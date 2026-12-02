> **Stage 3 Closeout (02.12.2026): CODE / WINDOWS NOT RUN.** Реализован пакет исправлений по замечаниям заключительного аудита: единый verified stream, SQLite incremental write, S3 bounded spool/readiness, full-resolution first-frame display, принадлежности/даты/описание/целостность в обоих GUI и расширенная регрессия. Предыдущие 9/9 на 10d7f5f относятся к прежнему коду. Проверка: `scripts/test_stage3_closeout.cmd --full`. TARGET и CI/CD остаются на Stage 6.5. [Реализация и ограничения](stage3_closeout.md).

# MVP pre-release — обязательная аттестация перед релизом

Решение владельца 02.12.2026: TARGET пока провести невозможно; перенести вместе с CI/CD в отдельную предрелизную контрольную точку после функциональных этапов 4–6 и до релиза MVP. Существующий учебный этап 3.5 не отменён как возможная более ранняя сдача; его инфраструктурные обязательства консолидированы здесь и должны быть завершены раньше, если учебная сдача произойдёт раньше MVP. Нормативные требования не изменяются.

| Gate | Статус | Условие закрытия |
|---|---|---|
| R1 TARGET NFR-04/05 | DEFERRED / NOT RUN | Windows 4 logical CPU, 8 GiB (runner accepts 7–8 visible), SSD TEMP and Docker backing disk, verify effective Docker CPU/RAM limits. Run `scripts/test_stage3_i_resources_target.cmd --full`, 6/6 actual workloads: 2x128MiB and 1000 assets each, SHA, cleanup, p95 ≤2s, whole-host samples. Use actual release code SHA and preserve JSON+logs; verify 1–10 MB representative corpus per TZ and memory behavior. No certification solely from host preflight or smoke. |
| R2 Reproducibility / 2.8-C | OPEN | exact Python constraints and Node lock, clean environment installation, pip check, dependency preflight, migrations and seed from empty PostgreSQL, documented install and versions |
| R3 CI / 2.8-D, Issue #3 | DEFERRED | activate only on owner approval; automatic push/PR installs dependencies, Ruff, production-type PG17 clean migration, tests; green run on actual release commit; frontend build/typecheck and appropriate gates; account for all skips |
| R4 CD / 2.8-F | DEFERRED | after green CI and main-branch merge automatically publish versioned release artifact or deploy; migration application at deployment or documented artifact install, protected secrets/least privilege; demonstrate actual release |
| R5 Final regression & scope | OPEN | final requirements traceability, full functional Stage 4–6 coverage and backup/restore, both storage modes, Stage 3 findings closure, final regression on release SHA, git diff --check, cleanup evidence |
| R6 Public delivery / 2.8-E | OPEN | full history/publication security review, .gitignore, example config, README/model/indexes/CI badge and migration/seed documentation; public repo and LMS link by owner. Topic agreement already confirmed. |

CURRENT 6/6 was observed on bda0112, development-host final 9/9 on 10d7f5f; neither replaces TARGET. No need to rerun on unchanged code now. Target script intentionally reports target_certified=false until separate hardware and result review; do not remove safeguards or simulate target via a simple process affinity setting. No CI/CD changes/Actions runs in this planning commit. See [audit](stage3_final_audit.md).

Closeout: release TARGET must remeasure current code after SQLite incremental write and S3 download spool. Fresh PG BYTEA binding and decoded full-display memory remain measurable risks; don't assume constant memory or remove actual hardware gate. R5 includes new Closeout parity and GUI tests. No release gate closed by code publication.
