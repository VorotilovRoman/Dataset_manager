@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-H PG NFR05 FAIL] Local .venv is missing.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_h_postgres_large_runner.py -v
if errorlevel 1 exit /b 1
if not exist "scripts\run_stage3_h_postgres_large.py" (
  echo [STAGE3-H PG NFR05 FAIL] Python runner script missing.
  exit /b 1
)
if /I "%~1"=="--full" (
  echo [STAGE3-H PG NFR05] Explicit 128MiB full upload on disposable PG17...
  ".venv\Scripts\python.exe" scripts\run_stage3_h_postgres_large.py --full
) else (
  echo [STAGE3-H PG NFR05] Default 4MiB isolated PostgreSQL17 smoke...
  ".venv\Scripts\python.exe" scripts\run_stage3_h_postgres_large.py
)
if errorlevel 1 exit /b 1
rem Independent PostgreSQL17 transactional audit-failure rollback regression.
rem It starts another own disposable PG17 container and never touches the load DB.
call scripts\test_stage3_postgres.cmd
if errorlevel 1 exit /b 1
exit /b 0
