> **Актуально 02.12.2026:** Stage 0–3 приняты на рабочем ПК, Closeout 9/9 на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026 (`f35746ed4efc965c013a22035f121eb29989d331`). TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. [Прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/mvp_pre_release_plan.md).

# MVP pre-release — обязательная аттестация перед релизом

Решение владельца 02.12.2026: TARGET пока провести невозможно; перенести вместе с CI/CD в отдельную предрелизную контрольную точку после функциональных этапов 4–6 и до релиза MVP. Существующий учебный этап 3.5 не отменён как возможная более ранняя сдача; его инфраструктурные обязательства консолидированы здесь и должны быть завершены раньше, если учебная сдача произойдёт раньше MVP. Нормативные требования не изменяются.

| Gate | Статус | Условие закрытия |
|---|---|---|
| R1 TARGET NFR-04/05 | DEFERRED / NOT RUN | Windows 4 logical CPU, 8 GiB (runner accepts 7–8 visible), SSD TEMP and Docker backing disk, verify effective Docker CPU/RAM limits. Run `scripts/test_stage3_i_resources_target.cmd --full`, 6/6 actual workloads: 2x128MiB and 1000 assets each, SHA, cleanup, p95 ≤2s, whole-host samples. Use actual release code SHA and preserve JSON+logs; verify 1–10 MB representative corpus per TZ and memory behavior. No certification solely from host preflight or smoke. |
| R2 Reproducibility / 2.8-C | OPEN | exact Python constraints and Node lock, clean environment installation, pip check, dependency preflight, migrations and seed from empty PostgreSQL, documented install and versions |
| R3 CI / 2.8-D, Issue #3 | DEFERRED | activate only on owner approval; automatic push/PR installs dependencies, Ruff, production-type PG17 clean migration, tests; green run on actual release commit; frontend build/typecheck and appropriate gates; account for all skips |
| R4 CD / 2.8-F | DEFERRED | after green CI and main-branch merge automatically publish versioned release artifact or deploy; migration application at deployment or documented artifact install, protected secrets/least privilege; demonstrate actual release |
| R5 Final regression & scope | OPEN | final requirements traceability, full functional Stage 4–6 coverage and backup/restore, both storage modes, verify retained Stage 3 Closeout contracts and residual limitations, final regression on release SHA, git diff --check, cleanup evidence |
| R6 Public delivery / 2.8-E | OPEN | full history/publication security review, .gitignore, example config, README/model/indexes/CI badge and migration/seed documentation; public repo and LMS link by owner. Topic agreement already confirmed. |

CURRENT 6/6 was observed on bda0112, development-host final Closeout 9/9 on 6e33d7e (previous baseline 10d7f5f); neither replaces TARGET. No need to rerun on unchanged code now. Target script intentionally reports target_certified=false until separate hardware and result review; do not remove safeguards or simulate target via a simple process affinity setting. No CI/CD changes/Actions runs in this planning commit. See [audit](stage3_final_audit.md).

Closeout: release TARGET must remeasure current code after SQLite incremental write and S3 download spool. Fresh PG BYTEA binding and decoded full-display memory remain measurable risks; don't assume constant memory or remove actual hardware gate. R5 includes new Closeout parity and GUI tests. Closeout development-host PASS and merge do not close the release gates.
