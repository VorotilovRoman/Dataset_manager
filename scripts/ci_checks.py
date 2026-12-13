"""Compare Ruff with the accepted pre-CI tree and enforce JUnit evidence."""
import collections
import json
import subprocess
import sys
import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = "9a59e8a5f83b060083b8478b0b621e89779dda4e"
ROOT = Path(__file__).resolve().parents[1]
PATHS = ("backend", "scripts", "frontend_2")


def lint(folder):
    run = subprocess.run([sys.executable, "-m", "ruff", "check", "--isolated",
                          "--select", "E4,E7,E9,F", "--output-format=json", *PATHS],
                         cwd=folder, capture_output=True, text=True, check=False)
    if run.returncode not in (0, 1):
        raise RuntimeError(run.stderr)
    findings = collections.Counter()
    for item in json.loads(run.stdout):
        path = Path(item["filename"])
        line = path.read_text(encoding="utf-8").splitlines()[item["location"]["row"] - 1]
        findings[(str(path.relative_to(folder)), item["code"], item["message"], line.strip())] += 1
    return findings


def fingerprint(finding):
    return hashlib.sha256(json.dumps(finding).encode()).hexdigest()


def check_lint():
    # Store fingerprints so a squash merge never requires an unreachable Git object.
    snapshot = json.loads((ROOT / "scripts/ruff_baseline.json").read_text())
    base = collections.Counter(snapshot["fingerprints"])
    if snapshot["sha"] != BASE or base.total() != 276:
        raise ValueError("Unexpected Ruff baseline")
    current = lint(ROOT)
    print(f"Ruff: baseline {base.total()}, current {current.total()}")
    failed = False
    for finding, count in current.items():
        if count > base[fingerprint(finding)]:
            print(*finding[:3])
            failed = True
    if failed:
        raise RuntimeError("New Ruff diagnostics")


TRANSFER_ONLY = {"test_postgres_stage6_h", "test_postgres_stage6_h_return", "test_postgres_stage6_k"}


def check_report(path, required, mode="strict"):
    cases = list(ET.parse(path).iter("testcase"))
    passed = set()
    for case in cases:
        name = case.get("name")
        if not name or case.find("error") is not None or case.find("failure") is not None:
            raise RuntimeError(f"Failed or unnamed case: {name}")
        skip = case.find("skipped")
        if skip is not None:
            offline = name.startswith(("test_postgres_", "test_real_minio_")) or name in {
                "test_stage6_k_sqlite", "test_clean_postgresql_migrations_and_constraints"}
            allowed = (mode == "offline" and offline) or (mode == "postgres" and name in TRANSFER_ONLY)
            if not allowed or not skip.get("message"):
                raise RuntimeError(f"Unexpected skip: {name}")
            print("Skipped", name, skip.get("message"))
        else:
            passed.add(name)
    missing = set(required) - passed
    if missing or not passed:
        raise RuntimeError(f"Missing mandatory tests: {sorted(missing)}")


if __name__ == "__main__":
    if sys.argv[1:] == ["lint"]:
        check_lint()
    elif len(sys.argv) >= 4 and sys.argv[1] in ("offline", "strict", "postgres"):
        check_report(sys.argv[2], sys.argv[3:], sys.argv[1])
    else:
        raise SystemExit(2)
