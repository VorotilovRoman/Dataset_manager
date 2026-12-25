"""Read-only, shareable failure summary for local distribution QA.

Only test identifiers, statuses and exception class names are emitted. Raw
tracebacks, exception messages, environment values and credentials stay local.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys

FAILED = {"FAIL", "ERROR", "TIMEOUT", "BLOCKED"}
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}")
SHA = re.compile(r"[a-f0-9]{40}")
UNIT = re.compile(r"^(?:FAIL|ERROR): (?:test_[A-Za-z0-9_]+|setUpClass|tearDownClass|setUpModule|tearDownModule)"
                  r" \(([A-Za-z_][A-Za-z0-9_.]*)\)")
PYTEST = re.compile(r"^(?:FAILED|ERROR) ((?:[A-Za-z0-9_-]+/)+[A-Za-z0-9_-]+\.py(?:::[A-Za-z_][\w]*)+)")
EXCEPTION = re.compile(r"^(?:[A-Za-z_]\w*\.)*([A-Za-z_]\w*(?:Error|Exception|Failure))(?::|$)")
LIMIT = 25

# Never return matched log text: fixed labels can be shared without leaking credentials.
SIGNATURES = {
    "compose-isolation": r"Compose isolation failed|Unexpected Compose container",
    "compose-image": r"no matching manifest|failed to resolve reference|image .* not found|failed to extract layer",
    "compose-network": r"failed to create network|pool overlaps|address pools have been fully subnetted",
    "docker-port": r"ports are not available|failed to bind host port|forbidden by its access permissions",
    "docker-build": r"failed to solve|failed to compute cache key|failed to build:|build failed:",
    "npm-install": r"npm (?:ERR!|error) (?:code|errno|network|command failed)",
    "pip-install": r"ERROR: (?:Failed to build|Could not install packages|Cannot install)",
    "network-transfer": r"ECONNRESET|ETIMEDOUT|EAI_AGAIN|incomplete read|connection aborted",
    "docker-timeout": r"IDM Docker command timed out",
    "docker-runtime": r"failed to create task|OCI runtime create failed|failed to mount|operation not permitted",
    "go-module": r"IDM upstream module (?:download|checksum) failed",
    "disk-space": r"No space left on device|not enough (?:disk )?space|disk full|WinError 112|ENOSPC|недостаточно места",
    "file-in-use": r"WinError (?:32|33)\b|being used by another process",
    "access-denied": r"WinError 5\b|PermissionError|UnauthorizedAccess|Access is denied",
    "port-conflict": r"WinError 10048\b|address already in use|port is already allocated",
    "docker-unavailable": r"Cannot connect to the Docker daemon|error during connect|dockerDesktopLinuxEngine",
    "container-unhealthy": r"container [^\r\n]{0,100} is unhealthy|health check failed",
    "image-pull": r"pull access denied|manifest unknown|failed to pull|toomanyrequests",
    "network-timeout": r"i/o timeout|connection timed out|ReadTimeout|ConnectTimeout|TLS handshake timeout",
    "connection-refused": r"connection refused|WinError 10061\b",
    "tls-certificate": r"CERTIFICATE_VERIFY_FAILED|certificate signed by unknown authority|certificate verify failed",
    "s3-auth": r"AccessDenied|InvalidAccessKeyId|SignatureDoesNotMatch",
    "minio-readiness": r"Disposable S3 server (?:exited before readiness|failed readiness)",
    "build-metadata": r"failed to (?:resolve source metadata|fetch anonymous token|authorize)|load metadata for .*ERROR",
    "docker-build-context": r"unable to prepare context|failed to read dockerfile|failed to read dockerfile from",
    "docker-buildx": r"buildx component is missing|unknown flag: --(?:progress|iidfile)|buildkit is enabled but",
    "docker-transport": r"rpc error: code = (?:Unavailable|Canceled)|unexpected EOF|connection reset by peer",
    "go-dependency": r"reading https://proxy.golang.org|go: .*invalid version|go: .*requires go >=|go: updates to go.mod needed",
    "go-integrity": r"checksum mismatch|SECURITY ERROR|verifying module:|checksum database disabled",
    "http-rate-limit": r"429 Too Many Requests|pull rate limit",
    "http-access": r"403 Forbidden|401 Unauthorized",
    "http-gateway": r"50[234] (?:Bad Gateway|Service Unavailable|Gateway Timeout)",
    "dns": r"no such host|temporary failure in name resolution|server misbehaving",
    "build-memory": r"signal: killed|out of memory|cannot allocate memory|exit code: 137",
    "minio-build": r"Cannot build pinned upstream MinIO",
    "docker-engine-unavailable": r"Docker Engine is unavailable|Docker CLI missing",
    "docker-cleanup-unconfirmed": r"Docker cleanup could not be confirmed",
    "path-too-long": r"WinError 206|File name too long|filename or extension is too long",
    "pip-resolution": r"No matching distribution found|ResolutionImpossible|Could not find a version that satisfies",
}
COMPOSE_PHASES = {
    "validate-config": "validate isolated Compose configuration",
    "start-services": "start isolated Compose services",
    "clean-build": "clean Docker build",
    "build-backend": "building backend-",
    "build-frontend": "building frontend-",
    "build-complete": "CLEAN BUILD PASS",
    "verify-services": "verify running services",
    "services-running": "independent services:",
    "storage-self-test": "FastAPI + React HTML + storage self-test",
    "react-e2e": "Playwright React -> real API",
    "qt-e2e": "PySide6 real GUI -> real API",
    "qt-catalog": "PySide6 catalog CRUD -> real API",
    "catalog": "catalog: Domain/Project/Class REST",
    "s3-persistence": "persistence: create object",
}
MINIO_PHASES = {"upstream-build": "[UPSTREAM MINIO]", "ready": "[STAGE3 MINIO] Ready",
                "api-acceptance": "[STAGE3 MINIO] Running real boto3/S3 Asset HTTP acceptance"}
CHECKPOINTS = {"verify-release", "compile-preflight", "extract-runtime", "download-wheels",
               "offline-dependency-check", "inventory-and-verify-payload", "compile-setup", "complete"}
STAGE_SUMMARY = {"windows-zip-lifecycle": ("zip-lifecycle", "summary.json"),
                 "windows-client-e2e": ("client-e2e", "summary.json"),
                 "windows-installed-providers": ("installed-providers", "summary.json"),
                 "setup-build": ("setup-build", "build-report.json"),
                 "windows-setup-lifecycle": ("setup-lifecycle", "summary.json")}
CLASS_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,79}(?:Error|Exception|Failure)")


def read_json(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Missing or unsafe QA summary")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Invalid QA summary")
    return value


def read_tests(log: Path) -> list[dict]:
    """Bounded identifiers only; never forward an assertion's values."""
    if log.is_symlink() or not log.is_file() or log.stat().st_size > 64 * 1024 * 1024:
        return []
    found = {}
    current = None
    with log.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if match := UNIT.match(line):
                name = match[1]
                current = found.setdefault(name, {"test": name, "status": line.split(":", 1)[0]})
            elif match := PYTEST.match(line.replace("\\", "/")):
                name = match[1]
                current = found.setdefault(name, {"test": name, "status": "ERROR" if line.startswith("ERROR ") else "FAIL"})
            elif current is not None and (match := EXCEPTION.match(line)):
                current["exception"] = match[1]
            elif line.startswith("===="):
                current = None
            if len(found) >= LIMIT:
                break
    return list(found.values())


def pytest_traceback_ids(log: Path) -> list[dict]:
    """Legacy -rs runs can contain tracebacks without a FAILED summary."""
    if log.is_symlink() or not log.is_file() or log.stat().st_size > 64 * 1024 * 1024:
        return []
    found = []
    current = None
    with log.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if line.startswith(("====", "____")):
                current = None
                match = re.match(r"^_{3,} (?:(ERROR at (?:setup|teardown) of) )?(?:[\w]+\.)*(test_[\w]+)(?:\[| )",
                                 line, re.ASCII)
                if match and len(found) < LIMIT:
                    current = {"test": match[2], "status": "ERROR" if match[1] else "FAIL"}
                    found.append(current)
            elif current is not None:
                match = re.match(r"^(backend/(?:[\w]+/)+[\w]+\.py):(\d{1,6}):", line.replace("\\", "/"), re.ASCII)
                if match:
                    current["locations"] = [f"{match[1]}:{match[2]}"]
                if line.startswith("E ") and (match := EXCEPTION.match(line[2:].lstrip())):
                    current["exception"] = match[1]
    return found


def backend_failures(root: Path) -> dict:
    """Read existing pytest evidence only. Never return values, parameters or traceback text."""
    import xml.etree.ElementTree as ET

    from qa_retention import redirected

    xml = root / "backend.xml"
    result = {"junit": "missing", "tests": []}
    try:
        if redirected(xml) or not xml.is_file() or xml.stat().st_size > 16 * 1024 * 1024:
            return {"junit": "unsafe-or-oversize", "tests": []}
        content = xml.read_bytes()
        if b"<!DOCTYPE" in content or b"\x00" in content:
            raise ValueError("Unexpected JUnit format")
        tree = ET.fromstring(content)
        if tree.tag not in ("testsuite", "testsuites"):
            raise ValueError("Unexpected JUnit root")
    except FileNotFoundError:
        return result
    except (OSError, ET.ParseError, ValueError, LookupError):
        return {"junit": "unreadable", "tests": []}

    counts = {"cases": 0, "failures": 0, "errors": 0, "skipped": 0}
    result.update(junit="parsed", counts=counts)
    for case in tree.iter("testcase"):
        counts["cases"] += 1
        if case.find("skipped") is not None:
            counts["skipped"] += 1
        for tag, status in (("failure", "FAIL"), ("error", "ERROR")):
            detail = case.find(tag)
            if detail is None:
                continue
            counts[tag + "s"] += 1
            if len(result["tests"]) >= LIMIT:
                continue
            name = case.get("name", "").partition("[")[0]
            module = case.get("classname", "")
            item = {"status": status}
            if re.fullmatch(r"test_[a-zA-Z0-9_]{1,240}", name):
                item["test"] = name
            if re.fullmatch(r"backend\.tests\.(?:[a-zA-Z0-9_]+\.)*test_[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)?", module):
                item["module"] = module
            text = (detail.text or "")[-65536:].replace("\\", "/")
            # Tracebacks often include the driver exception before JobError.
            # Expose fixed categories only, never a SQL statement or its parameters.
            for signature, category in (
                ("database is locked", "busy"), ("database table is locked", "locked"),
                ("database schema is locked", "locked"), ("disk i/o error", "io"),
                ("unable to open database file", "open"), ("no such table", "missing-table"),
                ("database or disk is full", "disk-full"), ("readonly database", "read-only"),
                ("database disk image is malformed", "corrupt"),
            ):
                if re.search(r"sqlite3\.\w+Error\)?\s*:?\s*" + re.escape(signature), text, re.I):
                    item["sqlite_hint"] = category
                    break
            if match := re.search(r"(?m)^E\s+assert ([1-5][0-9]{2}) == 422\b", text):
                item["observed_http_status"] = int(match[1])
            locations = re.findall(r"(?m)^(backend/(?:[a-zA-Z0-9_]+/)+[a-zA-Z0-9_]+\.py):([0-9]{1,6}):", text)
            if locations:
                item["locations"] = [f"{path}:{line}" for path, line in locations[-4:]]
            for line in reversed(text.splitlines()):
                match = EXCEPTION.match(re.sub(r"^E\s+", "", line))
                if not match:
                    match = EXCEPTION.match(re.sub(r"^backend/[\w/]+\.py:\d+:\s+", "", line))
                if match and CLASS_NAME.fullmatch(match[1]):
                    item["exception"] = match[1]
                    break
            result["tests"].append(item)
    return result


def docker_failure_labels(stderr: str) -> str:
    """Only allowlisted labels can leave a docker run failure (argv contains passwords)."""
    return " ".join(sorted(f"[{name}]" for name, pattern in SIGNATURES.items()
                            if re.search(pattern, stderr[-65536:], re.I))) or "unclassified"


def failure_hints(log: Path) -> list[str]:
    if log.is_symlink() or not log.is_file() or log.stat().st_size > 64 * 1024 * 1024:
        return []
    # Windows PowerShell can write OEM/ANSI output; all labels remain ASCII.
    found = set()
    with log.open("rb") as stream:
        for raw in stream:
            content = "\n".join(raw.decode(encoding, errors="replace")
                                for encoding in ("utf-8", "cp866", "cp1251"))
            # Docker displays the RUN instruction on failure, including literal
            # error patterns. Only classify the output from the instruction.
            if b"source.json" in raw and (b"grep " in raw or b"go mod download" in raw):
                continue
            if b"echo " in raw and b"IDM upstream module" in raw:
                continue
            for name, pattern in SIGNATURES.items():
                if name not in found and (re.search(pattern, content, re.I) or f"[{name}]" in content):
                    found.add(name)
    return sorted(found)


def log_stage_details(log: Path, name: str) -> dict:
    """Report only known progress checkpoints and numeric OS error codes."""
    if log.is_symlink() or not log.is_file() or log.stat().st_size > 64 * 1024 * 1024:
        return {}
    phases = COMPOSE_PHASES if name.startswith("compose-") else MINIO_PHASES if name == "upstream-minio" else {}
    result = {}
    codes = {"winerror_codes": set(), "errno_codes": set()}
    with log.open("rb") as stream:
        for raw in stream:
            line = raw.decode("utf-8", errors="replace")
            if phases and ((name.startswith("compose-") and line.startswith("[" + name.removeprefix("compose-") + "] "))
                           or (name == "upstream-minio" and line.startswith(("[UPSTREAM MINIO]", "[STAGE3 MINIO]")))):
                for stage, marker in phases.items():
                    if marker in line:
                        result["log_checkpoint"] = stage
            if name.startswith("compose-"):
                # Older builds logged "start" before build and had no post-up marker.
                if line.startswith("[command failed] exit="):
                    if match := re.match(r"\[command failed\] exit=(-?\d{1,10}): docker (compose|ps)\b", line):
                        result["docker_exit"] = int(match[1])
                        if match[2] == "ps":
                            result["log_checkpoint"] = "verify-services"
                if re.search(r"\[.*?\] Compose up was not attempted", line):
                    result["up_attempted"] = False
                if line.startswith("STAGE 1 MATRIX FAILED:"):
                    if "'up', '-d'" in line:
                        result["log_checkpoint"] = "start-services"
                        result["up_attempted"] = True
                    elif "Compose isolation failed" in line:
                        result["log_checkpoint"] = "verify-services"
                if match := re.search(r"exit code: (\d{1,3})\b", line):
                    result["build_exit"] = int(match[1])
                for tool, pattern in (("npm", r"npm (?:ERR!|error) code (EAI_AGAIN|ETIMEDOUT|ECONNRESET|EINTEGRITY|EUSAGE|ENOSPC|EACCES|ENOTFOUND)\b"),
                                      ("http", r"(?:status(?: code)?[: ]+|HTTP/\d\.\d )(4\d\d|5\d\d)\b")):
                    if match := re.search(pattern, line, re.I):
                        result[tool + "_code"] = match[1].upper()
            if name == "windows-installed-providers":
                match = re.match(r"^\[INSTALLED PROVIDERS FAIL\] (RuntimeError|ValueError|FileNotFoundError|"
                                 r"UnicodeDecodeError|JSONDecodeError|KeyError|PermissionError|OSError|"
                                 r"TimeoutExpired|ConnectionError|ImportError|ModuleNotFoundError)\s*$", line)
                if match:
                    result["launcher_exception"] = match[1]
            if name == "upstream-minio":
                if re.search(r"^#\d+ \[.*\] RUN .*go mod download", line):
                    result["build_progress"] = "go-step"
                elif re.search(r"^#\d+ .*go: downloading ", line):
                    result["build_progress"] = "go-dependencies"
                elif re.search(r"^#\d+ exporting to image", line):
                    result["build_progress"] = "export"
                if match := re.search(r"exit code: (\d{1,3})\b", line):
                    result["build_exit"] = int(match[1])
            for label, pattern in (("winerror_codes", r"\[WinError (\d{1,5})\]"),
                                   ("errno_codes", r"\[Errno (\d{1,5})\]")):
                codes[label].update(int(x) for x in re.findall(pattern, line) if int(x) <= 65535)
    result.update({label: sorted(values)[:LIMIT] for label, values in codes.items() if values})
    return result


def stage_details(root: Path, name: str, commit: str) -> dict:
    if name not in STAGE_SUMMARY:
        return {}
    folder, filename = STAGE_SUMMARY[name]
    path = root / folder / filename
    if path.parent.is_symlink() or path.parent.resolve() != path.parent:
        return {}
    try:
        doc = read_json(path)
    except (OSError, ValueError):
        return {}
    if doc.get("commit") != commit:
        return {}
    result = {}
    if isinstance(doc.get("error_type"), str) and CLASS_NAME.fullmatch(doc["error_type"]):
        result["error_type"] = doc["error_type"]
    if name == "setup-build" and isinstance(doc.get("stage"), str) and doc["stage"] in CHECKPOINTS:
        result["checkpoint"] = doc["stage"]
    for field in ("errno", "winerror"):
        value = doc.get(field)
        if type(value) is int and 0 <= value <= 65535:
            result[field] = value
    if doc.get("provider_step") in ("zip-identity", "port-8000", "managed-port", "local-docker"):
        result["provider_step"] = doc["provider_step"]
    if name == "windows-setup-lifecycle" and isinstance(doc.get("managed_setup_checks"), dict):
        result["managed_passed"] = [mode for mode in ("postgres", "s3")
                                    if doc["managed_setup_checks"].get(mode) == "PASS"]
        if doc.get("setup_step") in ("install", "receipt", "privileges", "http", "restart", "uninstall",
                                     "fixture", "cleanup", "offline-upgrade"):
            result["setup_step"] = doc["setup_step"]
    checks = doc.get("checks")
    if isinstance(checks, list):
        result["completed_checks"] = len(checks)
        if checks and isinstance(checks[-1], str) and NAME.fullmatch(checks[-1]):
            result["last_completed_check"] = checks[-1]
    if doc.get("active_mode") in ("sqlite", "postgres", "s3", "managed"):
        result["active_mode"] = doc["active_mode"]
    return result


def failures(qa: Path) -> dict:
    root = qa.resolve(strict=True)
    main = read_json(root / "summary.json")
    commit = main.get("commit", "")
    if not isinstance(commit, str) or not SHA.fullmatch(commit):
        raise ValueError("Invalid QA source commit")
    result = {"scope": "diagnostic-only; no acceptance claim", "commit": commit,
              "complete": main.get("complete") is True, "failed_stages": [], "failed_portable_groups": []}
    for name, item in main["results"].items():
        if NAME.fullmatch(name) and item.get("status") in FAILED:
            entry = {"name": name, "status": item["status"]}
            # Only the canonical local log name, not a path from JSON.
            entry["tests"] = read_tests(root / (name + ".log")) if name in {
                "all-script-gates", "backend-regression", "qt-regression"} else []
            if name == "backend-regression":
                backend = backend_failures(root)
                tests = backend.pop("tests")
                entry.update(backend)
                entry["tests"] = tests or entry["tests"] or pytest_traceback_ids(root / "backend-regression.log")
            space = item.get("free_gib")
            if isinstance(space, dict):
                entry["free_gib"] = {
                    phase: {key: value for key, value in values.items()
                            if key in {"qa", "fixtures", "temp"} and type(value) in (float, int)
                            and 0 <= value < 10**9}
                    for phase, values in space.items()
                    if phase in {"before", "after"} and isinstance(values, dict)}
            if type(item.get("returncode")) is int:
                entry["returncode"] = item["returncode"]
            if item["status"] == "BLOCKED":
                entry["blocked_by"] = [key for key in item.get("requires", [])
                                       if isinstance(key, str) and NAME.fullmatch(key)
                                       and main["results"].get(key, {}).get("status") != "PASS"]
            else:
                entry["hints"] = failure_hints(root / (name + ".log"))
                entry.update(log_stage_details(root / (name + ".log"), name))
                entry.update(stage_details(root, name, commit))
            result["failed_stages"].append(entry)
    portable = root / "portable"
    if not portable.is_symlink() and (portable / "summary.json").is_file():
        groups = read_json(portable / "summary.json")
        if groups.get("identity", {}).get("commit") != commit:
            raise ValueError("Portable report source differs from QA source")
        for name, item in groups["results"].items():
            if NAME.fullmatch(name) and item.get("status") in FAILED:
                result["failed_portable_groups"].append({
                    "name": name, "status": item["status"], "tests": read_tests(portable / (name + ".log"))})
    return result


def latest_qa(base: Path) -> Path:
    """Select only completed fresh top-level QA reports, not diagnostics."""
    candidates = []
    for summary in base.glob("*/summary.json"):
        if summary.parent.is_symlink():
            continue
        try:
            report = read_json(summary)
            if (report.get("complete") is True and report.get("resumed_from") is None
                    and report.get("requested_status") in {"PASS", "FAIL"}
                    and SHA.fullmatch(report.get("commit", ""))):
                candidates.append((summary.stat().st_mtime_ns, summary.parent))
        except (OSError, ValueError, TypeError):
            continue
    if not candidates:
        raise ValueError("No completed local QA found")
    return max(candidates)[1]


def emit(qa: Path, *, save=False) -> dict:
    report = failures(qa)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if save:
        (qa / "failures.json").write_text(rendered + "\n", encoding="utf-8")
    print(rendered, flush=True)
    return report


def retest_commands(report: dict, groups: dict) -> dict:
    failed = {item["name"] for item in report["failed_stages"]}
    selected = [item["name"] for item in report["failed_portable_groups"]]
    if not set(selected) <= set(groups):
        raise ValueError("Unknown portable group in prior report")
    commands = {name: groups[name] for name in selected}
    if "portable-regression" in failed and not selected:
        # Without group evidence, rerun the known portable groups only.
        commands.update(groups)
    if "all-script-gates" in failed:
        commands["all-script-gates"] = ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_*gate.py", "-v")
    if not commands:
        raise ValueError("No failed portable/script groups to retest")
    return commands


def retest(qa: Path) -> int:
    """Run failed portable groups against current HEAD in a new worktree.

    Use the dependency environment of the previous completed QA only for
    diagnostics; never carry PASS records into acceptance for a new SHA.
    """
    from run_distribution_full import GROUPS
    from run_local_distribution import ROOT, FULL_BRANCH, check_windows_host, checked_sha, clean_env, git

    check_windows_host()
    prior = read_json(qa / "summary.json")
    report = failures(qa)
    if not report["complete"] or prior.get("resumed_from") is not None:
        raise ValueError("Use a completed fresh QA report")
    if any(prior["results"].get(name, {}).get("status") != "PASS" for name in ("venv", "dependencies")):
        raise ValueError("Previous QA dependency environment is not verified")
    if git(ROOT, "branch", "--show-current") != FULL_BRANCH or git(ROOT, "status", "--porcelain"):
        raise ValueError("Use a clean distribution branch")
    commit = checked_sha(git(ROOT, "rev-parse", "HEAD"))
    if git(ROOT, "ls-remote", "origin", "refs/heads/" + FULL_BRANCH).split() != [
            commit, "refs/heads/" + FULL_BRANCH]:
        raise ValueError("HEAD differs from origin")
    old = checked_sha(report["commit"])
    if git(ROOT, "diff", "--name-only", old, commit, "--", "backend/requirements*.txt",
           "frontend_2/requirements*.txt"):
        raise ValueError("Python requirements changed; run full QA with a fresh environment")
    commands = retest_commands(report, GROUPS)
    py = qa / "venv" / "Scripts" / "python.exe"
    if not py.is_file() or py.resolve(strict=True) != py.absolute():
        raise ValueError("Prior QA Python environment is unavailable or redirected")
    out = Path(os.environ["LOCALAPPDATA"]) / "IDM-QA-DIAG" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True, exist_ok=False)
    hooks = out / "empty-hooks"
    hooks.mkdir()
    src = out / "src"
    subprocess.run(["git", "-c", "core.hooksPath=" + str(hooks), "-C", str(ROOT),
                    "worktree", "add", "--detach", str(src), commit], check=True, timeout=180)
    env = clean_env(out)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PATH"] = str(py.parent) + os.pathsep + env.get("PATH", "")
    result = {"scope": "diagnostic-only; no acceptance claim", "commit": commit,
              "previous_qa_commit": old, "results": {}}
    for name, command in commands.items():
        log = out / (name + ".log")
        with log.open("wb") as stream:
            try:
                code = subprocess.run([str(py), *command], cwd=src, env=env, stdout=stream,
                                      stderr=subprocess.STDOUT, timeout=3600, check=False).returncode
                status = "PASS" if code == 0 else "FAIL"
            except subprocess.TimeoutExpired:
                status = "TIMEOUT"
            except OSError:
                status = "ERROR"
        if status == "PASS" and command[:3] == ("-m", "unittest", "discover"):
            count = re.search(r"^Ran ([0-9]+) tests? in ", log.read_text(encoding="utf-8", errors="replace"), re.M)
            if count is None or int(count[1]) == 0:
                status = "ERROR"
        result["results"][name] = {"status": status, "tests": read_tests(log) if status != "PASS" else []}
        print(name + ": " + status, flush=True)
    result["status"] = "PASS" if all(item["status"] == "PASS" for item in result["results"].values()) else "FAIL"
    if result["status"] == "PASS":
        try:
            subprocess.run(["git", "-C", str(ROOT), "worktree", "remove", str(src)],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
            result["worktree_cleanup"] = "REMOVED"
        except (OSError, subprocess.SubprocessError):
            result["worktree_cleanup"] = "RETAINED_UNSAFE_OR_BUSY"
    (out / "diagnostic-summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)
    print("Diagnostic report: " + str(out / "diagnostic-summary.json"), flush=True)
    return 0 if result["status"] == "PASS" else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qa", type=Path, help="Specific QA directory; default most recent completed fresh QA")
    parser.add_argument("--retest", action="store_true", help="Run failed script/portable groups on current HEAD")
    parser.add_argument("--confirm-disposable", action="store_true")
    args = parser.parse_args(argv)
    if args.retest and not args.confirm_disposable:
        parser.error("--retest requires --confirm-disposable")
    try:
        qa = (args.qa or latest_qa(Path(os.environ["LOCALAPPDATA"]) / "IDM-QA")).resolve(strict=True)
        if args.retest:
            from local_distribution_resume import workspace_lock
            with workspace_lock(qa):
                return retest(qa)
        emit(qa)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        # No report contents are printed on malformed input.
        print("[DIAGNOSTICS ERROR] " + type(exc).__name__, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
