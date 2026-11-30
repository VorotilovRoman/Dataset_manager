@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-H LARGE FAIL] Local .venv is missing.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_h_large_upload_runner.py -v
if errorlevel 1 exit /b 1
if /I "%~1"=="--full" (
  echo [STAGE3-H LARGE] Explicit 128MiB boundary upload stress...
  ".venv\Scripts\python.exe" scripts\run_stage3_large_upload.py --full
) else (
  echo [STAGE3-H LARGE] Isolated 4MiB smoke, NOT a 128MiB test...
  ".venv\Scripts\python.exe" scripts\run_stage3_large_upload.py
)
if errorlevel 1 exit /b 1
exit /b 0
