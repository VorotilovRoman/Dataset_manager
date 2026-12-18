"""Run the portable distribution regression in separate, bounded processes.

This is not the Windows acceptance gate. No GitHub Actions or external
storage services are started. Results are tied to a clean source checkout.
"""
from __future__ import annotations

import argparse
import json
import importlib.metadata as metadata
import re
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    "production-state-web": ("-m", "pytest", "backend/tests/unit/test_production_web.py",
                             "backend/tests/unit/test_distribution_state_root.py", "-q"),
    "installer": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_windows_install_gate.py", "-v"),
    "lifecycle": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_installed_lifecycle_gate.py", "-v"),
    "shortcuts": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_installed_shortcuts_gate.py", "-v"),
    "security": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_installed_security_gate.py", "-v"),
    "setup-payload": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_setup_bundle_gate.py", "-v"),
    "backup-update": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_installed_upgrade_gate.py", "-v"),
    "uninstall": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_installed_uninstall_gate.py", "-v"),
    "runner": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_distribution_runner_gate.py", "-v"),
    "ci-contract": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_distribution_ci_gate.py", "-v"),
    "local-runner": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_local_distribution_gate.py", "-v"),
    "separate-state": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_installed_state_gate.py", "-v"),
    "components": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_installed_components_gate.py", "-v"),
    "setup-evidence": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_local_setup_evidence_gate.py", "-v"),
    "release-candidate": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_release_candidate_gate.py", "-v"),
    "installed-providers": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_installed_provider_gate.py", "-v"),
    "managed-providers": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_managed_provider_gate.py", "-v"),
    "canonical-maintenance": ("-m", "unittest", "discover", "-s", "scripts", "-p", "test_installed_canonical_gate.py", "-v"),
}
WINDOWS_PENDING = (
    "ISCC compilation", "offline Windows clean install and reboot",
    "React/PySide6 end-to-end authorization and CRUD", "PostgreSQL/SILO integration",
    "Windows ACL, shortcuts and registry", "two-release update and uninstall/reinstall",
    "full repository regression",
)


def identity() -> dict:
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True, timeout=20).strip()
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("Distribution gate requires a clean checkout")
    return {"commit": git("rev-parse", "HEAD"), "python": sys.version,
            "executable": str(Path(sys.executable).resolve()), "groups": {k: list(v) for k, v in GROUPS.items()},
            "packages": sorted([str(d.metadata.get("Name", "")), d.version] for d in metadata.distributions())}


def publish(path: Path, value: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def prior_passes(path: Path, current: dict) -> dict:
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("identity") != current or report.get("complete") is not True:
        raise ValueError("Previous report does not match this clean checkout or interpreter")
    results = report["results"]
    if set(results) != set(GROUPS) or any(item.get("status") not in {"PASS", "FAIL", "TIMEOUT", "ERROR"}
                                         for item in results.values()):
        raise ValueError("Previous report incomplete or invalid")
    return {name: dict(item, reused_from=str(path.resolve()))
            for name, item in results.items() if item["status"] == "PASS"}


def run_group(name: str, args: tuple, output: Path, timeout: int) -> dict:
    log = output / (name + ".log")
    started = time.monotonic()
    with log.open("wb") as stream:
        try:
            result = subprocess.run([sys.executable, *args], cwd=ROOT, stdout=stream,
                                    stderr=subprocess.STDOUT, timeout=timeout, check=False)
            status = "PASS" if result.returncode == 0 else "FAIL"
            code = result.returncode
        except subprocess.TimeoutExpired:
            status, code = "TIMEOUT", None
        except OSError:
            status, code = "ERROR", None
    if status == "PASS" and args[:3] == ("-m", "unittest", "discover"):
        # unittest discovery can exit zero when no tests were collected.
        match = re.search(r"^Ran ([0-9]+) tests? in ", log.read_text(encoding="utf-8", errors="replace"), re.M)
        if match is None or int(match.group(1)) == 0:
            status = "ERROR"
    return {"status": status, "returncode": code, "seconds": round(time.monotonic() - started, 3),
            "log": str(log)}


def run(output: Path, timeout: int, failed_only: Path | None = None) -> int:
    current = identity()
    results = prior_passes(failed_only, current) if failed_only else {}
    output = output.resolve()
    if output == ROOT or output.is_relative_to(ROOT):
        raise ValueError("Choose an output directory outside the checkout")
    output.mkdir(parents=True, exist_ok=False)
    report = {"identity": current, "started_at": datetime.now(timezone.utc).isoformat(),
              "complete": False, "results": results,
              "windows_acceptance": {"status": "NOT_RUN", "required": list(WINDOWS_PENDING)}}
    publish(output / "summary.json", report)
    for name, args in GROUPS.items():
        if name not in results:
            results[name] = run_group(name, args, output, timeout)
        print(name + ": " + results[name]["status"], flush=True)
        publish(output / "summary.json", report)
    # Detect source changes during testing. Never claim a clean complete run otherwise.
    if identity() != current:
        raise ValueError("Source checkout changed during test run")
    report["complete"] = True
    report["portable_status"] = "PASS" if all(item["status"] == "PASS" for item in results.values()) else "FAIL"
    publish(output / "summary.json", report)
    print("Portable distribution gate: " + report["portable_status"])
    print("Windows acceptance: NOT_RUN")
    return 0 if report["portable_status"] == "PASS" else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--failed-only", type=Path, help="Previous complete summary.json for identical checkout")
    args = parser.parse_args(argv)
    if not 1 <= args.timeout <= 3600:
        parser.error("Timeout must be between 1 and 3600 seconds per group")
    try:
        return run(args.out, args.timeout, args.failed_only)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        print(f"[DISTRIBUTION GATE ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
