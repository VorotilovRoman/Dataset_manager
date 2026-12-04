@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not "%~1"=="" if /i not "%~1"=="--local" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend/tests/integration/test_dataset_statistics.py backend/tests/unit/test_dataset_statistics.py backend/tests/integration/test_dataset_publication.py backend/tests/integration/test_dataset_validation.py backend/tests/integration/test_dataset_split.py backend/tests/integration/test_dataset_items.py backend/tests/unit/test_frozen_initial_migration.py backend/tests/unit/test_sql_schema_portability.py backend/tests/contract/test_sql_asset_search_migration.py backend/tests/integration/test_annotation_migration.py backend/tests/unit/test_dataset_domain.py backend/tests/integration/test_dataset_api.py backend/tests/integration/test_dataset_s3.py backend/tests/integration/test_annotation_body_limit.py -q
if errorlevel 1 exit /b 1
if /i "%~1"=="--local" (
  echo STAGE5 STATISTICS LOCAL PASS - real PG and SILO NOT RUN
  exit /b 0
)
call scripts\test_stage3_postgres.cmd --stage5-datasets
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\run_stage3_minio_acceptance.py --stage5-datasets
if errorlevel 1 exit /b 1
echo STAGE5 STATISTICS THREE PROVIDERS GATE PASS
exit /b 0
