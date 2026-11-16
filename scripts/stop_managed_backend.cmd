@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_managed_backend.ps1"
exit /b %ERRORLEVEL%
