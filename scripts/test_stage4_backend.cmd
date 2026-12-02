@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not "%~1"=="" if /i not "%~1"=="--local" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend/tests/unit/test_annotation_domain.py backend/tests/integration/test_annotation_api.py backend/tests/integration/test_annotation_body_limit.py backend/tests/integration/test_annotation_migration.py backend/tests/integration/test_annotation_s3.py backend/tests/integration/test_s3_asset_api.py backend/tests/unit/test_stage3_postgres_runner.py backend/tests/unit/test_stage3_minio_runner.py -q
if errorlevel 1 exit /b 1
if /i "%~1"=="--local" (
  echo STAGE 4 BACKEND LOCAL PASS - real providers not checked
  exit /b 0
)
call scripts\test_stage3_postgres.cmd --stage4-annotations
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\run_stage3_minio_acceptance.py --stage4-annotations
if errorlevel 1 exit /b 1
echo STAGE 4 BACKEND PARITY SLICE PASS - not complete Stage 4
exit /b 0
