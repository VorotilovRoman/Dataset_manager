@echo off
setlocal
cd /d "%~dp0.."
call "%~dp0test_stage2_seed.cmd" %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" exit /b %RESULT%
if "%~1"=="" (
  echo STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED
) else (
  echo STAGE 2.6 DESKTOP CATALOG PROFILE CHECK PASSED
)
exit /b 0
