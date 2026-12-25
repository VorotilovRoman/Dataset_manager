"""Start and stop the owned installed backend; never terminate foreign processes."""
from __future__ import annotations

import argparse
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import webbrowser

from install_windows import clean_environment
from installed_state import resolve_state
from installed_components import receipt_client_mode, require_action
from installed_permissions import PrivateACLError, safe_acl_failure

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "backend"))
from idm_lifecycle import (  # noqa: E402
    HOST, PORT, MANAGED_PORTS, INSTANCE_HEADER, Busy, LifecycleError, backend_busy, bind_listener,
    exclusive, read_record, request_stop, runtime_dir, stop_path,
)

START_TIMEOUT = 90
STOP_TIMEOUT = 90


def server_url(port: int) -> str:
    if port not in MANAGED_PORTS:
        raise LifecycleError("Invalid managed port")
    return f"http://{HOST}:{port}/"


def installation_state(app: Path) -> Path:
    root = app.parents[1]
    manifest = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
    receipt = json.loads((root / "installation.json").read_text(encoding="utf-8"))
    if (receipt.get("version") != app.name or manifest.get("version") != app.name
            or receipt.get("commit") != manifest.get("commit")
            or app.parent.name != "versions"):
        raise LifecycleError("Installation identity mismatch")
    try:
        return resolve_state(root, receipt)
    except (OSError, ValueError, TypeError) as exc:
        raise LifecycleError("Invalid installation state or owner") from exc


def child_env(state: Path) -> dict[str, str]:
    env = {k: v for k, v in clean_environment(state).items()
           if k.upper() not in {"IDM_API_URL", "IDM_LOCAL_LAUNCH_TICKET"}}
    env.pop("IDM_LOCAL_PORT", None)
    env["IDM_API_URL"] = server_url(PORT).rstrip("/")
    return env


def ready(nonce: str, port: int = PORT) -> bool:
    connection = HTTPConnection(HOST, port, timeout=1.0)
    try:
        connection.request("GET", "/api/v1/health/ready")
        response = connection.getresponse()
        if response.status != 200 or response.getheader(INSTANCE_HEADER) != nonce:
            return False
        return json.loads(response.read(4097)) == {"status": "ready"}
    except (OSError, HTTPException, ValueError):
        return False
    finally:
        connection.close()


def spawn(args: list[str], cwd: Path, state: Path, log: Path, *, ticket: str | None = None, port: int = PORT):
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} \
        if os.name == "nt" else {"start_new_session": True}
    env = child_env(state)
    env.pop("IDM_LOCAL_LAUNCH_TICKET", None)
    if ticket is not None:
        env["IDM_API_URL"] = server_url(port).rstrip("/")
        env["IDM_LOCAL_PORT"] = str(port)
        env["IDM_LOCAL_LAUNCH_TICKET"] = ticket
    with log.open("ab") as stream:
        return subprocess.Popen(args, cwd=cwd, env=env,
                                stdin=subprocess.DEVNULL, stdout=stream,
                                stderr=subprocess.STDOUT, close_fds=True, **flags)


def owned_record(runtime: Path, app: Path) -> dict:
    record = read_record(runtime)
    if record is None or record["app"] != str(app):
        raise LifecycleError("Active backend ownership is not confirmed for this version")
    return record


def wait_ready(runtime: Path, app: Path, nonce: str, process=None) -> None:
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise LifecycleError("Backend exited before readiness; inspect backend log")
        # Do not probe/acquire the backend lock until the child publishes its
        # own record; otherwise a nonblocking child could lose that lock race.
        record = read_record(runtime)
        if record is not None and record["instance"] == nonce and record["app"] == str(app):
            if stop_path(runtime, nonce).exists():
                raise LifecycleError("Backend shutdown already requested")
            server_url(record["port"])
            if backend_busy(runtime) and ready(nonce, record["port"]):
                return
        time.sleep(0.2)
    raise LifecycleError("Backend readiness timed out; inspect backend log")


def ensure_backend(app: Path, state: Path, runtime: Path, *, fallback=False) -> str:
    if backend_busy(runtime):
        record = owned_record(runtime, app)
        nonce = record["instance"]
        wait_ready(runtime, app, nonce)
        return nonce

    for port in MANAGED_PORTS if fallback else (PORT,):
        try:
            with (bind_listener() if port == PORT else bind_listener(port)):
                break
        except OSError:
            continue
    else:
        raise LifecycleError("Local port(s) occupied or unavailable; no foreign process was stopped")
    print("[Server] Starting " + server_url(port), flush=True)

    nonce = secrets.token_hex(16)
    logs = state / "logs"
    logs.mkdir(exist_ok=True)
    if logs.resolve() != logs:
        raise LifecycleError("Unsafe log directory")
    log = logs / ("backend-" + nonce + ".log")
    process = spawn([sys.executable, str(app / "backend" / "run.py"),
                     "--production", "--state-root", str(state),
                     "--managed-instance", nonce, "--managed-port", str(port), "--no-docker"], app, state, log)
    try:
        wait_ready(runtime, app, nonce, process)
    except (LifecycleError, OSError, KeyboardInterrupt):
        # Only this invocation's nonce is signalled. Never kill a PID.
        if process.poll() is None:
            request_stop(runtime, nonce)
        raise
    return nonce


def stop_backend(app: Path, runtime: Path) -> None:
    if not backend_busy(runtime):
        print("[Status] No managed backend running")
        return
    nonce = owned_record(runtime, app)["instance"]
    request_stop(runtime, nonce)
    deadline = time.monotonic() + STOP_TIMEOUT
    while time.monotonic() < deadline:
        if not backend_busy(runtime):
            print("[STOP PASS] Backend released its lifecycle lock")
            return
        time.sleep(0.2)
    raise LifecycleError("Shutdown pending; worker/storage may still be busy; no forced termination")


def status(app: Path, runtime: Path) -> int:
    if not backend_busy(runtime):
        print("[Status] No managed backend running")
        return 0
    record = owned_record(runtime, app)
    nonce, port = record["instance"], record["port"]
    url = server_url(port)
    if not stop_path(runtime, nonce).exists() and ready(nonce, port):
        print("[Status] Backend ready at " + url)
        return 0
    print("[Status] Backend starting, stopping, or not ready")
    return 2


def launch_clients(action: str, state: Path, runtime: Path, instance: str, port: int = PORT) -> None:
    from idm_launch_ticket import issue

    url = server_url(port)
    errors = []
    if action in ("web", "both"):
        print("[Web] Opening " + url, flush=True)
        # Keep the one-use ticket out of logs and HTTP requests.
        try:
            opened = webbrowser.open(url + "#idm-launch=" + issue(runtime, instance))
        except (webbrowser.Error, OSError):
            opened = False
        if not opened:
            errors.append("Browser did not open. Check your default browser and retry start_web.cmd")
    if action in ("desktop", "both"):
        print("[Desktop] Starting PySide6...", flush=True)
        log = state / "logs" / ("desktop-" + secrets.token_hex(16) + ".log")
        try:
            process = spawn([sys.executable, "-m", "frontend_2"], APP, state, log,
                            ticket=issue(runtime, instance), port=port)
            code = process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass  # Still running. Do not wait for the user to close the GUI.
        except OSError:
            errors.append(f"Could not start Desktop. Check {log}")
        else:
            if code:
                errors.append(f"Desktop exited with code {code}. Check {log}")
    if errors:
        raise LifecycleError(" ".join(errors))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("web", "desktop", "both", "server", "stop", "status", "shortcuts", "audit-state", "backup", "update", "rollback", "restore-copy", "deactivate",
                                           "storage-check", "storage-export", "storage-restore", "storage-verify"))
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--commit")
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--restore-dir", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--target-profile", type=Path)
    parser.add_argument("--target-sqlite", type=Path)
    parser.add_argument("--offline-confirmed", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--offline-bundle", type=Path)
    parser.add_argument("--offline-bundle-sha256")
    parser.add_argument("--confirm-rollback", action="store_true")
    args = parser.parse_args(argv)
    try:
        canonical = args.action.startswith("storage-")
        if not canonical and (args.output or args.target_profile or args.target_sqlite
                              or args.offline_confirmed or args.dry_run or args.resume):
            raise LifecycleError("Storage flags require a canonical storage action")
        if (args.offline_bundle is None) != (args.offline_bundle_sha256 is None):
            raise LifecycleError("Offline bundle and trusted manifest SHA-256 must be supplied together")
        if args.offline_bundle and args.action != "update":
            raise LifecycleError("Offline bundle is only supported for update")
        if args.action == "rollback":
            if not args.confirm_rollback or args.backup is None or args.commit is None or args.archive or args.restore_dir:
                raise LifecycleError("Rollback requires --backup, --commit and --confirm-rollback only")
        elif args.confirm_rollback:
            raise LifecycleError("Rollback confirmation requires rollback action")
        if args.action == "audit-state" and (args.archive or args.commit or args.backup or args.restore_dir):
            raise LifecycleError("State audit accepts no maintenance arguments")
        state = installation_state(APP)
        runtime = runtime_dir(state)
        with exclusive(runtime / "installed-command.lock"):
            # Dispatch may have read the old receipt before an upgrade.
            if installation_state(APP) != state:
                raise LifecycleError("Installation state changed during lock acquisition")
            receipt = json.loads((APP.parents[1] / "installation.json").read_text(encoding="utf-8"))
            clients = receipt_client_mode(receipt)
            try:
                require_action(clients, args.action)
            except ValueError as exc:
                raise LifecycleError(str(exc)) from None
            if args.action == "deactivate":
                from installed_uninstall import deactivate

                stop_backend(APP, runtime)
                deactivate(APP, state, runtime, fallback=True)
                print("[DEACTIVATE PASS] State retained")
            elif args.action == "restore-copy":
                from installed_maintenance import restore_copy

                if args.backup is None or args.restore_dir is None:
                    raise LifecycleError("Recovery requires --backup and --restore-dir")
                result = restore_copy(args.backup, args.restore_dir)
                print("[RECOVERY COPY PASS] " + str(result))
            elif canonical:
                from installed_canonical import command_args, separate_output

                command = command_args(args)
                if args.action == "storage-export":
                    separate_output(args.output, APP.parents[1], state)
                child = [sys.executable, str(APP / "scripts" / "installed_canonical.py"), *command]
                if args.action == "storage-verify":
                    result = subprocess.run(child, cwd=state, env=child_env(state), check=False)
                else:
                    stop_backend(APP, runtime)
                    # Child owns the ordinary maintenance lock; parent excludes
                    # the installed backend and competing port users.
                    from installed_maintenance import maintenance_listener
                    with exclusive(runtime / "installed-backend.lock"):
                        with maintenance_listener(runtime):
                            result = subprocess.run(child, cwd=state, env=child_env(state), check=False)
                if result.returncode:
                    raise LifecycleError("Canonical operation failed; inspect safe diagnostic above")
            elif args.action in ("backup", "update", "rollback"):
                from installed_maintenance import perform

                if args.action == "update" and (args.archive is None or args.commit is None):
                    raise LifecycleError("Update requires --archive and --commit")
                stop_backend(APP, runtime)
                backup = perform(APP, state, runtime, args.action, args.archive, args.commit,
                                 offline_bundle=args.offline_bundle, offline_bundle_sha256=args.offline_bundle_sha256,
                                 rollback_backup=args.backup if args.action == "rollback" else None,
                                 confirm_rollback=args.confirm_rollback)
                if args.action in ("update", "rollback"):
                    try:
                        from installed_registration import register

                        receipt = json.loads((APP.parents[1] / "installation.json").read_text(encoding="utf-8"))
                        register(APP.parents[1], receipt["version"])
                    except (OSError, ValueError, KeyError):
                        print("[UPDATE WARNING] Windows registration could not be refreshed", file=sys.stderr)
                print("[MAINTENANCE PASS] " + str(backup))
            elif args.action == "audit-state":
                from installed_permissions import audit_state

                try:
                    print(json.dumps(audit_state(state), sort_keys=True), flush=True)
                except PrivateACLError as exc:
                    raise LifecycleError(safe_acl_failure(exc)) from None
                except (RuntimeError, ValueError, OSError, subprocess.SubprocessError):
                    raise LifecycleError("Private state DACL audit failed; inspect permissions locally") from None
            elif args.action == "shortcuts":
                from installed_shortcuts import create_shortcuts

                try:
                    create_shortcuts(APP.parents[1], clients)
                except (RuntimeError, OSError, subprocess.SubprocessError):
                    raise LifecycleError("Shortcut creation failed; existing foreign links are not replaced") from None
                print("[SHORTCUTS PASS] Current-user shortcuts created or already present")
            elif args.action == "stop":
                stop_backend(APP, runtime)
            elif args.action == "status":
                return status(APP, runtime)
            else:
                print("[Server] Checking local service...", flush=True)
                print("[Logs]", state / "logs", flush=True)
                instance = ensure_backend(APP, state, runtime, fallback=True)
                record = owned_record(runtime, APP)
                url = server_url(record["port"])
                if record["instance"] != instance or not ready(instance, record["port"]):
                    raise LifecycleError("Server identity changed before launch")
                launch_clients(args.action, state, runtime, instance, record["port"])
                print("[START PASS] Backend ready at " + url)
        return 0
    except Busy:
        print("[Lifecycle] Another command is running; retry later", file=sys.stderr)
        return 2
    except PrivateACLError as exc:
        print("[Lifecycle] " + safe_acl_failure(exc), file=sys.stderr)
        return 2
    except LifecycleError as exc:
        print("[Lifecycle] " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt):
        print("[Lifecycle] Operation failed; inspect installation and logs", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
