@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONNOUSERSITE=1"
if not exist ".venv\Scripts\python.exe" (
  echo Missing .venv. Run scripts\setup_windows.ps1 first.
  exit /b 1
)
".venv\Scripts\python.exe" scripts\test_stage1_matrix.py %*
exit /b %ERRORLEVEL%
