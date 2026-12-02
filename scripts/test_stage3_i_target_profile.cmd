@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
rem Run ONLY on an independently provisioned Windows 4CPU/8GiB/SSD host.
rem This preflight never changes CPU affinity, Docker resources, or storage.
rem It deliberately FAILS on the normal 24-logical-CPU development host.
if /I not "%~1"=="--full" (
  echo [STAGE3-I TARGET FAIL] Usage: %~nx0 --full
  exit /b 2
)
if not exist ".venv\Scripts\python.exe" (
  echo [STAGE3-I TARGET FAIL] Missing local venv
  exit /b 1
)
for /f "delims=" %%G in ('git status --porcelain') do (
  echo [STAGE3-I TARGET FAIL] Dirty git worktree
  exit /b 1
)
set "PYTHONNOUSERSITE=1"
echo [STAGE3-I TARGET] Current SHA:
git rev-parse HEAD
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend\tests\unit\test_stage3_i_target_profile.py -v
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m scripts.stage3_i_target_profile --require-target-host
if errorlevel 1 (
  echo [STAGE3-I TARGET] NO TARGET ATTESTATION; full workload not started
  exit /b 1
)
echo [STAGE3-I TARGET] Hardware gate PASS. Running existing three-provider full NFR...
call scripts\test_stage3_i_integrity_parallel.cmd --full
if errorlevel 1 exit /b 1
echo [STAGE3-I TARGET] HOST PROFILE AND WORKLOAD PASSED
echo [STAGE3-I TARGET] Whole-system peaks and Docker hard-limit proof remain separate.
exit /b 0
