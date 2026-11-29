@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
call "%~dp0test_stage2_seed.cmd" %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" exit /b %RESULT%

rem Command-line flags for Docker Desktop do not make this a partial matrix.
rem A one-profile run or omitted unit/GUI checks must never be labeled FULL.
set "SCOPE=FULL"
:check_next_arg
if "%~1"=="" goto report
if /I "%~1"=="--profile" (
  shift
  if /I not "%~1"=="all" set "SCOPE=PARTIAL"
)
if /I "%~1"=="--skip-unit" set "SCOPE=PARTIAL"
if /I "%~1"=="--skip-browser" set "SCOPE=PARTIAL"
if /I "%~1"=="--skip-desktop" set "SCOPE=PARTIAL"
shift
goto check_next_arg
:report
if /I "%SCOPE%"=="FULL" (
  echo STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED
) else (
  echo STAGE 2.6 PARTIAL DESKTOP CATALOG MATRIX PASSED
)
exit /b 0
