"""Standalone clean Compose S3 diagnosis. Never reuse or modify prior evidence."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

from build_checkout import clone_sources
from installed_permissions import protect_state
from qa_triage import find_failed, summarize
from qa_volume import fixed_ntfs_roots
from run_local_distribution import (FULL_BRANCH, Gate, ROOT, checked_sha, check_windows_host,
                                    compose_step, docker_linux_ready, git, node_tools)
from test_pc import ensure_node, fixture_root


def previous_failure(local):
    try:
        run = find_failed(local, fixed_ntfs_roots())
        report = summarize(run)
        if "compose-s3" in report["failures"]:
            print("Previous compose-s3:", report["source"],
                  json.dumps(report["failures"]["compose-s3"], sort_keys=True), flush=True)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        print("Previous report unavailable. Starting independent check.", flush=True)


def exercise(gate, work, src, node, npm):
    py = work / "v/Scripts/python.exe"
    env = dict(gate.env, PLAYWRIGHT_BROWSERS_PATH=str(work / "browsers"),
               PATH=os.pathsep.join([str(Path(node).parent), str(py.parent), gate.env["PATH"]]))
    steps = [
        ("venv", [sys.executable, "-m", "venv", work / "v"]),
        ("pip-bootstrap", [py, "-m", "pip", "--isolated", "install", "pip==26.3.1"]),
        ("dependencies", [py, "-m", "pip", "--isolated", "install", "-r", "backend/requirements-dev.txt",
                          "-r", "frontend_2/requirements.txt"]),
        ("dependency-check", [py, "scripts/check_test_dependencies.py"]),
        ("npm-current", [npm, "--prefix", "frontend", "ci", "--no-audit", "--no-fund"]),
        ("react-current", [npm, "--prefix", "frontend", "run", "build"]),
        ("chromium", [node, "frontend/node_modules/@playwright/test/cli.js", "install", "chromium"]),
    ]
    for name, command in steps:
        if not gate.step(name, command, src, timeout=1800, env=env):
            return gate.finish()
    compose_step(gate, "s3", py, src, env)
    return gate.finish()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-disposable", action="store_true", required=True)
    parser.parse_args()
    check_windows_host()
    local = Path(os.environ["LOCALAPPDATA"])
    previous_failure(local)
    if git(ROOT, "branch", "--show-current") != FULL_BRANCH or git(ROOT, "status", "--porcelain"):
        raise ValueError("Use a clean master checkout")
    sha = checked_sha(git(ROOT, "rev-parse", "HEAD"))
    print("Compose S3 diagnostic only. Source:", sha, flush=True)
    docker_linux_ready()
    base = fixture_root(local, Path.home())
    base.mkdir(exist_ok=True)
    reports = local / "IDM-QA-DIAG"
    reports.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base, prefix="s3-") as tmp:
        work = Path(tmp)
        protect_state(work)
        node, npm = node_tools(ensure_node(work))
        src = work / "src"
        clone_sources(ROOT, src, FULL_BRANCH, cwd=ROOT)
        if git(src, "rev-parse", "HEAD") != sha:
            raise ValueError("Source changed during checkout")
        out = Path(tempfile.mkdtemp(dir=reports, prefix="compose-s3-"))
        protect_state(out)
        gate = Gate(out, sha, None, workspace=work)
        gate.report["scope"] = "compose-s3 diagnostic only"
        gate.publish()
        return exercise(gate, work, src, node, npm)


if __name__ == "__main__":
    raise SystemExit(main())
