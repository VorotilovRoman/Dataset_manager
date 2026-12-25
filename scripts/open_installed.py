"""Locate and launch an existing per-user installation from a visible terminal."""
import argparse
import json
import os
import re
import time
from pathlib import Path
import subprocess
import sys

from installed_components import receipt_client_mode, require_action
from installed_dispatch import active_app
from installed_registration import BASE, key_name
from installed_shortcuts import create_shortcuts
from installed_state import resolve_state


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from idm_lifecycle import bind_listener  # noqa: E402


def diagnose_port():

    try:
        with bind_listener():
            print("[Port] 127.0.0.1:8000 available")
        return
    except OSError as exc:
        print("[Port] 127.0.0.1:8000 unavailable. OS error", getattr(exc, "winerror", exc.errno))
    # Do not expose command lines, contact the listener or terminate it.
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    query = """
    Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
      Where-Object { $_.LocalAddress -in '0.0.0.0','127.0.0.1','::' } |
      ForEach-Object {
        $owner = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
        Write-Output ('[Port] PID={0} Process={1}' -f $_.OwningProcess, $owner.ProcessName)
      }
    """
    try:
        result = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", query],
                                capture_output=True, timeout=15, check=False)
        if result.stdout.strip():
            print("\n".join(dict.fromkeys(result.stdout.decode(errors="replace").splitlines())))
            return
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        netsh = Path(os.environ["SystemRoot"]) / "System32/netsh.exe"
        ranges = subprocess.run([str(netsh), "interface", "ipv4", "show", "excludedportrange",
                                 "protocol=tcp"], capture_output=True, timeout=5, check=True)
        for line in ranges.stdout.splitlines():
            match = re.fullmatch(rb"\s*(\d+)\s+(\d+)\s*\*?\s*", line)
            if match:
                low, high = map(int, match.groups())
                if low <= 8000 <= high:
                    print(f"[Port] Windows excludes TCP port 8000 (IPv4 range {low}-{high}).")
                    return
    except (OSError, subprocess.SubprocessError):
        pass
    print("[Port] No visible listener. Windows may reserve or restrict this port.")


def registered_roots():
    import winreg

    roots = set()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE) as parent:
        for i in range(winreg.QueryInfoKey(parent)[0]):
            name = winreg.EnumKey(parent, i)
            if not name.startswith("ImageDatasetManager-"):
                continue
            try:
                with winreg.OpenKey(parent, name) as key:
                    root = Path(winreg.QueryValueEx(key, "InstallLocation")[0])
                if root.is_absolute() and key_name(root) == name and (root / "installation.json").is_file():
                    roots.add(root)
            except OSError:
                continue
    return roots


def find_install():
    roots = registered_roots()
    if not roots:
        raise ValueError("No registered installation found. Use --root with the installation directory.")
    if len(roots) > 1:
        raise ValueError("Choose one installation with --root: " + ", ".join(map(str, sorted(roots))))
    return roots.pop()


def startup_errors(logs, previous):
    """Report only error types from new logs, never credentials or raw tracebacks."""
    if logs.resolve() != logs:
        return []
    errors = []
    for path in logs.glob("*.log"):
        if path in previous or not re.fullmatch(r"(backend|desktop)-[0-9a-f]{32}\.log", path.name):
            continue
        try:
            if path.is_symlink() or not path.is_file():
                continue
            with path.open("rb") as stream:
                stream.seek(max(0, path.stat().st_size - 16384))
                data = stream.read(16384).decode("utf-8", "replace")
        except OSError:
            continue
        matches = re.findall(r"(?m)^([A-Za-z]{1,60}(?:Error|Exception)):", data)
        if matches and "Traceback (most recent call last)" in data:
            errors.append(f"{path.name}: {matches[-1]}")
        elif "no Qt platform plugin could be initialized" in data:
            errors.append(f"{path.name}: Qt platform plugin error")
    return errors


def launch(root, action, shortcuts):
    root = root.resolve(strict=True)
    active_app(root)
    receipt = json.loads((root / "installation.json").read_text(encoding="utf-8"))
    state = resolve_state(root, receipt)
    clients = receipt_client_mode(receipt)
    if action == "auto":
        action = clients
    require_action(clients, action)
    print("Installation:", root, "\nComponents:", clients, "\nLogs:", state / "logs", flush=True)
    if shortcuts:
        try:
            create_shortcuts(root, clients)
            print("Shortcuts updated.", flush=True)
        except (OSError, RuntimeError, subprocess.SubprocessError):
            print("Shortcut update failed. Check for conflicting links. Continuing launch.", file=sys.stderr)
    name = {"web": "start_web.cmd", "desktop": "start_desktop.cmd", "both": "start_both.cmd",
            "status": "status.cmd"}[action]
    script = root / name
    if not script.is_file() or script.resolve() != script:
        raise ValueError("Missing or redirected launcher: " + name)
    print("Running", name, flush=True)
    logs = state / "logs"
    previous = set(logs.glob("*.log")) if logs.resolve() == logs else set()
    command = Path(os.environ["SystemRoot"]) / "System32/cmd.exe"
    code = subprocess.run([str(command), "/d", "/c", name], cwd=root,
                          stdin=subprocess.DEVNULL, check=False).returncode
    if not code and action in ("desktop", "both"):
        time.sleep(3)
    for error in startup_errors(logs, previous):
        print("[Startup log]", error, file=sys.stderr)
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", default="auto", choices=["auto", "web", "desktop", "both", "status"])
    parser.add_argument("--root", type=Path)
    parser.add_argument("--shortcuts", action="store_true", help="Refresh current-user shortcuts and icons")
    parser.add_argument("--update", action="store_true", help="Update standard SQLite from clean master before launch")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Windows required")
    try:
        root = (args.root or find_install()).resolve(strict=True)
        if args.update:
            app = active_app(root)
            receipt = json.loads((root / "installation.json").read_text(encoding="utf-8"))
            if receipt.get("storage") != "sqlite":
                sys.exit("Only standard SQLite installations support this update. No changes made.")
            if args.action != "auto":
                require_action(receipt_client_mode(receipt), args.action)
            python = app / ".venv/Scripts/python.exe"
            if python.resolve(strict=True) != python:
                sys.exit("Redirected installation interpreter")
            worker = Path(__file__).resolve().with_name("update_installed.py")
            result = subprocess.run([str(python), "-E", "-s", "-B", str(worker), str(root)], check=False)
            if result.returncode:
                sys.exit(result.returncode)
        result = launch(root, args.action, args.shortcuts)
        if result:
            diagnose_port()
        sys.exit(result)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
