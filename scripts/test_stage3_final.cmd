@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
rem One consolidated development-host acceptance; independent suites execute
rem sequentially to avoid competing for resources and Docker test isolation.
rem No target hardware certification: that requires an independent target.
set "ANNOTATION_LOAD="
if /i "%~1"=="--stage4-annotations" set "ANNOTATION_LOAD=--annotations"
if not "%~1"=="" if not defined ANNOTATION_LOAD (
  echo [STAGE3 FINAL] Usage: %~nx0 [--stage4-annotations]
  exit /b 2
)
if not exist ".venv\Scripts\python.exe" exit /b 1
git rev-parse --verify HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do (
  echo [STAGE3 FINAL FAIL] Dirty worktree; no reproducible acceptance.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1
where node >nul 2>nul
if errorlevel 1 exit /b 1
where npm >nul 2>nul
if errorlevel 1 exit /b 1
if not exist "frontend\node_modules\@playwright\test" (
  echo [STAGE3 FINAL FAIL] Frontend dependencies missing.
  exit /b 1
)
set "FAILED=0"
set "PASSED=0"
echo [STAGE3 FINAL] Nine independent groups; child suites fail closed.
call :run "01 Stage 1 and Stage 2 full catalog/seed/Compose matrix" scripts\test_stage2_catalog.cmd --profile all
call :run "02 React production build" scripts\test_stage3_react.cmd
call :run "03 Three-provider GUI/TCP/HTTP faults and 128MiB boundaries" scripts\test_stage3_i_extended_matrix.cmd --full
call :run "04 SQL/S3 integrity and parallel 2x128MiB on three providers" scripts\test_stage3_i_integrity_parallel.cmd --full
call :run "05 Physical S3 journal TCP and PostgreSQL 8-client race" scripts\test_stage3_i_store_tcp_and_sql_race.cmd --full
call :run "06 SQLite full catalog load" scripts\test_stage3_h_load.cmd --full %ANNOTATION_LOAD%
call :run "07 PostgreSQL full catalog load" scripts\test_stage3_h_postgres_load.cmd --full %ANNOTATION_LOAD%
call :run "08 SILO/S3 full catalog load" scripts\test_stage3_h_s3_load.cmd --full %ANNOTATION_LOAD%
echo [STAGE3 FINAL] START 09 tracked Git history audit
".venv\Scripts\python.exe" scripts\audit_git_history.py
if errorlevel 1 (
  set /a FAILED+=1
  echo [STAGE3 FINAL] FAIL 09 tracked Git history audit
) else (
  set /a PASSED+=1
  echo [STAGE3 FINAL] PASS 09 tracked Git history audit
)
echo [STAGE3 FINAL] Host profile evidence ^(informational; not attestation^):
".venv\Scripts\python.exe" -m scripts.stage3_i_target_profile
if errorlevel 1 (
  echo [STAGE3 FINAL] Host probe error; target NFR remains OPEN.
)
for /f "delims=" %%G in ('git status --porcelain') do (
  echo [STAGE3 FINAL FAIL] Test run changed tracked or unignored files.
  exit /b 1
)
echo [STAGE3 FINAL] GROUPS PASS=%PASSED% FAIL=%FAILED% EXPECTED=9
echo [STAGE3 FINAL] TARGET NFR 4vCPU/8GiB/SSD NOT CERTIFIED.
echo [STAGE3 FINAL] React server-ingress byte counter not measured by CDP.
if not "%FAILED%"=="0" exit /b 1
if not "%PASSED%"=="9" exit /b 1
echo STAGE 1-3 DEVELOPMENT-HOST FINAL REGRESSION PASSED
exit /b 0

:run
echo [STAGE3 FINAL] START %~1
call "%~2" %3 %4
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  set /a FAILED+=1
  echo [STAGE3 FINAL] FAIL %~1 exit=%RC%
) else (
  set /a PASSED+=1
  echo [STAGE3 FINAL] PASS %~1
)
exit /b 0
