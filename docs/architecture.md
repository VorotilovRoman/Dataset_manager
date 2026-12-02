# Архитектура принятой версии

> **Актуально 02.12.2026:** Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — реализация и комплексная регрессия на рабочем ПК PASS (3/3, SHA 9f19788), заключительный аудит покрытия и аттестация ещё открыты. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/architecture.md).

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

Domain → Project → Class, Project ↔ Asset. Оригинал неизменяем, SHA global dedup; link не равен blob. SQL original/preview в asset_blobs/asset_previews, S3 — в bucket без SQL. SQL description/revision в additive JSON с CAS+audit, S3 optional user_metadata и durable intent. Старые записи null/rev1. Миграции 0001_initial → 0002_stage2_catalog → 0003_asset_search.

## Потоки и восстановление

Upload limits → inspection → SHA → preview → repository/link. SQLite zeroblob/blobopen, PG fresh BYTEA full parameter, dedup incremental check, S3 verified spool. Единый open_verified_original, SHA/size до HTTP 200, owned stream close on cancel. Full-pixel PNG first frame, без EXIF transpose, high bit depth нормализуется только для display. Decoder/GUI memory не константна. S3 single writer per prefix, RLock, journal/replay и fail-closed readiness, не distributed ACID. Клиентские отмены и reconciliation, Qt queued callbacks. [Closeout](stage3_closeout.md).

## Расширение
Stage 4 sets/revisions; Stage 5 dataset versions; Stage 6 jobs/export/migrate/restore; Stage 6.5 TARGET/CI/CD. Контракт API v1 сохранять, новые миграции 0004+, UI не имеют прямого доступа к БД/S3. [План Stage 4](stage4_preliminary_plan.md).
## Stage 4 — архитектурное дополнение

Project/Asset → AnnotationSet → immutable AnnotationRevision → image labels и logical bbox objects. Исторический snapshot классов хранится в ревизии; последующие изменения класса не переписывают историю. SQL migration 0004 добавляет nullable metadata/object_key и четыре индекса, отказывается от неподдерживаемой старой истории до DDL; запись нового контракта требует валидных snapshots. S3 хранит неизменяемые ревизии и latest pointer с durable intent/replay, использует общий process-local writer_lock с каталогом и Asset; distributed multi-writer вне текущего объёма. GUI — встроенная вкладка в React и PySide6, не отдельное приложение. Обе реализации используют REST. Результаты 9f19788: regression PASS, [аудит покрытия](stage4_final_audit.md) открыт.
