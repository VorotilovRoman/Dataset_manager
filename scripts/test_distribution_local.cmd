@echo off
setlocal
py -3.12 "%~dp0run_local_distribution.py" %*
exit /b %errorlevel%
