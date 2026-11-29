@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [Reset] Missing Python venv. Run scripts\setup_windows.ps1
  exit /b 1
)
".venv\Scripts\python.exe" scripts\reset_local_storage.py %*
exit /b %ERRORLEVEL%
