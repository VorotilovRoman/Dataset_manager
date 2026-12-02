@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3 REACT E2E FAIL] Local .venv is missing.
  exit /b 1
)
where node >nul 2>nul
if errorlevel 1 (
  echo [STAGE3 REACT E2E FAIL] Node.js not found on PATH.
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
echo [STAGE3 REACT E2E] Isolated runner safety unit tests...
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_react_e2e_runner.py -v
if errorlevel 1 exit /b 1
echo [STAGE3 REACT E2E] Creating NEW temporary SQLite, backend, Vite and Chromium...
".venv\Scripts\python.exe" scripts\run_stage3_react_e2e.py
if errorlevel 1 (
  echo [STAGE3 REACT E2E FAIL] Read phase-specific diagnostics above. If Playwright reports Chromium missing, run: cd frontend ^& npx playwright install chromium
  exit /b 1
)
echo STAGE 3-F REACT BROWSER GATE PASSED
exit /b 0
