@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (echo Run scripts\setup_windows.ps1 first & exit /b 1)
pushd backend
"..\.venv\Scripts\python.exe" -m app.cli seed %*
set "SEED_EXIT=%errorlevel%"
popd
exit /b %SEED_EXIT%
