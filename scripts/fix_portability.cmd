@echo off
setlocal
set "PROJECT_ROOT=%~dp0.."
set "PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo [Portable config] Missing .venv Python. Run powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
  exit /b 1
)
"%PYTHON%" "%~dp0repair_run_configs.py"
if errorlevel 1 exit /b 1
"%PYTHON%" "%~dp0check_portability.py"
if errorlevel 1 exit /b 1
endlocal
