# План канонического переноса и восстановления (Stage 6)

**Актуально 04.12.2026:** Stage 0–5 ACCEPTED / MERGED на рабочем ПК. PR #6 merged, master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`; fresh 14/14 на `d762679495908a8fab2b7e30a4d7fbfe5583df1e`. [Приёмка](stage5_acceptance.md). Stage6 [план](stage6_implementation_plan.md) — PLANNED / NOT RUN. TARGET/CI/CD Stage6.5 NOT RUN.

**PLANNED / NOT RUN.** [Подробный план 6-C/6-G/6-H](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md). Сначала upgrade S3 history v1→v2; канонический формат не копирует внутренний layout. Offline/exclusive source, dry-run, complete manifest + graph and binary SHA, import into empty target, verify, explicit config switch and restart. 6 directed pairs SQLite/PG17/SILO, round trips and restore. Source never deleted; rollback config only before new target writes. No hot migration; .env switch is not transfer. CLI idm storage export/import/migrate/verify planned; do not run nonexistent commands. Current native backup instructions remain in database_setup.md.

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.
