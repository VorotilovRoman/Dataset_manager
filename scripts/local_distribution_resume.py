"""Reuse completed local QA evidence for the original immutable source commit.

The old report is retained. Retries write a new report and new artifact folders;
never delete an installation or overwrite an earlier log.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess

SHA = re.compile(r"[a-f0-9]{40}")
PREPARATION = ("checkout-current", "checkout-previous", "venv", "pip-bootstrap",
               "dependencies", "dependency-check", "portable-regression")
NODE_STEPS = {
    "node-version-current", "node-version-previous", "npm-current", "npm-previous",
    "react-current", "react-previous", "zip-current", "zip-previous", "zip-repeat",
    "zip-identical", "zip-verify", "windows-zip-lifecycle", "chromium",
    "windows-client-e2e", "compose-sqlite", "compose-postgres", "compose-s3",
    "setup-build", "windows-setup-lifecycle",
}


def node_allowed(actual: str, required: str, allow_newer: bool) -> bool:
    def version(value):
        if not re.fullmatch(r"\d+\.\d+\.\d+", value):
            raise ValueError("Expected a stable Node.js version")
        return tuple(map(int, value.split(".")))

    a, r = version(actual), version(required)
    return a == r or (allow_newer and a[0] == r[0] and a >= r)


def inside(workspace: Path, value: Path) -> Path:
    if value.is_symlink():
        raise ValueError("Redirected QA path")
    path = value.resolve(strict=True)
    if path == workspace or not path.is_relative_to(workspace):
        raise ValueError("QA evidence outside its workspace")
    return path


def load_resume(folder: Path) -> tuple[Path, dict, Path]:
    folder = folder.resolve(strict=True)
    report_path = folder / "summary.json"
    if report_path.is_symlink():
        raise ValueError("Redirected QA report")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("complete") is not True or not all(
        isinstance(report.get(key), str) and SHA.fullmatch(report[key])
        for key in ("commit", "previous_commit")
    ):
        raise ValueError("Resume requires a completed report with full source identities")
    workspace = Path(report.get("workspace", str(folder))).resolve(strict=True)
    if folder != workspace and not folder.is_relative_to(workspace):
        raise ValueError("Report is outside original QA workspace")
    results = report["results"]
    if any(results.get(name, {}).get("status") != "PASS" for name in PREPARATION):
        raise ValueError("Resume requires successful checkout, environment and portable regression; start fresh")
    for name, result in results.items():
        if result.get("status") not in {"PASS", "FAIL", "BLOCKED", "TIMEOUT", "ERROR", "NOT_REQUESTED"}:
            raise ValueError("Invalid previous result")
        if result["status"] == "PASS":
            if result.get("returncode") != 0:
                raise ValueError("Invalid passing result")
            log = Path(result["log"])
            if not log.is_absolute():
                log = folder / log
            if not inside(workspace, log).is_file():
                raise ValueError("Missing previous log: " + name)
            result["log"] = str(log.resolve())
    return workspace, report, report_path


def previous_artifact(workspace: Path, report: dict, name: str, default: str) -> Path:
    return inside(workspace, Path(report.get("artifacts", {}).get(name, str(workspace / default))))


def verify_workspace(workspace: Path, report: dict, env: dict[str, str]) -> None:
    for name, key in (("src", "commit"), ("old", "previous_commit")):
        root = inside(workspace, workspace / name)

        def git(*args):
            return subprocess.check_output(["git", "-C", str(root), *args],
                                           env=env, text=True, timeout=60).strip()

        if git("rev-parse", "HEAD") != report[key] or git("status", "--porcelain", "--untracked-files=normal"):
            raise ValueError("QA checkout changed: " + name)
    py = inside(workspace, workspace / "venv" / "Scripts" / "python.exe")
    portable = previous_artifact(workspace, report, "portable-regression", "portable")
    evidence = json.loads((portable / "summary.json").read_text(encoding="utf-8"))
    identity = evidence["identity"]
    if (evidence.get("complete") is not True or evidence.get("portable_status") != "PASS"
            or identity["commit"] != report["commit"]):
        raise ValueError("Missing matching portable regression evidence")
    actual = subprocess.check_output([
        str(py), "-I", "-c",
        "import sys,json,importlib.metadata as m; from pathlib import Path; "
        "print(json.dumps({'python':sys.version,'executable':str(Path(sys.executable).resolve()),"
        "'packages':sorted([str(d.metadata.get('Name','')),d.version] for d in m.distributions())}))",
    ], env=env, text=True, timeout=60)
    actual = json.loads(actual)
    if any(actual[key] != identity[key] for key in ("python", "executable", "packages")):
        raise ValueError("QA Python environment changed; start a fresh run")


@contextmanager
def workspace_lock(workspace: Path):
    path = workspace / "resume.lock"
    if path.is_symlink():
        raise ValueError("Redirected QA lock")
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("Another resume is using this QA workspace") from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def reusable(report: dict, toolchain: dict, *, setup_requested: bool) -> dict:
    # Old reports did not record the Node toolchain. Never inherit their Node PASS.
    excluded = set() if report.get("node_toolchain") == toolchain else NODE_STEPS.copy()
    if setup_requested:
        # Runtime archive/compiler are independently supplied inputs.
        excluded.update(("setup-build", "windows-setup-lifecycle"))
    return {name: dict(result) for name, result in report["results"].items()
            if result["status"] == "PASS" and name not in excluded}


if __name__ == "__main__":
    import sys

    actual = subprocess.check_output([sys.argv[1], "--version"], text=True, timeout=30).strip().removeprefix("v")
    required = Path(sys.argv[2]).read_text(encoding="utf-8").strip()
    allowed = node_allowed(actual, required, sys.argv[3] == "1")
    print(f"Node actual={actual}; pinned={required}; {'compatible diagnostic' if allowed and actual != required else 'strict'}")
    raise SystemExit(0 if allowed else 1)
