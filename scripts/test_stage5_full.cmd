@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if not "%~1"=="" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
set "PYTHONUNBUFFERED=1"
set "QT_QPA_PLATFORM=offscreen"
set "BRANCH="
set "START_SHA="
set "END_SHA="
set "REMOTE_SHA="
for /f "delims=" %%B in ('git branch --show-current') do set "BRANCH=%%B"
if not "!BRANCH!"=="stage5" (
  echo STAGE5 FULL FAIL - stage5 branch required
  exit /b 1
)
for /f "delims=" %%H in ('git rev-parse HEAD') do set "START_SHA=%%H"
if not defined START_SHA exit /b 1
for /f "delims=" %%H in ('git rev-parse --verify refs/remotes/origin/stage5') do set "REMOTE_SHA=%%H"
if not "!START_SHA!"=="!REMOTE_SHA!" (
  echo STAGE5 FULL FAIL - sync stage5 with origin/stage5 before starting
  exit /b 1
)
echo STAGE5 FULL SHA=!START_SHA!
git diff --check origin/master...HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo STAGE5 FULL FAIL - dirty worktree
  exit /b 1
)
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1
where node >nul 2>nul
if errorlevel 1 exit /b 1
where npm >nul 2>nul
if errorlevel 1 exit /b 1
if not exist "frontend\node_modules\@playwright\test" (
  echo STAGE5 FULL FAIL - frontend dependencies missing
  exit /b 1
)
set /a PASSED=0,FAILED=0
rem One mandatory fresh run. No historical evidence, resume, smoke or skip mode.
call :python "01 Stage5 focused backend incl. seed, security and migrations" scripts\run_stage5_local_gate.py
call :python "02 Real PostgreSQL17 complete Stage5 provider gate" scripts\run_stage3_postgres_acceptance.py --stage5-datasets
call :python "03 Real SILO complete Stage5 provider gate and corruption recovery" scripts\run_stage3_minio_acceptance.py --stage5-datasets
call :python "04 Real SILO publication TCP faults - 8 cases" scripts\run_stage5_s3_faults.py
call :python "05 SQLite 1000 Asset load and restart" scripts\run_stage5_dataset_load.py --provider sqlite --full
call :python "06 PostgreSQL17 1000 Asset load and restart" scripts\run_stage5_dataset_load.py --provider postgres --full
call :python "07 SILO 1000 Asset load and restart" scripts\run_stage5_dataset_load.py --provider s3 --full
call :python "08 SQLite 10000/10001 capacity and restart" scripts\run_stage5_dataset_load.py --provider sqlite --capacity
call :python "09 PostgreSQL17 10000/10001 capacity and restart" scripts\run_stage5_dataset_load.py --provider postgres --capacity
call :python "10 SILO 10000/10001 capacity, real journal limit and restart" scripts\run_stage5_dataset_load.py --provider s3 --capacity
call :group "11 Full Stage0-4 regression including real Compose seed matrix" scripts\test_stage4_final.cmd --full
call :group "12 React Stage5 all providers and reload" scripts\test_stage5_react.cmd
call :group "13 PySide6 Stage5 all providers and fresh MainWindow" scripts\test_stage5_qt.cmd
echo [STAGE5 FULL] START 14 Git audit and same SHA
git diff --check origin/master...HEAD
if errorlevel 1 goto gitfail
".venv\Scripts\python.exe" scripts\audit_git_history.py
if errorlevel 1 goto gitfail
for /f "delims=" %%G in ('git status --porcelain') do goto gitfail
for /f "delims=" %%H in ('git rev-parse HEAD') do set "END_SHA=%%H"
if not "!START_SHA!"=="!END_SHA!" goto gitfail
for /f "delims=" %%B in ('git branch --show-current') do set "BRANCH=%%B"
if not "!BRANCH!"=="stage5" goto gitfail
echo STAGE5 FULL VERIFIED SHA=!END_SHA!
set /a PASSED+=1
goto finish
:gitfail
set /a FAILED+=1
:finish
echo STAGE5 FULL GROUPS PASS=!PASSED! FAIL=!FAILED! EXPECTED=14
echo Fresh full Stage5 development-host evidence only. TARGET and CI/CD NOT CERTIFIED.
if not "!FAILED!"=="0" exit /b 1
if not "!PASSED!"=="14" exit /b 1
echo STAGE5 FULL ATTESTATION TESTS PASS - OWNER LOG REVIEW REQUIRED
exit /b 0

:python
echo [STAGE5 FULL] START %~1
".venv\Scripts\python.exe" %2 %3 %4 %5 %6
if errorlevel 1 (
  set /a FAILED+=1
  echo [STAGE5 FULL] FAIL %~1
) else (
  set /a PASSED+=1
  echo [STAGE5 FULL] PASS %~1
)
exit /b 0

:group
echo [STAGE5 FULL] START %~1
call "%~2" %3
if errorlevel 1 (
  set /a FAILED+=1
  echo [STAGE5 FULL] FAIL %~1
) else (
  set /a PASSED+=1
  echo [STAGE5 FULL] PASS %~1
)
exit /b 0
