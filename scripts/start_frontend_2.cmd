@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo No .venv found. Run scripts\setup_windows.ps1 first.
    exit /b 1
)
".venv\Scripts\python.exe" -m frontend_2
exit /b %errorlevel%
