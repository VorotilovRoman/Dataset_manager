@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
rem Stage 3-I next P0 batch: truly simultaneous, distinct TIFF originals.
rem A new empty disposable backend/provider is created FOR EACH run.
rem --full explicitly authorizes two concurrent 128 MiB files per provider.
rem Default is a bounded 2 x 4 MiB smoke, NOT NFR-05 certification.
if /I not "%~1"=="" if /I not "%~1"=="--full" (
  echo [STAGE3-I PARALLEL FAIL] Usage: %~nx0 [--full]
  exit /b 2
)
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I PARALLEL FAIL] Missing local project venv.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
echo [STAGE3-I PARALLEL] Current SHA:
git rev-parse HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo [STAGE3-I PARALLEL FAIL] Dirty worktree; acceptance must be reproducible.
  exit /b 1
)
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_i_parallel_nfr.py -v
if errorlevel 1 exit /b 1
echo [STAGE3-I PARALLEL] Verify Docker Linux Engine before PG17/SILO...
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1

if /I "%~1"=="--full" (
  echo [STAGE3-I PARALLEL] Explicit concurrent 2 x 128 MiB mode...
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_parallel_nfr --provider sqlite --full
  if errorlevel 1 exit /b 1
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_parallel_nfr --provider postgres --full
  if errorlevel 1 exit /b 1
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_parallel_nfr --provider s3 --full
  if errorlevel 1 exit /b 1
  echo STAGE 3-I THREE-PROVIDER PARALLEL 128MIB SHA AND RESOURCE MATRIX PASSED
) else (
  echo [STAGE3-I PARALLEL] Safe smoke concurrent 2 x 4 MiB mode...
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_parallel_nfr --provider sqlite
  if errorlevel 1 exit /b 1
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_parallel_nfr --provider postgres
  if errorlevel 1 exit /b 1
  ".venv\Scripts\python.exe" -m scripts.run_stage3_i_parallel_nfr --provider s3
  if errorlevel 1 exit /b 1
  echo STAGE 3-I THREE-PROVIDER PARALLEL SMOKE MATRIX PASSED
)
echo [STAGE3-I PARALLEL] 4vCPU/8GiB/SSD target environment NOT certified.
exit /b 0
