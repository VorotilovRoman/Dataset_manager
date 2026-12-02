@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-H PROVIDER FAIL] Local .venv is missing.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_h_provider_load_runner.py -v
if errorlevel 1 exit /b 1
if not exist "scripts\run_stage3_h_provider_load.py" (
  echo [STAGE3-H PROVIDER FAIL] Python provider load runner file is missing.
  exit /b 1
)
if /I "%~1"=="--full" (
  ".venv\Scripts\python.exe" scripts\run_stage3_h_provider_load.py --provider postgres --full
) else (
  ".venv\Scripts\python.exe" scripts\run_stage3_h_provider_load.py --provider postgres
)
if errorlevel 1 exit /b 1
exit /b 0
