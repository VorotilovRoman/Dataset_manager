@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I QT FAIL] Python venv missing.
  exit /b 1
)
if not exist "scripts\run_stage3_qt_provider_e2e.py" (
  echo [STAGE3-I QT FAIL] Provider runner missing.
  exit /b 1
)
if not exist "scripts\run_stage3_qt_gui_case.py" (
  echo [STAGE3-I QT FAIL] Native GUI test case missing.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_qt_provider_e2e_runner.py -v
if errorlevel 1 exit /b 1
rem Verify existing Qt HTTP/GUI unit tests without active backend.
call scripts\test_stage3_qt.cmd
if errorlevel 1 exit /b 1
rem True native MainWindow+QThread with real isolated HTTP and stores.
".venv\Scripts\python.exe" scripts\run_stage3_qt_provider_e2e.py --provider sqlite
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\run_stage3_qt_provider_e2e.py --provider postgres
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\run_stage3_qt_provider_e2e.py --provider s3
if errorlevel 1 exit /b 1
echo STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED
exit /b 0
