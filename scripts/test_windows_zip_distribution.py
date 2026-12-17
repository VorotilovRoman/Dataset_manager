"""Real Windows ZIP install/update/backup/uninstall/reinstall on fixture data only."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

from install_windows import archive_identity, install
from installed_dispatch import active_app
from installed_sqlite_backup import verify_snapshot
from test_windows_distribution import check_client_mode, check_http, database, graph, token, manager, state_of


def command(root: Path, name: str) -> None:
    # Fixed names only; no interpolated shell arguments.
    if name not in {"start_backend.cmd", "stop.cmd", "status.cmd", "backup.cmd", "uninstall.cmd"}:
        raise ValueError("Unexpected launcher")
    subprocess.run(["cmd.exe", "/d", "/c", name], cwd=root, check=True, timeout=180)


def dispatch(root: Path, *args: str) -> None:
    receipt = json.loads((root / "installation.json").read_text(encoding="utf-8"))
    from release_idm import version_name

    anchor = root / "versions" / version_name(receipt["launcher_version"])
    subprocess.run([str(anchor / ".venv" / "Scripts" / "python.exe"),
                    str(anchor / "scripts" / "installed_dispatch.py"), *args],
                   cwd=root, check=True, timeout=1800)


def assert_removed(root: Path) -> None:
    if (root / "installation.json").exists() or (root / "versions").exists():
        raise RuntimeError("Application code was not removed")
    state_of(root)  # Validate retained receipt and ownership.


def run(archive: Path, commit: str, previous: Path, previous_commit: str, out: Path, *,
        with_rollback=False) -> None:
    if os.name != "nt":
        raise RuntimeError("Windows only")
    if archive_identity(archive)[1] != commit or archive_identity(previous)[1] != previous_commit:
        raise ValueError("ZIP identity mismatch")
    if previous_commit == commit or archive_identity(archive)[0] == archive_identity(previous)[0]:
        raise ValueError("Upgrade requires two distinct commits and versions")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 8000))
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    first, second = out / "Установка с пробелами", out / "Recovered install"
    report = {"commit": commit, "previous_commit": previous_commit, "status": "RUNNING",
              "checks": [], "full_windows_acceptance": "NOT_RUN"}
    path = out / "summary.json"

    def record(name: str):
        report["checks"].append(name)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("[ZIP PASS] " + name, flush=True)

    try:
        install(previous, first, previous_commit)
        if active_app(first).name != archive_identity(previous)[0]:
            raise RuntimeError("Previous version mismatch")
        record("previous-zip-install")
        command(first, "start_backend.cmd")
        command(first, "status.cmd")
        domain = check_http(first)
        command(first, "stop.cmd")
        record("cmd-launch-and-rest-catalog")
        before = graph(database(first))
        original_token = token(first)
        dispatch(first, "update", "--archive", str(archive.resolve()), "--commit", commit)
        if active_app(first).name != archive_identity(archive)[0]:
            raise RuntimeError("Update did not activate new version")
        if graph(database(first)) != before or token(first) != original_token:
            raise RuntimeError("Update changed live data or API token")
        command(first, "start_backend.cmd")
        check_http(first, domain)
        command(first, "stop.cmd")
        record("real-two-commit-update-and-stable-launcher")
        if with_rollback:
            from windows_canonical_fixture import request
            from uuid import uuid4

            old_backups = [p for p in (state_of(first) / "backups").glob("snapshot-*")
                           if verify_snapshot(p)["commit"] == previous_commit]
            if len(old_backups) != 1:
                raise RuntimeError("Missing pre-update snapshot")
            manager(first, "server")
            try:
                request(first, "POST", "/domains", payload={"name": "Post-update write",
                        "slug": "after-update-" + uuid4().hex}, expected=201)
            finally:
                manager(first, "stop")
            changed = graph(database(first))
            if changed == before:
                raise RuntimeError("Post-update fixture did not change live graph")
            app = active_app(first)
            receipt = (first / "installation.json").read_bytes()
            result = subprocess.run([str(app / ".venv" / "Scripts" / "python.exe"),
                                     str(app / "scripts" / "installed_manager.py"), "rollback",
                                     "--backup", str(old_backups[0]), "--commit", previous_commit,
                                     "--confirm-rollback"], cwd=first, capture_output=True,
                                    text=True, errors="replace", timeout=300, check=False)
            if (result.returncode != 2 or "Live data or configuration changed" not in result.stderr
                    or (first / "installation.json").read_bytes() != receipt
                    or graph(database(first)) != changed):
                raise RuntimeError("Rollback after post-update writes was not safely refused")
            report["rollback_after_writes"] = "PASS"
        command(first, "backup.cmd")
        backups = list((state_of(first) / "backups").glob("snapshot-*"))
        # Upgrade itself creates a backup; choose a snapshot of the active version.
        matches = [p for p in backups if verify_snapshot(p)["commit"] == commit]
        if len(matches) != 1:
            raise RuntimeError("Expected one active-version backup")
        backup = matches[0]
        before = graph(database(first))
        if graph(backup / "idm.sqlite3") != before:
            raise RuntimeError("Backup graph mismatch")
        record("backup-verified")
        command(first, "uninstall.cmd")
        assert_removed(first)
        if graph(database(first)) != before or token(first) != original_token:
            raise RuntimeError("Uninstall changed state")
        record("uninstall-preserves-state")
        separate = out / "recovered-state"
        install(archive, second, commit, recover_from=backup, data_dir=separate, clients="web")
        check_client_mode(second, "web")
        report["web_only_recovery"] = "PASS"
        if state_of(second) != separate or (second / "state").exists():
            raise RuntimeError("Recovery did not use the selected separate state")
        if graph(database(second)) != before or token(second) == original_token:
            raise RuntimeError("Recovery mismatch")
        command(second, "start_backend.cmd")
        check_http(second, domain)
        command(second, "stop.cmd")
        command(second, "uninstall.cmd")
        assert_removed(second)
        if graph(database(first)) != before:
            raise RuntimeError("Original state changed")
        record("recover-current-zip-separate-state-and-uninstall")
        report["status"] = "PASS"
    except (Exception, KeyboardInterrupt) as exc:
        report["status"] = "FAIL"
        report["error_type"] = type(exc).__name__
        for root in (first, second):
            if (root / "installation.json").is_file():
                try:
                    manager(root, "stop")
                except Exception:
                    pass
        raise
    finally:
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--previous-archive", type=Path, required=True)
    parser.add_argument("--previous-commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--confirm-disposable", action="store_true", required=True)
    parser.add_argument("--with-rollback", action="store_true")
    args = parser.parse_args(argv)
    try:
        run(args.archive, args.commit, args.previous_archive, args.previous_commit, args.out,
            with_rollback=args.with_rollback)
    except (Exception, KeyboardInterrupt) as exc:
        print("[WINDOWS ZIP FAIL] " + type(exc).__name__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
