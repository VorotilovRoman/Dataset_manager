@echo off
setlocal
"%~dp0..\.venv\Scripts\python.exe" "%~dp0run_distribution_full.py" %*
exit /b %errorlevel%
