@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if not "%~1"=="" if /i not "%~1"=="--local" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
call scripts\test_stage3_react.cmd
if errorlevel 1 exit /b 1
if /i "%~1"=="--local" (
  echo STAGE 5 REACT BUILD PASS - live E2E NOT RUN
  exit /b 0
)
set /a failed=0
".venv\Scripts\python.exe" scripts\run_stage3_react_e2e.py --datasets
if errorlevel 1 set /a failed+=1
for %%p in (postgres s3) do (
  ".venv\Scripts\python.exe" scripts\run_stage3_react_provider_e2e.py --provider %%p --datasets
  if errorlevel 1 set /a failed+=1
)
if not "!failed!"=="0" (
  echo STAGE 5 REACT E2E FAIL - failed provider groups=!failed!
  exit /b 1
)
echo STAGE 5 REACT INITIAL 3/3 PROVIDER GROUPS PASS - residual coverage pending
exit /b 0
