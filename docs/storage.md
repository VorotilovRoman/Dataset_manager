# Автономные хранилища

> **Актуально 04.12.2026:** Stage 0–5 ACCEPTED / MERGED на рабочем ПК. PR #6 merged, master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`; свежий full 14/14 на `d762679495908a8fab2b7e30a4d7fbfe5583df1e`. [Stage5 acceptance](stage5_acceptance.md). Stage6 — [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), CODE NOT STARTED. TARGET/CI/CD — Stage6.5 NOT RUN.

SQL (SQLite/PostgreSQL17) хранит metadata + binary + preview в СУБД. S3/SILO — JSON, objects, durable journal, RAM indexes, без SQL. Один активный provider, общий REST и UUID/SHA. SQL транзакции, SQLite incremental BLOB, PG fresh BYTEA full parameter; S3 single writer, verified spool, readiness fail-closed, не distributed ACID. Оригинал immutable, preview и full display отдельно. Переключение профиля не переносит данные. Self-test не полный inventory/restore. [Архитектура](architecture.md), [настройка](database_setup.md), [переключение](storage_switching.md), [миграция](migration.md), [TARGET](mvp_pre_release_plan.md). Реальный AWS S3 отдельно не аттестован.


SQL head 0007_dataset_publication. S3 Stage5 aggregate cap 32 MiB; observed 17×10k, safe refusal. [Stage6 redesign/upgrade](stage6_implementation_plan.md) PLANNED. Jobs/artifacts будут постоянными в активном provider; канонический перенос не равен смене .env.

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.
