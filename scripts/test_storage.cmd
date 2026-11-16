@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0test_storage.ps1" %*
exit /b %ERRORLEVEL%
