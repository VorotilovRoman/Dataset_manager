@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Missing local .venv. Run scripts\setup_windows.ps1 first.
  exit /b 1
)
rem Stage 3-D autonomous S3 Assets with in-memory S3 fake.
rem This is NOT real MinIO acceptance: no Docker or SQL data touched.
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest ^
  backend\tests\contract\test_s3_asset_repository.py ^
  backend\tests\integration\test_s3_asset_api.py -v -s
exit /b %ERRORLEVEL%
