@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (echo Run scripts\setup_windows.ps1 first & exit /b 1)
rem Run from project root so relative SQLite URLs resolve as in managed FastAPI.
set "PYTHONPATH=%CD%\backend"
".venv\Scripts\python.exe" -m app.cli seed %*
exit /b %errorlevel%
