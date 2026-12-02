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
  echo STAGE4 AUDIT FAIL - dirty worktree
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
set /a passed=0,failed=0
echo START 01 Backend provider contracts, migration, display, security
call scripts\test_stage4_backend.cmd
if errorlevel 1 (set /a failed+=1) else (set /a passed+=1)
echo START 02 Both expanded editor E2E matrices
call scripts\test_stage4_gui.cmd
if errorlevel 1 (set /a failed+=1) else (set /a passed+=1)
echo START 03 Full backend regression
".venv\Scripts\python.exe" -m pytest backend/tests -q
if errorlevel 1 (set /a failed+=1) else (set /a passed+=1)
echo START 04 Native Qt process regression
call scripts\test_qt_stability.cmd --full
if errorlevel 1 (set /a failed+=1) else (set /a passed+=1)
echo START 05 Git audit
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
echo STAGE4 AUDIT GROUPS PASS=!passed! FAIL=!failed! EXPECTED=5
if not "!failed!"=="0" exit /b 1
if not "!passed!"=="5" exit /b 1
echo STAGE4 AUDIT COVERAGE GATE PASS
exit /b 0
