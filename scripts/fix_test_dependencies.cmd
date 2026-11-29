@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Missing local .venv. Run scripts\setup_windows.ps1 first.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
rem Reinstall only the affected test packages into the local .venv.
rem Do not uninstall/modify global or Windows Store user-site packages.
".venv\Scripts\python.exe" -m pip install --upgrade --force-reinstall "anyio>=4.15,<5" "httpx2>=2,<3"
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
exit /b %ERRORLEVEL%
