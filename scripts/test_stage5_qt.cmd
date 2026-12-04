@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if not "%~1"=="" if /i not "%~1"=="--local" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m unittest discover -s frontend_2/tests -p "test_dataset*.py" -v
if errorlevel 1 exit /b 1
if /i "%~1"=="--local" (
  echo STAGE 5 QT LOCAL PASS - live E2E NOT RUN
  exit /b 0
)
set /a failed=0
for %%p in (sqlite postgres s3) do (
  ".venv\Scripts\python.exe" scripts\run_stage3_qt_provider_e2e.py --provider %%p --datasets
  if errorlevel 1 set /a failed+=1
)
if not "!failed!"=="0" (
  echo STAGE 5 QT E2E FAIL - failed provider groups=!failed!
  exit /b 1
)
echo STAGE 5 QT EXTENDED 3/3 PROVIDER GROUPS PASS - fresh MainWindow checked
exit /b 0
