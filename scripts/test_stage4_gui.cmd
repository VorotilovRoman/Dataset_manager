@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if not "%~1"=="" if /i not "%~1"=="--local" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "PYTHONNOUSERSITE=1"
set "QT_QPA_PLATFORM=offscreen"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
call scripts\test_stage3_react.cmd
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend/tests/unit/test_stage4_gui_gate.py -q
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m unittest discover -s frontend_2/tests -p "test_annotation*.py" -v
if errorlevel 1 exit /b 1
if /i "%~1"=="--local" (
  echo STAGE 4 GUI LOCAL PASS - live provider E2E not run
  exit /b 0
)
set /a failed=0
".venv\Scripts\python.exe" scripts\run_stage3_react_e2e.py --annotations
if errorlevel 1 set /a failed+=1
for %%p in (postgres s3) do (
  ".venv\Scripts\python.exe" scripts\run_stage3_react_provider_e2e.py --provider %%p --annotations
  if errorlevel 1 set /a failed+=1
)
for %%p in (sqlite postgres s3) do (
  ".venv\Scripts\python.exe" scripts\run_stage3_qt_provider_e2e.py --provider %%p --annotations
  if errorlevel 1 set /a failed+=1
)
if not "!failed!"=="0" (
  echo STAGE 4 GUI E2E FAIL - failed provider groups=!failed!
  exit /b 1
)
echo STAGE 4 GUI INITIAL 6/6 PROVIDER GROUPS PASS - not complete Stage 4
exit /b 0
