@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Missing local .venv. Run scripts\setup_windows.ps1 first.
  exit /b 1
)
rem Stage 3 Asset REST integration for SQLite and in-memory S3.
rem PostgreSQL HTTP and real MinIO acceptance run separately.
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\integration\test_asset_api.py backend\tests\integration\test_asset_batch_api.py backend\tests\integration\test_asset_catalog_api.py backend\tests\integration\test_s3_asset_api.py backend\tests\integration\test_asset_rest_parity.py -v -s
exit /b %ERRORLEVEL%
