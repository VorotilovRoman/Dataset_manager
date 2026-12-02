@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Missing local .venv. Run scripts\setup_windows.ps1 first.
  exit /b 1
)
rem Create a disposable pgsty/SILO container: random loopback-only port,
rem no named volume, never touches the developer's Compose/buckets/DB.
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_minio_runner.py -v
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\run_stage3_minio_acceptance.py
exit /b %ERRORLEVEL%
