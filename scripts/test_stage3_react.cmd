@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
where node >nul 2>nul
if errorlevel 1 (
  echo [STAGE3 REACT FAIL] Node.js is not on PATH.
  exit /b 1
)
where npm >nul 2>nul
if errorlevel 1 (
  echo [STAGE3 REACT FAIL] npm is not on PATH.
  exit /b 1
)
pushd frontend
if not exist "node_modules\typescript\bin\tsc" (
  echo [STAGE3 REACT] Installing dependencies from frontend/package-lock.json...
  call npm ci --no-audit --no-fund
  if errorlevel 1 (
    popd
    exit /b 1
  )
)
echo [STAGE3 REACT] TypeScript and Vite production build...
call npm run build
if errorlevel 1 (
  popd
  exit /b 1
)
echo STAGE 3-F REACT STATIC BUILD PASSED
echo [STAGE3 REACT] Browser acceptance uses a new temporary SQLite and isolated
echo [STAGE3 REACT] backend/Vite. Run scripts\test_stage3_react_browser.cmd
echo [STAGE3 REACT] Do not use a developer API or data store for Asset browser tests.
popd
exit /b 0
