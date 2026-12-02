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
  echo STAGE4 CLOSEOUT FAIL - dirty worktree
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
set /a passed=0,failed=0
call :group "01 Backend parity, cross-operation races, JSON and SQL budgets" scripts\test_stage4_backend.cmd
call :group "02 Both GUIs on three providers" scripts\test_stage4_gui.cmd
echo START 03 Physical S3 annotation TCP faults
".venv\Scripts\python.exe" -m scripts.run_stage4_s3_faults
if errorlevel 1 (set /a failed+=1) else (set /a passed+=1)
call :group "04 Qt native stability" scripts\test_qt_stability.cmd --full
echo STAGE4 CLOSEOUT GROUPS PASS=!passed! FAIL=!failed! EXPECTED=4
echo Scope: focused closeout packet; full Stage0-4 regression and annotated load remain separate.
if not "!failed!"=="0" exit /b 1
if not "!passed!"=="4" exit /b 1
echo STAGE4 FOCUSED CLOSEOUT GATE PASS
exit /b 0

:group
echo START %~1
call "%~2" %3
if errorlevel 1 (set /a failed+=1) else (set /a passed+=1)
exit /b 0
