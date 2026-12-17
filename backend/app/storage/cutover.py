"""Verified local cutover selector; no automatic service restart or deletion.

The atomic receipt is the active provider pointer. Profile contents remain
in operator-owned files, not in the receipt. All managed operations share
the project OS lock. External writers must still be administratively excluded.
"""
from hashlib import sha256
from pathlib import Path
from tempfile import mkstemp
import os
from contextlib import ExitStack

from app.storage.canonical_backup import canonical, strict_json, require
from app.storage.maintenance_lock import runtime, exclusive

FIELDS = ("storage_mode", "database_url", "s3_endpoint_url", "s3_bucket",
          "s3_region", "s3_access_key", "s3_secret_key", "s3_prefix", "s3_ca_bundle")


def receipt_path(root):
    return runtime(root) / "storage-cutover.json"


def profile(path):
    from app.storage.maintenance_cli import target_settings
    path = Path(path).resolve()
    require(path.is_file(), "PROFILE_INVALID")
    with path.open("rb") as stream:
        before = stream.read(65537)
    require(len(before) <= 65536, "PROFILE_LIMIT")
    settings = target_settings(path)
    require(path.read_bytes() == before, "PROFILE_CHANGED")
    return {"path": str(path), "sha256": sha256(before).hexdigest()}, settings


def read_profile(ref):
    require(isinstance(ref, dict) and set(ref) == {"path", "sha256"}, "CUTOVER_RECEIPT_INVALID")
    actual, settings = profile(ref["path"])
    require(actual == ref, "PROFILE_CHANGED")
    return settings


def receipt(root):
    path = receipt_path(root)
    if not path.exists() and not path.is_symlink():
        return None
    require(path.is_file() and not path.is_symlink(), "CUTOVER_RECEIPT_INVALID")
    with path.open("rb") as stream:
        raw = stream.read(65537)
    doc = strict_json(raw, 65536)
    require(isinstance(doc, dict) and canonical(doc) == raw and set(doc) == {
        "schema_version", "state", "source", "target", "package_sha256",
        "graph_sha256", "source_view", "target_view"}, "CUTOVER_RECEIPT_INVALID")
    require(doc["schema_version"] == 1 and doc["state"] in ("activated", "rolled_back"),
            "CUTOVER_RECEIPT_INVALID")
    return doc


def select_settings(root, base):
    doc = receipt(root)
    if doc is None:
        return base
    selected = read_profile(doc["target" if doc["state"] == "activated" else "source"])
    return with_selected(base, selected)


def with_selected(base, selected):
    return base.model_copy(update={**{key: getattr(selected, key) for key in FIELDS},
        "auto_migrate": False, "local_docker_autostart": False, "local_docker_autocreate": False})


def identity(settings, root):
    from sqlalchemy.engine import make_url
    if settings.storage_mode == "sql":
        url = make_url(settings.database_url)
        if url.get_backend_name() == "sqlite" and url.database not in (None, ":memory:"):
            p = Path(url.database)
            return ("sqlite", str(p.resolve()))
        return ("sql", url)
    return ("s3", settings.s3_endpoint_url, settings.s3_region, settings.s3_bucket,
            settings.s3_prefix.strip("/"))


def view(backend, package, *, target):
    from app.storage.maintenance import scan
    from app.storage.canonical_restore import assert_graph
    inv = scan(backend)
    report = inv.report()
    require(report["status"] == "pass" and inv.files == package.entries, "CUTOVER_GRAPH_MISMATCH")
    if target:
        assert_graph(package, inv)
    return {key: report[key] for key in ("source_sha256", "physical_sha256",
             "physical_count", "issue_counts", "issues")}


def startup_check(settings):
    # Actual ASGI startup and shutdown, with background consumption disabled.
    # All package jobs are terminal; compare graph again after this check.
    import anyio
    from app.main import create_app
    async def run():
        app = create_app(settings, job_handlers={})
        async with app.router.lifespan_context(app):
            app.state.storage.check_ready()
            if app.state.job_executor is not None:
                app.state.job_executor.check_ready()
    anyio.run(run)


def publish(root, doc):
    path = receipt_path(root)
    raw=canonical(doc)
    require(len(raw)<=65536,"CUTOVER_RECEIPT_LIMIT")
    fd, name = mkstemp(prefix=".cutover-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def cutover(root, package_path, source_profile, target_profile, *, offline_confirmed=False, base=None):
    from app.core.config import Settings
    from app.storage.factory import make_storage_backend
    from app.storage.canonical_restore import Package, distinct
    require(offline_confirmed is True, "OFFLINE_CONFIRMATION_REQUIRED")
    with exclusive(root):
        package = Package(package_path)
        src_ref, src_settings = profile(source_profile)
        dst_ref, dst_settings = profile(target_profile)
        old = receipt(root)
        raw_base = base if base is not None else Settings(_env_file=Path(root)/".env")
        current = select_settings(root,raw_base)
        require(identity(current,root)==identity(src_settings,root), "ACTIVE_SOURCE_MISMATCH")
        with ExitStack() as stack:
            source = make_storage_backend(src_settings)
            stack.callback(source.close)
            target = make_storage_backend(dst_settings)
            stack.callback(target.close)
            distinct(source,target)
            src_view = view(source,package,target=False)
            dst_view = view(target,package,target=True)
            startup_check(with_selected(current,dst_settings))
            require(src_view==view(source,package,target=False) and dst_view==view(target,package,target=True),
                    "CUTOVER_SOURCE_OR_TARGET_CHANGED")
            package.recheck()
            require(profile(source_profile)[0]==src_ref and profile(target_profile)[0]==dst_ref,
                    "PROFILE_CHANGED")
            require(receipt(root)==old,"CUTOVER_RECEIPT_CHANGED")
            if base is None:
                require(identity(select_settings(root,Settings(_env_file=Path(root)/".env")),root)==identity(src_settings,root),
                        "ACTIVE_SOURCE_MISMATCH")
            doc = {"schema_version":1,"state":"activated","source":src_ref,"target":dst_ref,
                   "package_sha256":package.digest,"graph_sha256":package.manifest["graph_sha256"],
                   "source_view":src_view,"target_view":dst_view}
            publish(root,doc)
        return {"status":"pass","state":"activated","graph_sha256":doc["graph_sha256"],
                "restart_required":True}


def rollback(root, package_path, *, offline_confirmed=False):
    from app.storage.factory import make_storage_backend
    from app.storage.canonical_restore import Package
    require(offline_confirmed is True, "OFFLINE_CONFIRMATION_REQUIRED")
    with exclusive(root):
        doc=receipt(root)
        require(doc is not None,"CUTOVER_RECEIPT_REQUIRED")
        package=Package(package_path)
        require(package.digest==doc["package_sha256"],"CUTOVER_PACKAGE_MISMATCH")
        src_settings=read_profile(doc["source"])
        dst_settings=read_profile(doc["target"])
        with ExitStack() as stack:
            source=make_storage_backend(src_settings)
            stack.callback(source.close)
            target=make_storage_backend(dst_settings)
            stack.callback(target.close)
            require(view(source,package,target=False)==doc["source_view"] and
                    view(target,package,target=True)==doc["target_view"],"CUTOVER_POST_WRITE")
            startup_check(src_settings)
            require(view(source,package,target=False)==doc["source_view"] and
                    view(target,package,target=True)==doc["target_view"],"CUTOVER_POST_WRITE")
            package.recheck()
            read_profile(doc["source"])
            read_profile(doc["target"])
            if doc["state"] != "rolled_back":
                publish(root,{**doc,"state":"rolled_back"})
        return {"status":"pass","state":"rolled_back","graph_sha256":doc["graph_sha256"],
                "restart_required":True}
