"""Create disposable source copies without running checkout hooks."""
import os
import subprocess


def clone_commands(source, target, branch):
    # LFS can create post-checkout while filtering files during clone. Keep
    # clone protection enabled and populate the new worktree separately.
    return (
        ["git", "clone", "--no-checkout", "--template=", "--no-hardlinks",
         "--single-branch", "--branch", branch, "--", str(source), str(target)],
        ["git", "-C", str(target), "restore", "--source=HEAD", "--staged", "--worktree", "--", "."],
    )


def clone_sources(source, target, branch, *, cwd):
    env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
    for command in clone_commands(source, target, branch):
        subprocess.run(command, cwd=cwd, env=env, check=True, timeout=900)
