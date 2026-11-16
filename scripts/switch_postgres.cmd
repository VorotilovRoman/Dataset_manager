@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0switch_storage.ps1" -Mode postgres %*
exit /b %ERRORLEVEL%
