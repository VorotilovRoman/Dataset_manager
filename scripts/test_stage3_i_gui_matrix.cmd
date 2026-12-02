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
echo [STAGE3-I GUI] 1/5: frontend TypeScript compile-time verification...
where node >nul 2>nul
if errorlevel 1 (
  echo [STAGE3-I GUI FAIL] Node.js is not on PATH
  exit /b 1
)
if not exist "frontend\node_modules\typescript\bin\tsc" (
  echo [STAGE3-I GUI FAIL] Frontend TypeScript compiler not installed
  exit /b 1
)
node "frontend\node_modules\typescript\bin\tsc" -b frontend
if errorlevel 1 exit /b 1
echo [STAGE3-I GUI] 2/5: verify Docker Linux Engine...
".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
if errorlevel 1 exit /b 1
echo [STAGE3-I GUI] 3/5: real PySide6 MainWindow and gallery across SQLite / PG17 / SILO...
call scripts\test_stage3_qt_three_providers.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I GUI] 4/5: real React/Chromium gallery across SQLite / PG17 / SILO...
call scripts\test_stage3_react_three_providers.cmd
if errorlevel 1 exit /b 1
echo [STAGE3-I GUI] 5/5: backend full regression...
call scripts\test_backend.cmd
if errorlevel 1 exit /b 1
echo STAGE 3-I REACT AND PYSIDE6 THREE-PROVIDER GALLERY E2E PASSED
echo [STAGE3-I GUI] React GET body bytes and CDP Abort validated; React POST request/headers and CDP Abort validated; POST provider-side partial-byte count is not measured.
echo [STAGE3-I GUI] Target NFR resource profile 4vCPU/8GiB/SSD is a separate, not yet attested gate.
exit /b 0
