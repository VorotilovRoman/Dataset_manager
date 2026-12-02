@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if not "%~1"=="" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
git rev-parse HEAD
if errorlevel 1 exit /b 1
git diff --check origin/master...HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo STAGE4 RESIDUAL FAIL - dirty worktree
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
set /a passed=0,failed=0
echo START 01 SQL rollback phases, actual S3 corruption and reverse recovery gates
call scripts\test_stage4_backend.cmd
if errorlevel 1 (set /a failed+=1) else (set /a passed+=1)
echo START 02 Six live editor provider cases at device scale 1.25
set "IDM_STAGE4_VERIFY_SCALE=1"
set "QT_SCALE_FACTOR=1.25"
call scripts\test_stage4_gui.cmd
if errorlevel 1 (set /a failed+=1) else (set /a passed+=1)
set "IDM_STAGE4_VERIFY_SCALE="
set "QT_SCALE_FACTOR="
echo START 03 Git and clean working tree
".venv\Scripts\python.exe" scripts\audit_git_history.py
if errorlevel 1 goto gitfail
git diff --check origin/master...HEAD
if errorlevel 1 goto gitfail
for /f "delims=" %%G in ('git status --porcelain') do goto gitfail
set /a passed+=1
goto finish
:gitfail
set /a failed+=1
:finish
echo STAGE4 RESIDUAL GROUPS PASS=!passed! FAIL=!failed! EXPECTED=3
if not "!failed!"=="0" exit /b 1
if not "!passed!"=="3" exit /b 1
echo STAGE4 RESIDUAL VERIFICATION GATE PASS
exit /b 0
