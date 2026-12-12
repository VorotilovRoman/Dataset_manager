# Архитектура принятой версии

> **12.12.2026.** Stage 6 принят в автоматизированном объёме на `eed70872` и слит через PR #7. [Проверка master](master_full_gate.md) остаётся открытой. На `520929d9` прошли 8/9 и 68/71, на `acc988eb` отдельно прошли 3/3 повторных сценария. [Stage 6.5](stage6_5_implementation_plan.md) отложен до единого успешного прогона. [Аудит ТЗ](master_audit.md).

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

## Потоки и восстановление

Upload limits → inspection → SHA → preview → repository/link. SQLite zeroblob/blobopen, PG fresh BYTEA full parameter, dedup incremental check, S3 verified spool. Единый open_verified_original, SHA/size до HTTP 200, owned stream close on cancel. Full-pixel PNG first frame, без EXIF transpose, high bit depth нормализуется только для display. Decoder/GUI memory не константна. S3 single writer per prefix, RLock, journal/replay и fail-closed readiness, не distributed ACID. Клиентские отмены и reconciliation, Qt queued callbacks. [Closeout](stage3_closeout.md).

## Версии данных
Схема SQL включает задания (0008), бинарные результаты (0009) и совместимость истории (0010). Оба клиента работают через API v1. [Задания и экспорт](stage6_ij_gui.md) · [Перенос](migration.md).

## Stage 4 — архитектурное дополнение

Project/Asset → AnnotationSet → immutable AnnotationRevision → image labels и logical bbox objects. Исторический snapshot классов хранится в ревизии; последующие изменения класса не переписывают историю. SQL migration 0004 добавляет nullable metadata/object_key и четыре индекса, отказывается от неподдерживаемой старой истории до DDL; запись нового контракта требует валидных snapshots. S3 хранит неизменяемые ревизии и latest pointer с durable intent/replay, использует общий process-local writer_lock с каталогом и Asset; distributed multi-writer вне текущего объёма. GUI — встроенная вкладка в React и PySide6, не отдельное приложение. Обе реализации используют REST. Результаты 9f19788: regression PASS, [аудит покрытия](stage4_final_audit.md) открыт.


## От публикации до экспорта

Черновик хранит ссылки на изображения и ревизии. При публикации фиксируются состав, split и снимок классов. [Экспорт](../backend/app/jobs/yolo_export.py) формирует ZIP по зафиксированному состоянию. Оригиналы JPEG/PNG допускаются для одного кадра, глубины 8 бит и 1 или 3 каналов. Пропуски отражены в warnings.json. Для S3 v2 неизменяемые данные версии отделены от коротких указателей. Это снимает зависимость размера записи журнала от полной истории публикаций. Запись в один префикс остаётся одноэкземплярной.

## Производительность по журналам 12.12.2026

В полном прогоне master_full.log на 520929d9 взяты три записи Stage 3-H. Один рабочий ПК Windows, 20 логических CPU, 1000 оригиналов по 1 МиБ, seed 31337, 50 записей на страницу, 5 прогревов и 30 HTTP-замеров. Значения относятся к первой странице каталога.

| Хранилище | Медиана, мс | p95, мс | Максимум, мс |
|---|---:|---:|---:|
| SQLite | 12,298 | 34,112 | 36,928 |
| PostgreSQL | 17,879 | 32,202 | 41,167 |
| SILO | 5,775 | 25,315 | 29,428 |

Порог 2000 мс на этом ПК выдержан. Переносить результат на TARGET нельзя. На 4 vCPU, 8 ГиБ и SSD повторить [нагрузки](stage3_i_host_resources.md) с проверкой лимитов Docker, запросов SQL и чтения ключей оригиналов в S3. Проверить 1000 файлов в диапазоне 1–10 МБ, выделить прогрев, замерить память хоста и процессов при двух загрузках по 128 МиБ.

Отдельный C4 на acc988eb измерял другие операции. Для 1000 размеченных снимков с 1000 рамками и 1000 метками p95 статистики за 30 замеров составил 56,341 мс на черновике и 55,427 мс после публикации. На 17 исходных публикациях проверка перед переносом заняла 296,9 с, копирование в резерв 1422,7 с, подготовка новой раскладки 910,1 с и активация 618,2 с. Суммарно около 54 минут только на эти четыре фазы. Резервирование было самой долгой фазой. Время простоя для другого объёма требует отдельного замера.

## Технический долг в порядке проверки

| Приоритет | Риск и наблюдение | Действие и критерий закрытия |
|---|---|---|
| До начала 6.5 | Три сетевых сбоя полного прогона не повторились по отдельности. Причина неизвестна | Проверить журнал единого прогона. При отказе сверить PID, TCP, код выхода и первую ошибку до очистки. Не повторять POST автоматически |
| До выпуска | Интервалы версий Python и изменяемые теги образов допускают расхождение чистых установок | 6.5-B. Сравнить на двух хостах список пакетов, хеши, версии инструментов и digest. Проверить повторный seed |
| До выпуска | PostgreSQL при новой загрузке передаёт BYTEA целиком. Память декодера и GUI зависит от числа пикселей | 6.5-D. Замерить пиковую память процесса и хоста, временный диск, отмену и очистку. При нехватке измерить вклад каждого этапа до смены способа записи |
| До выпуска | У S3 нет межпроцессной координации записи. При неизвестном исходе переключения возможна рассинхронизация | Проверить исключение второго писателя организационно, сверку после рестарта и отказ небезопасного отката. Не расширять MVP до распределённой записи |
| До выпуска | Утерянный ответ после COMMIT моделировался логически. Неясный старый result_ref не переносится | Согласовать необходимость физического теста, документировать остановку и сверку. Контроль по UUID, SHA и числу версий |
| Приёмка GUI | Ключ неподтверждённого запроса живёт в памяти сессии. В React есть лимит 256 МиБ, в Qt публикация файла требует поддержки hard link | Сверить историю после рестарта, повтор с тем же ключом, отсутствие дубля и понятный отказ скачивания. [Чек-лист](gui_acceptance.md) |
| Сопровождение | Старые протоколы привязаны к разным SHA, названия профилей могут скрывать реального поставщика | В каждом протоколе указывать SHA, провайдера и digest, отделять результат сценария от полного прогона |
