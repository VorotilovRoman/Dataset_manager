"""Mandatory Stage6-A gate; always keeps a full redacted log outside Git."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from stage6_gate import (ROOT, Log, environment_facts, guarded_sha, make_log_dir,
                         run_groups, utc, write_summary)

UNIT_NAMES = [
    "test_redacts_known_values_and_credentials",
    "test_process_stdout_stderr_and_nonzero",
    "test_missing_marker_fails",
    "test_timeout_fails",
    "test_junit_exact_nodes",
    "test_groups_continue_and_block",
    "test_summary_atomic",
]
LOCAL_NAMES = UNIT_NAMES + ["test_stage6_sqlite_golden", "test_stage6_fake_s3_golden"]


def main():
    if len(sys.argv) != 1:
        print("Stage6-A does not support partial or skip modes")
        return 2
    directory = make_log_dir()
    env = {**os.environ, "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1",
           "PYTHONIOENCODING": "utf-8", "QT_QPA_PLATFORM": "offscreen"}
    # Do not accidentally enable live provider tests in local pytest.
    for name in list(env):
        if name.startswith(("IDM_STAGE2_PG_", "IDM_STAGE3_MINIO_", "IDM_TEST_POSTGRES_")):
            env.pop(name)
    env.pop("PYTEST_ADDOPTS", None)
    log = Log(directory / "stage6_a.log", os.environ)
    summary = {"gate": "6-A", "start_utc": utc(), "environment": environment_facts(),
               "sha": None, "groups": {}, "passed": False}
    print("Full redacted log:", directory / "stage6_a.log", flush=True)
    try:
        sha = guarded_sha(ROOT)
        summary["sha"] = sha
        log.write("STAGE6 A SHA=" + sha)
        py = sys.executable
        with tempfile.TemporaryDirectory(prefix="idm-stage6-junit-", dir=directory) as folder:
            report = Path(folder) / "local.xml"
            groups = [
                dict(name="dependencies", command=[py, "scripts/check_test_dependencies.py"],
                     timeout=180),
                dict(name="docker preflight", command=[py, "-m", "scripts.stage3_docker_preflight"],
                     timeout=180),
                dict(name="local logging + golden SQLite/fake S3", requires=["dependencies"],
                     command=[py, "-m", "pytest", "-q", "-s", "-rs",
                              "backend/tests/unit/test_stage6_gate.py",
                              "backend/tests/integration/test_stage6_baseline.py",
                              "--junitxml", str(report)], timeout=300, junit=report, required=LOCAL_NAMES),
                dict(name="real PostgreSQL17 golden", requires=["dependencies", "docker preflight"],
                     command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-baseline"],
                     timeout=600, marker="STAGE6 REAL POSTGRESQL GOLDEN PASS"),
                dict(name="real SILO golden", requires=["dependencies", "docker preflight"],
                     command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-baseline"],
                     timeout=600, marker="STAGE6 REAL SILO GOLDEN PASS"),
                dict(name="Git history audit", command=[py, "scripts/audit_git_history.py"], timeout=600),
            ]
            summary["groups"] = run_groups(groups, log, env=env, cwd=ROOT)
        guarded_sha(ROOT, sha)
        summary["verified_sha"] = sha
        passed = sum(group["passed"] for group in summary["groups"].values())
        summary["passed"] = passed == len(groups)
        log.write(f"STAGE6 A GROUPS PASS={passed} FAIL_OR_BLOCKED={len(groups)-passed} EXPECTED={len(groups)}")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        log.write("STAGE6 A FAIL - " + type(exc).__name__)
        # Guard errors contain fixed safe messages; no raw process command/DSN.
        if isinstance(exc, RuntimeError):
            log.write(str(exc))
    finally:
        summary["finish_utc"] = utc()
        write_summary(directory / "summary.json", summary)
        if summary["passed"]:
            log.write("STAGE6 A GATE PASS - OWNER LOG REVIEW REQUIRED")
        else:
            log.write("STAGE6 A GATE FAIL")
        log.write("LOG DIRECTORY=" + str(directory))
        log.close()
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
