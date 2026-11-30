@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3 QT FAIL] Missing local .venv. Run scripts\setup_windows.ps1.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
echo [STAGE3 QT] Real local HTTP Asset transport tests...
".venv\Scripts\python.exe" -m unittest discover -s frontend_2\tests -p "test_assets_api.py" -v
if errorlevel 1 exit /b 1
echo [STAGE3 QT] Offscreen PySide6 gallery and MainWindow navigation...
set "QT_QPA_PLATFORM=offscreen"
".venv\Scripts\python.exe" -m unittest discover -s frontend_2\tests -p "test_gallery_ui.py" -v
if errorlevel 1 exit /b 1
echo [STAGE3 QT] All existing PySide6 regression and app smoke...
call scripts\test_frontend_2.cmd
if errorlevel 1 exit /b 1
echo STAGE 3-G PYSIDE6 GALLERY LOCAL ACCEPTANCE PASSED
exit /b 0
