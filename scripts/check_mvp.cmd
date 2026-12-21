@echo off
setlocal
cd /d "%~dp0.." || exit /b 2
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Start-IDMTests.ps1" -Mode Full -ConfirmDisposable
exit /b %errorlevel%
