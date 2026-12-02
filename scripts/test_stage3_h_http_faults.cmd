@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-H TCP FAIL] Local .venv is missing.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_h_http_faults_runner.py -v
if errorlevel 1 exit /b 1
if /I "%~1"=="--full" (
  echo [STAGE3-H TCP] Explicit 16 MiB, eight HTTP clients...
  ".venv\Scripts\python.exe" scripts\run_stage3_http_faults.py --full
) else (
  echo [STAGE3-H TCP] Disposable 4 MiB, four HTTP client smoke...
  ".venv\Scripts\python.exe" scripts\run_stage3_http_faults.py
)
if errorlevel 1 exit /b 1
exit /b 0
