@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [Frontend] Missing .venv Python. Run scripts\setup_windows.ps1 first.
  exit /b 1
)
".venv\Scripts\python.exe" scripts\run_frontend.py
exit /b %ERRORLEVEL%
