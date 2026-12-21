@echo off
setlocal
where py >nul 2>&1
if errorlevel 1 (
    python "%~dp0scripts\install_windows.py" %*
) else (
    py -3.12 "%~dp0scripts\install_windows.py" %*
)
exit /b %errorlevel%
