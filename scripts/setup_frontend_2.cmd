@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo No .venv found. Run scripts\setup_windows.ps1 first.
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r frontend_2\requirements.txt
if errorlevel 1 exit /b 1
echo PySide6 frontend is installed. Run scripts\start_frontend_2.cmd
