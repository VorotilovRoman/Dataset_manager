"""Mandatory Stage6-D.3.1 durable blob and affected schema regression gate."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from stage6_gate import (ROOT, Log, environment_facts, guarded_sha, make_log_dir,
                         run_groups, utc, write_summary)

LOCAL_NAMES = [
    "test_stage6_sqlite_job_blobs",
    "test_stage6_fake_s3_job_blobs",
    "test_job_complete_and_cas",
    "test_job_cancel_queue_and_running_race",
    "test_job_restart_and_retry_frozen_input",
    "test_job_idempotency_normalized_request",
    "test_job_progress_and_invalid_persisted_record",
    "test_stage6_sqlite_jobs",
    "test_stage6_fake_s3_jobs",
    "test_stage6_s3_job_corruption_and_cross_domain_guard",
    "test_stage6_s3_jobs_lifespan_recovery",
    "test_frozen_migration_matches_original_sqlite_schema",
    "test_existing_v1_sqlite_database_is_not_recreated",
    "test_schema_compiles_for_sqlite_and_postgresql",
    "test_migration_0002_to_0003_retains_assets_links_and_binary",
    "test_sqlite_stage5_populated_upgrade",
    "test_populated_stage3_upgrade_preserves_original",
    "test_legacy_annotation_rows_refused_before_ddl",
    "test_stage6_fake_s3_golden",
]


def main():
    if len(sys.argv) != 1:
        print("Stage6-D.3.1 does not support partial or skip modes")
        return 2
    directory = make_log_dir()
    env = {**os.environ, "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1",
           "PYTHONIOENCODING": "utf-8", "QT_QPA_PLATFORM": "offscreen"}
    # Do not accidentally enable live provider tests in local pytest.
    for name in list(env):
        if name.startswith(("IDM_STAGE2_PG_", "IDM_STAGE3_MINIO_", "IDM_TEST_POSTGRES_")):
            env.pop(name)
    env.pop("PYTEST_ADDOPTS", None)
    log = Log(directory / "stage6_d3_1.log", os.environ)
    summary = {"gate": "6-D.3.1", "start_utc": utc(), "environment": environment_facts(),
               "sha": None, "groups": {}, "passed": False}
    print("Full redacted log:", directory / "stage6_d3_1.log", flush=True)
    try:
        sha = guarded_sha(ROOT)
        summary["sha"] = sha
        log.write("STAGE6 D3.1 SHA=" + sha)
        py = sys.executable
        with tempfile.TemporaryDirectory(prefix="idm-stage6-junit-", dir=directory) as folder:
            report = Path(folder) / "local.xml"
            groups = [
                dict(name="dependencies", command=[py, "scripts/check_test_dependencies.py"],
                     timeout=180),
                dict(name="docker preflight", command=[py, "-m", "scripts.stage3_docker_preflight"],
                     timeout=180),
                dict(name="local job blobs and affected schema regressions", requires=["dependencies"],
                     command=[py, "-m", "pytest", "-q", "-s", "-rs",
                              "backend/tests/unit/test_job_domain.py",
                              "backend/tests/integration/test_stage6_jobs.py",
                              "backend/tests/integration/test_stage6_job_blobs.py",
                              "backend/tests/unit/test_frozen_initial_migration.py",
                              "backend/tests/unit/test_sql_schema_portability.py",
                              "backend/tests/contract/test_sql_asset_search_migration.py",
                              "backend/tests/integration/test_dataset_closeout.py::test_sqlite_stage5_populated_upgrade",
                              "backend/tests/integration/test_annotation_migration.py",
                              "backend/tests/integration/test_stage6_baseline.py::test_stage6_fake_s3_golden",
                              "--junitxml", str(report)], timeout=600, junit=report, required=LOCAL_NAMES),
                dict(name="real PostgreSQL17 job blobs", requires=["dependencies", "docker preflight"],
                     command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-job-blobs"],
                     timeout=600, marker="STAGE6 REAL POSTGRESQL JOB BLOBS PASS"),
                dict(name="real SILO job blobs", requires=["dependencies", "docker preflight"],
                     command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-job-blobs"],
                     timeout=600, marker="STAGE6 REAL SILO JOB BLOBS PASS"),
                dict(name="Git history audit", command=[py, "scripts/audit_git_history.py"], timeout=600),
            ]
            summary["groups"] = run_groups(groups, log, env=env, cwd=ROOT)
        guarded_sha(ROOT, sha)
        summary["verified_sha"] = sha
        passed = sum(group["passed"] for group in summary["groups"].values())
        summary["passed"] = passed == len(groups)
        log.write(f"STAGE6 D3.1 GROUPS PASS={passed} FAIL_OR_BLOCKED={len(groups)-passed} EXPECTED={len(groups)}")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        log.write("STAGE6 D3.1 FAIL - " + type(exc).__name__)
        # Guard errors contain fixed safe messages; no raw process command/DSN.
        if isinstance(exc, RuntimeError):
            log.write(str(exc))
    finally:
        summary["finish_utc"] = utc()
        write_summary(directory / "summary.json", summary)
        if summary["passed"]:
            log.write("STAGE6 D3.1 GATE PASS - OWNER LOG REVIEW REQUIRED")
        else:
            log.write("STAGE6 D3.1 GATE FAIL")
        log.write("LOG DIRECTORY=" + str(directory))
        log.close()
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
