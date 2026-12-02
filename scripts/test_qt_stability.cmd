@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" -m scripts.run_qt_stability %*
exit /b %ERRORLEVEL%
