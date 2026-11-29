@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Missing local .venv. Run scripts\setup_windows.ps1 first.
  exit /b 1
)
rem Isolate pip and pytest from per-user site-packages. Never modify global packages.
set "PYTHONNOUSERSITE=1"
echo [Repair] Restore the COMPLETE backend and desktop dependency set in local .venv.
echo [Repair] Includes Stage 3 Pillow and python-multipart; no user-site fallback.
rem Do not force-reinstall two packages alone: this leaves required deps missing.
".venv\Scripts\python.exe" -m pip install -r backend\requirements-dev.txt -r frontend_2\requirements.txt
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
exit /b %ERRORLEVEL%
