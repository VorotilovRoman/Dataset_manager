"""Run 6.5-B from a clean checkout without modifying the developer's files."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from run_master_full import run_gate
from stage6_gate import ROOT, git, guarded_sha

BRANCH = "stage6.5"


def launch(root):
    if git(root, "branch", "--show-current") != BRANCH:
        raise RuntimeError("stage6.5 branch required")
    sha = git(root, "rev-parse", "HEAD")
    if sha != git(root, "rev-parse", "--verify", "refs/remotes/origin/" + BRANCH):
        raise RuntimeError("sync stage6.5 with origin/stage6.5 before gate")
    shallow = git(root, "rev-parse", "--is-shallow-repository") == "true"
    dirty = bool(git(root, "status", "--porcelain"))
    if not (dirty or shallow):
        return run_gate(install_only=True)

    base = Path(tempfile.gettempdir()).resolve()
    if base.is_relative_to(root.resolve()):
        raise RuntimeError("TEMP must be outside the repository")
    print(f"[6.5-B] dirty={dirty} shallow={shallow}. Testing isolated commit {sha}.",
          flush=True)
    with tempfile.TemporaryDirectory(prefix="idm-65-src-", dir=base,
                                     ignore_cleanup_errors=True) as folder:
        clone = Path(folder) / "src"
        # A shallow repository cannot supply missing history. Never run a newer tip.
        source = git(root, "remote", "get-url", "origin") if shallow else str(root)
        result = subprocess.run(
            ["git", "clone", "--no-hardlinks", "--single-branch", "--branch", BRANCH,
             "--", source, str(clone)], cwd=root, capture_output=True, timeout=900, check=False)
        if result.returncode:
            raise RuntimeError(f"isolated git clone failed (exit {result.returncode})")
        guarded_sha(clone, sha, branch=BRANCH)
        if git(clone, "rev-parse", "--is-shallow-repository") != "false":
            raise RuntimeError("full Git history required in isolated clone")
        return subprocess.run(
            [sys.executable, "-c",
             "from run_master_full import run_gate; raise SystemExit(run_gate(install_only=True))"],
            cwd=clone / "scripts", check=False).returncode


def main():
    if os.name != "nt" or sys.argv[1:] or sys.version_info[:2] != (3, 12):
        return run_gate(install_only=True)
    try:
        return launch(ROOT)
    except RuntimeError as exc:
        print("[6.5-B] " + str(exc), flush=True)
    except (OSError, subprocess.SubprocessError) as exc:
        print("[6.5-B] Git/launcher failure: " + type(exc).__name__, flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
