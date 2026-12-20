@echo off
setlocal
cd /d "%~dp0.." || exit /b 2
if not exist ".venv\Scripts\python.exe" (
  echo Missing project Python 3.12 environment.
  exit /b 2
)
".venv\Scripts\python.exe" -m unittest discover -s scripts -p test_local_distribution_gate.py -v
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\run_local_distribution.py --full --confirm-disposable --reclaim-legacy-qa
exit /b %errorlevel%
