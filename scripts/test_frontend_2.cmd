@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONNOUSERSITE=1"
if not exist ".venv\Scripts\python.exe" (
    echo No .venv found. Run scripts\setup_windows.ps1 first.
    exit /b 1
)
set QT_QPA_PLATFORM=offscreen
".venv\Scripts\python.exe" -m unittest discover -s frontend_2\tests -p "test_*.py" -v
if errorlevel 1 exit /b 1
set QT_QPA_PLATFORM=offscreen
".venv\Scripts\python.exe" -m frontend_2 --smoke-ui
if errorlevel 1 exit /b 1
echo PySide6 frontend tests PASSED.
