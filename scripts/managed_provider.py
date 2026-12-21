"""Explicit, non-destructive provisioning of a new local Windows Docker provider."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from install_windows import clean_environment, create_state
from installed_permissions import protect_state, safe_acl_failure
from installed_profiles import load_profile
from installed_sqlite_backup import atomic_json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from idm_lifecycle import exclusive  # noqa: E402

LABEL = "idm.cd.managed-provider"
PG_IMAGE = "postgres:17-alpine@sha256:69bacad2d537e24ac7f3e54cf875c3f0c2e8a985a40db3f63d27ab777748cd67"
SILO_IMAGE = "pgsty/silo:RELEASE.2026-11-12T00-00-00Z@sha256:c20d112390b9a9ce8c11b8af95ad35bcaa62f4759663c09c936cd8d2b511f329"
SPECS = {
    "postgres": (PG_IMAGE, 5432, "/var/lib/postgresql/data"),
    "s3": (SILO_IMAGE, 9000, "/data"),
}
IDENTITY = re.compile(r"[a-f0-9]{32}")
CID = re.compile(r"[a-f0-9]{64}")
RECEIPT = "provider.json"


def docker_call(docker, *args, env=None, timeout=30, stdin=None):
    result = subprocess.run([*docker, *args], cwd=ROOT, env=env, capture_output=True,
                            text=True, check=False, timeout=timeout, input=stdin)
    if result.returncode:
        # Do not include raw Docker output, profile values or subprocess arguments.
        raise RuntimeError("Docker command failed: " + args[0])
    return result.stdout.strip()


def local_docker():
    if os.name != "nt":
        raise RuntimeError("Local provisioning requires Windows Docker Desktop")
    exe = shutil.which("docker.exe")
    if not exe:
        raise RuntimeError("Docker CLI is required")
    if os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        raise RuntimeError("Unset Docker endpoint overrides")
    context = docker_call([exe], "context", "show")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", context):
        raise RuntimeError("Invalid Docker context")
    doc = json.loads(docker_call([exe], "context", "inspect", context))
    host = doc[0]["Endpoints"]["docker"]["Host"]
    if not re.fullmatch(r"npipe:////\./pipe/[A-Za-z0-9_.-]+", host, flags=re.I):
        raise RuntimeError("Only a local Windows Docker named pipe is supported")
    docker = [exe, "--context", context]
    if docker_call(docker, "info", "--format", "{{.OSType}}") != "linux":
        raise RuntimeError("Docker Linux Engine is required")
    engine = docker_call(docker, "info", "--format", "{{.ID}}")
    if not engine or len(engine) > 128 or any(c.isspace() for c in engine):
        raise RuntimeError("Cannot identify Docker Engine")
    return docker, context, engine


def valid_port(port):
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Use an explicit loopback host port between 1024 and 65535")
    return port


def names(mode, identity):
    if mode not in SPECS or not isinstance(identity, str) or not IDENTITY.fullmatch(identity):
        raise ValueError("Invalid managed provider identity")
    name = "idm-managed-" + mode + "-" + identity
    return name, name + "-data"


def provider_spec(mode, identity, port, password):
    name, volume = names(mode, identity)
    valid_port(port)
    image, internal, mount = SPECS[mode]
    args = ["run", "-d", "--name", name, "--label", LABEL + "=" + identity,
            "--restart", "unless-stopped", "--publish", f"127.0.0.1:{port}:{internal}",
            "--mount", f"type=volume,source={volume},target={mount}"]
    if mode == "postgres":
        env = {"POSTGRES_USER": "idm", "POSTGRES_DB": "idm", "POSTGRES_PASSWORD": password}
        profile = {"storage": mode, "host": "127.0.0.1", "port": port, "database": "idm",
                   "username": "idm", "password": password, "sslmode": "disable"}
        command = []
    else:
        access = "idm_" + identity
        env = {"MINIO_ROOT_USER": access, "MINIO_ROOT_PASSWORD": password}
        profile = {"storage": mode, "endpoint": f"http://127.0.0.1:{port}",
                   "bucket": "idm-" + identity, "prefix": "idm/v1", "region": "us-east-1",
                   "access_key": access, "secret_key": password}
        command = ["server", "/data", "--console-address", ":9001"]
    for key in env:
        args += ["-e", key]
    return args + [image] + command, env, profile


def safe_root(root, *, new):
    root = root.absolute()
    if root.resolve() != root or root.is_symlink() or not root.parent.is_dir():
        raise ValueError("Choose an ordinary local directory with an existing parent")
    if os.name == "nt" and (not root.drive or root.drive.startswith("\\\\")):
        raise ValueError("Choose a local drive")
    if root == ROOT or root.is_relative_to(ROOT) or ROOT.is_relative_to(root):
        raise ValueError("Provider registry must be separate from application source")
    if new and root.exists():
        raise ValueError("Provider registry already exists; no adoption or overwrite")
    if not new and not root.is_dir():
        raise ValueError("Provider registry does not exist")
    return root


def owned_volume(docker, doc):
    _, volume = names(doc["mode"], doc["identity"])
    value = json.loads(docker_call(docker, "volume", "inspect", "--format",
                                   "{{json .}}", volume))
    if (value.get("Name") != volume or value.get("Driver") != "local" or value.get("Options")
            or (value.get("Labels") or {}).get(LABEL) != doc["identity"]):
        raise RuntimeError("Managed volume ownership not confirmed")


def owned_container(docker, doc):
    name, volume = names(doc["mode"], doc["identity"])
    cid = doc["container_id"]
    if not isinstance(cid, str) or not CID.fullmatch(cid):
        raise ValueError("Invalid managed container ID")
    image, internal, mount = SPECS[doc["mode"]]
    # Narrow inspect fields only: Config.Env contains secrets.
    def inspect(template):
        return docker_call(docker, "inspect", "--type", "container", "--format", template, cid)
    if (inspect("{{.Id}}") != cid or inspect("{{.Name}}") != "/" + name
            or inspect('{{index .Config.Labels "' + LABEL + '"}}') != doc["identity"]
            or inspect("{{.Config.Image}}") != image):
        raise RuntimeError("Managed container ownership not confirmed")
    mounts = json.loads(inspect("{{json .Mounts}}"))
    if (not isinstance(mounts, list) or len(mounts) != 1 or mounts[0].get("Type") != "volume"
            or mounts[0].get("Name") != volume or mounts[0].get("Destination") != mount
            or mounts[0].get("RW") is not True):
        raise RuntimeError("Managed container volume mismatch")
    bindings = json.loads(inspect("{{json .HostConfig.PortBindings}}"))
    if bindings != {f"{internal}/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(doc["port"])}]}:
        raise RuntimeError("Managed container port binding mismatch")
    owned_volume(docker, doc)
    return inspect("{{.State.Status}}")


def wait_ready(docker, doc):
    if owned_container(docker, doc) != "running":
        raise RuntimeError("Managed container is not running")
    mode = doc["mode"]
    args = ("pg_isready", "-h", "127.0.0.1", "-U", "idm", "-d", "idm") if mode == "postgres" else (
        "silo", "healthcheck", "ready")
    deadline = time.monotonic() + 120
    while True:
        try:
            docker_call(docker, "exec", doc["container_id"], *args, timeout=10)
            with socket.create_connection(("127.0.0.1", doc["port"]), timeout=3):
                pass
            return
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            if time.monotonic() >= deadline:
                raise RuntimeError("Managed provider readiness timeout") from None
            time.sleep(1)


INITIALIZE = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from fastapi.testclient import TestClient
from app.core.config import get_settings
from app.main import create_app
from app.storage.installed_attach import check_existing
settings = get_settings()
# Initialization permissions exist only for this explicit child process.
settings = settings.model_copy(update={
    "auto_migrate": settings.storage_mode == "sql",
    "s3_allow_initialize": settings.storage_mode == "s3",
})
with TestClient(create_app(settings, job_handlers={})) as client:
    if client.get("/api/v1/health/ready").json() != {"status": "ready"}:
        raise RuntimeError("Provider not ready")
check_existing(settings.model_copy(update={"auto_migrate": False, "s3_allow_initialize": False}))
if settings.storage_mode == "sql":
    # The new container's administrator is retained only in its protected
    # initialization-state. Publish a separate non-owner login for normal IDM.
    sys.path.insert(0, str(Path(sys.argv[1]).parent / "scripts"))
    from managed_provider import create_postgres_runtime
    create_postgres_runtime(Path(sys.argv[2]))
else:
    sys.path.insert(0, str(Path(sys.argv[1]).parent / "scripts"))
    from managed_provider import create_s3_runtime
    create_s3_runtime(Path(sys.argv[2]), settings)
"""


def pg_connection(profile):
    import psycopg

    return psycopg.connect(host=profile["host"], port=profile["port"],
                           dbname=profile["database"], user=profile["username"],
                           password=profile["password"], sslmode=profile["sslmode"],
                           connect_timeout=5)


def verify_postgres_runtime(profile):
    """Read-only privilege checks for newly managed PostgreSQL runtime logins."""
    if profile["storage"] != "postgres" or profile["username"] != "idm_runtime":
        raise RuntimeError("Managed PostgreSQL runtime identity mismatch")
    with pg_connection(profile) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT NOT rolsuper AND NOT rolcreatedb AND NOT rolcreaterole
                       AND NOT rolreplication AND NOT rolbypassrls,
                       NOT has_schema_privilege(current_user, 'public', 'CREATE'),
                       NOT has_database_privilege(current_user, current_database(), 'TEMP'),
                       has_table_privilege(current_user, 'public.schema_migrations', 'SELECT'),
                       NOT has_table_privilege(current_user, 'public.schema_migrations', 'INSERT'),
                       NOT has_table_privilege(current_user, 'public.schema_migrations', 'UPDATE'),
                       NOT has_table_privilege(current_user, 'public.schema_migrations', 'DELETE'),
                       NOT has_table_privilege(current_user, 'public.schema_migrations', 'TRUNCATE')
                FROM pg_roles WHERE rolname = current_user
            """)
            if cur.fetchone() != (True,) * 8:
                raise RuntimeError("Managed PostgreSQL runtime privileges are too broad")
    return True


def create_postgres_runtime(root):
    """Called only during explicit provisioning of a brand new owned container."""
    import psycopg
    from psycopg import sql

    path = root / "pending-profile.json"
    doc = json.loads((root / RECEIPT).read_text(encoding="utf-8"))
    docker, context, engine = local_docker()
    if (doc.get("mode") != "postgres" or doc.get("phase") != "container-created"
            or doc.get("status") != "RUNNING" or (doc.get("context"), doc.get("engine")) != (context, engine)
            or owned_container(docker, doc) != "running"):
        raise RuntimeError("Managed PostgreSQL ownership not confirmed for role provisioning")
    admin = json.loads(path.read_text(encoding="utf-8"))
    if (admin.get("storage") != "postgres" or admin.get("database") != "idm"
            or admin.get("username") != "idm" or admin.get("host") != "127.0.0.1"
            or admin.get("port") != doc["port"]):
        raise RuntimeError("Unexpected managed PostgreSQL initialization identity")
    runtime = dict(admin, username="idm_runtime", password=secrets.token_hex(24))
    # All SQL identifiers are fixed for the newly initialized database. No SQL
    # is run against attached/existing providers. Never log the generated secret.
    try:
        with pg_connection(admin) as conn:
            with conn.cursor() as cur:
                cur.execute(sql.SQL("CREATE ROLE idm_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                                    "NOREPLICATION NOBYPASSRLS PASSWORD {}").format(sql.Literal(runtime["password"])))
                cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                cur.execute("REVOKE CONNECT, TEMPORARY ON DATABASE idm FROM PUBLIC")
                cur.execute("GRANT CONNECT ON DATABASE idm TO idm_runtime")
                cur.execute("GRANT USAGE ON SCHEMA public TO idm_runtime")
                cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO idm_runtime")
                cur.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO idm_runtime")
                cur.execute("REVOKE INSERT, UPDATE, DELETE ON public.schema_migrations FROM idm_runtime")
        verify_postgres_runtime(runtime)
    except psycopg.Error:
        raise RuntimeError("Managed PostgreSQL runtime role provisioning failed") from None
    atomic_json(path, runtime)


def s3_runtime_profile(identity, port, secret):
    _, _, profile = provider_spec("s3", identity, port, secret)
    return dict(profile, access_key="idm_runtime_" + identity)


def s3_runtime_policy(identity):
    names("s3", identity)
    bucket = "arn:aws:s3:::idm-" + identity
    # HeadBucket also requires ListBucket. Listing is bucket-wide; object
    # access is restricted to the IDM prefix of this dedicated bucket.
    return {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["s3:GetBucketLocation", "s3:ListBucket"],
         "Resource": [bucket]},
        {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
         "Resource": [bucket + "/idm/v1/*"]},
    ]}


# The pinned SILO image already contains mcli. Use its container-local root
# credentials, never pass them to Windows argv or persist an admin alias.
# mcli user add accepts the new secret on stdin; policy create reads /dev/stdin.
SILO_ADMIN = """set -eu
config=$(mktemp -d)
trap 'rm -rf -- "$config"' EXIT
export MC_HOST_idm="http://${MINIO_ROOT_USER}:${MINIO_ROOT_PASSWORD}@127.0.0.1:9000"
export MC_UPDATE=off NO_PROXY=127.0.0.1 no_proxy=127.0.0.1
export HTTP_PROXY= HTTPS_PROXY= ALL_PROXY= http_proxy= https_proxy= all_proxy=
mcli --config-dir "$config" --json "$@"
"""


def silo_admin(docker, doc, *args, stdin=None):
    # Caller must have confirmed the immutable container ownership first.
    return docker_call(docker, "exec", "-i", doc["container_id"], "sh", "-c",
                       SILO_ADMIN, "idm-mcli", *args, stdin=stdin, timeout=30)


def normalized_s3_policy(policy):
    # SILO may reorder actions, statements and resources when serializing.
    # Do not ignore conditions, denies, principals or extra permissions.
    policy = dict(policy)
    if policy.get("Id") == "":
        policy.pop("Id")
    statements = []
    for entry in policy["Statement"]:
        entry = dict(entry)
        if entry.get("Sid") == "":
            entry.pop("Sid")
        for key in ("Action", "Resource"):
            value = entry[key]
            entry[key] = sorted([value] if isinstance(value, str) else value)
        statements.append(entry)
    policy["Statement"] = sorted(statements, key=lambda value: json.dumps(value, sort_keys=True))
    return policy


def verify_s3_runtime_policy(docker, doc, profile):
    """Read only: require the expected enabled user, sole policy and exact grants."""
    if (doc["mode"] != "s3" or profile != s3_runtime_profile(
            doc["identity"], doc["port"], profile["secret_key"])
            or owned_container(docker, doc) != "running"):
        raise RuntimeError("Managed SILO runtime identity or ownership mismatch")
    try:
        user = json.loads(silo_admin(docker, doc, "admin", "user", "info", "idm", profile["access_key"]))
        policy = json.loads(silo_admin(docker, doc, "admin", "policy", "info", "idm", "idm-runtime"))
        info = policy["policyInfo"]
        if (user["status"] != "success" or user["accessKey"] != profile["access_key"]
                or user["userStatus"] != "enabled" or user["policyName"] != "idm-runtime"
                or user.get("memberOf")
                or policy["status"] != "success" or policy["policy"] != "idm-runtime"
                or info["PolicyName"] != "idm-runtime"
                or normalized_s3_policy(info["Policy"]) != normalized_s3_policy(s3_runtime_policy(doc["identity"]))):
            raise ValueError("Unexpected privileges")
    except (ValueError, TypeError, KeyError):
        raise RuntimeError("Managed SILO runtime policy verification failed") from None
    return True


def verify_s3_runtime_access(settings):
    """Read-only denial check using the exact runtime credentials."""
    from app.storage.s3.backend import S3Backend
    from botocore.exceptions import ClientError

    backend = S3Backend(settings)
    try:
        try:
            backend.client.get_bucket_policy(Bucket=backend.bucket)
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code", "")) in {"AccessDenied", "403"}:
                return True
            raise RuntimeError("Managed SILO privilege denial could not be verified") from None
        raise RuntimeError("Managed SILO runtime can read bucket policy")
    finally:
        backend.close()


def create_s3_runtime(root, settings):
    """Provision a restricted user only in the explicitly newly created container."""
    from app.storage.installed_attach import check_existing

    path = root / "pending-profile.json"
    doc = json.loads((root / RECEIPT).read_text(encoding="utf-8"))
    docker, context, engine = local_docker()
    if (doc.get("mode") != "s3" or doc.get("phase") != "container-created"
            or doc.get("status") != "RUNNING" or (doc.get("context"), doc.get("engine")) != (context, engine)
            or owned_container(docker, doc) != "running"):
        raise RuntimeError("Managed SILO ownership not confirmed for user provisioning")
    admin = json.loads(path.read_text(encoding="utf-8"))
    _, _, expected = provider_spec("s3", doc["identity"], doc["port"], admin["secret_key"])
    if admin != expected:
        raise RuntimeError("Unexpected managed SILO initialization identity")
    runtime = s3_runtime_profile(doc["identity"], doc["port"], secrets.token_hex(24))
    silo_admin(docker, doc, "admin", "policy", "create", "idm", "idm-runtime", "/dev/stdin",
               stdin=json.dumps(s3_runtime_policy(doc["identity"])))
    silo_admin(docker, doc, "admin", "user", "add", "idm", runtime["access_key"],
               stdin=runtime["secret_key"] + "\n")
    silo_admin(docker, doc, "admin", "policy", "attach", "idm", "idm-runtime",
               "--user", runtime["access_key"])
    verify_s3_runtime_policy(docker, doc, runtime)
    # Confirm the runtime credentials really attach to the initialized schema.
    from pydantic import SecretStr
    runtime_settings = settings.model_copy(update={
        "auto_migrate": False, "s3_allow_initialize": False,
        "s3_access_key": SecretStr(runtime["access_key"]), "s3_secret_key": SecretStr(runtime["secret_key"]),
    })
    check_existing(runtime_settings)
    verify_s3_runtime_access(runtime_settings)
    atomic_json(path, runtime)


def initialize(root, mode):
    actual, settings = load_profile(root / "pending-profile.json")
    if mode != actual:
        raise ValueError("Managed provider profile mode mismatch")
    state = root / "initialization-state"
    create_state(state, settings)
    result = subprocess.run([sys.executable, "-c", INITIALIZE, str(ROOT / "backend"), str(root)],
                            cwd=state, env=clean_environment(state), stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, check=False, timeout=180)
    if result.returncode:
        raise RuntimeError("New provider initialization/read-only verification failed")


def provision(root, mode, port, *, confirm=False):
    if not confirm:
        raise ValueError("Explicit --confirm-create is required")
    valid_port(port)
    if mode not in SPECS:
        raise ValueError("Unsupported provider")
    root = safe_root(root, new=True)
    docker, context, engine = local_docker()
    identity = secrets.token_hex(16)
    args, env, profile = provider_spec(mode, identity, port, secrets.token_hex(24))
    root.mkdir(mode=0o700, exist_ok=False)
    protect_state(root)
    with exclusive(root / "provider-operation.lock"):
        return provision_locked(root, mode, port, docker, context, engine, identity, args, env, profile)


def provision_locked(root, mode, port, docker, context, engine, identity, args, env, profile):
    name, volume = names(mode, identity)
    doc = {"format": 1, "identity": identity, "mode": mode, "port": port,
           "context": context, "engine": engine, "container_id": None,
           "phase": "planned", "status": "RUNNING"}
    receipt = root / RECEIPT

    def phase(value):
        doc["phase"] = value
        atomic_json(receipt, doc)

    phase("planned")
    atomic_json(root / "pending-profile.json", profile)
    try:
        # Never adopt a pre-existing name or volume.
        if (volume in docker_call(docker, "volume", "ls", "--format", "{{.Name}}").splitlines()
                or name in docker_call(docker, "ps", "-a", "--format", "{{.Names}}").splitlines()):
            raise RuntimeError("Managed resource name collision")
        if docker_call(docker, "volume", "create", "--driver", "local", "--label",
                       LABEL + "=" + identity, volume) != volume:
            raise RuntimeError("Unexpected managed volume name")
        owned_volume(docker, doc)
        phase("volume-created")
        cid = docker_call(docker, *args, env={**os.environ, **env}, timeout=300)
        if not CID.fullmatch(cid):
            raise RuntimeError("Unexpected managed container ID")
        doc["container_id"] = cid
        phase("container-created")
        wait_ready(docker, doc)
        initialize(root, mode)
        published = json.loads((root / "pending-profile.json").read_text(encoding="utf-8"))
        if mode == "postgres":
            if published.get("username") != "idm_runtime" or published.get("port") != port:
                raise RuntimeError("Restricted PostgreSQL runtime profile was not prepared")
        elif published != s3_runtime_profile(identity, port, published["secret_key"]):
            raise RuntimeError("Restricted SILO runtime profile was not prepared")
        phase("initialized")
        (root / "pending-profile.json").replace(root / "profile.json")
        doc["status"] = "PASS"
        phase("ready")
        return doc
    except (Exception, KeyboardInterrupt):
        # Deliberately retain registry, container, volume and credentials for recovery.
        # No rm/prune/volume-delete operations, even on failure.
        durable = json.loads(receipt.read_text(encoding="utf-8"))
        # A failure after the atomic commit must not invalidate a ready receipt.
        if durable.get("phase") != "ready" or durable.get("status") != "PASS":
            durable["status"] = "FAIL"
            atomic_json(receipt, durable)
        raise


def recovery_profile(root, doc):
    """Choose exactly one private profile and bind it to the owned provider."""
    paths = [root / "pending-profile.json", root / "profile.json"]
    existing = [path for path in paths if path.exists() or path.is_symlink()]
    if len(existing) != 1:
        raise ValueError("Ambiguous or missing recovery profile")
    path = existing[0]
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("Unsafe recovery profile")
    raw = path.read_bytes()
    profile = json.loads(raw)
    mode, settings = load_profile(path)
    if mode != doc["mode"]:
        raise ValueError("Recovery profile mode mismatch")
    secret = profile["password" if mode == "postgres" else "secret_key"]
    _, _, expected = provider_spec(mode, doc["identity"], doc["port"], secret)
    if mode == "postgres":
        # Never publish the administrator or reset a partially created role.
        expected["username"] = "idm_runtime"
    else:
        expected = s3_runtime_profile(doc["identity"], doc["port"], secret)
    if profile != expected or path.read_bytes() != raw:
        raise ValueError("Recovery profile is not the expected runtime identity")
    if path.name == "profile.json" and doc["phase"] != "initialized":
        raise ValueError("Published profile requires initialized receipt")
    return path, raw, profile, settings


VERIFY_RECOVERY = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from app.core.config import get_settings
from app.storage.installed_attach import check_existing
settings = get_settings()
check_existing(settings)
# Keep privilege validation in this same isolated child. A second connection
# in the parent would inherit libpq defaults absent from the verified profile.
if sys.argv[2] == "postgres" and settings.storage_mode == "sql":
    from sqlalchemy.engine import make_url
    sys.path.insert(0, str(Path(sys.argv[1]).parent / "scripts"))
    from managed_provider import verify_postgres_runtime
    url = make_url(settings.database_url)
    verify_postgres_runtime({"storage": "postgres", "host": url.host, "port": url.port,
                             "database": url.database, "username": url.username,
                             "password": url.password, "sslmode": url.query["sslmode"]})
elif sys.argv[2] == "s3" and settings.storage_mode == "s3":
    sys.path.insert(0, str(Path(sys.argv[1]).parent / "scripts"))
    from managed_provider import verify_s3_runtime_access
    verify_s3_runtime_access(settings)
else:
    raise RuntimeError("Recovery storage mode mismatch")
"""


def verify_recovery(root, profile, settings):
    """Read-only attach, no initialization, migration, credential reset or writes."""
    with TemporaryDirectory(prefix="recovery-check-", dir=root) as folder:
        state = Path(folder) / "state"
        create_state(state, settings)
        result = subprocess.run([sys.executable, "-c", VERIFY_RECOVERY, str(ROOT / "backend"), profile["storage"]],
                                cwd=state, env=clean_environment(state), stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=False, timeout=180)
        if result.returncode:
            raise RuntimeError("Recovery requires a fully initialized compatible provider")


def recover(root, expected_identity, *, confirm=False):
    """Finalize an interrupted publication only after exact ownership and read-only checks."""
    if not confirm or not isinstance(expected_identity, str) or not IDENTITY.fullmatch(expected_identity):
        raise ValueError("Recovery requires --confirm-recover and exact --identity")
    root = safe_root(root, new=False)
    with exclusive(root / "provider-operation.lock"):
        path = root / RECEIPT
        if not path.is_file() or path.resolve(strict=True) != path or path.stat().st_size > 65536:
            raise ValueError("Missing or redirected provider receipt")
        raw = path.read_bytes()
        doc = json.loads(raw)
        if (doc.get("format") != 1 or doc.get("identity") != expected_identity
                or doc.get("phase") not in {"container-created", "initialized"}
                or doc.get("status") not in {"FAIL", "RUNNING"}):
            raise ValueError("Recovery supports only interrupted initialization/publication; inspect earlier phases manually")
        names(doc["mode"], doc["identity"])
        valid_port(doc["port"])
        docker, context, engine = local_docker()
        if (context, engine) != (doc["context"], doc["engine"]):
            raise RuntimeError("Docker Engine identity mismatch")
        if owned_container(docker, doc) != "running":
            raise RuntimeError("Recovery requires the owned container already running")
        profile_path, profile_raw, profile, settings = recovery_profile(root, doc)
        if doc["mode"] == "s3":
            verify_s3_runtime_policy(docker, doc, profile)
        verify_recovery(root, profile, settings)
        if (path.read_bytes() != raw or profile_path.read_bytes() != profile_raw
                or owned_container(docker, doc) != "running"):
            raise RuntimeError("Provider identity changed during recovery")
        # Persist initialized before rename, so a crash between the two atomic
        # operations is itself recoverable. Never overwrite another profile.
        doc.update(phase="initialized", status="RUNNING")
        atomic_json(path, doc)
        if profile_path.name == "pending-profile.json":
            destination = root / "profile.json"
            if destination.exists() or destination.is_symlink():
                raise RuntimeError("Recovery destination already exists")
            profile_path.replace(destination)
        doc.update(phase="ready", status="PASS")
        atomic_json(path, doc)
        return doc


def inspect_registry(root):
    """Diagnose partial provisioning without adoption, creation or provider writes."""
    root = safe_root(root, new=False)
    with exclusive(root / "provider-operation.lock"):
        path = root / RECEIPT
        if not path.is_file() or path.resolve(strict=True) != path or path.stat().st_size > 65536:
            raise ValueError("Missing or redirected provider receipt")
        doc = json.loads(path.read_text(encoding="utf-8"))
        if (doc.get("format") != 1 or doc.get("phase") not in
                {"planned", "volume-created", "container-created", "initialized", "ready"}
                or doc.get("status") not in {"RUNNING", "FAIL", "PASS"}):
            raise ValueError("Invalid provider receipt")
        name, volume = names(doc["mode"], doc["identity"])
        valid_port(doc["port"])
        profile_files = [p for p in (root / "pending-profile.json", root / "profile.json")
                         if p.exists() or p.is_symlink()]
        profile_state = "MISSING"
        if len(profile_files) > 1:
            profile_state = "AMBIGUOUS"
        elif profile_files:
            item = profile_files[0]
            profile_state = ("PENDING" if item.name == "pending-profile.json" else "PUBLISHED") \
                if item.is_file() and item.resolve(strict=True) == item else "UNSAFE"
        report = {"identity": doc["identity"], "mode": doc["mode"], "port": doc["port"],
                  "phase": doc["phase"], "provision_status": doc["status"], "profile": profile_state,
                  "engine": "UNVERIFIED", "volume": "UNVERIFIED", "container": "UNVERIFIED",
                  "recovery": "MANUAL_REQUIRED"}
        try:
            docker, context, engine = local_docker()
        except (RuntimeError, OSError, subprocess.SubprocessError):
            report["engine"] = "UNAVAILABLE"
            return report
        if (context, engine) != (doc["context"], doc["engine"]):
            report["engine"] = "MISMATCH"
            return report
        report["engine"] = "MATCH"
        try:
            volumes = docker_call(docker, "volume", "ls", "--format", "{{.Name}}").splitlines()
            if volume not in volumes:
                report["volume"] = "MISSING"
            else:
                owned_volume(docker, doc)
                report["volume"] = "OWNED"
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
            return report
        try:
            if doc["container_id"] is None:
                containers = docker_call(docker, "ps", "-a", "--format", "{{.Names}}").splitlines()
                report["container"] = "UNRECORDED" if name in containers else "MISSING"
            else:
                state = owned_container(docker, doc)
                if state in {"created", "running", "paused", "restarting", "removing", "exited", "dead"}:
                    report["container"] = state.upper()
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
            return report
        if (doc["phase"] == "ready" and doc["status"] == "PASS"
                and report["volume"] == "OWNED" and report["container"] in {"RUNNING", "EXITED", "CREATED"}
                and profile_state == "PUBLISHED"):
            report["recovery"] = "NOT_NEEDED"
        elif (doc["phase"] in {"container-created", "initialized"}
              and doc["status"] in {"FAIL", "RUNNING"} and report["container"] == "RUNNING"
              and report["volume"] == "OWNED"):
            try:
                recovery_profile(root, doc)
            except (ValueError, OSError, KeyError, TypeError):
                pass
            else:
                # A metadata-only indication, not a schema/credentials PASS.
                report["recovery"] = "REQUIRES_READ_ONLY_VALIDATION"
        return report


def manage(root, action, *, confirm_stop=False):
    if action not in {"status", "start", "stop"}:
        raise ValueError("Unsupported action")
    if action == "stop" and not confirm_stop:
        raise ValueError("Stop IDM first and supply --confirm-stop")
    root = safe_root(root, new=False)
    with exclusive(root / "provider-operation.lock"):
        return manage_locked(root, action)


def manage_locked(root, action):
    path = root / RECEIPT
    if not path.is_file() or path.resolve() != path:
        raise ValueError("Missing or redirected provider receipt")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("format") != 1 or doc.get("phase") != "ready" or doc.get("status") != "PASS":
        raise ValueError("Provider is not fully provisioned; inspect private registry manually")
    names(doc["mode"], doc["identity"])
    valid_port(doc["port"])
    docker, context, engine = local_docker()
    if (context, engine) != (doc["context"], doc["engine"]):
        raise RuntimeError("Docker Engine identity mismatch")
    state = owned_container(docker, doc)
    if action == "start":
        if state != "running":
            docker_call(docker, "start", doc["container_id"], timeout=60)
        wait_ready(docker, doc)
    elif action == "stop" and state == "running":
        docker_call(docker, "stop", "--time", "15", doc["container_id"], timeout=60)
    return {"mode": doc["mode"], "port": doc["port"], "state": owned_container(docker, doc)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("create")
    create.add_argument("--registry", required=True, type=Path)
    create.add_argument("--mode", choices=tuple(SPECS), required=True)
    create.add_argument("--port", type=int, required=True)
    create.add_argument("--confirm-create", action="store_true")
    resume = sub.add_parser("recover")
    resume.add_argument("--registry", required=True, type=Path)
    resume.add_argument("--identity", required=True)
    resume.add_argument("--confirm-recover", action="store_true")
    for action in ("status", "start", "stop", "inspect"):
        cmd = sub.add_parser(action)
        cmd.add_argument("--registry", required=True, type=Path)
        if action == "stop":
            cmd.add_argument("--confirm-stop", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "create":
            doc = provision(args.registry, args.mode, args.port, confirm=args.confirm_create)
            result = {"status": doc["status"], "mode": doc["mode"], "port": doc["port"],
                      "profile": str(args.registry.absolute() / "profile.json")}
        elif args.action == "recover":
            doc = recover(args.registry, args.identity, confirm=args.confirm_recover)
            result = {"status": doc["status"], "mode": doc["mode"], "port": doc["port"],
                      "profile": str(args.registry.absolute() / "profile.json")}
        elif args.action == "inspect":
            result = inspect_registry(args.registry)
        else:
            result = manage(args.registry, args.action, confirm_stop=getattr(args, "confirm_stop", False))
        print(json.dumps(result, indent=2))
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        print("[MANAGED PROVIDER ERROR] " + (safe_acl_failure(exc) or type(exc).__name__)
              + "; resources, if created, are retained; inspect the private registry.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
