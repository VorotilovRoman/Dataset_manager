@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I TCP FAIL] Missing local Python venv.
  exit /b 1
)
if not exist "scripts\run_stage3_tcp_abort_provider.py" (
  echo [STAGE3-I TCP FAIL] Missing provider runner.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_tcp_abort_runner.py backend\tests\unit\test_stage3_tcp_abort_provider.py -v
if errorlevel 1 exit /b 1
rem First the previously accepted real TCP SQLite gate on a fresh database.
".venv\Scripts\python.exe" -m scripts.run_stage3_tcp_abort_sqlite
if errorlevel 1 exit /b 1
rem Each of these creates a NEW --rm provider container, never existing Compose.
".venv\Scripts\python.exe" -m scripts.run_stage3_tcp_abort_provider --provider postgres
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m scripts.run_stage3_tcp_abort_provider --provider s3
if errorlevel 1 exit /b 1
echo STAGE 3-I REAL TCP THREE-PROVIDER FAULT AND COMMIT RECONCILIATION PASSED
exit /b 0
