"""Run the registered Windows reinstall from an isolated checkout, even after a failed pull."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ORIGIN = "https://github.com/VorotilovRoman/Dataset_manager.git"


def reinstall(push=False, check=None, update=False, desktop=False):
    base = Path.home() / ".idm-iq"
    base.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k.upper() not in {
        "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
    }}
    env["GIT_LFS_SKIP_SMUDGE"] = "1"
    with tempfile.TemporaryDirectory(dir=base, prefix="r") as folder:
        repo = Path(folder) / "src"

        def git(*args, cwd=repo):
            return subprocess.check_output(["git", *args], cwd=cwd, env=env, text=True).strip()

        git("clone", "--no-checkout", "--template=", "--single-branch", "--branch", "master",
            "--", ORIGIN, str(repo), cwd=folder)
        git("restore", "--source=HEAD", "--staged", "--worktree", "--", ".")
        if git("branch", "--show-current") != "master" or git("status", "--porcelain"):
            raise ValueError("Expected a clean master checkout")
        if push:
            git("lfs", "version")
            for key in ("user.name", "user.email"):
                identity = git("config", "--get", key, cwd=Path.cwd())
                if not identity:
                    raise ValueError("Missing Git setting: " + key)
                git("config", "--local", key, identity)
        print("Isolated master:", git("rev-parse", "HEAD"), flush=True)
        command = [sys.executable, "-E", "-s", "-B"]
        if update or desktop:
            command.extend(["scripts/open_installed.py", "desktop" if desktop else "web", "--update"])
        else:
            command.append("scripts/reinstall_windows.py")
        if check is not None:
            command.extend(["--check", check])
        elif push:
            command.append("--push")
        subprocess.run(command, cwd=repo, env=env, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--update-desktop", action="store_true", help="Update SQLite in place and open PySide6")
    mode.add_argument("--update", action="store_true", help="Update SQLite in place and open Web")
    mode.add_argument("--check", metavar="SHA", help="Verify only, without building or uninstalling")
    mode.add_argument("--push", action="store_true", help="Publish verified Setup to master via Git LFS")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Windows required")
    try:
        reinstall(args.push, args.check, args.update, args.update_desktop)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit("[Isolated reinstall] " + str(exc))
