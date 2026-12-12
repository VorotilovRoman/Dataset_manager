@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not "%~1"=="" exit /b 2
set "PYTHONNOUSERSITE=1"
where py.exe >nul 2>nul
if errorlevel 1 goto fallback
py -3.12 scripts\run_stage65_install.py
exit /b %ERRORLEVEL%
:fallback
python scripts\run_stage65_install.py
exit /b %ERRORLEVEL%
