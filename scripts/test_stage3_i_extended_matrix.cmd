@echo off
setlocal EnableExtensions
cd /d "%~dp0.."

rem Stage 3-I batch: real TCP faults, native Qt, React/Chromium and backend.
rem --full additionally opts into independent 128MiB SQLite/PG17/SILO and
rem 16MiB 8-client HTTP-stress runners; all use disposable resources.
rem --local runs SQLite TCP, Qt unit, SQLite React browser and backend WITHOUT Docker.
rem Never touches an existing Compose stack, working DB, named volume or S3 bucket.
if /I not "%~1"=="" if /I not "%~1"=="--full" if /I not "%~1"=="--local" (
  echo [STAGE3-I MATRIX FAIL] Usage: %~nx0 [--full ^| --local]
  exit /b 2
)
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I MATRIX FAIL] Missing local .venv.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
echo [STAGE3-I MATRIX] Exact tested commit:
git rev-parse HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo [STAGE3-I MATRIX FAIL] Dirty Git worktree, no reproducible acceptance.
  exit /b 1
)

if /I "%~1"=="--local" goto local_matrix

echo [STAGE3-I MATRIX] Checking Docker Linux Engine without cmd pipes...
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 (
  echo [STAGE3-I MATRIX FAIL] Docker prerequisite not ready; no provider E2E ran.
  echo [STAGE3-I MATRIX] You can still run the independent --local regression.
  exit /b 1
)

echo [STAGE3-I MATRIX] Preflight: targeted local HTTP cancellation tests
".venv\Scripts\python.exe" -m pytest frontend_2\tests\test_assets_api.py -q
if errorlevel 1 exit /b 1
echo [STAGE3-I MATRIX] 1/4: real TCP fault / lost reply / concurrent dedup, 3 providers
call scripts\test_stage3_tcp_abort_three_providers.cmd
if errorlevel 1 exit /b 1

echo [STAGE3-I MATRIX] 2/4: native PySide6 live gallery, 3 providers
call scripts\test_stage3_qt_three_providers.cmd
if errorlevel 1 exit /b 1

echo [STAGE3-I MATRIX] 3/4: React Chromium live gallery, 3 providers
call scripts\test_stage3_react_three_providers.cmd
if errorlevel 1 exit /b 1

echo [STAGE3-I MATRIX] 4/4: backend regression
call scripts\test_backend.cmd
if errorlevel 1 exit /b 1
echo STAGE 3-I EXTENDED THREE-PROVIDER FUNCTIONAL REGRESSION PASSED

if /I "%~1"=="--full" (
  echo [STAGE3-I MATRIX] --full: 16MiB 8-client HTTP fault/stress...
  call scripts\test_stage3_h_http_faults.cmd --full
  if errorlevel 1 exit /b 1
  echo [STAGE3-I MATRIX] --full: 128MiB SQLite boundary...
  call scripts\test_stage3_h_large_upload.cmd --full
  if errorlevel 1 exit /b 1
  echo [STAGE3-I MATRIX] --full: 128MiB PostgreSQL17 boundary/rollback...
  call scripts\test_stage3_h_postgres_large.cmd --full
  if errorlevel 1 exit /b 1
  echo [STAGE3-I MATRIX] --full: 128MiB SILO/S3 boundary/fault tests...
  call scripts\test_stage3_h_s3_large.cmd --full
  if errorlevel 1 exit /b 1
  echo STAGE 3-I EXTENDED FULL EXISTING NFR05 BOUNDARY MATRIX PASSED
  echo [STAGE3-I MATRIX] This does NOT certify concurrent 128MiB on 4vCPU/8GiB/SSD.
)
exit /b 0

:local_matrix
echo [STAGE3-I MATRIX] Docker-free local suite only; PostgreSQL/SILO NOT CHECKED.
echo [STAGE3-I MATRIX] Preflight: targeted local HTTP cancellation tests
".venv\Scripts\python.exe" -m pytest frontend_2\tests\test_assets_api.py -q
if errorlevel 1 exit /b 1
echo [STAGE3-I MATRIX] 1/4: SQLite real TCP fault/commit reconciliation
call scripts\test_stage3_tcp_abort_sqlite.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I MATRIX] 2/4: PySide6 local HTTP/Qt tests
call scripts\test_stage3_qt.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I MATRIX] 3/4: React SQLite isolated Chromium E2E
call scripts\test_stage3_react_browser.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I MATRIX] 4/4: backend regression
call scripts\test_backend.cmd
if errorlevel 1 exit /b 1
echo STAGE 3-I DOCKER-FREE SQLITE-ONLY REGRESSION PASSED
echo [STAGE3-I MATRIX] PG17/SILO and full NFR NOT RUN; no full acceptance claim.
exit /b 0
