@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if not "%~1"=="" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
for /f "delims=" %%B in ('git branch --show-current') do set "BRANCH=%%B"
if not "!BRANCH!"=="stage5" (
  echo STAGE5 CLOSEOUT FAIL - stage5 branch required
  exit /b 1
)
for /f "delims=" %%H in ('git rev-parse HEAD') do set "START_SHA=%%H"
if not defined START_SHA exit /b 1
echo STAGE5 CLOSEOUT SHA=!START_SHA!
git diff --check origin/master...HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo STAGE5 CLOSEOUT FAIL - dirty worktree
  exit /b 1
)
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1
set /a PASSED=0,FAILED=0
call :python "01 Local focused backend and closeout" scripts\run_stage5_local_gate.py
call :python "02 PostgreSQL17 mandatory Stage5 provider node" scripts\run_stage3_postgres_acceptance.py --stage5-datasets
call :python "03 SILO mandatory Stage5 provider node" scripts\run_stage3_minio_acceptance.py --stage5-datasets
call :python "04 Physical SILO publication pre/post-commit TCP" scripts\run_stage5_s3_faults.py
for %%P in (sqlite postgres s3) do (
  call :python "Dataset load %%P - 1000 real Assets" scripts\run_stage5_dataset_load.py --provider %%P --full
)
echo [STAGE5 CLOSEOUT] START 08 Git audit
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
echo STAGE5 CLOSEOUT GROUPS PASS=!PASSED! FAIL=!FAILED! EXPECTED=8
echo This packet is NOT full Stage5 acceptance. Capacity, remaining fault/security coverage and final regression remain open.
if not "!FAILED!"=="0" exit /b 1
if not "!PASSED!"=="8" exit /b 1
echo STAGE5 CLOSEOUT PACKET PASS - FINAL ATTESTATION PENDING
exit /b 0

:python
echo [STAGE5 CLOSEOUT] START %~1
".venv\Scripts\python.exe" %2 %3 %4 %5 %6
if errorlevel 1 (
  set /a FAILED+=1
  echo [STAGE5 CLOSEOUT] FAIL %~1
) else (
  set /a PASSED+=1
  echo [STAGE5 CLOSEOUT] PASS %~1
)
exit /b 0
