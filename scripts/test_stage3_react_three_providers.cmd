@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I REACT FAIL] Missing local venv.
  exit /b 1
)
if not exist "scripts\run_stage3_react_provider_e2e.py" (
  echo [STAGE3-I REACT FAIL] Provider runner file is missing.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_react_provider_e2e_runner.py -v
if errorlevel 1 exit /b 1
rem Independent baseline: disposable SQLite React browser E2E.
call scripts\test_stage3_react_browser.cmd
if errorlevel 1 exit /b 1
rem Real Docker-backed provider E2E, isolated 127.0.0.1 and empty storage.
".venv\Scripts\python.exe" scripts\run_stage3_react_provider_e2e.py --provider postgres
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\run_stage3_react_provider_e2e.py --provider s3
if errorlevel 1 exit /b 1
echo STAGE 3-I REACT THREE-PROVIDER ISOLATED BROWSER E2E PASSED
exit /b 0
