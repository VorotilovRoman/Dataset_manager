@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
rem New Stage 3-I slice: backend-to-S3 actual mid-Object TCP loss and
rem PG17 concurrent same-SHA dedup/link race. Do not repeat 2x128MiB GUI/NFR.
rem Every provider/port/bucket is a new disposable test-only instance.
if /I not "%~1"=="" if /I not "%~1"=="--full" (
  echo [STAGE3-I STORE TCP+SQL FAIL] Usage: %~nx0 [--full]
  exit /b 2
)
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I STORE TCP+SQL FAIL] Missing local project Python venv
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
echo [STAGE3-I STORE TCP+SQL] Exact tested SHA:
git rev-parse HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo [STAGE3-I STORE TCP+SQL FAIL] Dirty worktree; refusing acceptance
  exit /b 1
)
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
echo [STAGE3-I STORE TCP+SQL] 1/4 isolated S3 TCP, S3 journal and PG race unit tests...
".venv\Scripts\python.exe" -m pytest ^
  backend\tests\unit\test_stage3_i_s3_tcp_proxy.py ^
  backend\tests\unit\test_stage3_i_s3_journal_recovery.py ^
  backend\tests\unit\test_stage3_i_pg_sha_race.py -v
if errorlevel 1 exit /b 1
echo [STAGE3-I STORE TCP+SQL] Checking Docker Linux Engine...
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1
echo [STAGE3-I STORE TCP+SQL] 2/4 real S3 backend-to-store PUT/GET body fault...
if /I "%~1"=="--full" (
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_s3_tcp_live --full
) else (
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_s3_tcp_live
)
if errorlevel 1 exit /b 1
echo [STAGE3-I STORE TCP+SQL] 3/4 PG17 same-SHA/link contention...
if /I "%~1"=="--full" (
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_pg_sha_race --full
) else (
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_pg_sha_race
)
if errorlevel 1 exit /b 1
echo [STAGE3-I STORE TCP+SQL] 4/4 backend full regression...
call scripts\test_backend.cmd
if errorlevel 1 exit /b 1
if /I "%~1"=="--full" (
  echo STAGE 3-I S3 REAL 128MIB STORE TCP AND PG17 8-CLIENT SHA RACE PASSED
) else (
  echo STAGE 3-I S3 REAL STORE TCP AND PG17 SHA RACE SMOKE PASSED
)
echo [STAGE3-I STORE TCP+SQL] 4vCPU/8GiB/SSD still requires separate attestation.
exit /b 0
