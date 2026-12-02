@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-H FAIL] Local .venv is missing.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_h_load_runner.py -v
if errorlevel 1 exit /b 1
if /I "%~1"=="--full" (
  echo [STAGE3-H] Explicit full 1000+ real Asset SQLite load...
  ".venv\Scripts\python.exe" scripts\run_stage3_load.py --full
) else (
  echo [STAGE3-H] Disposable five-Asset smoke; NOT a full NFR test...
  ".venv\Scripts\python.exe" scripts\run_stage3_load.py
)
if errorlevel 1 exit /b 1
exit /b 0
