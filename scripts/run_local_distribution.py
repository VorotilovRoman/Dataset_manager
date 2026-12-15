"""One-command isolated Windows distribution regression, without GitHub Actions."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "0b4f46af3dc6cf98fc2227e92a832a630b7b84ad"
SHA = re.compile(r"[a-f0-9]{40}")
# Deliberately do not inherit application credentials, cloud credentials,
# production profile selection, test provider URLs or developer Python paths.
OS_ENV = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC",
          "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "HOME", "USERNAME", "USERDOMAIN",
          "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "ALLUSERSPROFILE", "PUBLIC",
          "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "PROCESSOR_ARCHITECTURE",
          "PROCESSOR_IDENTIFIER", "NUMBER_OF_PROCESSORS", "OS", "TEMP", "TMP"}


def clean_env(out: Path) -> dict[str, str]:
    env = {key: val for key, val in os.environ.items() if key.upper() in OS_ENV}
    env.update(PYTHONNOUSERSITE="1", QT_QPA_PLATFORM="offscreen",
               PIP_CONFIG_FILE=os.devnull, NPM_CONFIG_USERCONFIG=str(out / "empty.npmrc"),
               GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull)
    return env


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   text=True, timeout=60).strip()


def checked_sha(value: str) -> str:
    if not SHA.fullmatch(value):
        raise ValueError("Expected full Git commit SHA")
    return value


def npm_command() -> str:
    path = shutil.which("npm.cmd")
    if not path:
        raise ValueError("Node.js and npm.cmd must be installed")
    return path


class Gate:
    def __init__(self, out: Path, commit: str, previous: str):
        self.out = out
        self.env = clean_env(out)
        self.report = {"commit": commit, "previous_commit": previous,
                       "started": datetime.now(timezone.utc).isoformat(),
                       "complete": False, "results": {},
                       "full_windows_acceptance": "NOT_RUN",
                       "uncovered": ["Windows reboot", "offline clean machine without system Python",
                                     "manual visual GUI acceptance", "installed PostgreSQL/SILO attachment",
                                     "Windows ACL/shortcut ownership", "full external-provider regression"]}
        self.publish()

    def publish(self):
        path = self.out / "summary.json"
        tmp = self.out / "summary.tmp"
        tmp.write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)

    def step(self, name: str, command: list, cwd: Path, *,
             requires=(), timeout=600, env=None) -> bool:
        results = self.report["results"]
        if any(results.get(key, {}).get("status") != "PASS" for key in requires):
            results[name] = {"status": "BLOCKED", "requires": list(requires)}
            self.publish()
            print(name + ": BLOCKED", flush=True)
            return False
        log = self.out / (name + ".log")
        started = time.monotonic()
        try:
            with log.open("wb") as stream:
                result = subprocess.run([str(x) for x in command], cwd=cwd,
                                        env=self.env if env is None else env,
                                        stdout=stream, stderr=subprocess.STDOUT,
                                        check=False, timeout=timeout)
            status, code = ("PASS" if result.returncode == 0 else "FAIL"), result.returncode
        except subprocess.TimeoutExpired:
            status, code = "TIMEOUT", None
        except OSError:
            status, code = "ERROR", None
        args = [str(x) for x in command]
        if status == "PASS" and args[1:4] == ["-m", "unittest", "discover"]:
            match = re.search(r"^Ran ([0-9]+) tests? in ", log.read_text(encoding="utf-8", errors="replace"), re.M)
            if match is None or int(match.group(1)) == 0:
                status = "ERROR"
        results[name] = {"status": status, "returncode": code, "log": log.name,
                         "seconds": round(time.monotonic() - started, 3)}
        self.publish()
        print(name + ": " + status, flush=True)
        return status == "PASS"

    def skip(self, name: str, reason: str):
        self.report["results"][name] = {"status": "NOT_REQUESTED", "reason": reason}
        self.publish()

    def finish(self):
        self.report["complete"] = True
        self.report["requested_status"] = (
            "PASS" if all(item["status"] in {"PASS", "NOT_REQUESTED"}
                          for item in self.report["results"].values()) else "FAIL")
        self.publish()
        print("Requested checks: " + self.report["requested_status"], flush=True)
        print("Full Windows acceptance: NOT_RUN", flush=True)
        print("Report: " + str(self.out / "summary.json"), flush=True)
        return 0 if self.report["requested_status"] == "PASS" else 1


def run(args) -> int:
    if os.name != "nt" or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        raise ValueError("Requires Windows x64 and Python 3.12 x64")
    commit = checked_sha(git(ROOT, "rev-parse", "HEAD"))
    previous = checked_sha(args.previous_commit)
    if previous == commit or git(ROOT, "rev-parse", previous + "^{commit}") != previous:
        raise ValueError("Previous commit must exist locally and differ from HEAD")
    if subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", previous, commit],
                      check=False, timeout=60).returncode:
        raise ValueError("Previous commit must be an ancestor of HEAD")
    npm = npm_command()
    node = shutil.which("node.exe")
    if not node:
        raise ValueError("Node.js must be installed")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 8000))
    out = args.out.resolve() if args.out else (
        Path(os.environ["LOCALAPPDATA"]) / "IDM-QA" / datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    if out == ROOT or out.is_relative_to(ROOT) or ROOT.is_relative_to(out):
        raise ValueError("Choose a new output directory outside the repository")
    if any(c in str(out) for c in "%!&|<>^"):
        raise ValueError("Choose a test output path without CMD metacharacters")
    if args.setup_runtime and (not args.runtime_sha256 or not args.iscc):
        raise ValueError("Setup build needs --setup-runtime, --runtime-sha256 and --iscc")
    if not args.setup_runtime and (args.runtime_sha256 or args.iscc):
        raise ValueError("Specify all three Setup build arguments together")
    out.mkdir(parents=True, exist_ok=False)
    (out / "empty.npmrc").touch()
    hooks = out / "empty-hooks"
    hooks.mkdir()
    gate = Gate(out, commit, previous)
    src, old = out / "src", out / "old"
    py = out / "venv" / "Scripts" / "python.exe"
    env = dict(gate.env)
    env["PATH"] = str(py.parent) + os.pathsep + env.get("PATH", "")
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(out / "browsers")
    worktree = ["git", "-c", "core.hooksPath=" + str(hooks), "-C", ROOT, "worktree", "add", "--detach"]
    gate.step("checkout-current", [*worktree, src, commit], ROOT)
    gate.step("checkout-previous", [*worktree, old, previous], ROOT)
    gate.step("venv", [sys.executable, "-m", "venv", out / "venv"], ROOT, timeout=300)
    gate.step("pip-bootstrap", [py, "-m", "pip", "--isolated", "install", "pip==26.3.1"],
              ROOT, requires=("venv",), env=env)
    gate.step("dependencies", [py, "-m", "pip", "--isolated", "install", "-r",
                              src / "backend/requirements-dev.txt", "-r", src / "frontend_2/requirements.txt"],
              src, requires=("checkout-current", "pip-bootstrap"), timeout=1800, env=env)
    gate.step("dependency-check", [py, "scripts/check_test_dependencies.py"], src,
              requires=("dependencies",), env=env)
    gate.step("ruff", [py, "scripts/ci_checks.py", "lint"], src,
              requires=("dependencies",), env=env)
    gate.step("portability", [py, "scripts/check_portability.py"], src,
              requires=("dependencies",), env=env)
    gate.step("history-audit", [py, "scripts/audit_git_history.py"], src,
              requires=("dependencies",), timeout=1800, env=env)
    gate.step("portable-regression", [py, "scripts/run_distribution_full.py", "--out", out / "portable"],
              src, requires=("dependency-check",), timeout=3600, env=env)
    gate.step("all-script-gates", [py, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_*gate.py", "-v"],
              src, requires=("dependency-check",), timeout=3600, env=env)
    gate.step("backend-regression", [py, "-m", "pytest", "backend/tests", "-q", "-rs",
                                    "--junitxml=" + str(out / "backend.xml")],
              src, requires=("dependency-check",), timeout=7200, env=env)
    gate.step("backend-evidence", [py, "scripts/ci_checks.py", "offline", out / "backend.xml",
                                   "test_stage6_sqlite_export_and_completion", "test_stage6_h22_local"],
              src, requires=("backend-regression",), env=env)
    gate.step("qt-regression", [py, "-m", "unittest", "discover", "-s", "frontend_2/tests", "-p", "test_*.py", "-v"],
              src, requires=("dependency-check",), timeout=3600, env=env)
    for name, root, dep in (("current", src, "checkout-current"), ("previous", old, "checkout-previous")):
        gate.step("node-version-" + name, [node, "-e",
                  "const fs=require('fs'); if(process.versions.node!==fs.readFileSync('frontend/.nvmrc','utf8').trim()) process.exit(1)"],
                  root, requires=(dep,))
        gate.step("npm-" + name, [npm, "--prefix", "frontend", "ci", "--no-audit", "--no-fund"],
                  root, requires=("node-version-" + name,), timeout=1800)
        gate.step("react-" + name, [npm, "--prefix", "frontend", "run", "build"],
                  root, requires=("npm-" + name,), timeout=600)
        gate.step("zip-" + name, [py, "scripts/release_idm.py", "build", out / ("zip-" + name)],
                  root, requires=("react-" + name, "dependency-check"), timeout=600, env=env)
    current_zip = out / "zip-current" / ("Dataset_manager-candidate-" + commit[:12] + ".zip")
    old_zip = out / "zip-previous" / ("Dataset_manager-candidate-" + previous[:12] + ".zip")
    gate.step("zip-repeat", [py, "scripts/release_idm.py", "build", out / "zip-repeat"],
              src, requires=("zip-current",), timeout=600, env=env)
    gate.step("zip-identical", [py, "-c",
              "import hashlib,sys; from pathlib import Path; "
              "a,b=map(Path,sys.argv[1:]); assert hashlib.sha256(a.read_bytes()).digest()==hashlib.sha256(b.read_bytes()).digest()",
              current_zip, out / "zip-repeat" / current_zip.name], src,
              requires=("zip-repeat",), env=env)
    gate.step("zip-verify", [py, "scripts/release_idm.py", "verify", current_zip, commit, out / "verified"],
              src, requires=("zip-current", "zip-identical"), timeout=600, env=env)
    gate.step("windows-zip-lifecycle", [py, "scripts/test_windows_zip_distribution.py",
              "--archive", current_zip, "--commit", commit, "--previous-archive", old_zip,
              "--previous-commit", previous, "--out", out / "zip-lifecycle", "--confirm-disposable"],
              src, requires=("zip-verify", "zip-previous"), timeout=7200, env=env)
    gate.step("chromium", [node, src / "frontend/node_modules/@playwright/test/cli.js", "install", "chromium"],
              src, requires=("npm-current",), timeout=1800, env=env)
    gate.step("windows-client-e2e", [py, "scripts/test_windows_clients.py",
              "--archive", current_zip, "--commit", commit, "--node", node,
              "--out", out / "client-e2e", "--confirm-disposable"],
              src, requires=("zip-verify", "chromium"), timeout=3600, env=env)
    if args.with_providers:
        provider_env = dict(env, IDM_MASTER_CLEAN_BUILD="1", IDM_STAGE65_INSTALL="1")
        for profile in ("sqlite", "postgres", "s3"):
            gate.step("compose-" + profile, [py, "scripts/test_stage1_matrix.py",
                      "--profile", profile, "--skip-unit", "--with-seed"],
                      src, requires=("dependency-check", "react-current", "chromium"),
                      timeout=7200, env=provider_env)
        gate.step("upstream-minio", [py, "scripts/run_stage3_minio_acceptance.py", "--upstream"],
                  src, requires=("dependency-check",), timeout=7200, env=env)
    else:
        for profile in ("sqlite", "postgres", "s3"):
            gate.skip("compose-" + profile, "Run with --with-providers on disposable Docker Linux Engine")
        gate.skip("upstream-minio", "Run with --with-providers")
    if args.setup_runtime:
        setupdir = out / "setup-build"
        gate.step("setup-build", [py, "scripts/build_windows_setup.py", "--archive", current_zip,
                  "--runtime", args.setup_runtime.resolve(), "--runtime-sha256", args.runtime_sha256,
                  "--commit", commit, "--out", setupdir, "--iscc", args.iscc.resolve()],
                  src, requires=("zip-verify",), timeout=7200, env=env)
        setup = setupdir / "dist" / ("DatasetManager-candidate-" + commit[:12] + "-Setup.exe")
        setup_sha = digest(setup) if setup.is_file() else ""
        zip_sha = digest(current_zip) if current_zip.is_file() else ""
        gate.step("windows-setup-lifecycle", [py, "scripts/test_windows_distribution.py",
                  "--setup", setup, "--sha256", setup_sha, "--zip-sha256", zip_sha,
                  "--commit", commit, "--out", out / "setup-lifecycle", "--confirm-disposable"],
                  src, requires=("setup-build",), timeout=7200, env=env)
    else:
        gate.skip("setup-build", "Provide trusted runtime archive, digest and ISCC")
        gate.skip("windows-setup-lifecycle", "Setup build not requested")
    return gate.finish()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--previous-commit", default=BASELINE)
    parser.add_argument("--with-providers", action="store_true", help="Run isolated existing Compose and MinIO gates")
    parser.add_argument("--setup-runtime", type=Path)
    parser.add_argument("--runtime-sha256")
    parser.add_argument("--iscc", type=Path)
    parser.add_argument("--confirm-disposable", required=True, action="store_true",
                        help="Use only a disposable Windows account/machine and free port 8000")
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        print("[LOCAL DISTRIBUTION ERROR] " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
