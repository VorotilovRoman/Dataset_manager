@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not "%~2"=="" exit /b 2
if /I not "%~1"=="" if /I not "%~1"=="--full" if /I not "%~1"=="--self-test" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_i_host_resources.py backend\tests\unit\test_stage3_i_target_profile.py -q
if errorlevel 1 exit /b 1
if /I not "%~1"=="--self-test" (
  ".venv\Scripts\python.exe" scripts\check_test_dependencies.py
  if errorlevel 1 exit /b 1
  ".venv\Scripts\python.exe" -m scripts.stage3_docker_preflight
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m scripts.stage3_i_host_resources --profile current %1
exit /b %ERRORLEVEL%
