"""Strict project Ruff checks and mandatory JUnit evidence."""
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATHS = ("backend", "scripts", "frontend_2")


def check_lint():
    subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--isolated", "--select", "E4,E7,E9,F", *PATHS],
        cwd=ROOT,
        check=True,
    )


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
