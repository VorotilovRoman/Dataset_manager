@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if /i not "%~1"=="--full" if not "%~1"=="" exit /b 2
if not "%~2"=="" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
git rev-parse HEAD
if errorlevel 1 exit /b 1
git diff --check origin/master...HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo STAGE4 FINAL FAIL - dirty worktree
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1
set /a PASSED=0,FAILED=0
echo [STAGE4 FINAL] Group 1: Stage4 focused regression with extended physical TCP
call scripts\test_stage4_closeout.cmd
if errorlevel 1 (set /a FAILED+=1) else (set /a PASSED+=1)
echo [STAGE4 FINAL] Group 2: Nine baseline regression groups including annotated loads
call scripts\test_stage3_final.cmd --stage4-annotations
if errorlevel 1 (set /a FAILED+=1) else (set /a PASSED+=1)
echo [STAGE4 FINAL] Group 3: Git integrity and clean exit
git diff --check origin/master...HEAD
if errorlevel 1 goto gitfail
".venv\Scripts\python.exe" scripts\audit_git_history.py
if errorlevel 1 goto gitfail
for /f "delims=" %%G in ('git status --porcelain') do goto gitfail
set /a PASSED+=1
goto finish
:gitfail
set /a FAILED+=1
:finish
echo STAGE4 FINAL GROUPS PASS=!PASSED! FAIL=!FAILED! EXPECTED=3
echo TARGET and CI/CD remain Stage 6.5. This is observed-host regression evidence.
if not "!FAILED!"=="0" exit /b 1
if not "!PASSED!"=="3" exit /b 1
echo STAGE 0-4 DEVELOPMENT-HOST REGRESSION GATE PASS
exit /b 0
