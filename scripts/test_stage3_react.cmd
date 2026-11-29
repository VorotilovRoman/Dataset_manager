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
echo [STAGE3 REACT] Browser E2E uses persistent global SHA assets. To run it, set up a DISPOSABLE
echo [STAGE3 REACT] backend and Vite first, then set IDM_E2E_TOKEN and IDM_E2E_STAGE3_ISOLATED=1:
echo [STAGE3 REACT] npx playwright test tests/e2e/assets.spec.ts
popd
exit /b 0
