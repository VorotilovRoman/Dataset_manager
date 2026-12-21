"""Disposable Windows Setup smoke: install, start, backup, remove, recover.

This gate is not offline/reboot or GUI acceptance. Never run it on a machine
holding working IDM data. No production registry or provider is needed.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import sqlite3
import socket
import subprocess
import sys

from installed_sqlite_backup import check_db, verify_snapshot
from installed_dispatch import active_app
from installed_state import resolve_state
from installed_components import receipt_client_mode
from installed_permissions import PrivateACLError, safe_acl_failure

HEX64 = re.compile(r"[a-f0-9]{64}")
HEX40 = re.compile(r"[a-f0-9]{40}")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_setup(setup: Path, expected: str) -> None:
    if not HEX64.fullmatch(expected) or setup.suffix.lower() != ".exe" or digest(setup) != expected:
        raise ValueError("Setup digest mismatch")
    if setup.with_suffix(".exe.sha256").read_text(encoding="ascii").strip() != f"{expected}  {setup.name}":
        raise ValueError("Setup sidecar mismatch")


def execute(args, *, cwd: Path, timeout=180):
    # Do not upload raw logs: they can include local configuration details.
    result = subprocess.run([str(x) for x in args], cwd=cwd, timeout=timeout,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if result.returncode:
        raise RuntimeError("Child returned nonzero")


def install(setup: Path, root: Path, commit: str, backup: Path | None = None, *,
            data_dir: Path | None = None, clients: str = "both",
            managed_mode: str | None = None, registry: Path | None = None, port: int | None = None):
    if root.exists():
        raise ValueError("Test installation root must be new")
    args = [setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
            "/IDMSHORTCUTS=0", "/IDMDIR=" + str(root), "/IDMCLIENTS=" + clients,
            "/IDMSTORAGE=" + ("managed-" + managed_mode if managed_mode else "sqlite")]
    if managed_mode:
        args.extend(["/IDMREGISTRY=" + str(registry), "/IDMPORT=" + str(port), "/IDMCREATE=1"])
    if backup is not None:
        args.append("/IDMRECOVERY=" + str(backup))
    if data_dir is not None:
        args.append("/IDMDATA=" + str(data_dir))
    execute(args, cwd=root.parent, timeout=1800)
    app = active_app(root)
    receipt = json.loads((root / "installation.json").read_text(encoding="utf-8"))
    if receipt["commit"] != commit or receipt["runtime"] != "bundled" or receipt["storage"] != (managed_mode or "sqlite"):
        raise RuntimeError("Unexpected installed identity")
    if managed_mode and receipt.get("managed_registry") != str(registry):
        raise RuntimeError("Unexpected managed registry identity")
    if data_dir is not None and (receipt["format"] != 2 or resolve_state(root, receipt) != data_dir):
        raise RuntimeError("Unexpected separate state identity")
    if receipt_client_mode(receipt) != clients:
        raise RuntimeError("Unexpected installed client selection")
    python = app / ".venv" / "Scripts" / "python.exe"
    expected_base = app / "python"
    result = subprocess.run([str(python), "-I", "-c", "import sys; print(sys.base_prefix)"],
                            cwd=app, capture_output=True, text=True, check=True, timeout=30)
    if Path(result.stdout.strip()).resolve() != expected_base.resolve():
        raise RuntimeError("Installed venv is not based on permanent bundled Python")
    check_client_mode(root, clients)
    return app, python


def check_client_mode(root: Path, clients: str) -> None:
    app = active_app(root)
    receipt = json.loads((root / "installation.json").read_text(encoding="utf-8"))
    if receipt_client_mode(receipt) != clients:
        raise RuntimeError("Client mode receipt mismatch")
    python = app / ".venv" / "Scripts" / "python.exe"
    result = subprocess.run([str(python), "-I", "-c",
                             "import importlib.util; print(int(importlib.util.find_spec('PySide6') is not None))"],
                            cwd=app, capture_output=True, text=True, check=True, timeout=30)
    if result.stdout.strip() != ("1" if clients == "both" else "0"):
        raise RuntimeError("Unexpected Qt dependency installation")
    for name in ("start_desktop.cmd", "start_both.cmd"):
        if (root / name).is_file() != (clients == "both"):
            raise RuntimeError("Client launcher mismatch")
    if clients == "web":
        for action in ("desktop", "both"):
            result = subprocess.run([str(python), str(app / "scripts" / "installed_manager.py"), action],
                                    cwd=app, capture_output=True, text=True, timeout=30, check=False)
            if result.returncode != 2 or "Desktop client is not installed" not in result.stderr:
                raise RuntimeError("Unavailable client was not explicitly refused")


def manager(root: Path, action: str):
    app = active_app(root)
    execute([app / ".venv" / "Scripts" / "python.exe",
             app / "scripts" / "installed_manager.py", action], cwd=app)


def request(method: str, path: str, token: str | None = None,
            payload: dict | None = None) -> tuple[int, bytes]:
    connection = HTTPConnection("127.0.0.1", 8000, timeout=10)
    try:
        headers = {"Authorization": "Bearer " + token} if token else {}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, response.read(1024 * 1024)
    finally:
        connection.close()


def state_of(root: Path) -> Path:
    paths = (root / "installation.json", root / "uninstalled.json",
             root / "state" / "uninstalled.json")
    matches = [path for path in paths if path.is_file()]
    if len(matches) != 1:
        raise RuntimeError("Missing or ambiguous installation receipt")
    return resolve_state(root, json.loads(matches[0].read_text(encoding="utf-8")))


def database(root: Path) -> Path:
    return state_of(root) / "data" / "idm.sqlite3"


def token(root: Path) -> str:
    # The installer creates one simple hexadecimal token for new SQLite.
    match = re.search(r"^API_TOKEN=([a-f0-9]{64})$", (state_of(root) / ".env").read_text(encoding="utf-8"), re.M)
    if match is None:
        raise RuntimeError("Missing generated token")
    return match.group(1)


def check_http(root: Path, domain_id: str | None = None) -> str:
    manager(root, "server")
    try:
        status, body = request("GET", "/api/v1/health/ready")
        if status != 200 or json.loads(body) != {"status": "ready"}:
            raise RuntimeError("API not ready")
        if request("GET", "/")[0] != 200 or request("GET", "/api/v1/storage/status")[0] != 401:
            raise RuntimeError("Web or auth check failed")
        if request("GET", "/api/v1/storage/status", token(root))[0] != 200:
            raise RuntimeError("Authenticated storage status failed")
        if request("POST", "/api/v1/storage/self-test", token(root))[0] != 200:
            raise RuntimeError("Storage self-test failed")
        if domain_id is None:
            code, body = request("POST", "/api/v1/domains", token(root),
                                 {"name": "Distribution acceptance fixture", "slug": "distribution-acceptance"})
            if code != 201:
                raise RuntimeError("Catalog fixture creation failed")
            domain_id = json.loads(body)["id"]
        code, body = request("GET", "/api/v1/domains/" + domain_id, token(root))
        if code != 200 or json.loads(body).get("slug") != "distribution-acceptance":
            raise RuntimeError("Persisted catalog fixture unavailable")
        return domain_id
    finally:
        manager(root, "stop")


def graph(path: Path) -> str:
    check_db(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        return hashlib.sha256("\n".join(conn.iterdump()).encode("utf-8")).hexdigest()


def remove(root: Path):
    # Invoke the actual external cleanup script after Python exits. The same
    # script is used by uninstall.cmd; Windows Apps invocation is a separate gate.
    execute(["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "RemoteSigned",
             "-File", root / "uninstall_windows.ps1"], cwd=root)
    if (root / "installation.json").exists() or (root / "versions").exists():
        raise RuntimeError("Uninstall did not remove installed code")
    state_of(root)  # The retained receipt and state owner must still be valid.


def managed_setup_check(setup, commit, out, report, publish, checkpoint):
    # Imported here to avoid a module cycle; disposable cleanup is shared.
    import managed_provider as managed
    from test_windows_installed_providers import free_loopback_port, cleanup_managed_fixture, fixture_check
    for mode in ("postgres", "s3"):
        root = out / ("setup-" + mode)
        registry = out / ("registry-" + mode)
        try:
            checkpoint("install", mode)
            install(setup, root, commit, clients="web", managed_mode=mode,
                    registry=registry, port=free_loopback_port())
            checkpoint("receipt", mode)
            doc = json.loads((registry / managed.RECEIPT).read_text(encoding="utf-8"))
            if doc["mode"] != mode or managed.manage(registry, "status")["state"] != "running":
                raise RuntimeError("Managed Setup provider mismatch")
            checkpoint("privileges", mode)
            if mode == "postgres":
                managed.verify_postgres_runtime(json.loads((registry / "profile.json").read_text(encoding="utf-8")))
            checkpoint("http", mode)
            domain = check_http(root)
            checkpoint("restart", mode)
            managed.manage(registry, "stop", confirm_stop=True)
            managed.manage(registry, "start")
            check_http(root, domain)
            checkpoint("uninstall", mode)
            remove(root)
            if (state_of(root) / "data" / "idm.sqlite3").exists():
                raise RuntimeError("Unexpected SQLite fallback")
            checkpoint("fixture", mode)
            fixture_check(registry / "initialization-state", domain)
            checkpoint("cleanup", mode)
            cleanup_managed_fixture(registry, doc)
            report[mode] = "PASS"
            publish()
        finally:
            if (root / "installation.json").is_file():
                manager(root, "stop")


def offline_upgrade_check(out, previous_archive, previous_commit, build_report, commit, zip_sha):
    from install_windows import install as install_zip
    from setup_bundle import MANIFEST, verify_bundle
    from test_windows_zip_distribution import dispatch

    build = json.loads(build_report.read_text(encoding="utf-8"))
    if build["status"] != "PASS" or build["commit"] != commit or build["zip_sha256"] != zip_sha:
        raise RuntimeError("Offline update build identity mismatch")
    bundle = Path(build["work_directory"]) / "payload"
    manifest_sha = build["bundle_manifest_sha256"]
    if digest(bundle / MANIFEST) != manifest_sha:
        raise RuntimeError("Offline update payload manifest mismatch")
    manifest = verify_bundle(bundle)
    archive = bundle / "release" / manifest["archive"]
    if manifest["commit"] != commit or digest(archive) != zip_sha:
        raise RuntimeError("Offline update ZIP identity mismatch")
    root = out / "offline-upgrade"
    checks = {}
    try:
        install_zip(previous_archive, root, previous_commit, clients="web")
        domain = check_http(root)
        initial = json.loads((root / "installation.json").read_text(encoding="utf-8"))
        original = graph(database(root))
        original_token = token(root)
        args = ("update", "--archive", str(archive), "--commit", commit,
                "--offline-bundle", str(bundle), "--offline-bundle-sha256")
        # Wrong trusted digest must fail before preparing the candidate.
        try:
            dispatch(root, *args, "0" * 64)
        except subprocess.CalledProcessError:
            pass
        else:
            raise RuntimeError("Wrong offline bundle digest accepted")
        if json.loads((root / "installation.json").read_text(encoding="utf-8")) != initial:
            raise RuntimeError("Rejected offline update modified receipt")
        checks["wrong-bundle-digest-refused"] = "PASS"
        dispatch(root, *args, manifest_sha)
        active = json.loads((root / "installation.json").read_text(encoding="utf-8"))
        if (active["commit"] != commit or graph(database(root)) != original
                or token(root) != original_token or receipt_client_mode(active) != "web"):
            raise RuntimeError("Offline update changed installation identity or live data")
        check_client_mode(root, "web")
        checks["offline-wheelhouse-update"] = "PASS"
        backups = [p for p in (state_of(root) / "backups").glob("snapshot-*")
                   if verify_snapshot(p)["commit"] == previous_commit]
        if len(backups) != 1:
            raise RuntimeError("Expected one pre-upgrade recovery snapshot")
        backup = backups[0]
        rollback = ("rollback", "--backup", str(backup), "--commit", previous_commit)
        try:
            dispatch(root, *rollback)
        except subprocess.CalledProcessError:
            pass
        else:
            raise RuntimeError("Unconfirmed rollback accepted")
        checks["unconfirmed-rollback-refused"] = "PASS"
        dispatch(root, *rollback, "--confirm-rollback")
        restored = json.loads((root / "installation.json").read_text(encoding="utf-8"))
        if restored != initial or graph(database(root)) != original or token(root) != original_token:
            raise RuntimeError("Rollback did not preserve the live installation")
        checks["receipt-only-rollback"] = "PASS"
        if not (root / "versions" / active["version"]).is_dir():
            raise RuntimeError("Rollback deleted retained candidate")
        check_http(root, domain)
        remove(root)
        if graph(database(root)) != original or token(root) != original_token:
            raise RuntimeError("Rollback/uninstall changed live graph")
        checks["rollback-start-and-uninstall"] = "PASS"
        return {"status": "PASS", "previous_commit": previous_commit, "commit": commit,
                "bundle_manifest_sha256": manifest_sha, "zip_sha256": zip_sha,
                "checks": checks, "network_isolation": "NOT_RUN"}
    finally:
        if (root / "installation.json").is_file():
            manager(root, "stop")


def run(setup: Path, expected: str, zip_sha: str, commit: str, out: Path, *, with_managed=False,
        previous_archive=None, previous_commit=None, setup_build_report=None):
    if os.name != "nt":
        raise RuntimeError("Windows only")
    if not HEX40.fullmatch(commit) or not HEX64.fullmatch(zip_sha):
        raise ValueError("Invalid source identity")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 8000))
    setup = setup.resolve(strict=True)
    verify_setup(setup, expected)
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    first = out / "Установка с пробелами"
    second = out / "Recovered installation"
    report = {"commit": commit, "zip_sha256": zip_sha, "setup_sha256": expected,
              "status": "RUNNING", "checks": [], "component_checks": {}, "full_windows_acceptance": "NOT_RUN"}
    path = out / "summary.json"

    def record(check):
        report["checks"].append(check)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(check, flush=True)

    try:
        install(setup, first, commit, data_dir=out / "separate state")
        report["component_checks"]["both"] = "PASS"
        record("permanent-bundled-install-separate-state")
        domain_id = check_http(first)
        record("http-readiness-auth-storage-catalog")
        from windows_canonical_fixture import run_canonical_graph
        report["canonical_sqlite"] = run_canonical_graph(first, out / "canonical-private", "sqlite")
        from installed_permissions import assert_private_acl, audit_state
        state = state_of(first)
        audit_state(state)
        app = active_app(first)
        audit = subprocess.run([str(app / ".venv" / "Scripts" / "python.exe"),
                                str(app / "scripts" / "installed_manager.py"), "audit-state"],
                               cwd=first, capture_output=True, text=True, timeout=60, check=False)
        if audit.returncode != 0:
            # Only a whitelisted ACL message may cross the child boundary.
            prefix = "[Lifecycle] "
            message = audit.stderr.strip()
            if message.startswith(prefix + "Private Windows DACL "):
                raise PrivateACLError(safe_acl_failure(PrivateACLError(message[len(prefix):])))
            raise RuntimeError("Installed audit-state action failed")
        installed_audit = json.loads(audit.stdout)
        if installed_audit != audit_state(state):
            raise RuntimeError("Installed audit-state evidence mismatch")
        report["private_acl_checks"] = {"separate-state": "PASS"}
        manager(first, "backup")
        copies = list((state_of(first) / "backups").glob("snapshot-*"))
        if len(copies) != 1:
            raise RuntimeError("Expected one backup")
        backup = copies[0]
        verify_snapshot(backup)
        before = graph(database(first))
        if graph(backup / "idm.sqlite3") != before:
            raise RuntimeError("Backup graph mismatch")
        old_token = token(first)
        record("verified-sqlite-backup")
        remove(first)
        if graph(database(first)) != before or token(first) != old_token:
            raise RuntimeError("Uninstall changed retained state")
        verify_snapshot(backup)
        assert_private_acl(state, state / ".env", backup, backup / "configuration.env", backup / "idm.sqlite3")
        report["private_acl_checks"]["retained-backup"] = "PASS"
        record("uninstall-retains-state")
        install(setup, second, commit, backup, clients="web")
        report["component_checks"]["web"] = "PASS"
        if graph(database(second)) != before or token(second) == old_token:
            raise RuntimeError("Recovery mismatch")
        record("reinstall-verified-copy")
        check_http(second, domain_id)
        audit_state(state_of(second))
        report["private_acl_checks"]["recovered-state"] = "PASS"
        remove(second)
        if graph(database(first)) != before:
            raise RuntimeError("Original database changed")
        record("recovered-start-stop-uninstall")
        if with_managed:
            def checkpoint(step, mode):
                report.update(setup_step=step, active_mode=mode)
                path.write_text(json.dumps(report, indent=2), encoding="utf-8")

            report["managed_setup_checks"] = {}
            managed_setup_check(setup, commit, out, report["managed_setup_checks"],
                                lambda: path.write_text(json.dumps(report, indent=2), encoding="utf-8"), checkpoint)
            report.pop("active_mode", None)
            report.pop("setup_step", None)
        if previous_archive is not None:
            report["setup_step"] = "offline-upgrade"
            report["offline_upgrade"] = offline_upgrade_check(out, previous_archive, previous_commit,
                                                             setup_build_report, commit, zip_sha)
        report.pop("setup_step", None)
        report["status"] = "PASS"
    except (Exception, KeyboardInterrupt) as exc:
        report["status"] = "FAIL"
        report["error_type"] = type(exc).__name__
        acl_failure = safe_acl_failure(exc)
        if acl_failure is not None:
            report["acl_failure"] = acl_failure
        # On failure attempt only cooperative shutdown for owned installations.
        for root in (first, second):
            if (root / "installation.json").is_file():
                try:
                    manager(root, "stop")
                except Exception:
                    pass
        raise
    finally:
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--zip-sha256", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--confirm-disposable", action="store_true", required=True)
    parser.add_argument("--with-managed-providers", action="store_true")
    parser.add_argument("--previous-archive", type=Path)
    parser.add_argument("--previous-commit")
    parser.add_argument("--setup-build-report", type=Path)
    args = parser.parse_args(argv)
    if any((args.previous_archive, args.previous_commit, args.setup_build_report)) and not all(
            (args.previous_archive, args.previous_commit, args.setup_build_report)):
        parser.error("Offline upgrade requires all three previous/build identity inputs")
    try:
        run(args.setup, args.sha256, args.zip_sha256, args.commit, args.out,
            with_managed=args.with_managed_providers, previous_archive=args.previous_archive,
            previous_commit=args.previous_commit, setup_build_report=args.setup_build_report)
    except (Exception, KeyboardInterrupt) as exc:
        print("[WINDOWS SMOKE FAIL] " + (safe_acl_failure(exc) or type(exc).__name__), file=sys.stderr)
        return 1
    print("[WINDOWS SMOKE PASS] Full Windows acceptance remains NOT_RUN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
