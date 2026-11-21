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
import re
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
from verify_stack import VerificationError, verify  # noqa: E402

PROFILES = {
    'sqlite': ('sql-sqlite', 'sql', 'sqlite', {'backend-sqlite', 'frontend-sqlite'}),
    'postgres': ('sql-postgres', 'sql', 'postgresql', {'postgres', 'backend-postgres', 'frontend-postgres'}),
    's3': ('s3-minio', 's3', 's3-compatible', {'minio', 'backend-s3', 'frontend-s3'}),
}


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
    return subprocess.run(argv, env=env, cwd=cwd, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, check=check)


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



def _cli_document(output: str) -> dict:
    """Parse the CLI JSON even if Docker Compose prints container notices."""
    found = None
    for match in re.finditer(r'(?m)^\{\s*    _, expected_mode, provider, _ = PROFILES[profile]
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
        try:
            print(f'[{profile}] isolated project {project} (no existing data/containers touched)', flush=True)
            config_result = run(base + ['config', '--quiet'], env=env)
            if config_result.returncode != 0:
                raise RuntimeError('Compose config invalid')
            started = run(base + ['up', '-d', '--build'], env=env)
            if started.returncode:
                raise RuntimeError(started.stdout)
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
            if browser:
                e2e_env = {**env, 'IDM_E2E_TOKEN': token, 'IDM_E2E_PROFILE': profile,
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
                verify_seed_compose(base, env, profile, provider, backend_url,
                                    frontend_url, token, identity, timeout, project)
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
                except Exception:
                    pass
            # This project name is generated for this invocation, and -v only removes ITS volumes.
            result = run(base + ['down', '--volumes', '--remove-orphans'], env=env, check=False)
            if result.returncode != 0:
                print(f'[{profile}] WARNING: project cleanup failed; remove manually: {project}', file=sys.stderr)
            else:
                print(f'[{profile}] temporary containers + volumes removed; developer containers untouched', flush=True)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile', choices=('all', *PROFILES), default='all')
    p.add_argument('--with-seed', action='store_true', help='Add Stage 2.4 real Docker seed acceptance')
    p.add_argument('--skip-unit', action='store_true', help='Skip Python + desktop fake API tests (e.g. already run in CI)')
    p.add_argument('--skip-browser', action='store_true', help='Skip browser (not full acceptance)')
    p.add_argument('--skip-desktop', action='store_true', help='Skip PySide6 GUI (not full acceptance)')
    p.add_argument('--timeout', type=int, default=120, help='Seconds to wait for each Compose stack')
    args = p.parse_args()
    try:
        if not shutil.which('docker'):
            raise RuntimeError('Docker CLI not found. Start Docker Desktop (or Docker Engine).')
        run(['docker', 'compose', 'version'])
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
            completed = run([sys.executable, '-m', 'pytest', 'backend/tests', '-q'])
            print(completed.stdout[-3000:], flush=True)
            print('[unit] desktop fake API + GUI tests', flush=True)
            qt_env = os.environ.copy()
            qt_env.setdefault('QT_QPA_PLATFORM', 'offscreen')
            completed = run([sys.executable, '-m', 'unittest', 'discover', '-s', 'frontend_2/tests', '-p', 'test_*.py', '-v'], env=qt_env)
            print(completed.stdout[-3000:], flush=True)
        for profile in (PROFILES if args.profile == 'all' else (args.profile,)):
            exercise_profile(profile, browser=not args.skip_browser, desktop=not args.skip_desktop,
                             timeout=args.timeout, seed=args.with_seed)
        if args.with_seed:
            print('STAGE 2.4 FULL SEED MATRIX PASSED' if not (args.skip_browser or args.skip_desktop)
                  else 'STAGE 2.4 SEED MATRIX PASSED (some GUI checks skipped)', flush=True)
            return 0
        print('STAGE 1 FULL MATRIX PASSED' if not (args.skip_browser or args.skip_desktop)
              else 'STAGE 1 PARTIAL MATRIX PASSED (some E2E checks skipped)', flush=True)
        return 0
    except (OSError, RuntimeError, AssertionError, subprocess.CalledProcessError) as exc:
        print(f'STAGE 1 MATRIX FAILED: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
, output):
        try:
            doc, _ = json.JSONDecoder().raw_decode(output[match.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(doc, dict) and ("namespace" in doc or "records_count" in doc):
            found = doc
    if found is None:
        raise RuntimeError(f'No CLI JSON in Docker output: {output[-1800:]}')
    return found


def _seed_cli(base: list[str], env: dict[str, str], service: str,
              command: str, args: list[str] | None = None, *, exit_code: int = 0,
              json_result: bool = True) -> dict:
    """Run a one-shot CLI attached to the SAME disposable Compose storage.

    The API service must be stopped first; no second S3 writer is allowed.
    Docker run uses neither -P nor --service-ports, so no additional host
    ports are published. --no-deps prevents unrelated services starting.
    """
    argv = base + ['run', '--rm', '--no-deps', '-T', service,
                   'python', '-m', 'app.cli', command] + (args or [])
    result = run(argv, env=env, check=False)
    if result.returncode != exit_code:
        raise RuntimeError(
            f'Seed CLI expected exit {exit_code}, got {result.returncode}: '
            + result.stdout[-3500:]
        )
    return _cli_document(result.stdout) if json_result else {}


def _expect_seed_counts(report: dict, provider: str, *, created: dict,
                        skipped: dict, mode: str, status: str = 'ok') -> None:
    if (report.get('status') != status or report.get('mode') != mode
            or report.get('provider') != provider
            or report.get('create') != created or report.get('skip') != skipped
            or report.get('conflict_count') != 0):
        raise RuntimeError(f'Unexpected seed {mode} report: {report}')


def verify_seed_compose(base: list[str], env: dict[str, str], profile: str,
                        provider: str, backend_url: str, frontend_url: str,
                        token: str, identity: dict[str, str], timeout: int,
                        project: str) -> None:
    """Real seed CLI + REST + storage persistence, wholly inside disposable Docker."""
    service = {'sqlite': 'backend-sqlite', 'postgres': 'backend-postgres',
               's3': 'backend-s3'}[profile]
    namespace = f'stage2-auto-{uuid.uuid4().hex[:8]}'
    foreign_namespace = f'stage2-foreign-{uuid.uuid4().hex[:8]}'
    expected = {'domains': 3, 'projects': 10, 'classes': 30}
    zeros = {kind: 0 for kind in expected}

    def api(method: str, path: str, body: dict | None = None):
        code, payload, etag = catalog_live_request(
            backend_url, token, method, path, body,
        )
        if code not in (200, 201):
            raise RuntimeError(f'Seed REST {method} {path}: {code} {payload}')
        return payload, etag

    foreign, _ = api('POST', '/api/v1/domains', {
        'name': 'Существующая пользовательская запись',
        'slug': f'{foreign_namespace}-weld',
        'description': 'DO NOT MODIFY: isolated foreign seed test',
    })
    baseline, _ = api('GET', '/api/v1/storage/status')
    count_before = baseline['records_count']
    print(f'[{profile}] seed: stop API writer; inspect disposable {provider} storage...', flush=True)
    run(base + ['stop', service], env=env)
    if service in compose_services(project):
        raise RuntimeError('API writer did not stop before seed CLI')

    def seed(ns: str, *options: str, exit_code: int = 0, document: bool = True) -> dict:
        return _seed_cli(
            base, env, service, 'seed',
            ['--namespace', ns, '--projects', '10', *options],
            exit_code=exit_code, json_result=document,
        )

    preview = seed(namespace, '--dry-run')
    _expect_seed_counts(preview, provider, created=expected,
                        skipped=zeros, mode='dry-run')
    state_before = _seed_cli(base, env, service, 'status')
    if state_before.get('records_count') != count_before:
        raise RuntimeError('Dry-run changed persistent record count')

    # Errors must exit nonzero and must never mutate data.
    other_provider = 'postgresql' if provider != 'postgresql' else 'sqlite'
    failed = _seed_cli(
        base, env, service, 'seed',
        ['--namespace', namespace, '--projects', '10', '--apply',
         '--confirm-provider', other_provider],
        exit_code=1, json_result=False,
    )
    _ = failed
    seed(namespace, '--projects', '0', '--dry-run', exit_code=1, document=False)
    collision = seed(foreign_namespace, '--dry-run', exit_code=2)
    if collision.get('status') != 'conflict' or collision.get('conflict_count', 0) < 1:
        raise RuntimeError(f'Foreign domain collision not detected: {collision}')
    collision_apply = seed(
        foreign_namespace, '--apply', '--confirm-provider', provider, exit_code=2,
    )
    if collision_apply.get('status') != 'conflict':
        raise RuntimeError('Foreign domain seed apply was not blocked')
    state_after_negative = _seed_cli(base, env, service, 'status')
    if state_after_negative['records_count'] != count_before:
        raise RuntimeError('Negative seed cases changed persistent data')

    first = seed(namespace, '--apply', '--confirm-provider', provider)
    _expect_seed_counts(first, provider, created=expected,
                        skipped=zeros, mode='apply', status='applied')
    if first.get('created') != expected:
        raise RuntimeError(f'First seed must create 43 entities: {first}')
    count_after_first = _seed_cli(base, env, service, 'status')['records_count']
    # Each entity generates one immutable audit record on all three providers.
    if count_after_first != count_before + 86:
        raise RuntimeError(
            f'Expected 43 entities + 43 audit records; '
            f'count {count_before} -> {count_after_first}'
        )

    repeated = seed(namespace, '--apply', '--confirm-provider', provider)
    _expect_seed_counts(repeated, provider, created=zeros,
                        skipped=expected, mode='apply', status='applied')
    if repeated.get('created') != zeros:
        raise RuntimeError(f'Repeat seed created duplicates: {repeated}')
    after = seed(namespace, '--dry-run')
    _expect_seed_counts(after, provider, created=zeros,
                        skipped=expected, mode='dry-run')
    if _seed_cli(base, env, service, 'status')['records_count'] != count_after_first:
        raise RuntimeError('Repeat seed unexpectedly wrote business/audit records')

    # Recreate only the API. The SQL volume / PostgreSQL service / S3
    # bucket stays in place and must reload its catalog from persistent data.
    print(f'[{profile}] seed: recreate API, validate persisted Domain/Project/Class...', flush=True)
    run(base + ['up', '-d', '--no-deps', '--force-recreate', service], env=env)
    wait_for_api(backend_url, identity, frontend_url, timeout)
    check_services(compose_services(project), profile)
    persisted, _ = api('GET', '/api/v1/storage/status')
    if persisted['records_count'] != count_after_first:
        raise RuntimeError('Restart changed seed data or audit count')
    foreign_after, _ = api('GET', f'/api/v1/domains/{foreign["id"]}')
    if foreign_after != foreign:
        raise RuntimeError('Existing foreign Domain was modified by seed')

    domains, _ = api('GET', f'/api/v1/domains?limit=100&q={namespace}&sort=slug')
    projects, _ = api('GET', f'/api/v1/projects?limit=100&q={namespace}&sort=slug')
    if domains['total'] != 3 or projects['total'] != 10:
        raise RuntimeError('Seed Domain/Project pagination totals incorrect after restart')
    domain_by_slug = {entry['slug']: entry for entry in domains['items']}
    mechanics = domain_by_slug[f'{namespace}-mechanics']
    electronics = domain_by_slug[f'{namespace}-electronics']
    if mechanics['parent_id'] != electronics['id']:
        raise RuntimeError('Seed Domain hierarchy was not persisted')
    without_domain = 0
    original_class_codes = {'IMAGE', 'DEFECT', 'MIXED'}
    prefix = namespace.replace('-', '_').upper() + '_'
    for p in projects['items']:
        if p['domain_id'] is None:
            without_domain += 1
        if p.get('revision') != 1 or not p['slug'].startswith(namespace + '-project-'):
            raise RuntimeError('Seed project slug/revision differs from specification')
        classes, _ = api(
            'GET', f'/api/v1/projects/{p["id"]}/classes?limit=100&sort=code',
        )
        if classes['total'] != 3 or set(
            c['code'] for c in classes['items']
        ) != {prefix + suffix for suffix in original_class_codes}:
            raise RuntimeError(f'Seed classes missing for project {p["slug"]}')
        if {c['kind'] for c in classes['items']} != {'image', 'object', 'both'}:
            raise RuntimeError('Seed classes have incorrect kind values')
        if any(c['revision'] != 1 or not c['is_active'] for c in classes['items']):
            raise RuntimeError('Seed class revision/active state incorrect')
    if without_domain != 2:
        raise RuntimeError(f'Expected 2 projects without Domain, got {without_domain}')
    print(
        f'[{profile}] seed: PASS — dry-run=0 writes, '
        f'apply=3/10/30, repeat=0, conflict blocked, '
        f'43 records + 43 audit, REST/restart persisted',
        flush=True,
    )


def exercise_profile(profile: str, *, browser: bool, desktop: bool, timeout: int, seed: bool = False) -> None:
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
        try:
            print(f'[{profile}] isolated project {project} (no existing data/containers touched)', flush=True)
            config_result = run(base + ['config', '--quiet'], env=env)
            if config_result.returncode != 0:
                raise RuntimeError('Compose config invalid')
            started = run(base + ['up', '-d', '--build'], env=env)
            if started.returncode:
                raise RuntimeError(started.stdout)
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
            if browser:
                e2e_env = {**env, 'IDM_E2E_TOKEN': token, 'IDM_E2E_PROFILE': profile,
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
                except Exception:
                    pass
            # This project name is generated for this invocation, and -v only removes ITS volumes.
            result = run(base + ['down', '--volumes', '--remove-orphans'], env=env, check=False)
            if result.returncode != 0:
                print(f'[{profile}] WARNING: project cleanup failed; remove manually: {project}', file=sys.stderr)
            else:
                print(f'[{profile}] temporary containers + volumes removed; developer containers untouched', flush=True)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile', choices=('all', *PROFILES), default='all')
    p.add_argument('--skip-unit', action='store_true', help='Skip Python + desktop fake API tests (e.g. already run in CI)')
    p.add_argument('--skip-browser', action='store_true', help='Skip browser (not full acceptance)')
    p.add_argument('--skip-desktop', action='store_true', help='Skip PySide6 GUI (not full acceptance)')
    p.add_argument('--timeout', type=int, default=120, help='Seconds to wait for each Compose stack')
    args = p.parse_args()
    try:
        if not shutil.which('docker'):
            raise RuntimeError('Docker CLI not found. Start Docker Desktop (or Docker Engine).')
        run(['docker', 'compose', 'version'])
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
            completed = run([sys.executable, '-m', 'pytest', 'backend/tests', '-q'])
            print(completed.stdout[-3000:], flush=True)
            print('[unit] desktop fake API + GUI tests', flush=True)
            qt_env = os.environ.copy()
            qt_env.setdefault('QT_QPA_PLATFORM', 'offscreen')
            completed = run([sys.executable, '-m', 'unittest', 'discover', '-s', 'frontend_2/tests', '-p', 'test_*.py', '-v'], env=qt_env)
            print(completed.stdout[-3000:], flush=True)
        for profile in (PROFILES if args.profile == 'all' else (args.profile,)):
            exercise_profile(profile, browser=not args.skip_browser, desktop=not args.skip_desktop,
                             timeout=args.timeout)
        print('STAGE 1 FULL MATRIX PASSED' if not (args.skip_browser or args.skip_desktop)
              else 'STAGE 1 PARTIAL MATRIX PASSED (some E2E checks skipped)', flush=True)
        return 0
    except (OSError, RuntimeError, AssertionError, subprocess.CalledProcessError) as exc:
        print(f'STAGE 1 MATRIX FAILED: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
