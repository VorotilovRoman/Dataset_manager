@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I TCP FAIL] Project Python venv missing.
  exit /b 1
)
if not exist "scripts\run_stage3_tcp_abort_sqlite.py" (
  echo [STAGE3-I TCP FAIL] Isolated TCP runner missing.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_tcp_abort_runner.py -v
if errorlevel 1 exit /b 1
rem Fresh temporary SQLite backend only; never an active developer database.
".venv\Scripts\python.exe" -m scripts.run_stage3_tcp_abort_sqlite
if errorlevel 1 exit /b 1
echo STAGE 3-I SQLITE REAL TCP FAULT GATE PASSED
exit /b 0
