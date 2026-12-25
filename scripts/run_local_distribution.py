"""One-command isolated Windows distribution regression, without GitHub Actions."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePath
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from qa_port import available_port
from qa_retention import (InsufficientSpace, cleanup_completed, cleanup_fixtures, compact_old_successes, disk_space, mark_completed_workspace,
                          mark_fixture, redirected, require_space, storage_inventory)

from local_distribution_resume import (
    load_resume, node_allowed, previous_artifact, reusable, verify_workspace, workspace_lock,
)

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "0b4f46af3dc6cf98fc2227e92a832a630b7b84ad"
SHA = re.compile(r"[a-f0-9]{40}")
FULL_BRANCH = "master"
FULL_PREVIOUS = "ca9084dcc82eafbaa654830702248344a5e2fe0e"
PORT_PREVIOUS = "9fc1529700686d84e65b65c4ac22faa756c43d60"
FULL_RUNTIME_NAME = "cpython-3.12.16+20261211-x86_64-pc-windows-msvc-install_only.tar.gz"
FULL_RUNTIME_SHA256 = "f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82"
FULL_RUNTIME_SIZE = 47531873
FULL_RUNTIME_URL = ("https://github.com/astral-sh/python-build-standalone/releases/download/20261211/"
                    "cpython-3.12.16%2B20261211-x86_64-pc-windows-msvc-install_only.tar.gz")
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


def validate_setup_inputs(args) -> None:
    """Fail before creating worktrees, even for the manual runner."""
    if not args.setup_runtime:
        if args.runtime_sha256 or args.iscc:
            raise ValueError("Specify all three Setup build arguments together")
        return
    if not args.runtime_sha256 or not args.iscc:
        raise ValueError("Setup build needs --setup-runtime, --runtime-sha256 and --iscc")
    if not args.setup_runtime.is_file():
        raise ValueError("Setup runtime archive missing: " + str(args.setup_runtime))
    if not args.iscc.is_file():
        raise ValueError("Inno Setup compiler missing: " + str(args.iscc))
    if (not re.fullmatch(r"[0-9a-fA-F]{64}", args.runtime_sha256)
            or digest(args.setup_runtime) != args.runtime_sha256.lower()):
        raise ValueError("Setup runtime SHA256 mismatch")


def full_runtime(cache: Path, downloads: Path) -> Path:
    """Reuse the pinned archive or download exactly that verified release asset."""
    target = cache / FULL_RUNTIME_NAME
    for folder in (cache, downloads):
        if not folder.is_dir():
            continue
        for candidate in (folder / FULL_RUNTIME_NAME, *sorted(folder.glob("*install_only.tar.gz"))):
            if (candidate.is_file() and candidate.stat().st_size == FULL_RUNTIME_SIZE
                    and digest(candidate) == FULL_RUNTIME_SHA256):
                return candidate.resolve()
    # Preserve a mismatched existing archive rather than overwriting it.
    if target.exists() or target.is_symlink():
        target = cache / FULL_RUNTIME_SHA256[:12] / FULL_RUNTIME_NAME
        if target.is_file() and target.stat().st_size == FULL_RUNTIME_SIZE and digest(target) == FULL_RUNTIME_SHA256:
            return target.resolve()
        if target.exists() or target.is_symlink():
            raise ValueError("Verified runtime cache destination is occupied by an invalid file")
    target.parent.mkdir(parents=True, exist_ok=True)
    print("Downloading pinned CPython runtime from official release", flush=True)
    scratch = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix="runtime-", suffix=".part", delete=False) as stream:
            scratch = Path(stream.name)
            size = 0
            with urlopen(FULL_RUNTIME_URL, timeout=60) as response:
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > FULL_RUNTIME_SIZE:
                        raise ValueError("Runtime download exceeds pinned size")
                    stream.write(chunk)
        if size != FULL_RUNTIME_SIZE or digest(scratch) != FULL_RUNTIME_SHA256:
            raise ValueError("Downloaded runtime does not match pinned size/SHA256")
        if target.exists() or target.is_symlink():
            raise ValueError("Runtime destination appeared during download")
        scratch.replace(target)
        return target.resolve()
    finally:
        if scratch is not None:
            scratch.unlink(missing_ok=True)


def full_iscc() -> Path:
    candidates = [Path(p) / "Inno Setup 6" / "ISCC.exe"
                  for key in ("ProgramFiles(x86)", "ProgramFiles") if (p := os.environ.get(key))]
    if local := os.getenv("LOCALAPPDATA"):
        candidates.append(Path(local) / "Programs/Inno Setup 6/ISCC.exe")
    if found := shutil.which("ISCC.exe"):
        candidates.append(Path(found))
    for item in candidates:
        if item.is_file():
            return item.resolve()
    raise ValueError("Inno Setup 6 compiler not found in Program Files or PATH")


def check_windows_host() -> None:
    if os.name != "nt" or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        raise ValueError("Requires Windows x64 and Python 3.12 x64")


def full_storage_preflight(args) -> dict:
    local = Path(os.environ["LOCALAPPDATA"])
    paths = {"qa": getattr(args, "out", None) or local / "IDM-QA",
             "fixtures": getattr(args, "windows_test_root", None) or local / "IQ",
             "temp": Path(tempfile.gettempdir()), "localappdata": local}
    print("QA free before cleanup GiB: " + json.dumps(disk_space(paths), sort_keys=True), flush=True)
    compacted = compact_old_successes(local / "IDM-QA", ROOT,
                                      reclaim_legacy=getattr(args, "reclaim_legacy_qa", False))
    print("QA older workspace cleanup: " + json.dumps(compacted, sort_keys=True), flush=True)
    try:
        return require_space(paths)
    except InsufficientSpace as exc:
        print("QA storage inventory: " + json.dumps(storage_inventory(local), sort_keys=True), flush=True)
        if not getattr(args, "auto_volume", False):
            raise
        print(str(exc), flush=True)
        from qa_volume import relocate
        return relocate(args)


def docker_linux_ready(*, attempts: int = 3) -> None:
    """Read-only readiness checks, no restart, prune, global changes or indefinite wait."""
    if not shutil.which("docker"):
        raise ValueError("Docker CLI missing from PATH")
    for attempt in range(1, attempts + 1):
        try:
            result = subprocess.check_output(
                ["docker", "info", "--format", "{{.OSType}}"], text=True,
                stderr=subprocess.DEVNULL, timeout=20).strip()
        except subprocess.TimeoutExpired:
            status = "TIMEOUT"
        except (OSError, subprocess.CalledProcessError):
            status = "UNAVAILABLE"
        else:
            if result == "linux":
                print("Docker Linux Engine: PASS", flush=True)
                return
            if result == "windows":
                raise ValueError("Docker is in Windows container mode; switch to Linux containers")
            status = "UNEXPECTED_RESPONSE"
        print(f"Docker Linux Engine attempt {attempt}/{attempts}: {status}", flush=True)
        if attempt < attempts:
            time.sleep(5)
    raise ValueError("Docker Linux Engine not responding; start or repair Docker Desktop after checking disk space")


def full_arguments(args) -> None:
    """Automate only the current strict Windows release-candidate QA."""
    if (args.resume or args.allow_newer_node or args.previous_commit or args.previous_node_dir
            or args.setup_runtime or args.runtime_sha256 or args.iscc):
        raise ValueError("--full selects fresh strict QA and pinned inputs automatically")
    check_windows_host()
    if git(ROOT, "branch", "--show-current") != FULL_BRANCH or git(ROOT, "status", "--porcelain"):
        raise ValueError("Full QA requires a clean " + FULL_BRANCH + " checkout")
    commit = checked_sha(git(ROOT, "rev-parse", "HEAD"))
    remote = git(ROOT, "ls-remote", "origin", "refs/heads/" + FULL_BRANCH).split()
    if remote != [commit, "refs/heads/" + FULL_BRANCH]:
        raise ValueError("HEAD differs from origin; git pull --ff-only first")
    args.full_commit = commit
    print("QA source/runner: " + commit, flush=True)
    baseline = FULL_PREVIOUS if available_port() == 8000 else PORT_PREVIOUS
    print("Previous: " + baseline, flush=True)
    previous = git(ROOT, "rev-parse", baseline + "^{commit}")
    if previous != baseline or previous == commit or subprocess.run(
            ["git", "-C", str(ROOT), "merge-base", "--is-ancestor", previous, commit],
            check=False, timeout=60).returncode:
        raise ValueError("Pinned previous QA commit is not a distinct ancestor")
    if getattr(args, "auto_volume", False):
        from test_pc import fixture_root
        args.windows_test_root = fixture_root(Path(os.environ["LOCALAPPDATA"]), Path.home())
    args.disk_free_before = full_storage_preflight(args)
    node, npm = node_tools()
    actual = subprocess.check_output([node, "--version"], text=True, timeout=30).strip()
    required = [(ROOT / "frontend/.nvmrc").read_text().strip(),
                git(ROOT, "show", baseline + ":frontend/.nvmrc").strip()]
    if any(not node_allowed(actual.lstrip("v"), value.lstrip("v"), False) for value in required):
        raise ValueError("Node version must match both pinned .nvmrc files: " + ", ".join(required))
    subprocess.check_output([npm, "--version"], text=True, timeout=30)
    try:
        docker_linux_ready()
    except ValueError:
        print("QA storage inventory: " + json.dumps(
            storage_inventory(Path(os.environ["LOCALAPPDATA"])), sort_keys=True), flush=True)
        raise
    args.iscc = full_iscc()
    args.setup_runtime = full_runtime(Path(os.environ["LOCALAPPDATA"]) / "IDM-Tools", Path.home() / "Downloads")
    args.runtime_sha256 = FULL_RUNTIME_SHA256
    args.previous_commit = previous
    args.with_providers = args.with_offline_upgrade = True
    print("Setup runtime: " + str(args.setup_runtime), flush=True)
    print("Inno Setup: " + str(args.iscc), flush=True)


def node_tools(directory: Path | None = None) -> tuple[str, str]:
    if directory is None:
        path = shutil.which("node.exe")
        if not path:
            raise ValueError("Node.js must be installed")
        directory = Path(path).resolve().parent
    directory = directory.resolve(strict=True)
    node, npm = directory / "node.exe", directory / "npm.cmd"
    if not node.is_file() or not npm.is_file():
        raise ValueError("Choose a Node.js directory containing node.exe and npm.cmd")
    return str(node), str(npm)


def node_environment(env: dict[str, str], node: str) -> dict[str, str]:
    result = dict(env)
    result["PATH"] = str(Path(node).parent) + os.pathsep + result.get("PATH", "")
    return result


MAX_SMOKE_ROOT_UNITS = 55


def check_smoke_path_budget(base: PurePath) -> None:
    if len(str(base / "q12345678" / "i").encode("utf-16-le")) // 2 > MAX_SMOKE_ROOT_UNITS:
        raise ValueError("Windows test root is too long; specify --windows-test-root with a short path")


def short_test_directory(base: Path) -> Path:
    """Use a separate, fresh permanent-install path, not the report hierarchy.

    Reserve space for versions/<candidate>/.venv and nested wheel filenames.
    Reserve 55 units for the smoke root, leaving room for the longest fixture
    subdirectory and versions/candidate-<sha> within the 110-unit app budget.
    Never modify the OS LongPathsEnabled setting.
    """
    base = base.resolve()
    if base == ROOT or base.is_relative_to(ROOT) or ROOT.is_relative_to(base):
        raise ValueError("Windows test root must be outside the source repository")
    if any(char in str(base) for char in "%!&|<>^"):
        raise ValueError("Windows test root contains CMD metacharacters")
    check_smoke_path_budget(base)
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="q", dir=base)) / "i"


class Gate:
    def __init__(self, out: Path, commit: str, previous: str | None, *,
                 workspace: Path | None = None, prior: dict | None = None,
                 prior_path: Path | None = None, toolchain: dict | None = None,
                 setup_requested: bool = False):
        self.out = out
        self.workspace = workspace or out
        self.prior = prior or {}
        self.prior_path = prior_path
        self.reuse = reusable(prior, toolchain or {}, setup_requested=setup_requested) if prior else {}
        self.executed = set()
        self.full_run = False
        self.storage_paths = {}
        self.owned_fixtures: dict[str, Path] = {}
        self.env = clean_env(self.workspace)
        self.report = {"commit": commit, "previous_commit": previous,
                       "started": datetime.now(timezone.utc).isoformat(),
                       "complete": False, "results": {}, "artifacts": {},
                       "workspace": str(self.workspace), "runner_commit": git(ROOT, "rev-parse", "HEAD") if prior else commit,
                       "node_toolchain": toolchain, "resumed_from": str(prior_path) if prior_path else None,
                       "full_windows_acceptance": "NOT_RUN",
                       "uncovered": ["Windows reboot", "offline clean machine without system Python",
                                     "manual visual GUI acceptance", "remote PostgreSQL/SILO TLS acceptance",
                                     "Windows ACL/shortcut ownership", "full external-provider regression"]}
        self.publish()

    def publish(self):
        path = self.out / "summary.json"
        tmp = self.out / "summary.tmp"
        tmp.write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)

    def can_reuse(self, name: str, requires=()) -> bool:
        return (name in self.reuse and not self.executed.intersection(requires)
                and all(self.report["results"].get(dep, {}).get("status") == "PASS" for dep in requires))

    def artifact(self, name: str, relative: str, *, requires=()) -> Path:
        path = (previous_artifact(self.workspace, self.prior, name, relative)
                if self.can_reuse(name, requires) else self.out / relative)
        self.report["artifacts"][name] = str(path)
        return path

    def step(self, name: str, command: list, cwd: Path, *,
             requires=(), timeout=600, env=None) -> bool:
        results = self.report["results"]
        if any(results.get(key, {}).get("status") != "PASS" for key in requires):
            results[name] = {"status": "BLOCKED", "requires": list(requires)}
            self.publish()
            print(name + ": BLOCKED", flush=True)
            return False
        if self.can_reuse(name, requires):
            results[name] = dict(self.reuse[name], reused_from=str(self.prior_path))
            self.publish()
            print(name + ": PASS (reused)", flush=True)
            return True
        self.executed.add(name)
        storage = {}
        def sample(key):
            if self.storage_paths:
                try:
                    storage[key] = disk_space(self.storage_paths)
                except (OSError, ValueError, RuntimeError):
                    storage[key] = None  # Diagnostics must not obscure the stage outcome.
        sample("before")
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
        sample("after")
        results[name] = {"status": status, "returncode": code, "log": log.name,
                         "seconds": round(time.monotonic() - started, 3)}
        if storage:
            results[name]["free_gib"] = storage
        self.publish()
        print(name + ": " + status, flush=True)
        return status == "PASS"

    def windows_step(self, name: str, command: list, cwd: Path, relative: str, base: Path, *,
                     requires=(), timeout=7200, env=None) -> bool:
        # Keep report artifacts in the original workspace so resume can validate
        # them, but run actual installations at a much shorter absolute path.
        evidence = self.artifact(name, relative, requires=requires)
        if self.can_reuse(name, requires):
            prior_dirs = self.prior.get("windows_test_dirs", {})
            if name in prior_dirs:
                self.report.setdefault("windows_test_dirs", {})[name] = prior_dirs[name]
            return self.step(name, command, cwd, requires=requires, timeout=timeout, env=env)
        if any(self.report["results"].get(dep, {}).get("status") != "PASS" for dep in requires):
            return self.step(name, command, cwd, requires=requires, timeout=timeout, env=env)
        target = short_test_directory(base)
        mark_fixture(target.parent, self.out, name)
        self.owned_fixtures[name] = target.parent
        self.report.setdefault("windows_test_dirs", {})[name] = str(target)
        self.publish()
        print("Windows test directory: " + str(target), flush=True)
        passed = self.step(name, [*command, "--out", target], cwd,
                           requires=requires, timeout=timeout, env=env)
        # Copy only the JSON evidence, never a database, backup or .env.
        summary = target / "summary.json"
        try:
            if target.resolve(strict=True) != target or redirected(target) or redirected(summary):
                raise ValueError("Redirected Windows summary")
            evidence.mkdir(exist_ok=False)
            copied = evidence / "summary.json"
            if not summary.is_file() or summary.stat().st_size > 16 * 1024 * 1024:
                raise ValueError("Invalid Windows summary")
            shutil.copyfile(summary, copied)
            if self.full_run and passed:
                from distribution_diagnostics import read_json
                data = read_json(copied)
                if data.get("status") != "PASS" or data.get("commit") != self.report["commit"]:
                    raise ValueError("Windows summary identity or status mismatch")
        except (OSError, ValueError, RuntimeError) as exc:
            if passed:
                self.report["results"][name]["status"] = "ERROR"
                passed = False
            self.report["results"][name]["summary_error"] = type(exc).__name__
            print(name + ": " + self.report["results"][name]["status"] + " (Windows summary unavailable or inconsistent)", flush=True)
        if self.full_run and passed:
            # Later stages use the archive and copied JSON, never this installation.
            cleanup = cleanup_fixtures(self.report, {name: target.parent}, base, self.out)
            self.report.setdefault("fixture_cleanup", {}).update(cleanup)
            if cleanup[name] == "REMOVED":
                del self.owned_fixtures[name]
        self.publish()
        return passed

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
        if self.report["requested_status"] != "PASS":
            from distribution_diagnostics import emit
            try:
                emit(self.out, save=True)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print("Failure diagnostics unavailable: " + type(exc).__name__, flush=True)
        return 0 if self.report["requested_status"] == "PASS" else 1


def compose_step(gate, profile, py, src, env):
    provider_env = dict(env, IDM_MASTER_CLEAN_BUILD="1", IDM_STAGE65_INSTALL="1",
                        PYTHONIOENCODING="utf-8:replace")
    return gate.step("compose-" + profile, [py, "scripts/test_stage1_matrix.py",
                     "--profile", profile, "--skip-unit", "--with-seed"],
                     src, requires=("dependency-check", "react-current", "chromium"),
                     timeout=7200, env=provider_env)


def upstream_minio(gate, py, src, env, requires=("dependency-check",)):
    return gate.step("upstream-minio", [py, "scripts/run_stage3_minio_acceptance.py", "--upstream"],
                     src, requires=requires, timeout=7200, env=env)


def run(args) -> int:
    check_windows_host()
    port = available_port()
    control_commit = checked_sha(git(ROOT, "rev-parse", "HEAD"))
    if getattr(args, "full", False) and (control_commit != args.full_commit
                                        or git(ROOT, "status", "--porcelain")):
        raise ValueError("Full QA source changed after preflight")
    prior = prior_path = workspace = None
    if args.resume:
        if args.out:
            raise ValueError("--out cannot be combined with --resume")
        workspace, prior, prior_path = load_resume(args.resume)
        commit = checked_sha(prior["commit"])
        previous = checked_sha(prior["previous_commit"])
        if args.previous_commit is not None and args.previous_commit != previous:
            raise ValueError("Resume cannot change the previous source commit")
        if git(ROOT, "rev-parse", commit + "^{commit}") != commit:
            raise ValueError("Original QA commit is not available")
        # A resume is a continuation of the original commit, not evidence for HEAD.
        print("Resuming source " + commit + " using runner " + control_commit, flush=True)
        args.with_providers = args.with_providers or any(
            prior["results"].get(name, {}).get("status") not in (None, "NOT_REQUESTED")
            for name in ("compose-sqlite", "compose-postgres", "compose-s3", "upstream-minio"))
        if (prior["results"].get("setup-build", {}).get("status") not in (None, "NOT_REQUESTED")
                and not args.setup_runtime):
            raise ValueError("Resume of requested Setup requires the runtime and compiler arguments again")
    else:
        commit = control_commit
        previous = checked_sha(args.previous_commit or (BASELINE if port == 8000 else PORT_PREVIOUS))
    if port != 8000 and previous in (BASELINE, FULL_PREVIOUS):
        raise ValueError("Selected historical ZIP needs 8000. Start a fresh --full run to select a compatible ZIP.")
    if previous == commit or git(ROOT, "rev-parse", previous + "^{commit}") != previous:
        raise ValueError("Previous commit must exist locally and differ from HEAD")
    if subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", previous, commit],
                      check=False, timeout=60).returncode:
        raise ValueError("Previous commit must be an ancestor of HEAD")
    node, npm = node_tools()
    old_node, old_npm = node_tools(args.previous_node_dir) if args.previous_node_dir else (node, npm)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out = (workspace / ("resume-" + stamp) if workspace is not None else
           args.out.resolve() if args.out else Path(os.environ["LOCALAPPDATA"]) / "IDM-QA" / stamp)
    if out == ROOT or out.is_relative_to(ROOT) or ROOT.is_relative_to(out):
        raise ValueError("Choose a new output directory outside the repository")
    if any(c in str(out) for c in "%!&|<>^"):
        raise ValueError("Choose a test output path without CMD metacharacters")
    validate_setup_inputs(args)
    short_base = (args.windows_test_root or Path(os.environ["LOCALAPPDATA"]) / "IQ").resolve()
    free = None
    if getattr(args, "full", False):
        # Recheck just before allocating a fresh workspace (tools may use disk).
        free = require_space({"qa": out, "fixtures": short_base,
                              "temp": Path(tempfile.gettempdir()),
                              "localappdata": Path(os.environ["LOCALAPPDATA"])})
    if workspace is not None:
        verify_workspace(workspace, prior, clean_env(workspace))
    out.mkdir(parents=True, exist_ok=False)
    workspace = workspace or out
    (workspace / "empty.npmrc").touch(exist_ok=True)
    hooks = workspace / "empty-hooks"
    hooks.mkdir(exist_ok=True)
    def versions(node_path, npm_path):
        tool_env = node_environment(clean_env(workspace), node_path)
        return {
            "node": subprocess.check_output([node_path, "--version"], env=tool_env, text=True, timeout=30).strip(),
            "npm": subprocess.check_output([npm_path, "--version"], env=tool_env, text=True, timeout=30).strip(),
            "node_path": str(Path(node_path).resolve()), "npm_path": str(Path(npm_path).resolve()),
        }

    toolchain = versions(node, npm)
    toolchain["policy"] = "allow-newer-same-major" if args.allow_newer_node else "exact"
    if args.previous_node_dir:
        toolchain["previous"] = versions(old_node, old_npm)
    gate = Gate(out, commit, previous, workspace=workspace, prior=prior, prior_path=prior_path,
                toolchain=toolchain, setup_requested=bool(args.setup_runtime))
    if free is not None:
        gate.full_run = True
        gate.storage_paths = {"qa": out, "fixtures": short_base, "temp": Path(tempfile.gettempdir())}
        gate.report["disk_free_before_gib"] = free
        gate.publish()
    src, old = workspace / "src", workspace / "old"
    py = workspace / "venv" / "Scripts" / "python.exe"
    env = dict(gate.env)
    env["PATH"] = str(py.parent) + os.pathsep + env.get("PATH", "")
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(workspace / "browsers")
    env = node_environment(env, node)
    old_env = node_environment(env, old_node)
    worktree = ["git", "-c", "core.hooksPath=" + str(hooks), "-C", ROOT, "worktree", "add", "--detach"]
    gate.step("checkout-current", [*worktree, src, commit], ROOT)
    gate.step("checkout-previous", [*worktree, old, previous], ROOT)
    gate.step("venv", [sys.executable, "-m", "venv", workspace / "venv"], ROOT, timeout=300)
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
    portable = gate.artifact("portable-regression", "portable", requires=("dependency-check",))
    gate.step("portable-regression", [py, "scripts/run_distribution_full.py", "--out", portable],
              src, requires=("dependency-check",), timeout=3600, env=env)
    gate.step("all-script-gates", [py, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_*gate.py", "-v"],
              src, requires=("dependency-check",), timeout=3600, env=env)
    backend_xml = gate.artifact("backend-regression", "backend.xml", requires=("dependency-check",))
    gate.step("backend-regression", [py, "-m", "pytest", "backend/tests", "-q", "-rfEs",
                                    "--junitxml=" + str(backend_xml)],
              src, requires=("dependency-check",), timeout=7200, env=env)
    gate.step("backend-evidence", [py, "scripts/ci_checks.py", "offline", backend_xml,
                                   "test_stage6_sqlite_export_and_completion", "test_stage6_h22_local"],
              src, requires=("backend-regression",), env=env)
    gate.step("qt-regression", [py, "-m", "unittest", "discover", "-s", "frontend_2/tests", "-p", "test_*.py", "-v"],
              src, requires=("dependency-check",), timeout=3600, env=env)
    zips = {}
    for name, root, dep, node_path, npm_path, build_env in (
        ("current", src, "checkout-current", node, npm, env),
        ("previous", old, "checkout-previous", old_node, old_npm, old_env),
    ):
        gate.step("node-version-" + name, [sys.executable, ROOT / "scripts/local_distribution_resume.py",
                  node_path, root / "frontend/.nvmrc", "1" if args.allow_newer_node else "0"],
                  root, requires=(dep,), env=build_env)
        gate.step("npm-" + name, [npm_path, "--prefix", "frontend", "ci", "--no-audit", "--no-fund"],
                  root, requires=("node-version-" + name,), timeout=1800, env=build_env)
        gate.step("react-" + name, [npm_path, "--prefix", "frontend", "run", "build"],
                  root, requires=("npm-" + name,), timeout=600, env=build_env)
        zips[name] = gate.artifact("zip-" + name, "zip-" + name, requires=("react-" + name, "dependency-check"))
        gate.step("zip-" + name, [py, "scripts/release_idm.py", "build", zips[name]],
                  root, requires=("react-" + name, "dependency-check"), timeout=600, env=env)
    current_zip = zips["current"] / ("Dataset_manager-candidate-" + commit[:12] + ".zip")
    old_zip = zips["previous"] / ("Dataset_manager-candidate-" + previous[:12] + ".zip")
    repeat = gate.artifact("zip-repeat", "zip-repeat", requires=("zip-current",))
    gate.step("zip-repeat", [py, "scripts/release_idm.py", "build", repeat],
              src, requires=("zip-current",), timeout=600, env=env)
    gate.step("zip-identical", [py, "-c",
              "import hashlib,sys; from pathlib import Path; "
              "a,b=map(Path,sys.argv[1:]); assert hashlib.sha256(a.read_bytes()).digest()==hashlib.sha256(b.read_bytes()).digest()",
              current_zip, repeat / current_zip.name], src,
              requires=("zip-repeat",), env=env)
    verified = gate.artifact("zip-verify", "verified", requires=("zip-current", "zip-identical"))
    gate.step("zip-verify", [py, "scripts/release_idm.py", "verify", current_zip, commit, verified],
              src, requires=("zip-current", "zip-identical"), timeout=600, env=env)
    gate.windows_step("windows-zip-lifecycle", [py, "scripts/test_windows_zip_distribution.py",
                      "--archive", current_zip, "--commit", commit, "--previous-archive", old_zip,
                      "--previous-commit", previous, "--confirm-disposable",
                      *(["--with-rollback"] if getattr(args, "with_offline_upgrade", False) else [])],
                      src, "zip-lifecycle", short_base, requires=("zip-verify", "zip-previous"),
                      timeout=7200, env=env)
    gate.step("chromium", [node, src / "frontend/node_modules/@playwright/test/cli.js", "install", "chromium"],
              src, requires=("npm-current",), timeout=1800, env=env)
    gate.windows_step("windows-client-e2e", [py, "scripts/test_windows_clients.py",
                      "--archive", current_zip, "--commit", commit, "--node", node,
                      "--confirm-disposable"], src, "client-e2e", short_base,
                      requires=("zip-verify", "chromium"), timeout=3600, env=env)
    if args.with_providers:
        for profile in ("sqlite", "postgres", "s3"):
            compose_step(gate, profile, py, src, env)
        gate.windows_step("windows-installed-providers", [py, "scripts/test_windows_installed_providers.py",
                          "--archive", current_zip, "--commit", commit, "--confirm-disposable"],
                          src, "installed-providers", short_base, requires=("zip-verify", "dependency-check"),
                          timeout=7200, env=env)
    else:
        for profile in ("sqlite", "postgres", "s3"):
            gate.skip("compose-" + profile, "Run with --with-providers on disposable Docker Linux Engine")
        gate.skip("upstream-minio", "Run with --with-providers")
        gate.skip("windows-installed-providers", "Run with --with-providers")
    if args.setup_runtime:
        setupdir = out / "setup-build"
        gate.step("setup-build", [py, "scripts/build_windows_setup.py", "--archive", current_zip,
                  "--runtime", args.setup_runtime.resolve(), "--runtime-sha256", args.runtime_sha256,
                  "--commit", commit, "--out", setupdir, "--iscc", args.iscc.resolve(), "--work-root", short_base],
                  src, requires=("zip-verify",), timeout=7200, env=env)
        build_report = setupdir / "build-report.json"
        if build_report.is_file() and not build_report.is_symlink():
            try:
                build = json.loads(build_report.read_text(encoding="utf-8"))
                if isinstance(build, dict) and build.get("commit") == commit and build.get("work_directory"):
                    gate.owned_fixtures["setup-build"] = Path(build["work_directory"])
            except (OSError, ValueError, TypeError):
                pass  # Malformed report remains available for diagnostics.
        setup = setupdir / "dist" / ("DatasetManager-candidate-" + commit[:12] + "-Setup.exe")
        setup_sha = digest(setup) if setup.is_file() else ""
        zip_sha = digest(current_zip) if current_zip.is_file() else ""
        offline_args = (["--previous-archive", old_zip, "--previous-commit", previous,
                         "--setup-build-report", setupdir / "build-report.json"]
                        if getattr(args, "with_offline_upgrade", False) else [])
        gate.windows_step("windows-setup-lifecycle", [py, "scripts/test_windows_distribution.py",
                          "--setup", setup, "--sha256", setup_sha, "--zip-sha256", zip_sha,
                          "--commit", commit, "--confirm-disposable",
                          *(["--with-managed-providers"] if args.with_providers else []), *offline_args],
                          src, "setup-lifecycle", short_base,
                          requires=("setup-build", "zip-previous") if offline_args else ("setup-build",), timeout=7200, env=env)
    else:
        gate.skip("setup-build", "Provide trusted runtime archive, digest and ISCC")
        gate.skip("windows-setup-lifecycle", "Setup build not requested")
    # A resource-intensive Go build must not precede the installed provider tests.
    if args.with_providers:
        upstream_minio(gate, py, src, env)
    result = gate.finish()
    if result == 0 and getattr(args, "full", False):
        from verify_local_setup_evidence import verify
        evidence = verify(out, commit, require_recovery=True)
        (out / "evidence.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
        print("Evidence: PASS — " + str(out / "evidence.json"), flush=True)
        from release_candidate import prepare_handoff
        verifier = "scripts/verify_candidate_windows.ps1"
        if git(src, "rev-parse", commit + ":" + verifier) != git(src, "hash-object", verifier):
            raise ValueError("Windows verifier differs from tested source")
        handoff, info = prepare_handoff(out, commit, src / verifier)
        print("Candidate handoff: " + str(handoff), flush=True)
        print("Candidate manifest SHA256: " + info["manifest_sha256"], flush=True)
        print("Independent review: NOT_RUN; publication_authorized: false", flush=True)
    if getattr(args, "full", False):
        gate.report.setdefault("fixture_cleanup", {}).update(cleanup_fixtures(
            gate.report, gate.owned_fixtures, short_base, out))
        gate.report["disk_free_after_gib"] = disk_space({"qa": out, "fixtures": short_base,
                                                        "temp": Path(tempfile.gettempdir()),
                                                        "localappdata": Path(os.environ["LOCALAPPDATA"])})
        gate.publish()
        if result == 0:
            from qa_retention import verify_offline_payload
            payload = out / "setup-build" / "payload"
            build = json.loads((payload.parent / "build-report.json").read_text(encoding="utf-8"))
            verify_offline_payload(payload, build)
            print("W06 offline payload verified: " + str(payload), flush=True)
        if result == 0 and args.out is None:
            mark_completed_workspace(out, commit)
            cleanup_completed(out, ROOT)
        print("QA fixture cleanup: " + json.dumps(gate.report["fixture_cleanup"], sort_keys=True), flush=True)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Fresh full Windows QA with automatic pinned tools and evidence")
    parser.add_argument("--reclaim-legacy-qa", action="store_true",
                        help="Also compact verified older successful default QA runs; retain newest, failure evidence and artifacts")
    parser.add_argument("--auto-volume", action="store_true",
                        help="Allow a fresh private workspace on a fixed NTFS drive if default storage is low")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--windows-test-root", type=Path,
                        help="Short parent for real fixture installations (default LOCALAPPDATA/IQ)")
    parser.add_argument("--previous-commit")
    parser.add_argument("--previous-node-dir", type=Path,
                        help="Optional Node directory for the historical checkout's exact .nvmrc")
    parser.add_argument("--resume", type=Path, help="Continue a completed QA report using its original commit")
    parser.add_argument("--allow-newer-node", action="store_true",
                        help="Diagnostic only: allow a newer stable Node in the same major version")
    parser.add_argument("--with-providers", action="store_true", help="Run isolated existing Compose and MinIO gates")
    parser.add_argument("--with-offline-upgrade", action="store_true",
                        help="Test offline update and rollback from an explicit compatible previous commit")
    parser.add_argument("--setup-runtime", type=Path)
    parser.add_argument("--runtime-sha256")
    parser.add_argument("--iscc", type=Path)
    parser.add_argument("--confirm-disposable", required=True, action="store_true",
                        help="Use only a disposable Windows account/machine and one free port in 8000-8010")
    args = parser.parse_args(argv)
    if args.auto_volume and (not args.full or args.out or args.windows_test_root):
        parser.error("--auto-volume requires --full without manual paths")
    if args.reclaim_legacy_qa and not args.full:
        parser.error("--reclaim-legacy-qa requires --full --confirm-disposable")
    if not args.full and args.with_offline_upgrade and (args.resume or not args.setup_runtime or not args.previous_commit):
        parser.error("Offline update gate requires fresh run, Setup runtime and explicit previous commit")
    try:
        if args.full:
            from distribution_diagnostics import emit, latest_qa, read_json
            try:
                prior_qa = latest_qa(Path(os.environ["LOCALAPPDATA"]) / "IDM-QA")
                if read_json(prior_qa / "summary.json").get("requested_status") == "FAIL":
                    print("Previous QA failure diagnostics:", flush=True)
                    emit(prior_qa)
            except (OSError, ValueError, KeyError, TypeError):
                pass  # First run or unavailable history; never treat it as a pass.
            full_arguments(args)
        if args.resume:
            workspace, _, _ = load_resume(args.resume)
            with workspace_lock(workspace):
                return run(args)
        return run(args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        print("[LOCAL DISTRIBUTION ERROR] " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
