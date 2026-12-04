"""Mandatory Stage6-B.3 layout selection and physical TCP acceptance gate."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from stage6_gate import (ROOT, Log, environment_facts, guarded_sha, make_log_dir,
                         run_groups, utc, write_summary)

LOCAL_NAMES = [
    "test_v2_explicit_layout_and_corruption",
    "test_v2_activation_refuses_populated_legacy",
    "test_v2_activation_requires_initialized_storage",
    "test_stage6_sqlite_golden",
    "test_s3_dataset_catalog_parity_restart_and_races",
]


def main():
    if len(sys.argv) != 1:
        print("Stage6-B.3 does not support partial or skip modes")
        return 2
    directory = make_log_dir()
    env = {**os.environ, "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1",
           "PYTHONIOENCODING": "utf-8", "QT_QPA_PLATFORM": "offscreen"}
    # Do not accidentally enable live provider tests in local pytest.
    for name in list(env):
        if name.startswith(("IDM_STAGE2_PG_", "IDM_STAGE3_MINIO_", "IDM_TEST_POSTGRES_")):
            env.pop(name)
    env.pop("PYTEST_ADDOPTS", None)
    log = Log(directory / "stage6_b3.log", os.environ)
    summary = {"gate": "6-B.3", "start_utc": utc(), "environment": environment_facts(),
               "sha": None, "groups": {}, "passed": False}
    print("Full redacted log:", directory / "stage6_b3.log", flush=True)
    try:
        sha = guarded_sha(ROOT)
        summary["sha"] = sha
        log.write("STAGE6 B3 SHA=" + sha)
        py = sys.executable
        with tempfile.TemporaryDirectory(prefix="idm-stage6-junit-", dir=directory) as folder:
            report = Path(folder) / "local.xml"
            groups = [
                dict(name="dependencies", command=[py, "scripts/check_test_dependencies.py"],
                     timeout=180),
                dict(name="docker preflight", command=[py, "-m", "scripts.stage3_docker_preflight"],
                     timeout=180),
                dict(name="local layout guards and SQL/legacy regression", requires=["dependencies"],
                     command=[py, "-m", "pytest", "-q", "-s", "-rs",
                              "backend/tests/integration/test_stage6_layout.py",
                              "backend/tests/integration/test_stage6_baseline.py::test_stage6_sqlite_golden",
                              "backend/tests/integration/test_dataset_s3.py::test_s3_dataset_catalog_parity_restart_and_races",
                              "--junitxml", str(report)], timeout=600, junit=report, required=LOCAL_NAMES),
                dict(name="real SILO v2 layout and corruption", requires=["dependencies", "docker preflight"],
                     command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-v2-layout"],
                     timeout=600, marker="STAGE6 REAL SILO V2 LAYOUT PASS"),
                dict(name="real SILO physical TCP 12 cases", requires=["dependencies", "docker preflight"],
                     command=[py, "scripts/run_stage6_b3_tcp.py"], timeout=1800,
                     marker="STAGE6 B3 S3 PHYSICAL PRE/POST-COMMIT TCP 12/12 PASS"),
                dict(name="Git history audit", command=[py, "scripts/audit_git_history.py"], timeout=600),
            ]
            summary["groups"] = run_groups(groups, log, env=env, cwd=ROOT)
        guarded_sha(ROOT, sha)
        summary["verified_sha"] = sha
        passed = sum(group["passed"] for group in summary["groups"].values())
        summary["passed"] = passed == len(groups)
        log.write(f"STAGE6 B3 GROUPS PASS={passed} FAIL_OR_BLOCKED={len(groups)-passed} EXPECTED={len(groups)}")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        log.write("STAGE6 B3 FAIL - " + type(exc).__name__)
        # Guard errors contain fixed safe messages; no raw process command/DSN.
        if isinstance(exc, RuntimeError):
            log.write(str(exc))
    finally:
        summary["finish_utc"] = utc()
        write_summary(directory / "summary.json", summary)
        if summary["passed"]:
            log.write("STAGE6 B3 GATE PASS - OWNER LOG REVIEW REQUIRED")
        else:
            log.write("STAGE6 B3 GATE FAIL")
        log.write("LOG DIRECTORY=" + str(directory))
        log.close()
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
