@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Missing local .venv. Run scripts\setup_windows.ps1 first.
  exit /b 1
)
rem Stage 3-E metadata-only Asset catalogue and additive Alembic 0003.
set "PYTHONNOUSERSITE=1"
".venv\Scripts\python.exe" scripts\check_test_dependencies.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pytest ^
  backend\tests\integration\test_asset_catalog_api.py ^
  backend\tests\contract\test_sql_asset_search_migration.py ^
  backend\tests\contract\test_sql_asset_query_budget.py -v -s
exit /b %ERRORLEVEL%
