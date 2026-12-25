"""Disposable, isolated stage-1 acceptance matrix (SQLite, PostgreSQL, S3/SILO).

Starts a separate Docker Compose project per profile, with unique host ports and
Docker volumes. Never stops/reuses the developer's idm-postgres/idm-minio, does
not edit .env, and removes ONLY its own temporary Compose project/volumes.

Every profile: verify actual Compose services, backend API/ready/diagnostic,
React -> POST via Playwright, and PySide6 -> POST through the real GUI.
For S3: prove an object survives forced replacement of the API container.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
from docker_desktop_lifecycle import (  # noqa: E402
    DockerLifecycleError,
    start_desktop_if_stopped,
    stop_desktop_if_owned,
)
from verify_stack import VerificationError, verify  # noqa: E402

PROFILES = {
    'sqlite': ('sql-sqlite', 'sql', 'sqlite', {'backend-sqlite', 'frontend-sqlite'}),
    'postgres': ('sql-postgres', 'sql', 'postgresql', {'postgres', 'backend-postgres', 'frontend-postgres'}),
    's3': ('s3-minio', 's3', 's3-compatible', {'minio', 'backend-s3', 'frontend-s3'}),
}


def verify_postgres_head(base, env):
    query = ("SELECT current_setting('server_version_num')::int / 10000, "
             "version_num FROM schema_migrations")
    result = run(base + ['exec', '-T', 'postgres', 'psql', '-XAt', '-v', 'ON_ERROR_STOP=1',
                         '-U', 'idm', '-d', 'idm', '-c', query], env=env)
    if result.stdout.strip() != '17|0010_history_compat':
        raise RuntimeError('Expected PostgreSQL 17 with exactly one migration head 0010_history_compat')
    print('[postgres] PostgreSQL 17 / 0010_history_compat PASS', flush=True)


def available_port(exclude: set[int]) -> int:
    """Choose a presently unused loopback TCP port; keep an in-process distinct set."""
    for _ in range(30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        if port not in exclude:
            exclude.add(port)
            return port
    raise RuntimeError('Could not allocate an unused host TCP port')


def make_env(profile: str, ports: dict[str, int], api_token: str, postgres_pass: str, s3_key: str) -> dict[str, str]:
    """All Compose interpolation values are supplied without touching project .env."""
    return {
        'API_TOKEN': api_token,
        'POSTGRES_PASSWORD': postgres_pass,
        'DATABASE_URL': f'postgresql+psycopg://idm:{postgres_pass}@postgres:5432/idm',
        'S3_ACCESS_KEY': 'idm-stage1-matrix',
        'S3_SECRET_KEY': s3_key,
        'IDM_COMPOSE_BACKEND_PORT': str(ports['backend']),
        'IDM_COMPOSE_FRONTEND_PORT': str(ports['frontend']),
        'IDM_COMPOSE_S3_PORT': str(ports['s3']),
        'IDM_COMPOSE_S3_CONSOLE_PORT': str(ports['console']),
    }


def expected_services(profile: str) -> set[str]:
    return set(PROFILES[profile][3])


def check_services(running: set[str], profile: str) -> None:
    expected = expected_services(profile)
    if running != expected:
        raise RuntimeError(f'Compose isolation failed for {profile}: expected services {sorted(expected)}, found {sorted(running)}')
    # Profile selection must not secretly start an unrelated database service.
    if profile == 's3' and any('postgres' in service or 'sqlite' in service for service in running):
        raise RuntimeError('S3 started a SQL service')
    if profile != 's3' and any('minio' in service or 's3' in service for service in running):
        raise RuntimeError('SQL started an S3 service')


def run(argv: list[str], *, env: dict[str, str] | None = None, cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    print('+', ' '.join(argv[:5]), '...' if len(argv) > 5 else '', flush=True)
    # Never log env_file contents, API_TOKEN, or database passwords.
    result = subprocess.run(argv, env=env, cwd=cwd, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, check=False, errors='replace')
    if check and result.returncode:
        print(f'[command failed] exit={result.returncode}: {argv[0]} '
              f'{" ".join(argv[1:5])}', file=sys.stderr, flush=True)
        # Preserve the actual pytest traceback instead of reducing every failure
        # to the same uninformative CalledProcessError message.
        if result.stdout:
            print('[command output — last 16000 characters]', file=sys.stderr, flush=True)
            print(result.stdout[-16000:], file=sys.stderr, flush=True)
        raise subprocess.CalledProcessError(result.returncode, argv, output=result.stdout)
    return result


def compose_base(project: str, env_file: Path, profile: str) -> list[str]:
    return ['docker', 'compose', '--project-name', project,
            '--env-file', str(env_file), '-f', str(ROOT / 'infra/compose.yml'),
            '--profile', PROFILES[profile][0]]


def compose_services(project: str) -> set[str]:
    # Docker labels make the check independent of active profiles and Compose CLI output shape.
    result = run(['docker', 'ps', '--filter', f'label=com.docker.compose.project={project}', '--format', '{{.Names}}'])
    services = set()
    for name in result.stdout.splitlines():
        # Docker Compose v2: <project>-<service>-<ordinal>; profile names contain hyphens.
        if not name.startswith(project + '-'):
            raise RuntimeError(f'Unexpected container belonging to test project: {name}')
        if '-' not in name[len(project) + 1:]:
            raise RuntimeError(f'Unexpected Compose container name: {name}')
        service, suffix = name[len(project) + 1:].rsplit('-', 1)
        if not suffix.isdigit():
            raise RuntimeError(f'Unexpected Compose container ordinal: {name}')
        services.add(service)
    return services


def wait_for_api(base_url: str, env: dict[str, str], frontend: str, timeout: int) -> dict:
    last = 'Not started'
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        try:
            # The real status/self-test is retried only while the stack starts.
            return verify(base_url, frontend, env, include_frontend=True)
        except (VerificationError, OSError, json.JSONDecodeError, ValueError, TimeoutError) as exc:
            last = str(exc)
            time.sleep(2)
    raise RuntimeError(f'Stack not ready within {timeout}s: {last}')


def s3_persistence_before_recreate(s3_port: int, key: str) -> tuple[object, str, bytes]:
    """Create a disposable object directly in S3; verify it after backend recreation."""
    import boto3
    from botocore.config import Config

    client = boto3.client('s3', endpoint_url=f'http://127.0.0.1:{s3_port}', region_name='us-east-1',
                          aws_access_key_id='idm-stage1-matrix', aws_secret_access_key=key,
                          config=Config(s3={'addressing_style': 'path'}))
    object_key = f'idm/v1/system/acceptance/{uuid.uuid4().hex}.json'
    payload = json.dumps({'case': 'backend-container-recreated', 'id': uuid.uuid4().hex}).encode()
    client.put_object(Bucket='image-dataset-manager', Key=object_key, Body=payload,
                      ContentType='application/json')
    return client, object_key, payload


def verify_s3_persistence(client: object, key: str, expected: bytes) -> None:
    actual = client.get_object(Bucket='image-dataset-manager', Key=key)['Body'].read()
    if actual != expected:
        raise RuntimeError('S3 object changed/lost after backend container replacement')


def catalog_live_request(base_url: str, token: str, method: str, path: str,
                            payload: dict | None = None, etag: str | None = None) -> tuple[int, dict, str | None]:
    """Minimal live HTTP client for isolated SQL/S3 catalog acceptance."""
    headers = {'Authorization': f'Bearer {token}'}
    if payload is not None:
        headers['Content-Type'] = 'application/json'
    if etag is not None:
        headers['If-Match'] = etag
    request = Request(
        base_url + path, method=method, headers=headers,
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8') if payload is not None else None,
    )
    try:
        with urlopen(request, timeout=20) as response:
            body = response.read()
            return response.status, json.loads(body) if body else {}, response.headers.get('ETag')
    except HTTPError as exc:
        body = exc.read()
        details = json.loads(body) if body else {}
        return exc.code, details, exc.headers.get('ETag')


def verify_catalog_live(base_url: str, token: str, previous: dict | None = None) -> dict:
    """Exercise provider-neutral Domain/Project/Class REST and restart recovery."""
    def call(method, path, payload=None, etag=None):
        return catalog_live_request(
            base_url, token, method, path, payload, etag,
        )
    if previous is None:
        code, area, _ = call('POST', '/api/v1/domains', {
            'name': 'Предметная область', 'slug': 'stage2-s3-area',
        })
        if code != 201:
            raise RuntimeError(f'S3 catalog Domain POST failed: {code} {area}')
        code, item, etag = call('POST', '/api/v1/projects', {
            'name': 'Сохранённый проект', 'slug': 'stage2-s3-project',
            'domain_id': area['id'],
        })
        if code != 201 or etag != '"rev-1"':
            raise RuntimeError(f'S3 catalog Project POST failed: {code} {item}')
        code, klass, _ = call('POST', f'/api/v1/projects/{item["id"]}/classes', {
            'name': 'Трещина', 'code': 'CRACK', 'color_hex': '#112233', 'kind': 'object',
        })
        if code != 201:
            raise RuntimeError(f'S3 catalog Class POST failed: {code} {klass}')
        code, result, _ = call('PATCH', f'/api/v1/projects/{item["id"]}', {
            'name': 'Проект после обновления',
        }, etag)
        if code != 200 or result.get('revision') != 2:
            raise RuntimeError(f'S3 catalog Project PATCH failed: {code} {result}')
        code, result, _ = call('PATCH', f'/api/v1/projects/{item["id"]}', {
            'name': 'Устаревшее изменение',
        }, etag)
        if code != 412:
            raise RuntimeError(f'S3 catalog stale If-Match must be 412: {code} {result}')
        previous = {'domain': area['id'], 'project': item['id'], 'klass': klass['id']}
    code, result, etag = call('GET', f'/api/v1/projects/{previous["project"]}')
    if code != 200 or result.get('name') != 'Проект после обновления' or etag != '"rev-2"':
        raise RuntimeError(f'S3 catalog persistence failed: {code} {result}')
    code, result, _ = call('GET', f'/api/v1/classes/{previous["klass"]}')
    if code != 200 or result.get('code') != 'CRACK':
        raise RuntimeError(f'S3 catalog Class persistence failed: {code} {result}')
    code, result, _ = call('GET', '/api/v1/projects?limit=1&offset=0')
    if code != 200 or result.get('total') != 1:
        raise RuntimeError(f'S3 catalog pagination failed: {code} {result}')
    return previous


def require_docker_engine(*, auto_start: bool = False, docker_startup_timeout: int = 360) -> bool:
    """Check Linux daemon; optionally start a STOPPED Windows Docker Desktop.

    Returns True only when this test invocation started Docker Desktop.
    """
    result = run(['docker', 'info', '--format', '{{.OSType}}'], check=False)
    started = False
    if result.returncode != 0:
        if not auto_start:
            raise RuntimeError(
                'Docker Engine is unavailable. Start Docker Desktop, wait until '
                'Linux Engine is running; or use --start-docker to opt in to '
                'automated startup. No isolated Compose resources have been created.'
            )
        started = start_desktop_if_stopped(wait_seconds=docker_startup_timeout)
        result = run(['docker', 'info', '--format', '{{.OSType}}'], check=False)
        if result.returncode:
            raise RuntimeError(
                'Docker Desktop was launched, but Linux Engine is still not '
                'available. Desktop was left running for diagnosis.'
            )
    if result.stdout.strip().lower() != 'linux':
        raise RuntimeError(
            f'Docker Engine is in {result.stdout.strip() or "unknown"} container mode; '
            'the acceptance matrix requires Linux containers. '
            'In Docker Desktop switch to Linux containers.'
        )
    return started


def prepare_images(base, env, profile):
    """Build each clean profile once. Never start containers after a failed build."""
    if env.get("IDM_MASTER_CLEAN_BUILD") != "1":
        return "--build"
    print(f'[{profile}] clean Docker build (no layer cache, pull base images)...', flush=True)
    # Serialize API and UI builds to limit peak memory on Docker Desktop.
    for component in ("backend", "frontend"):
        service = f"{component}-{profile}"
        print(f"[{profile}] building {service}", flush=True)
        run(base + ["build", "--no-cache", "--pull", service],
            env=dict(env, BUILDKIT_PROGRESS="plain"))
    print(f'[{profile}] CLEAN BUILD PASS', flush=True)
    return "--no-build"


def exercise_profile(profile: str, *, browser: bool, desktop: bool, timeout: int,
                     seed: bool = False) -> None:
    _, expected_mode, provider, _ = PROFILES[profile]
    project = f'idm-stage1-{uuid.uuid4().hex[:10]}'
    chosen: set[int] = set()
    ports = {name: available_port(chosen) for name in ('backend', 'frontend', 's3', 'console')}
    token = secrets.token_urlsafe(32)
    pg_pass = secrets.token_urlsafe(24)
    s3_password = secrets.token_urlsafe(24)
    config = make_env(profile, ports, token, pg_pass, s3_password)
    backend_url = f'http://127.0.0.1:{ports["backend"]}'
    frontend_url = f'http://127.0.0.1:{ports["frontend"]}'
    env = os.environ.copy()
    # Prevent local PyCharm/IDE variables from overriding selected Compose interpolation.
    for prefix in ('STORAGE_MODE', 'DATABASE_URL', 'S3_ENDPOINT_URL', 'S3_BUCKET',
                   'S3_REGION', 'S3_ACCESS_KEY', 'S3_SECRET_KEY', 'S3_PREFIX',
                   'COMPOSE_PROFILES'):
        env.pop(prefix, None)
    env.update(config)
    # Backends are isolated and there are no preexisting containers under this project name.
    with tempfile.TemporaryDirectory(prefix='idm_stage1_') as tmp:
        env_file = Path(tmp) / 'compose.env'
        env_file.write_text(''.join(f'{k}={v}\n' for k, v in config.items()), encoding='utf-8')
        # POSIX permissions where supported; on Windows the temporary directory is private.
        try:
            env_file.chmod(0o600)
        except OSError:
            pass
        base = compose_base(project, env_file, profile)
        s3_fixture = None
        s3_catalog_fixture = None
        started_compose_up = False
        try:
            print(f'[{profile}] isolated project {project} (no existing data/containers touched)', flush=True)
            print(f'[{profile}] validate isolated Compose configuration...', flush=True)
            config_result = run(base + ['config', '--quiet'], env=env)
            if config_result.returncode != 0:
                raise RuntimeError('Compose config invalid')
            build_mode = prepare_images(base, env, profile)
            print(f'[{profile}] start isolated Compose services...', flush=True)
            started_compose_up = True  # An interrupted "up" may create partial resources.
            started = run(base + ['up', '-d', build_mode], env=env)
            if started.returncode:
                raise RuntimeError(started.stdout)
            print(f'[{profile}] verify running services...', flush=True)
            running = compose_services(project)
            check_services(running, profile)
            print(f'[{profile}] independent services: {", ".join(sorted(running))}', flush=True)
            identity = {
                'API_TOKEN': token,
                'STORAGE_MODE': expected_mode,
                'DATABASE_URL': 'sqlite:////data/idm.sqlite3' if profile == 'sqlite' else config['DATABASE_URL'],
            }
            print(f'[{profile}] FastAPI + React HTML + storage self-test...', flush=True)
            result = wait_for_api(backend_url, identity, frontend_url, timeout)
            assert result['provider'] == provider and result['frontend_http'] == 'passed'
            if profile == 'postgres' and env.get('IDM_STAGE65_INSTALL') == '1':
                verify_postgres_head(base, env)
            if browser:
                e2e_env = {**env, 'IDM_E2E_CATALOG': '1', 'IDM_E2E_TOKEN': token, 'IDM_E2E_PROFILE': profile,
                           'IDM_E2E_BASE_URL': frontend_url}
                print(f'[{profile}] Playwright React -> real API...', flush=True)
                result = run(['npm.cmd' if os.name == 'nt' else 'npm', 'run', 'test:e2e'], env=e2e_env, cwd=ROOT / 'frontend')
                print(result.stdout[-3500:], flush=True)
            if desktop:
                qt_env = {**env, 'IDM_E2E_TOKEN': token, 'IDM_EXPECTED_MODE': expected_mode,
                          'IDM_EXPECTED_PROVIDER': provider, 'IDM_LIVE_BACKEND_URL': backend_url}
                qt_env.setdefault('QT_QPA_PLATFORM', 'offscreen')
                print(f'[{profile}] PySide6 real GUI -> real API...', flush=True)
                result = run([sys.executable, str(ROOT / 'scripts/verify_desktop_gui.py')], env=qt_env)
                print(result.stdout[-2000:], flush=True)
                if seed:
                    # Mutating Qt CRUD E2E runs only with disposable Compose volumes.
                    qt_catalog_env = {**qt_env, 'IDM_E2E_DESKTOP_CATALOG': '1'}
                    print(f'[{profile}] PySide6 catalog CRUD -> real API...', flush=True)
                    qt_catalog = run(
                        [sys.executable, str(ROOT / 'scripts/verify_desktop_catalog.py')],
                        env=qt_catalog_env,
                    )
                    print(qt_catalog.stdout[-2600:], flush=True)
            print(f'[{profile}] catalog: Domain/Project/Class REST, PATCH/ETag and pagination...', flush=True)
            s3_catalog_fixture = verify_catalog_live(backend_url, token)
            if profile == 's3':
                print('[s3] persistence: create object, recreate ONLY FastAPI container, read object...', flush=True)
                s3_fixture = s3_persistence_before_recreate(ports['s3'], s3_password)
                result = run(base + ['up', '-d', '--no-deps', '--force-recreate', 'backend-s3'], env=env)
                print(result.stdout[-1500:], flush=True)
                check_services(compose_services(project), profile)
                wait_for_api(backend_url, identity, frontend_url, timeout)
                verify_s3_persistence(*s3_fixture)
                verify_catalog_live(backend_url, token, previous=s3_catalog_fixture)
                print('[s3] object and Domain/Project/Class survived backend container replacement: PASS', flush=True)
            if seed:
                import stage2_seed_matrix
                stage2_seed_matrix.verify_seed_compose(
                    sys.modules[__name__], base, env, profile, provider,
                    backend_url, frontend_url, token, identity, timeout, project,
                )
            print(f'[{profile}] PASS — isolated Compose, API, React' +
                  (', Playwright' if browser else '') + (', PySide6' if desktop else ''), flush=True)
        except subprocess.CalledProcessError as exc:
            print(f'[{profile}] command failed: {exc.stdout[-6000:] if exc.stdout else str(exc)}', file=sys.stderr)
            raise
        finally:
            if s3_fixture:
                client, object_key, _ = s3_fixture
                try:
                    client.delete_object(Bucket='image-dataset-manager', Key=object_key)
                    client.close()
                except Exception as exc:  # noqa: BLE001 - still run Compose teardown
                    # Never include credentials or endpoint details in cleanup diagnostics.
                    print(f'[s3] object cleanup warning: {type(exc).__name__}', file=sys.stderr)
            # Compose config validation cannot create a container or volume.
            # Only attempt cleanup if Compose "up" was actually attempted.
            if not started_compose_up:
                print(f'[{profile}] Compose up was not attempted; no test containers/volumes '
                      'created by this profile.', flush=True)
            else:
                # This project name is unique to this run. Never clean all Docker resources.
                original_error = sys.exc_info()[0] is not None
                result = run(base + ['down', '--volumes', '--remove-orphans', '--rmi', 'local'], env=env, check=False)
                if result.returncode != 0:
                    print(f'[{profile}] WARNING: Docker cleanup could not be confirmed for '
                          f'disposable project {project}. Once Docker Desktop is running, '
                          'inspect its containers/volumes by compose project label and '
                          'remove only this isolated project. Do not run docker volume prune.',
                          file=sys.stderr, flush=True)
                    if original_error:
                        # Do not replace the original failure (e.g. Docker daemon unavailable)
                        # with an unhelpful secondary cleanup exception.
                        print(f'[{profile}] preserving original test/startup failure.',
                              file=sys.stderr, flush=True)
                    else:
                        raise RuntimeError(
                            f'Isolated Compose cleanup failed for disposable project {project}'
                        )
                else:
                    print(f'[{profile}] temporary containers + volumes removed; '
                          'developer containers untouched', flush=True)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile', choices=('all', *PROFILES), default='all')
    p.add_argument('--with-seed', action='store_true',
                   help='Run Stage 2.4 live seed checks in each disposable Compose profile')
    p.add_argument('--skip-unit', action='store_true', help='Skip Python + desktop fake API tests (e.g. already run in CI)')
    p.add_argument('--skip-browser', action='store_true', help='Skip browser (not full acceptance)')
    p.add_argument('--skip-desktop', action='store_true', help='Skip PySide6 GUI (not full acceptance)')
    p.add_argument('--timeout', type=int, default=120, help='Seconds to wait for each Compose stack')
    p.add_argument('--start-docker', action='store_true',
                   help='Windows only: start Docker Desktop if confirmed stopped; never restart an active engine')
    p.add_argument('--docker-startup-timeout', type=int, default=360,
                   help='Overall Linux Engine readiness wait after cold start (15–900 seconds; default 360)')
    p.add_argument('--stop-started-docker', action='store_true',
                   help='After tests, stop Desktop ONLY if this run started it and no containers remain running')
    args = p.parse_args()
    if args.stop_started_docker and not args.start_docker:
        p.error('--stop-started-docker requires --start-docker')
    if not 15 <= args.docker_startup_timeout <= 900:
        p.error('--docker-startup-timeout must be between 15 and 900 seconds')
    started_docker = False
    matrix_success = False
    try:
        if not args.skip_unit:
            print('[preflight] Verify isolated AnyIO/httpx2 test dependencies...', flush=True)
            preflight = run([sys.executable, str(ROOT / 'scripts/check_test_dependencies.py')])
            print(preflight.stdout[-1600:], flush=True)
        if not shutil.which('docker'):
            raise RuntimeError('Docker CLI not found. Start Docker Desktop (or Docker Engine).')
        run(['docker', 'compose', 'version'])
        started_docker = require_docker_engine(
            auto_start=args.start_docker,
            docker_startup_timeout=args.docker_startup_timeout,
        )
        print('[preflight] Docker Linux Engine: READY' +
              (' (Desktop CLI startup; optional shutdown eligible)'
               if started_docker else ' (pre-existing or legacy GUI startup)'), flush=True)
        if not args.skip_browser:
            if not (ROOT / 'frontend/node_modules/@playwright/test').is_dir():
                raise RuntimeError('Install frontend: cd frontend; npm install; npx playwright install chromium')
            if not shutil.which('npm.cmd' if os.name == 'nt' else 'npm'):
                raise RuntimeError('npm not found in PATH')
        if not args.skip_desktop:
            try:
                import PySide6  # noqa: F401
            except ImportError as exc:
                raise RuntimeError('PySide6 missing. Install: python -m pip install -r frontend_2/requirements.txt') from exc
        if not args.skip_unit:
            print('[unit] Python backend tests', flush=True)
            completed = run([sys.executable, '-m', 'pytest', 'backend/tests', '-q', '-rs'])
            print(completed.stdout[-3000:], flush=True)
            print('[unit] desktop fake API + GUI tests', flush=True)
            qt_env = os.environ.copy()
            qt_env['QT_QPA_PLATFORM'] = 'offscreen'
            qt_env['PYTHONNOUSERSITE'] = '1'
            qt_env['PYTHONFAULTHANDLER'] = '1'
            completed = run([sys.executable, '-m', 'scripts.run_qt_stability'], env=qt_env)
            print(completed.stdout[-3000:], flush=True)
        for profile in (PROFILES if args.profile == 'all' else (args.profile,)):
            exercise_profile(profile, browser=not args.skip_browser, desktop=not args.skip_desktop,
                             timeout=args.timeout, seed=args.with_seed)
            if (os.environ.get('IDM_STAGE65_INSTALL') == '1'
                    and os.environ.get('IDM_MASTER_CLEAN_BUILD') == '1' and args.with_seed
                    and not args.skip_browser and not args.skip_desktop):
                print(f'[{profile}] CLEAN INSTALL PASS', flush=True)
        full_matrix = (
            args.profile == 'all' and not (
                args.skip_unit or args.skip_browser or args.skip_desktop
            )
        )
        if args.with_seed:
            print('STAGE 2.4 FULL SEED MATRIX PASSED' if full_matrix
                  else 'STAGE 2.4 PARTIAL SEED MATRIX PASSED (one or more checks omitted)',
                  flush=True)
            matrix_success = True
            return 0
        print('STAGE 1 FULL MATRIX PASSED' if full_matrix
              else 'STAGE 1 PARTIAL MATRIX PASSED (one or more checks omitted)', flush=True)
        matrix_success = True
        return 0
    except (OSError, RuntimeError, AssertionError, subprocess.CalledProcessError) as exc:
        print(f'STAGE 1 MATRIX FAILED: {exc}', file=sys.stderr)
        return 1
    finally:
        if args.stop_started_docker:
            if not matrix_success:
                print('[docker] Matrix failed or did not finish; leaving Docker Desktop '
                      'running for diagnosis. No automatic shutdown attempted.',
                      file=sys.stderr, flush=True)
            else:
                try:
                    stop_desktop_if_owned(started_this_run=started_docker)
                except DockerLifecycleError as exc:
                    # Shutdown is optional; never hide a real test result.
                    print(f'[docker] WARNING: {exc}', file=sys.stderr, flush=True)


if __name__ == '__main__':
    raise SystemExit(main())
