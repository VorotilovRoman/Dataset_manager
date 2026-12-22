@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
if not "%~1"=="" exit /b 2
if not exist ".venv\Scripts\python.exe" exit /b 1
set "BRANCH="
set "START_SHA="
set "END_SHA="
for /f "delims=" %%B in ('git branch --show-current') do set "BRANCH=%%B"
if not "!BRANCH!"=="master" exit /b 1
for /f "delims=" %%H in ('git rev-parse HEAD') do set "START_SHA=%%H"
if not defined START_SHA exit /b 1
set "REMOTE_SHA="
for /f "delims=" %%H in ('git rev-parse --verify refs/remotes/origin/master') do set "REMOTE_SHA=%%H"
if not "!START_SHA!"=="!REMOTE_SHA!" exit /b 1
echo STAGE5 SEED RECOVERY SHA=!START_SHA!
git diff --check origin/master...HEAD
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do exit /b 1
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest backend/tests/integration/test_catalog_seed.py -q
if errorlevel 1 exit /b 1
call scripts\test_stage2_catalog.cmd --profile all
if errorlevel 1 exit /b 1
git diff --check origin/master...HEAD
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\audit_git_history.py
if errorlevel 1 exit /b 1
for /f "delims=" %%G in ('git status --porcelain') do exit /b 1
for /f "delims=" %%H in ('git rev-parse HEAD') do set "END_SHA=%%H"
if not "!START_SHA!"=="!END_SHA!" exit /b 1
echo MASTER SEED RECOVERY PASS
exit /b 0
