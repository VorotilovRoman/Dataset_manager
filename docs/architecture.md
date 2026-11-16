# Архитектура и размещение модулей

```text
frontend (React/TS) ── REST /api/v1 ──> FastAPI routers
                                             │
                                      application services
                                             │
                                   storage/contracts (ports)
                                        ╱             ╲
                                SQLBackend          S3Backend
                                SQLite/PG           MinIO/AWS
                              metadata+BLOB        JSON+blobs
```

Каждый модуль должен поддерживать независимую работу с пользователем: просмотр, редактирование, сохранение и экспорт вызываются отдельными операциями. Доменная модель не зависит от ORM или SDK конкретного провайдера. При `STORAGE_MODE=s3` SQL-соединения не создаются, а при `sql` не создаётся boto3 клиент.

## Где что находится

- `api/v1`: HTTP endpoints + Pydantic request/response DTO; здесь нет SQL.
- `core`: Settings, security, logging and errors.
- `domain`: агрегаты и правила предметной области (стартует на этапе 2).
- `services`: сценарии приложения, портами подключены к storage.
- `storage/contracts`: общие интерфейсы.
- `storage/sql`: SQLAlchemy Core/ORM, миграции Alembic и бинарные поля LargeBinary.
- `storage/s3`: операции S3; в последующих этапах — JSON, индекс RAM, защита revision, recovery.
- `storage/migration`: канонический перенос на этапе 6.
- `imaging`: чтение изображений / метаданные / миниатюры (этап 2).
- `exports`: YOLO export (этап 6).
- `jobs`: очередь задач (этап 6).
- `frontend/src/features`: самостоятельные UI-модули.

## Правила следующего этапа

1. Идентификаторы UUIDv4, метки даты в UTC, оригиналы неизменяемы.
2. Каталог хранит только metadata, binary загружается отдельно.
3. Функциональные контрактные тесты должны выполняться с SQL и S3 без изменений.
4. При S3 источник истины — bucket. In-memory индекс является восстановимым кэшем.
5. Для SQL бинарные данные остаются в той же СУБД, что и metadata.
6. Промышленный многопроцессный S3-writer, DICOM, ML — за рамками MVP.
