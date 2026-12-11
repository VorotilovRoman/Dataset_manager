# Архитектура принятой версии

> **Актуально 04.12.2026:** Stage 0–5 ACCEPTED / MERGED на рабочем ПК. PR #6 merged, master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`; свежий full 14/14 на `d762679495908a8fab2b7e30a4d7fbfe5583df1e`. [Stage5 acceptance](stage5_acceptance.md). Stage6 — [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), CODE NOT STARTED. TARGET/CI/CD — Stage6.5 NOT RUN.

## Слои

```mermaid
flowchart TD
 R[React / TypeScript] --> A[FastAPI REST v1]
 Q[PySide6 / HTTP] --> A
 A --> S[Domain / Services / Imaging]
 S --> C[Repository contracts]
 C --> SQL[SQLAlchemy / Alembic]
 C --> S3[S3 JSON / journal]
 SQL --> L[SQLite BLOB]
 SQL --> P[PostgreSQL BYTEA]
 S3 --> B[SILO / S3 bucket]
```

| Модуль | Ответственность |
|---|---|
| backend/app/api/v1 | Routes, DTO, token, request_id, errors |
| backend/app/core | Settings, security/logging |
| backend/app/domain, services | Инварианты и сценарии |
| backend/app/imaging | Инспекция, WebP, display PNG |
| backend/app/storage/contracts | Repository ports |
| backend/app/storage/sql | SQLAlchemy, транзакции, constraints, audit |
| backend/app/storage/s3 | JSON, RAM indexes, single writer, durable intent/replay |
| frontend/src/features | React views/API |
| frontend_2/app/api, app/ui | Независимый HTTP, Qt Widgets, QThread |
| infra, scripts | Compose, запуск, тесты |

Domain → Project → Class, Project ↔ Asset. Оригинал неизменяем, SHA global dedup; link не равен blob. SQL original/preview в asset_blobs/asset_previews, S3 — в bucket без SQL. SQL description/revision в additive JSON с CAS+audit, S3 optional user_metadata и durable intent. Старые записи null/rev1. Миграции 0001_initial → … → 0007_dataset_publication; 0004 annotation revisions, 0005 dataset catalog, 0006 split, 0007 publication.

## Потоки и восстановление

Upload limits → inspection → SHA → preview → repository/link. SQLite zeroblob/blobopen, PG fresh BYTEA full parameter, dedup incremental check, S3 verified spool. Единый open_verified_original, SHA/size до HTTP 200, owned stream close on cancel. Full-pixel PNG first frame, без EXIF transpose, high bit depth нормализуется только для display. Decoder/GUI memory не константна. S3 single writer per prefix, RLock, journal/replay и fail-closed readiness, не distributed ACID. Клиентские отмены и reconciliation, Qt queued callbacks. [Closeout](stage3_closeout.md).

## Расширение
Stage4 sets/revisions и Stage5 dataset versions реализованы; Stage6 jobs/export/migrate/restore и S3 v2 запланированы; Stage 6.5 TARGET/CI/CD. Контракт API v1 сохранять, новые миграции 0008+, UI не имеют прямого доступа к БД/S3. [План Stage 4](stage4_preliminary_plan.md).
## Stage 4 — архитектурное дополнение

Project/Asset → AnnotationSet → immutable AnnotationRevision → image labels и logical bbox objects. Исторический snapshot классов хранится в ревизии; последующие изменения класса не переписывают историю. SQL migration 0004 добавляет nullable metadata/object_key и четыре индекса, отказывается от неподдерживаемой старой истории до DDL; запись нового контракта требует валидных snapshots. S3 хранит неизменяемые ревизии и latest pointer с durable intent/replay, использует общий process-local writer_lock с каталогом и Asset; distributed multi-writer вне текущего объёма. GUI — встроенная вкладка в React и PySide6, не отдельное приложение. Обе реализации используют REST. Результаты 9f19788: regression PASS, [аудит покрытия](stage4_final_audit.md) открыт.


## Stage5 и Stage6

Dataset → DatasetVersion → pinned Asset/AnnotationRevision, CAS, deterministic split, immutable publication/snapshot, digest, stats. S3 aggregate before/after journal 32 MiB: observed 17×10k, безопасный отказ v18. Stage6 планирует immutable per-version payload + compact locators/heads + bounded journal, offline upgrade, durable jobs, export, canonical backup/restore. [Проект](stage6_implementation_plan.md).

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.
