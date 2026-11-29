@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Missing local .venv. Run scripts\setup_windows.ps1 first.
  exit /b 1
)
rem Four REAL provider-specific runs of the SAME Asset HTTP parity scenario:
rem disposable SQLite, fake S3, disposable PG17, disposable SILO.
rem No existing database, bucket, named volume or Compose project is changed.
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
echo [STAGE3 PARITY] SQLite and in-memory S3 common REST acceptance...
".venv\Scripts\python.exe" -m pytest backend\tests\integration\test_asset_rest_parity.py -v -s
if errorlevel 1 exit /b 1
echo [STAGE3 PARITY] Dedicated isolated PostgreSQL17 acceptance...
call scripts\test_stage3_postgres.cmd
if errorlevel 1 exit /b 1
echo [STAGE3 PARITY] Dedicated isolated real S3/SILO acceptance...
call scripts\test_stage3_minio.cmd
if errorlevel 1 exit /b 1
echo STAGE 3 ASSET REST FOUR-PROVIDER PARITY PASSED
exit /b 0
