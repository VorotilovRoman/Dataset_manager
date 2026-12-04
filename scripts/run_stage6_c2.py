"""Mandatory Stage6-C.2 exact legacy backup and resumable copy gate."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from stage6_gate import (ROOT, Log, environment_facts, guarded_sha, make_log_dir,
                         run_groups, utc, write_summary)

LOCAL_NAMES = [
    "test_legacy_backup_and_resumable_stage",
    "test_legacy_backup_disk_failure_is_not_complete",
    "test_legacy_upgrade_read_only_preflight",
    "test_legacy_upgrade_refuses_activated_v2",
    "test_legacy_upgrade_refuses_missing_source",
]


def main():
    if len(sys.argv) != 1:
        print("Stage6-C.2 does not support partial or skip modes")
        return 2
    directory = make_log_dir()
    env = {**os.environ, "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1",
           "PYTHONIOENCODING": "utf-8", "QT_QPA_PLATFORM": "offscreen"}
    # Do not accidentally enable live provider tests in local pytest.
    for name in list(env):
        if name.startswith(("IDM_STAGE2_PG_", "IDM_STAGE3_MINIO_", "IDM_TEST_POSTGRES_")):
            env.pop(name)
    env.pop("PYTEST_ADDOPTS", None)
    log = Log(directory / "stage6_c2.log", os.environ)
    summary = {"gate": "6-C.2", "start_utc": utc(), "environment": environment_facts(),
               "sha": None, "groups": {}, "passed": False}
    print("Full redacted log:", directory / "stage6_c2.log", flush=True)
    try:
        sha = guarded_sha(ROOT)
        summary["sha"] = sha
        log.write("STAGE6 C2 SHA=" + sha)
        py = sys.executable
        with tempfile.TemporaryDirectory(prefix="idm-stage6-junit-", dir=directory) as folder:
            report = Path(folder) / "local.xml"
            groups = [
                dict(name="dependencies", command=[py, "scripts/check_test_dependencies.py"],
                     timeout=180),
                dict(name="docker preflight", command=[py, "-m", "scripts.stage3_docker_preflight"],
                     timeout=180),
                dict(name="local backup, copy and preflight regression", requires=["dependencies"],
                     command=[py, "-m", "pytest", "-q", "-s", "-rs",
                              "backend/tests/integration/test_stage6_upgrade.py",
                              "backend/tests/integration/test_stage6_upgrade_copy.py",
                              "--junitxml", str(report)], timeout=600, junit=report, required=LOCAL_NAMES),
                dict(name="real SILO legacy backup and copy", requires=["dependencies", "docker preflight"],
                     command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-legacy-copy"],
                     timeout=600, marker="STAGE6 REAL SILO LEGACY COPY PASS"),
                dict(name="Git history audit", command=[py, "scripts/audit_git_history.py"], timeout=600),
            ]
            summary["groups"] = run_groups(groups, log, env=env, cwd=ROOT)
        guarded_sha(ROOT, sha)
        summary["verified_sha"] = sha
        passed = sum(group["passed"] for group in summary["groups"].values())
        summary["passed"] = passed == len(groups)
        log.write(f"STAGE6 C2 GROUPS PASS={passed} FAIL_OR_BLOCKED={len(groups)-passed} EXPECTED={len(groups)}")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        log.write("STAGE6 C2 FAIL - " + type(exc).__name__)
        # Guard errors contain fixed safe messages; no raw process command/DSN.
        if isinstance(exc, RuntimeError):
            log.write(str(exc))
    finally:
        summary["finish_utc"] = utc()
        write_summary(directory / "summary.json", summary)
        if summary["passed"]:
            log.write("STAGE6 C2 GATE PASS - OWNER LOG REVIEW REQUIRED")
        else:
            log.write("STAGE6 C2 GATE FAIL")
        log.write("LOG DIRECTORY=" + str(directory))
        log.close()
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
