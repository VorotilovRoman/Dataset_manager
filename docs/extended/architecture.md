# Архитектура Image Dataset Manager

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

Domain → Project → Class, Project ↔ Asset. Оригинал неизменяем, SHA global dedup; link не равен blob. SQL original/preview в asset_blobs/asset_previews, S3 — в bucket без SQL. SQL description/revision в additive JSON с CAS+audit, S3 optional user_metadata и durable intent. Старые записи null/rev1. Миграции 0001_initial → … → 0010_history_compat; 0004 annotation revisions, 0005 dataset catalog, 0006 split, 0007 publication.

## Обработка изображений

Сервер проверяет размер и формат, вычисляет SHA-256 и создаёт превью. Перед выдачей оригинала он сверяет размер и контрольную сумму. Для просмотра клиент получает PNG первого кадра. Преобразование глубины цвета при просмотре сохраняет оригинал без изменений.

SQLite читает большие объекты по частям. При записи нового BYTEA в PostgreSQL и при декодировании на клиенте расход памяти зависит от размера изображения. Для S3 сервер проверяет временную копию и восстанавливает незавершённые операции по журналу. Одновременная запись из нескольких процессов в один префикс не поддерживается.

## Версии данных
Схема SQL включает задания (0008), бинарные результаты (0009) и совместимость истории (0010). Оба клиента работают через API v1. [Задания и экспорт](api.md) · [Перенос](migration.md).

## Разметка

Разметка связывает изображение с проектом. Каждая ревизия сохраняет метки изображения, объекты, координаты рамок и снимок классов. Изменение класса не переписывает историю разметки. В SQL эту связь поддерживает схема ревизий, в S3 — неизменяемые объекты и указатель на последнюю ревизию.

## От публикации до экспорта

Черновик хранит ссылки на изображения и ревизии. Публикация фиксирует состав, split и классы. [Экспорт](../../backend/app/jobs/yolo_export.py) сохраняет совместимые оригиналы, для остальных применяет [политику копирования](api.md). В S3 v2 неизменяемые данные версии отделены от коротких указателей. Запись в один префикс остаётся одноэкземплярной.
