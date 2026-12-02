@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
rem Full is the existing nine-group regression with new closeout tests.
rem Local is optional fast diagnosis; no live provider acceptance.
if /i "%~1"=="--full" goto full
if /i "%~1"=="--local" goto local
if not "%~1"=="" (
  echo Usage: %~nx0 [--full ^| --local]
  exit /b 2
)
:full
git diff --check origin/master...HEAD
if errorlevel 1 exit /b 1
call scripts\test_stage3_final.cmd
exit /b %ERRORLEVEL%

:local
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend/tests/integration/test_stage3_closeout.py backend/tests/integration/test_asset_rest_parity.py backend/tests/integration/test_s3_asset_api.py backend/tests/integration/test_asset_api.py -q
if errorlevel 1 exit /b 1
call scripts\test_qt_stability.cmd
if errorlevel 1 exit /b 1
call scripts\test_stage3_react.cmd
if errorlevel 1 exit /b 1
echo STAGE 3 CLOSEOUT LOCAL PASS - not full provider acceptance
exit /b 0
