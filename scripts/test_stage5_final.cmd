@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if not "%~1"=="" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
for /f "delims=" %%B in ('git branch --show-current') do set "BRANCH=%%B"
if not "!BRANCH!"=="stage5" (
  echo STAGE5 FINAL FAIL - stage5 branch required
  exit /b 1
)
for /f "delims=" %%H in ('git rev-parse HEAD') do set "START_SHA=%%H"
if not defined START_SHA exit /b 1
echo STAGE5 FINAL SHA=!START_SHA!
git diff --check origin/master...HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo STAGE5 FINAL FAIL - dirty worktree
  exit /b 1
)
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1
set /a PASSED=0,FAILED=0
call :python "01 Stage5 focused backend with security" scripts\run_stage5_local_gate.py
call :python "02 Real PG17 dataset regression and security" scripts\run_stage3_postgres_acceptance.py --stage5-datasets
call :python "03 Real SILO dataset regression and corrupt document recovery" scripts\run_stage3_minio_acceptance.py --stage5-datasets
call :group "04 Stage0-4 full development-host regression" scripts\test_stage4_final.cmd --full
call :group "05 Stage5 React all providers and browser reload" scripts\test_stage5_react.cmd
call :group "06 Stage5 Qt all providers and fresh MainWindow" scripts\test_stage5_qt.cmd
echo [STAGE5 FINAL] START 07 Git audit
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
echo STAGE5 FINAL GROUPS PASS=!PASSED! FAIL=!FAILED! EXPECTED=7
echo Prior physical TCP and load/capacity evidence is separate; no rerun on unchanged production code. TARGET and CI/CD NOT CERTIFIED.
if not "!FAILED!"=="0" exit /b 1
if not "!PASSED!"=="7" exit /b 1
echo STAGE5 FINAL REGRESSION PASS - OWNER LOG REVIEW AND ACCEPTANCE PENDING
exit /b 0

:python
echo [STAGE5 FINAL] START %~1
".venv\Scripts\python.exe" %2 %3 %4 %5 %6
if errorlevel 1 (
  set /a FAILED+=1
  echo [STAGE5 FINAL] FAIL %~1
) else (
  set /a PASSED+=1
  echo [STAGE5 FINAL] PASS %~1
)
exit /b 0

:group
echo [STAGE5 FINAL] START %~1
call "%~2" %3
if errorlevel 1 (
  set /a FAILED+=1
  echo [STAGE5 FINAL] FAIL %~1
) else (
  set /a PASSED+=1
  echo [STAGE5 FINAL] PASS %~1
)
exit /b 0
