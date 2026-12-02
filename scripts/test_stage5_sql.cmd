@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not "%~1"=="" if /i not "%~1"=="--local" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend/tests/unit/test_dataset_domain.py backend/tests/integration/test_dataset_api.py backend/tests/integration/test_annotation_migration.py backend/tests/unit/test_frozen_initial_migration.py backend/tests/unit/test_sql_schema_portability.py backend/tests/contract/test_sql_asset_search_migration.py backend/tests/unit/test_stage3_postgres_runner.py -q
if errorlevel 1 exit /b 1
if /i "%~1"=="--local" (
  echo STAGE5 SQL LOCAL PASS - PostgreSQL NOT RUN
  exit /b 0
)
call scripts\test_stage3_postgres.cmd --stage5-datasets
if errorlevel 1 exit /b 1
echo STAGE5 SQL CATALOG GATE PASS
exit /b 0
