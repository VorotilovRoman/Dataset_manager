@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if not "%~1"=="" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
for /f "delims=" %%B in ('git branch --show-current') do set "BRANCH=%%B"
if not "!BRANCH!"=="stage5" (
  echo STAGE5 CAPACITY FAIL - stage5 branch required
  exit /b 1
)
for /f "delims=" %%H in ('git rev-parse HEAD') do set "START_SHA=%%H"
if not defined START_SHA exit /b 1
echo STAGE5 CAPACITY SHA=!START_SHA!
git diff --check origin/master...HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo STAGE5 CAPACITY FAIL - dirty worktree
  exit /b 1
)
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1
set /a PASSED=0,FAILED=0
for %%P in (sqlite postgres s3) do (
  call :python "Capacity %%P - 10000 valid items and 10001 rejection" scripts\run_stage5_dataset_load.py --provider %%P --capacity
)
echo [STAGE5 CAPACITY] START 04 Git audit
git diff --check origin/master...HEAD
if errorlevel 1 goto gitfail
".venv\Scripts\python.exe" scripts\audit_git_history.py
if errorlevel 1 goto gitfail
for /f "delims=" %%G in ('git status --porcelain') do goto gitfail
for /f "delims=" %%H in ('git rev-parse HEAD') do set "END_SHA=%%H"
if not "!START_SHA!"=="!END_SHA!" goto gitfail
set /a PASSED+=1
goto finish
:gitfail
set /a FAILED+=1
:finish
echo STAGE5 CAPACITY GROUPS PASS=!PASSED! FAIL=!FAILED! EXPECTED=4
echo This packet is NOT full Stage5 acceptance. Remaining security/corruption, GUI restart and final regression remain open.
if not "!FAILED!"=="0" exit /b 1
if not "!PASSED!"=="4" exit /b 1
echo STAGE5 CAPACITY PACKET PASS - FINAL ATTESTATION PENDING
exit /b 0

:python
echo [STAGE5 CAPACITY] START %~1
".venv\Scripts\python.exe" %2 %3 %4 %5 %6
if errorlevel 1 (
  set /a FAILED+=1
  echo [STAGE5 CAPACITY] FAIL %~1
) else (
  set /a PASSED+=1
  echo [STAGE5 CAPACITY] PASS %~1
)
exit /b 0
