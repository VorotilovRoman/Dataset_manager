"""Build first, let Windows uninstall the registered SQLite copy, then open Setup."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from install_windows import launchers
from installed_components import receipt_client_mode
from installed_dispatch import active_app
from installed_registration import BASE, key_name, register
from installed_state import deactivation_marker, resolve_state
from open_installed import find_install, registered_roots
from run_local_distribution import checked_sha
from package_windows import check_windows_host, digest, package
from release_idm import version_name
from update_installed import apply_update
from installed_maintenance import checked_receipt, perform
from installed_manager import stop_backend
from idm_lifecycle import LifecycleError, exclusive, runtime_dir


def registered(root):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE + "\\" + key_name(root)) as key:
            if winreg.QueryValueEx(key, "InstallLocation")[0] != str(root):
                raise ValueError("Unexpected Windows registration")
            return True
    except FileNotFoundError:
        return False


def refresh_cleanup(root, doc):
    # Updates keep the original dispatcher. Refresh the external cleanup script
    # only when the installed copy still matches a verified distribution file.
    current = root / "uninstall_windows.ps1"
    replacement = active_app(root) / "scripts/uninstall_windows.ps1"
    if current.resolve(strict=True) != current or replacement.resolve(strict=True) != replacement:
        raise ValueError("Redirected uninstall script")
    expected = json.loads((replacement.parents[1] / "manifest.json").read_text(encoding="utf-8"))
    if digest(replacement) != expected["files"]["scripts/uninstall_windows.ps1"]:
        raise ValueError("Uninstall script integrity mismatch")
    if digest(current) == digest(replacement):
        return
    anchor = root / "versions" / version_name(doc["launcher_version"])
    original = json.loads((anchor / "manifest.json").read_text(encoding="utf-8"))
    if digest(current) != original["files"]["scripts/uninstall_windows.ps1"]:
        raise ValueError("Modified uninstall script. Refusing replacement.")
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as temp:
        temp.write(replacement.read_bytes())
    try:
        os.replace(temp.name, current)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def prepare(root, archive, sha):
    app = active_app(root)
    doc = checked_receipt(app)
    state = resolve_state(root, doc)
    runtime = runtime_dir(state)
    with exclusive(runtime / "installed-command.lock"):
        if active_app(root) != app:
            raise LifecycleError("Installation changed")
        stop_backend(app, runtime)
        if doc["commit"] == sha:
            print("[Backup]", perform(app, state, runtime, "backup"), flush=True)
    if doc["commit"] != sha:
        apply_update(root, app, state, runtime, archive, sha)
    with exclusive(runtime / "installed-command.lock"):
        current = active_app(root)
        doc = checked_receipt(current)
        if doc["commit"] != sha or resolve_state(root, doc) != state:
            raise LifecycleError("Unexpected installation after preparation")
        refresh_cleanup(root, doc)
        register(root, current.name)


def expected_launchers(doc):
    # Recreate known CMD files in isolation. Never trust a glob in the install root.
    anchor = version_name(doc["launcher_version"])
    with tempfile.TemporaryDirectory() as folder:
        sample = Path(folder)
        scripts = sample / "versions" / anchor / "scripts"
        scripts.mkdir(parents=True)
        for name in ("installed_canonical.py", "installed_permissions.py",
                     "installed_maintenance.py", "uninstall_windows.ps1"):
            shutil.copyfile(Path(__file__).with_name(name), scripts / name)
        launchers(sample, anchor, receipt_client_mode(doc))
        return {path.name: digest(path) for path in sample.iterdir() if path.is_file()}


def clean_launchers(root, expected):
    if root.resolve(strict=True) != root or any(os.path.lexists(root / name)
                                               for name in ("installation.json", "versions")):
        raise ValueError("Installation still active or redirected")
    for name, checksum in expected.items():
        path = root / name
        if path.is_file() and not path.is_symlink() and path.resolve(strict=True) == path and digest(path) == checksum:
            path.unlink()


def removed(root, state, doc):
    if any(os.path.lexists(root / name) for name in ("installation.json", "versions")) or registered(root):
        return False
    marker = deactivation_marker(root, state, doc)
    if marker.resolve(strict=True) != marker or json.loads(marker.read_text(encoding="utf-8")) != doc:
        raise ValueError("Cannot confirm removal of the selected installation")
    if resolve_state(root, doc) != state:
        raise ValueError("Retained state changed")
    return True


def verify_install(sha, previous=()):
    checked_sha(sha)
    roots = registered_roots().difference(previous)
    if len(roots) != 1:
        raise ValueError(f"Expected one registered installation, found {len(roots)}. Installation unconfirmed.")
    root = roots.pop()
    app = active_app(root)
    doc = checked_receipt(app)
    if doc["commit"] != sha:
        raise ValueError(f"Installed commit {doc['commit']} differs from expected {sha}")
    for path in (app / ".venv/Scripts/python.exe", root / "start.cmd", root / "uninstall.cmd"):
        if not path.is_file() or path.resolve(strict=True) != path:
            raise ValueError(f"Missing or redirected installation file: {path}")
    print("[Installation verified]", app.name, receipt_client_mode(doc), flush=True)
    print("Installation:", root, "\nActive data:", resolve_state(root, doc), flush=True)


def reinstall(root, push):
    app = active_app(root)
    doc = checked_receipt(app)
    state = resolve_state(root, doc)
    python = app / ".venv/Scripts/python.exe"
    if python.resolve(strict=True) != python or not registered(root):
        raise ValueError("Expected an ordinary registered installation")
    print("Installation:", root, "\nData will be retained:", state, flush=True)
    archive, exe, checksum, sha = package(push)
    if app != active_app(root) or checked_receipt(app) != doc:
        raise ValueError("Installation changed during build")
    subprocess.run([str(python), "-E", "-s", "-B", str(Path(__file__).resolve()),
                    "--prepare", str(root), str(archive), sha], check=True)
    doc = checked_receipt(active_app(root))
    if doc["commit"] != sha or resolve_state(root, doc) != state or digest(exe) != checksum:
        raise ValueError("Preparation mismatch. Do not uninstall.")
    expected = expected_launchers(doc)
    for name in ("uninstall.cmd", "uninstall_windows.ps1"):
        path = root / name
        if path.resolve(strict=True) != path or digest(path) != expected[name]:
            raise ValueError("Unrecognized Windows uninstaller")
    print("Setup ready:", exe, flush=True)
    print("Select Image Dataset Manager in Programs and Features and click Uninstall.")
    print("Keep this terminal open. Press Ctrl+C to cancel waiting.", flush=True)
    system = Path(os.environ["SystemRoot"]) / "System32"
    subprocess.Popen([str(system / "control.exe"), "appwiz.cpl"], cwd=system)
    deadline = time.monotonic() + 1800
    while not removed(root, state, doc):
        if time.monotonic() >= deadline:
            raise TimeoutError("Uninstall not confirmed. Setup was not started.")
        time.sleep(2)
    # Windows may still have the uninstall CMD open just after deregistration.
    for attempt in range(10):
        try:
            clean_launchers(root, expected)
            break
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(1)
    print("Removal confirmed. Retained data:", state, flush=True)
    if digest(exe) != checksum:
        raise ValueError("Setup changed during removal")
    previous = registered_roots()
    print("Starting Setup. Waiting for installation to finish...", flush=True)
    subprocess.run([str(exe), "/LANG=russian"], cwd=exe.parent, check=True)
    verify_install(sha, previous)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", metavar="SHA", help="Only verify the registered SQLite installation")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--push", action="store_true", help="Also publish the verified installer to master")
    parser.add_argument("--prepare", nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.check is not None:
            verify_install(args.check)
            sys.exit(0)
        check_windows_host()
        if args.prepare:
            folder, archive, sha = args.prepare
            prepare(Path(folder), Path(archive), sha)
        else:
            reinstall((args.root or find_install()).resolve(strict=True), args.push)
    except (ValueError, OSError, KeyError, LifecycleError, subprocess.SubprocessError) as exc:
        sys.exit("[Reinstall] " + str(exc))
