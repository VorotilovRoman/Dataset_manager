"""Single fresh Stage0-6 K regression. No historical evidence substitution.

Stage6 leaf commands and exact node lists are retained from accepted packet
runners. C4 runs the Stage5 S3 near-cap fixture before v2 capacity; avoid
running that identical expensive v1 fixture twice. All other legacy groups
are retained. Independent leaves continue, dependencies fail closed.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from stage6_gate import (ROOT, Log, environment_facts, guarded_sha, make_log_dir,
                         run_groups, run_command, utc, write_summary)
from run_stage6_a import LOCAL_NAMES as names_a
from run_stage6_b1 import LOCAL_NAMES as names_b1
from run_stage6_b2 import LOCAL_NAMES as names_b2
from run_stage6_b3 import LOCAL_NAMES as names_b3
from run_stage6_c1 import LOCAL_NAMES as names_c1
from run_stage6_c2 import LOCAL_NAMES as names_c2
from run_stage6_c3 import LOCAL_NAMES as names_c3
from run_stage6_d2 import LOCAL_NAMES as names_d2
from run_stage6_d3_1 import LOCAL_NAMES as names_d3_1
from run_stage6_d3_2 import LOCAL_NAMES as names_d3_2
from run_stage6_d4 import LOCAL_NAMES as names_d4
from run_stage6_d4_e import LOCAL_NAMES as names_d4_e
from run_stage6_fg import LOCAL_NAMES as names_fg
from run_stage6_h import LOCAL_NAMES as names_h
from run_stage6_h2 import LOCAL_NAMES as names_h2
from run_stage6_h22 import LOCAL_NAMES as names_h22
from run_stage6_ij import LOCAL_NAMES as names_ij

EXPECTED=71


def plan(py, folder):
    groups=[
        dict(name="dependencies", command=[py,"scripts/check_test_dependencies.py"],timeout=180),
        dict(name="docker preflight",command=[py,"-m","scripts.stage3_docker_preflight"],timeout=180),
        dict(name="Stage0-4 full regression", requires=["dependencies","docker preflight"], command=["cmd.exe","/d","/c","scripts\\test_stage4_final.cmd","--full"], timeout=28800, marker="STAGE 0-4 DEVELOPMENT-HOST REGRESSION GATE PASS"),
        dict(name="Stage5 local regression", requires=["dependencies"], command=[py,"scripts/run_stage5_local_gate.py"], timeout=1800),
        dict(name="Stage5 PostgreSQL provider", requires=["dependencies","docker preflight"], command=[py,"scripts/run_stage3_postgres_acceptance.py","--stage5-datasets"], timeout=1800, marker="STAGE 5 POSTGRESQL DATASET CATALOG ACCEPTANCE PASSED"),
        dict(name="Stage5 SILO provider", requires=["dependencies","docker preflight"], command=[py,"scripts/run_stage3_minio_acceptance.py","--stage5-datasets"], timeout=1800, marker="STAGE 5 REAL S3 DATASET ACCEPTANCE PASSED"),
        dict(name="Stage5 SILO publication TCP", requires=["dependencies","docker preflight"], command=[py,"scripts/run_stage5_s3_faults.py"], timeout=3600, marker="STAGE5 S3 PHYSICAL PRE/POST-COMMIT TCP 8/8 PASS"),
        dict(name="Stage5 sqlite 1000 annotated assets", requires=["dependencies"], command=[py,"scripts/run_stage5_dataset_load.py","--provider","sqlite","--full"], timeout=28800, marker="STAGE5 DATASET LOAD SQLITE 1000 ASSETS PASS"),
        dict(name="Stage5 postgres 1000 annotated assets", requires=["dependencies","docker preflight"], command=[py,"scripts/run_stage5_dataset_load.py","--provider","postgres","--full"], timeout=28800, marker="STAGE5 DATASET LOAD POSTGRES 1000 ASSETS PASS"),
        dict(name="Stage5 s3 1000 annotated assets", requires=["dependencies","docker preflight"], command=[py,"scripts/run_stage5_dataset_load.py","--provider","s3","--full"], timeout=28800, marker="STAGE5 DATASET LOAD S3 1000 ASSETS PASS"),
        dict(name="Stage5 sqlite 10000/10001 capacity", requires=["dependencies"], command=[py,"scripts/run_stage5_dataset_load.py","--provider","sqlite","--capacity"], timeout=28800, marker="STAGE5 CAPACITY SQLITE 10000/10001 PASS"),
        dict(name="Stage5 postgres 10000/10001 capacity", requires=["dependencies","docker preflight"], command=[py,"scripts/run_stage5_dataset_load.py","--provider","postgres","--capacity"], timeout=28800, marker="STAGE5 CAPACITY POSTGRES 10000/10001 PASS"),
        dict(name="Stage5 React all providers", requires=["dependencies","docker preflight"], command=["cmd.exe","/d","/c","scripts\\test_stage5_react.cmd"], timeout=3600, marker="STAGE 5 REACT EXTENDED 3/3 PROVIDER GROUPS PASS - browser reload checked"),
        dict(name="Stage5 Qt all providers", requires=["dependencies","docker preflight"], command=["cmd.exe","/d","/c","scripts\\test_stage5_qt.cmd"], timeout=3600, marker="STAGE 5 QT EXTENDED 3/3 PROVIDER GROUPS PASS - fresh MainWindow checked"),
        dict(name="A / local logging + golden SQLite/fake S3", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/unit/test_stage6_gate.py",
             "backend/tests/integration/test_stage6_baseline.py",
             "--junitxml", str(folder / "a.xml")], timeout=300, junit=folder / "a.xml", required=names_a),
        dict(name="A / real PostgreSQL17 golden", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-baseline"],
             timeout=600, marker="STAGE6 REAL POSTGRESQL GOLDEN PASS"),
        dict(name="A / real SILO golden", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-baseline"],
             timeout=600, marker="STAGE6 REAL SILO GOLDEN PASS"),
        dict(name="B1 / local v2 document primitive", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/unit/test_stage6_v2_documents.py",
             "--junitxml", str(folder / "b1.xml")], timeout=300, junit=folder / "b1.xml", required=names_b1),
        dict(name="B1 / real SILO v2 documents and SDK faults", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-v2-documents"],
             timeout=600, marker="STAGE6 REAL SILO V2 DOCUMENTS PASS"),
        dict(name="B2 / local v2 REST and legacy regression", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_v2_repository.py",
             "backend/tests/integration/test_stage6_baseline.py::test_stage6_fake_s3_golden",
             "backend/tests/integration/test_dataset_s3.py::test_s3_dataset_catalog_parity_restart_and_races",
             "--junitxml", str(folder / "b2.xml")], timeout=600, junit=folder / "b2.xml", required=names_b2),
        dict(name="B2 / real SILO v2 REST and recovery", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-v2-repository"],
             timeout=600, marker="STAGE6 REAL SILO V2 REPOSITORY PASS"),
        dict(name="B3 / local layout guards and SQL/legacy regression", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_layout.py",
             "backend/tests/integration/test_stage6_baseline.py::test_stage6_sqlite_golden",
             "backend/tests/integration/test_dataset_s3.py::test_s3_dataset_catalog_parity_restart_and_races",
             "--junitxml", str(folder / "b3.xml")], timeout=600, junit=folder / "b3.xml", required=names_b3),
        dict(name="B3 / real SILO v2 layout and corruption", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-v2-layout"],
             timeout=600, marker="STAGE6 REAL SILO V2 LAYOUT PASS"),
        dict(name="B3 / real SILO physical TCP 12 cases", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage6_b3_tcp.py"], timeout=1800,
             marker="STAGE6 B3 S3 PHYSICAL PRE/POST-COMMIT TCP 12/12 PASS"),
        dict(name="C1 / local legacy preflight", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_upgrade.py",
             "--junitxml", str(folder / "c1.xml")], timeout=600, junit=folder / "c1.xml", required=names_c1),
        dict(name="C1 / real SILO legacy preflight", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-legacy-preflight"],
             timeout=600, marker="STAGE6 REAL SILO LEGACY PREFLIGHT PASS"),
        dict(name="C2 / local backup, copy and preflight regression", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_upgrade.py",
             "backend/tests/integration/test_stage6_upgrade_copy.py",
             "--junitxml", str(folder / "c2.xml")], timeout=600, junit=folder / "c2.xml", required=names_c2),
        dict(name="C2 / real SILO legacy backup and copy", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-legacy-copy"],
             timeout=600, marker="STAGE6 REAL SILO LEGACY COPY PASS"),
        dict(name="C3 / local cutover and related layout/copy regression", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_upgrade.py",
             "backend/tests/integration/test_stage6_upgrade_copy.py",
             "backend/tests/integration/test_stage6_upgrade_cutover.py",
             "backend/tests/integration/test_stage6_layout.py",
             "backend/tests/integration/test_stage6_v2_repository.py::test_v2_rest_parity",
             "backend/tests/integration/test_stage6_v2_repository.py::test_v2_refuses_legacy_without_upgrade",
             "--junitxml", str(folder / "c3.xml")], timeout=600, junit=folder / "c3.xml", required=names_c3),
        dict(name="C3 / real SILO legacy cutover and rollback", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-legacy-cutover"],
             timeout=600, marker="STAGE6 REAL SILO LEGACY CUTOVER PASS"),
        dict(name="C4 / real SILO full legacy migration and v2 capacity", requires=["dependencies","docker preflight"],
             command=[py,"scripts/run_stage6_capacity.py"], timeout=28800,
             marker="STAGE6 C4 REAL SILO CAPACITY PASS"),
        dict(name="D2 / local domain, SQLite/fake S3 jobs and schema regressions", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/unit/test_job_domain.py",
             "backend/tests/integration/test_stage6_jobs.py",
             "backend/tests/unit/test_frozen_initial_migration.py",
             "backend/tests/unit/test_sql_schema_portability.py",
             "backend/tests/contract/test_sql_asset_search_migration.py",
             "backend/tests/integration/test_dataset_closeout.py::test_sqlite_stage5_populated_upgrade",
             "backend/tests/integration/test_annotation_migration.py",
             "backend/tests/integration/test_stage6_baseline.py::test_stage6_fake_s3_golden",
             "--junitxml", str(folder / "d2.xml")], timeout=600, junit=folder / "d2.xml", required=names_d2),
        dict(name="D2 / real PostgreSQL17 job migration and CAS", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-jobs"],
             timeout=600, marker="STAGE6 REAL POSTGRESQL JOBS PASS"),
        dict(name="D2 / real SILO jobs and recovery", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-jobs"],
             timeout=600, marker="STAGE6 REAL SILO JOBS PASS"),
        dict(name="D3_1 / local job blobs and affected schema regressions", requires=["dependencies"],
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
             "--junitxml", str(folder / "d3_1.xml")], timeout=600, junit=folder / "d3_1.xml", required=names_d3_1),
        dict(name="D3_1 / real PostgreSQL17 job blobs", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-job-blobs"],
             timeout=600, marker="STAGE6 REAL POSTGRESQL JOB BLOBS PASS"),
        dict(name="D3_1 / real SILO job blobs", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-job-blobs"],
             timeout=600, marker="STAGE6 REAL SILO JOB BLOBS PASS"),
        dict(name="D3_2 / local SQLite and fake S3 executor", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_executor.py",
             "--junitxml", str(folder / "d3_2.xml")], timeout=600, junit=folder / "d3_2.xml", required=names_d3_2),
        dict(name="D3_2 / real PostgreSQL17 executor", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-executor"],
             timeout=600, marker="STAGE6 REAL POSTGRESQL EXECUTOR PASS"),
        dict(name="D3_2 / real SILO executor", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-executor"],
             timeout=600, marker="STAGE6 REAL SILO EXECUTOR PASS"),
        dict(name="D4 / local SQLite and fake S3 jobs API", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_jobs_api.py",
             "--junitxml", str(folder / "d4.xml")], timeout=600, junit=folder / "d4.xml", required=names_d4),
        dict(name="D4 / real PostgreSQL17 jobs API", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-jobs-api"],
             timeout=600, marker="STAGE6 REAL POSTGRESQL JOBS API PASS"),
        dict(name="D4 / real SILO jobs API", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-jobs-api"],
             timeout=600, marker="STAGE6 REAL SILO JOBS API PASS"),
        dict(name="D4_E / local SQLite and fake S3 D4-E", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_d4_e.py",
             "--junitxml", str(folder / "d4_e.xml")], timeout=600, junit=folder / "d4_e.xml", required=names_d4_e),
        dict(name="D4_E / real PostgreSQL17 D4-E", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-d4-e"],
             timeout=1800, marker="STAGE6 REAL POSTGRESQL D4-E PASS"),
        dict(name="D4_E / real SILO D4-E", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-d4-e"],
             timeout=1800, marker="STAGE6 REAL SILO D4-E PASS"),
        dict(name="FG / local SQLite and fake S3 F-G", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_fg.py",
             "--junitxml", str(folder / "fg.xml")], timeout=1800, junit=folder / "fg.xml", required=names_fg),
        dict(name="FG / real PostgreSQL17 F-G", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-fg"],
             timeout=1800, marker="STAGE6 REAL POSTGRESQL F-G PASS"),
        dict(name="FG / real SILO F-G", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-fg"],
             timeout=1800, marker="STAGE6 REAL SILO F-G PASS"),
        dict(name="H / local SQLite and fake S3 H", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_h.py",
             "--junitxml", str(folder / "h.xml")], timeout=1800, junit=folder / "h.xml", required=names_h),
        dict(name="H / real PostgreSQL17 H", requires=["dependencies", "docker preflight","H / local SQLite and fake S3 H"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-h"],
             timeout=1800, marker="STAGE6 REAL POSTGRESQL H PASS"),
        dict(name="H / real SILO H", requires=["dependencies", "docker preflight","H / real PostgreSQL17 H"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-h"],
             timeout=1800, marker="STAGE6 REAL SILO H PASS"),
        dict(name="H / real PostgreSQL17 H return", requires=["H / real SILO H"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-h-return"],
             timeout=1800, marker="STAGE6 REAL POSTGRESQL H RETURN PASS"),
        dict(name="H2 / local SQLite H2", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_h2.py",
             "--junitxml", str(folder / "h2.xml")], timeout=1800, junit=folder / "h2.xml", required=names_h2),
        dict(name="H2 / real PostgreSQL17 H2", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-h2"],
             timeout=1800, marker="STAGE6 REAL POSTGRESQL H2 PASS"),
        dict(name="H2 / real SILO H2", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-h2"],
             timeout=1800, marker="STAGE6 REAL SILO H2 PASS"),
        dict(name="H22 / local SQLite H22", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "backend/tests/integration/test_stage6_h22.py",
             "backend/tests/unit/test_sql_schema_portability.py",
             "backend/tests/unit/test_frozen_initial_migration.py",
             "backend/tests/integration/test_stage6_h2.py",
             "backend/tests/integration/test_annotation_migration.py",
             "--junitxml", str(folder / "h22.xml")], timeout=1800, junit=folder / "h22.xml", required=names_h22),
        dict(name="H22 / real PostgreSQL17 H22", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_postgres_acceptance.py", "--stage6-h22"],
             timeout=1800, marker="STAGE6 REAL POSTGRESQL H22 PASS"),
        dict(name="H22 / real SILO H22", requires=["dependencies", "docker preflight"],
             command=[py, "scripts/run_stage3_minio_acceptance.py", "--stage6-h22"],
             timeout=1800, marker="STAGE6 REAL SILO H22 PASS"),
        dict(name="IJ / React production build", requires=["dependencies"],
             command=["cmd.exe", "/d", "/c", "scripts\\test_stage3_react.cmd"],
             timeout=600, marker="STAGE 3-F REACT STATIC BUILD PASSED"),
        dict(name="IJ / Qt local transport and UI regression", requires=["dependencies"],
             command=[py, "-m", "pytest", "-q", "-s", "-rs",
             "frontend_2/tests/test_ui.py", "frontend_2/tests/test_assets_api.py",
             "frontend_2/tests/test_api_client.py", "frontend_2/tests/test_qt_runtime.py",
             "--junitxml", str(folder / "ij.xml")], timeout=600, junit=folder / "ij.xml", required=names_ij),
        dict(name="IJ / React SQLite", requires=["IJ / React production build"],
             command=[py, "scripts/run_stage3_react_e2e.py", "--jobs"],
             timeout=600, marker="STAGE 6 REACT SQLITE JOBS E2E PASSED"),
        dict(name="IJ / React PostgreSQL17", requires=["IJ / React production build","docker preflight"],
             command=[py, "scripts/run_stage3_react_provider_e2e.py", "--provider", "postgres", "--jobs"],
             timeout=600, marker="STAGE 6 REACT POSTGRESQL17 JOBS E2E PASSED"),
        dict(name="IJ / React SILO v2", requires=["IJ / React production build","docker preflight"],
             command=[py, "scripts/run_stage3_react_provider_e2e.py", "--provider", "s3", "--jobs"],
             timeout=600, marker="STAGE 6 REACT REAL SILO/S3 JOBS E2E PASSED"),
        dict(name="IJ / PySide6 SQLite", requires=["dependencies","IJ / Qt local transport and UI regression"],
             command=[py, "scripts/run_stage3_qt_provider_e2e.py", "--provider", "sqlite", "--jobs"],
             timeout=600, marker="STAGE 6 PYSIDE6 SQLITE JOBS E2E PASSED"),
        dict(name="IJ / PySide6 PostgreSQL17", requires=["dependencies","docker preflight","IJ / Qt local transport and UI regression"],
             command=[py, "scripts/run_stage3_qt_provider_e2e.py", "--provider", "postgres", "--jobs"],
             timeout=600, marker="STAGE 6 PYSIDE6 POSTGRESQL17 JOBS E2E PASSED"),
        dict(name="IJ / PySide6 SILO v2", requires=["dependencies","docker preflight","IJ / Qt local transport and UI regression"],
             command=[py, "scripts/run_stage3_qt_provider_e2e.py", "--provider", "s3", "--jobs"],
             timeout=600, marker="STAGE 6 PYSIDE6 REAL SILO/S3 JOBS E2E PASSED"),
        dict(name="K SQLite 1000 image export/backup", requires=["dependencies"], command=[py,"-m","pytest","-q","-s","-rs","backend/tests/integration/test_stage6_k.py","--junitxml",str(folder/"k.xml")], timeout=28800, junit=folder/"k.xml", required=["test_stage6_k_sqlite"]),
        dict(name="K PostgreSQL 1000 image export/backup", requires=["dependencies","docker preflight"], command=[py,"scripts/run_stage3_postgres_acceptance.py","--stage6-k"], timeout=28800, marker="STAGE6 REAL POSTGRESQL K PASS"),
        dict(name="K SILO v2 1000 image export/backup", requires=["dependencies","docker preflight"], command=[py,"scripts/run_stage3_minio_acceptance.py","--stage6-k"], timeout=28800, marker="STAGE6 REAL SILO K PASS"),
        dict(name="Git history audit",command=[py,"scripts/audit_git_history.py"],timeout=600),
    ]
    names=[g["name"] for g in groups]
    if len(names)!=EXPECTED or len(names)!=len(set(names)):
        raise RuntimeError("Final matrix count or name mismatch")
    seen=set()
    for group in groups:
        if not set(group.get("requires",[]))<=seen:
            raise RuntimeError("Final matrix dependency order invalid")
        seen.add(group["name"])
    return groups


def main():
    if sys.argv[1:] not in ([], ["--master"]):
        print("Stage6 FULL supports only --master or default stage6; no partial, skip or resume modes")
        return 2
    branch = "master" if sys.argv[1:] else "stage6"
    directory=make_log_dir()
    env={**os.environ,"PYTHONNOUSERSITE":"1","PYTHONUNBUFFERED":"1",
         "PYTHONIOENCODING":"utf-8","QT_QPA_PLATFORM":"offscreen"}
    for key in list(env):
        if key.startswith(("IDM_STAGE2_PG_","IDM_STAGE3_MINIO_","IDM_TEST_POSTGRES_")) or key in (
            "PYTEST_ADDOPTS","IDM_STAGE6_H_TRANSFER_DIR","IDM_STAGE6_K_WORKLOAD"):
            env.pop(key)
    log=Log(directory/"stage6_full.log",os.environ)
    summary={"gate":"6-K","expected_groups":EXPECTED,"start_utc":utc(),
             "sha":None,"branch":branch,"groups":{},"passed":False}
    print("Full redacted log:",directory/"stage6_full.log",flush=True)
    try:
        summary["environment"]=environment_facts()
        sha=guarded_sha(ROOT,branch=branch)
        summary["sha"]=sha
        log.write("STAGE6 FULL SHA="+sha)
        with tempfile.TemporaryDirectory(prefix="idm-stage6-h-transfer-",dir=directory) as transfer, \
             tempfile.TemporaryDirectory(prefix="idm-stage6-full-junit-",dir=directory) as reports:
            groups=plan(sys.executable,Path(reports))
            names_by_command={tuple(g["command"]):g["name"] for g in groups}
            if len(names_by_command)!=EXPECTED:
                raise RuntimeError("Duplicate final matrix command")
            def execute(command,logger,*,env,cwd,timeout,marker=None):
                guarded_sha(ROOT,sha,branch=branch)
                name=names_by_command[tuple(command)]
                child=dict(env)
                if name.startswith("H / "):
                    child["IDM_STAGE6_H_TRANSFER_DIR"]=transfer
                if name.startswith("K "):
                    child["IDM_STAGE6_K_WORKLOAD"]="1"
                result=run_command(command,logger,env=child,cwd=cwd,timeout=timeout,marker=marker)
                guarded_sha(ROOT,sha,branch=branch)
                return result
            # Persist each completed group's result even if a subsequent
            # group raises a SHA/cleanup guard or the owner interrupts.
            for group in groups:
                if any(not summary["groups"].get(dep,{}).get("passed") for dep in group.get("requires",[])):
                    summary["groups"][group["name"]]={"passed":False,"blocked":True}
                    log.write("[GATE BLOCKED] "+group["name"])
                else:
                    isolated={**group,"requires":[]}
                    summary["groups"].update(run_groups([isolated],log,env=env,cwd=ROOT,execute=execute))
                write_summary(directory/"progress.json",summary)
        guarded_sha(ROOT,sha,branch=branch)
        summary["verified_sha"]=sha
        passed=sum(g["passed"] for g in summary["groups"].values())
        summary["passed"]=passed==EXPECTED
        log.write(f"STAGE6 FULL GROUPS PASS={passed} FAIL_OR_BLOCKED={EXPECTED-passed} EXPECTED={EXPECTED}")
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError,KeyboardInterrupt) as exc:
        log.write("STAGE6 FULL FAIL - "+type(exc).__name__)
        if isinstance(exc,RuntimeError):
            log.write(str(exc))
    finally:
        summary["finish_utc"]=utc()
        write_summary(directory/"summary.json",summary)
        log.write("STAGE6 FULL GATE PASS - OWNER LOG REVIEW REQUIRED" if summary["passed"] else "STAGE6 FULL GATE FAIL")
        log.write("LOG DIRECTORY="+str(directory))
        log.write("REQUIRED FILES: "+str(directory/"stage6_full.log")+" ; "+str(directory/"summary.json"))
        log.close()
    return 0 if summary["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
