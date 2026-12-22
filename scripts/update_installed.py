"""SQLite upgrade worker run by open_installed with the installation interpreter."""
from pathlib import Path
import subprocess
import sys
import tempfile

from build_checkout import clone_sources
from installed_dispatch import active_app
from installed_registration import register
from installed_state import resolve_state
from package_windows import ROOT, build_archive, check_windows_host, git, source

sys.path.insert(0, str(ROOT / "backend"))
from idm_lifecycle import Busy, LifecycleError, backend_busy, exclusive, runtime_dir  # noqa: E402
from installed_maintenance import checked_receipt, perform, sqlite_source  # noqa: E402


def apply_update(root, app, state, runtime, archive, sha):
    with exclusive(runtime / "installed-command.lock"):
        if active_app(root) != app:
            raise LifecycleError("Active installation changed during build")
        backup = perform(app, state, runtime, "update", archive, sha)
        print("[Backup]", backup, flush=True)
        current = active_app(root)
        if checked_receipt(current)["commit"] != sha:
            raise LifecycleError("Unexpected active version after update")
        try:
            register(root, current.name)
        except (OSError, ValueError, KeyError):
            print("[Warning] Could not refresh Windows Apps registration")
        print("[Update] Active version:", current.name, flush=True)


def update(root):
    check_windows_host()
    sha, _ = source(False)
    if git(ROOT, "rev-parse", "origin/master") != sha:
        raise LifecycleError("Sync master with origin before updating")
    app = active_app(root)
    receipt = checked_receipt(app)
    if receipt["commit"] == sha:
        print("[Update] Already current")
        return
    state = resolve_state(root, receipt)
    runtime = runtime_dir(state)
    if backend_busy(runtime):
        raise Busy("Close the application and run stop.cmd before updating")
    with exclusive(runtime / "installed-command.lock"), exclusive(runtime / "installed-backend.lock"), \
            exclusive(runtime / "storage-maintenance.lock"):
        sqlite_source(state, runtime)
    print("[Update] Building", sha, flush=True)
    base = Path.home() / ".idm-iq"
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base, prefix="u") as folder:
        work = Path(folder)
        repo = work / "src"
        clone_sources(ROOT, repo, "master", cwd=ROOT)
        if git(repo, "rev-parse", "HEAD") != sha:
            raise LifecycleError("Source changed during clone")
        archive = build_archive(repo, work, work, sha, sys.executable)
        apply_update(root, app, state, runtime, archive, sha)


if __name__ == "__main__":
    try:
        update(Path(sys.argv[1]).resolve(strict=True))
    except Busy:
        sys.exit("[Update] Installation busy. Close the application and run stop.cmd first.")
    except LifecycleError as exc:
        sys.exit("[Update] " + str(exc))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit("[Update] Failed: " + type(exc).__name__)
