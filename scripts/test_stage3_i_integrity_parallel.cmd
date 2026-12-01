@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
rem Large Stage 3-I follow-up: SQL negative/rollback, real PG17, S3 contract
rem and real recovery, parallel TIFF uploads/downloads on three providers,
rem then complete backend regression. No duplicate React/PySide6 E2E.
rem Uses only disposable provider containers, never working Compose/volumes.
if /I not "%~1"=="" if /I not "%~1"=="--full" (
  echo [STAGE3-I INTEGRITY FAIL] Usage: %~nx0 [--full]
  exit /b 2
)
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I INTEGRITY FAIL] Project venv missing
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
echo [STAGE3-I INTEGRITY] Exact tested SHA:
git rev-parse HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo [STAGE3-I INTEGRITY FAIL] Dirty git worktree
  exit /b 1
)
echo [STAGE3-I INTEGRITY] Checking isolated Docker Linux Engine...
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1

echo [STAGE3-I INTEGRITY] 1/6 SQLite/SQL Asset negative/rollback contract
call scripts\test_stage3_sql.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I INTEGRITY] 2/6 SQLite-fake S3 fault/replay contract
call scripts\test_stage3_s3.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I INTEGRITY] 3/6 PostgreSQL17 real rollback/integrity
call scripts\test_stage3_postgres.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I INTEGRITY] 4/6 SILO real S3 transport fault + startup recovery
call scripts\test_stage3_minio.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I INTEGRITY] 5/6 Real concurrent distinct TIFF POST/GET and SHA
if /I "%~1"=="--full" (
  call scripts\test_stage3_i_parallel_three_providers.cmd --full
) else (
  call scripts\test_stage3_i_parallel_three_providers.cmd
)
if errorlevel 1 exit /b 1
echo [STAGE3-I INTEGRITY] 6/6 Full backend regression including new guards
call scripts\test_backend.cmd
if errorlevel 1 exit /b 1
if /I "%~1"=="--full" (
  echo STAGE 3-I EXTENDED INTEGRITY AND PARALLEL 128MIB MATRIX PASSED
) else (
  echo STAGE 3-I EXTENDED INTEGRITY AND PARALLEL SMOKE MATRIX PASSED
)
echo [STAGE3-I INTEGRITY] No 4vCPU/8GiB/SSD target certification.
exit /b 0
