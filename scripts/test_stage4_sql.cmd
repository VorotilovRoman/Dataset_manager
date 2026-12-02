@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not "%~1"=="" if /i not "%~1"=="--local" if /i not "%~1"=="--postgres-only" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
if /i "%~1"=="--postgres-only" goto postgres_only
".venv\Scripts\python.exe" -m pytest backend/tests/unit/test_annotation_domain.py backend/tests/integration/test_annotation_api.py backend/tests/integration/test_annotation_migration.py backend/tests/unit/test_frozen_initial_migration.py backend/tests/contract/test_sql_asset_search_migration.py backend/tests/integration/test_catalog_seed.py backend/tests/unit/test_stage3_postgres_runner.py -q
if errorlevel 1 exit /b 1
if /i "%~1"=="--local" (
  echo STAGE 4 SQL LOCAL PASS - PostgreSQL not checked
  exit /b 0
)
call scripts\test_stage3_postgres.cmd
if errorlevel 1 exit /b 1
call scripts\test_stage3_postgres.cmd --stage4-annotations
if errorlevel 1 exit /b 1
echo STAGE 4 SQL SLICE PASS - not complete Stage 4
exit /b 0

:postgres_only
call scripts\test_stage3_postgres.cmd --stage4-annotations
exit /b %ERRORLEVEL%
