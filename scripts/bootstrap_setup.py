"""Entry point executed by bundled Python from the Inno Setup payload."""
import argparse
from pathlib import Path
import subprocess
import sys

from setup_bundle import verify_bundle
from install_windows import InstallPathError, install
from installed_components import CLIENT_MODES


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--install-dir", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--storage-profile", type=Path)
    parser.add_argument("--storage-mode", choices=("auto", "sqlite", "postgres", "s3"), default="auto")
    parser.add_argument("--managed-registry", type=Path)
    parser.add_argument("--managed-port", type=int)
    parser.add_argument("--confirm-create-managed", action="store_true")
    parser.add_argument("--clients", choices=CLIENT_MODES, default="both")
    parser.add_argument("--confirm-exclusive-storage", action="store_true")
    parser.add_argument("--shortcuts", action="store_true")
    parser.add_argument("--recover-from", type=Path)
    args = parser.parse_args(argv)
    try:
        bundle = args.bundle.resolve(strict=True)
        doc = verify_bundle(bundle)
        root = args.install_dir.resolve()
        # Pass the original path to the shared installer for its symlink check.
        install(bundle / "release" / doc["archive"], args.install_dir, doc["commit"],
                storage_profile=args.storage_profile,
                confirm_exclusive_storage=args.confirm_exclusive_storage,
                bundled_runtime=bundle / "runtime", wheelhouse=bundle / "wheels", recover_from=args.recover_from,
                data_dir=args.data_dir, clients=args.clients, expected_storage=args.storage_mode,
                managed_registry=args.managed_registry, managed_port=args.managed_port,
                confirm_create_managed=args.confirm_create_managed)
    except InstallPathError as exc:
        print("[SETUP FAILED] " + str(exc), file=sys.stderr)
        return 3
    except (Exception, KeyboardInterrupt) as exc:
        print(f"[SETUP FAILED] {type(exc).__name__}; existing data not deleted", file=sys.stderr)
        return 1
    if args.shortcuts:
        # Core install is already committed; shortcut failure is nonfatal.
        try:
            import json
            receipt = json.loads((root / "installation.json").read_text(encoding="utf-8"))
            app = root / "versions" / receipt["version"]
            subprocess.run([str(app / ".venv" / "Scripts" / "python.exe"),
                            str(app / "scripts" / "installed_manager.py"), "shortcuts"],
                           cwd=app, check=True, timeout=45)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            print("[SETUP WARNING] Shortcuts not created; use shortcuts.cmd", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
