@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not "%~1"=="" exit /b 2
if not exist ".venv\Scripts\python.exe" (
  echo Stage6-D.3.1 requires project .venv
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\run_stage6_d3_1.py
exit /b %ERRORLEVEL%
