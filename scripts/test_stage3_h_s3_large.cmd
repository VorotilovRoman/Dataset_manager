@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-H S3 NFR05 FAIL] Local .venv is missing.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_h_s3_large_runner.py -v
if errorlevel 1 exit /b 1
if not exist "scripts\run_stage3_h_s3_large.py" (
  echo [STAGE3-H S3 NFR05 FAIL] Python runner file is missing.
  exit /b 1
)
if /I "%~1"=="--full" (
  echo [STAGE3-H S3 NFR05] 128MiB on disposable SILO/S3...
  ".venv\Scripts\python.exe" scripts\run_stage3_h_s3_large.py --full
) else (
  echo [STAGE3-H S3 NFR05] Disposable 4MiB SILO/S3 smoke...
  ".venv\Scripts\python.exe" scripts\run_stage3_h_s3_large.py
)
if errorlevel 1 exit /b 1
rem Independent live SILO network-fault injection/recovery unit+API tests.
rem Uses a separate disposable SILO, never modifies the load container.
call scripts\test_stage3_minio.cmd
if errorlevel 1 exit /b 1
exit /b 0
