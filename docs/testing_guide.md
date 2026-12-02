# Руководство по тестированию

> **Актуально 02.12.2026:** Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — предварительный план, код не начат. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/testing_guide.md).

Все команды из корня, локальная .venv, Python 3.12, Node/npm/Chromium; Docker Linux Engine для full. После переноса — fix_test_dependencies.cmd, pip check, fix_portability.cmd. Не запускать матрицы одновременно.

| Назначение | Скрипт в scripts/ |
|---|---|
| Backend | test_backend.cmd |
| Desktop | test_frontend_2.cmd |
| Qt stability | test_qt_stability.cmd [--full / --isolate] |
| React build | test_stage3_react.cmd |
| Рабочее хранилище smoke | test_storage.cmd |
| Stage 1 | test_stage1_matrix.cmd |
| Stage 2 | test_stage2_catalog.cmd --profile all |
| Closeout local | test_stage3_closeout.cmd --local |
| Closeout full | test_stage3_closeout.cmd --full |

Full: git diff --check и 9 групп, disposable Compose/DB/volumes, seed, build, extended GUI/TCP/HTTP/128MiB, integrity/parallel, S3 journal/PG race, 3×1000 PNG, Git audit. Local не заменяет реальные provider gates.

```powershell
git rev-parse HEAD
git status --short
$env:PYTHONUNBUFFERED = "1"
cmd.exe /d /c 'scripts\test_stage3_closeout.cmd --full 2>&1' |
    Tee-Object -FilePath "$env:TEMP\stage3_closeout_full.log"
Write-Host "CLOSEOUT exit code: $LASTEXITCODE"
```

PASS = GROUPS PASS=9 FAIL=0 EXPECTED=9, DEVELOPMENT-HOST FINAL REGRESSION PASSED, exit 0. Baseline 416/22, Qt51. Точное число меняется с кодом; skipped не PASS.

## Диагностика по необходимости
- REST: test_stage3_api.cmd, test_stage3_parity.cmd; real PG/S3: test_stage3_postgres.cmd, test_stage3_minio.cmd.
- GUI: test_stage3_qt_three_providers.cmd, test_stage3_react_three_providers.cmd; extended test_stage3_i_extended_matrix.cmd --full.
- Large parallel: test_stage3_i_integrity_parallel.cmd --full; S3 TCP/PG race: test_stage3_i_store_tcp_and_sql_race.cmd.
- Load: test_stage3_h_load.cmd, test_stage3_h_postgres_load.cmd, test_stage3_h_s3_load.cmd (параметры см. скрипты).
- Docker ENGINE_UNAVAILABLE: Docker Desktop, docker version, docker info --format '{{.OSType}}' → linux. Native Qt OK + nonzero exit = FAIL; --isolate. Не отключать Git diff gate и не увеличивать timeout без диагностики.

## TARGET / CURRENT
```powershell
.\scripts\test_stage3_i_resources_current.cmd --full
.\scripts\test_stage3_i_resources_target.cmd --full
```
TARGET только 4 CPU/8 GiB/SSD с подтверждёнными Docker limits, Stage 6.5. CURRENT 6/6 ранее bda0112. --self-test измерителя не аттестация. [Метрики](stage3_i_host_resources.md). Не тестировать fault/seed на рабочей БД. История: [Closeout](stage3_closeout.md), [приёмка](acceptance.md), [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/testing_guide.md). CI/CD пока не запускать.

## Stage 4 working branch — focused gates

From clean stage4 working tree: scripts/test_stage4_backend.cmd (60 local + two real mandatory provider nodes PASS at e8309a6); scripts/test_stage4_gui.cmd (new, NOT RUN) builds React, checks exact browser result, runs Qt geometry/native tests, then six isolated E2E groups (React and Qt on SQLite/PG/SILO). --local skips live groups and is not acceptance. Keep old Stage3 default runner modes. No TARGET/CI/CD. Full Stage4 final runner remains to implement in 4-G. [Evidence](stage4_acceptance.md).

Closeout followup: explicit read-only reconciliation of uncertain save by operation_id, parent and canonical labels/objects in both GUIs; no implicit retry or automatic overwrite. React E2E sends real POST and discards response via Playwright; Qt E2E sends real HTTP then raises synthetic transport error at client boundary. Both confirm via history and restore historical content as a new revision. These are client-level lost-response tests, not physical post-commit S3 cuts. Gallery stale class-request guard corrected. Physical runner uses a bounded HTTP helper that preserves expected 503 status rather than success-only Stage3 request. CODE / NOT RUN.

Focused Closeout: scripts/test_stage4_closeout.cmd runs backend parity/limits/races/query budgets, extended GUI (6 real groups), five physical pre-commit S3 cuts, Qt full native stability. Not final Stage0–4 acceptance; full annotated workload and remaining mandatory matrix are still open.
