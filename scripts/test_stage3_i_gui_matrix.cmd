@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
rem Dedicated Stage 3-I native/browser GUI acceptance on ALL THREE providers.
rem The two existing runners use only temporary SQLite and disposable --rm
rem PostgreSQL17/SILO instances. This is a gallery E2E acceptance gate,
rem NOT a target 4CPU/8GiB hardware NFR gate or a 128MiB stress rerun.
if not "%~1"=="" (
  echo [STAGE3-I GUI FAIL] Usage: %~nx0
  exit /b 2
)
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I GUI FAIL] Project-local Python venv missing
  exit /b 1
)
if not exist "frontend\node_modules\vite\bin\vite.js" (
  echo [STAGE3-I GUI FAIL] Frontend npm dependencies missing
  exit /b 1
)
for /f "delims=" %%G in ('git status --porcelain') do (
  echo [STAGE3-I GUI FAIL] Dirty Git worktree, refusing acceptance
  exit /b 1
)
echo [STAGE3-I GUI] Exact tested SHA:
git rev-parse HEAD
if errorlevel 1 exit /b 1
set "PYTHONNOUSERSITE=1"
echo [STAGE3-I GUI] 1/4: verify Docker Linux Engine...
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1
echo [STAGE3-I GUI] 2/4: real PySide6 MainWindow and gallery across SQLite / PG17 / SILO...
call scripts\test_stage3_qt_three_providers.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I GUI] 3/4: real React/Chromium gallery across SQLite / PG17 / SILO...
call scripts\test_stage3_react_three_providers.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I GUI] 4/4: backend full regression...
call scripts\test_backend.cmd
if errorlevel 1 exit /b 1
echo STAGE 3-I REACT AND PYSIDE6 THREE-PROVIDER GALLERY E2E PASSED
echo [STAGE3-I GUI] Real network-mid-transfer cancellation and 4vCPU/8GiB limits are separate gates.
exit /b 0
