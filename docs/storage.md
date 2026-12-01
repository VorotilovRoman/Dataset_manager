## Stage 3-I — реальный S3-store TCP и PostgreSQL SHA race (01.12.2026)

**Принятый Windows SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** 12/12 SQLite contracts, 17/17 S3 fake faults, 5/5 real PG17, 6/6 real SILO, 2 × 128 МиБ parallel на каждом из трёх storage с SHA/dedup/cleanup, **344 passed / 22 skipped** backend; backend uvicorn peaks SQLite/PG/SILO **729,46 / 651,16 / 426,47 МиБ** (на хосте с 24 CPU, **не** 4 vCPU/8GiB/SSD).

**Новый CODE / WINDOWS NOT RUN:** `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — обрывы **backend→S3 PUT** и **S3→backend GET** на теле 128MiB, 503/fail-closed/restart/orphan/SHA; PG17 8 настоящих concurrent contenders на одном SHA, 1 Asset и корректные links/audits, негативная auth/SQL search, `EXPLAIN (ANALYZE, BUFFERS)` и индексы. **19** новых unit-tests, backend ориентир **363/22** (не проверено Windows). Нет автоматического merge и Actions. Сохраняющиеся ниже старые `NOT RUN` — история прежних SHA. [План](stage3_i_s3_tcp_pg_race.md).

---

## Stage 3-I — результаты Windows parallel 128 МиБ приняты (01.12.2026)

**Точный проверенный SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` PASS. SQLite contracts **12/12**, S3 fake faults **17/17**, PG17 real **5/5**, SILO real **6/6**, unit параллельной передачи **7/7**, на каждом из 3 storage одновременно отправлены и загружены **два разных файла по 128 МиБ** (SHA, 2 Asset/link, dedup, cleanup), backend **344 passed / 22 skipped**. Исторический пик RAM uvicorn SQLite/PG17/SILO **729,46 / 651,16 / 426,47 МиБ**, времена циклов **2,836 / 21,956 / 9,336 с**; target 4vCPU/8GiB/SSD **НЕ аттестован**.

**Незакрыто:** physical TCP abort между uvicorn и S3 во время 128MiB PUT/GET, journal/replay/orphan validation; PG17 dedup concurrency, SQL negative security и EXPLAIN; после них target 4vCPU/8GiB/SSD gate. Старые `CODE/WINDOWS NOT RUN` ниже относятся к прежним SHA и сохранены как история. [План](stage3_i_parallel_128.md). `master`/Actions не менять.

---

## Stage3-I — storage acceptance vs новая parallel нагрузка (01.12.2026)

Windows SHA `518db73`: настоящий TCP abort/commit/dedup GET на SQLite/PG17/SILO 3/3, одиночный NFR05 128MiB+1/413/SHA ×3, PG17 real rollback и 6 SILO real MinIO SDK fault/replay tests **PASS**. **Новый CODE / WINDOWS NOT RUN:** два разных TIFF 128MiB одновременно POST/GET ×3, SHA, два Asset/link без phantom, повторный dedup, CPU/peak RSS и очищенный disposable store. *Реальный* S3 TCP outage **посреди** 128MiB PUT/GET, SQL concurrency/security matrix, target 4vCPU/8GiB/SSD остаются OPEN. [План](stage3_i_parallel_128.md).

---

## Stage 3-I — HTTP transport correctness не равно StorageRepository acceptance (01.12.2026)

Windows `9e240db`: 14/15 HTTP с GET cancel FAIL, после fail-fast PG17/SILO TCP, Qt/React и NFR NOT RUN. Новый client-side `select` readiness и idle/total timeouts + `Connection: close`/Content-Length/sha checks опубликованы, **WINDOWS NOT RUN**, прогноз 23 HTTP/48 PySide6. SQL/S3 репозитории и REST API не менялись. Продолжают быть OPEN: реальная parity TCP faults SQLite/PG17/SILO на новом SHA, S3 intent/recovery, SQL concurrency/security, parallel 128 МиБ и 4vCPU/8GiB/SSD. [План](stage3_i_batch_plan.md).

---

## Stage 3-I — результаты real TCP на SQLite/PG17/SILO (30.11.2026)

Windows `91139c2`: Docker Linux Engine READY, SQLite incomplete POST/lost HTTP reply/concurrent duplicate upload PASS; **SQLite GET cancellation FAIL**, поэтому PostgreSQL17, SILO/S3 и 128 МиБ в этом прогоне NOT RUN. Повтор `--local` показал тот же GET FAIL. Новый client-only `read1` + фаза body reader ещё не проверен на Windows; SQL/S3 репозитории не изменялись. Исторический PG17 GET FAIL на `014c8b7` остаётся OPEN; real S3 fault/recovery, parallel 128 МиБ и 4vCPU/8GiB/SSD остаются OPEN. [План](stage3_i_batch_plan.md).

---

## Stage 3-I — Docker preflight BLOCKED, состояние провайдеров (01.12.2026)

Windows `4835689`: `--full` остановился на `docker info | findstr` до попытки подключения к PostgreSQL или SILO; на этом SHA **не выполнен ни один storage тест**, состояние daemon пока неизвестно. Новый Python preflight и явная `--local` матрица реализованы, Windows NOT RUN. Предыдущие результаты PG17 incomplete POST/lost reply PASS + cancelled GET FAIL (`014c8b7`) остаются только историческими; SILO не проверялся в том TCP прогоне. PostgreSQL/SILO проверять исключительно в disposable контейнерах после подтверждения Linux Engine; `--local` не удостоверяет хранилища. [План](stage3_i_batch_plan.md).

---

## Stage 3-I — дополнение к текущей матрице хранилищ

В новом клиентском коде socket удерживается отдельно при HTTP/1.0 `Connection: close`, а независимый watchdog завершает медленно поступающий ответ в абсолютный deadline. Усиленный TCP runner проверяет concurrent identical POST, truncated GET и stalled original timeout **на SQLite, PG17, SILO**; эти новые сценарии **WINDOWS NOT RUN**. Единый `scripts/test_stage3_i_extended_matrix.cmd` объединяет TCP/Qt/React/backend; `--full` опционально добавляет существующие 128MiB граничные тесты. Настоящая *параллельная* передача 128MiB, S3 intent/recovery и целевой 4vCPU/8GiB профиль остаются OPEN. [Текущий план](stage3_i_batch_plan.md).

---

## Stage 3-I — TCP GET cancellation, provider consistency и будущие NFR (01.12.2026)

Факт `014c8b7`: SQLite incompleted POST/lost response/GET cancel PASS; реальный PostgreSQL17 incomplete POST + lost commit response/dedup PASS, **GET cancel FAIL**; SILO/S3 NOT RUN из-за fail-fast. Backend 319 pass/22 skipped. Новый клиентский fix удерживает TCP socket для HTTP/1.0 response, real TCP suite добавляет concurrent dedup, truncated GET и deadline на всех storage providers. Тестовая версия **CODE / WINDOWS NOT RUN**. Опция `--full` общей матрицы запускает уже существующие реальные 128MiB boundary + PostgreSQL rollback/SILO fault, но это не параллельная передача двух 128MiB и не целевой 4vCPU/8GiB/SSD сертификат. [План проверки хранилищ](stage3_i_batch_plan.md), [протокол](acceptance.md).

---

## Stage 3-I: TCP-прерывания Asset транспорта и consistency (01.12.2026)

На изолированном SQLite backend real socket cut неполного multipart POST и потеря клиентского ответа после server commit прошли Windows gate SHA `1d44ae3`; SHA/dedup, прерывание GET и file cleanup PASS. Это не подтверждает транзакционную паритетность PostgreSQL17/SILO. Для этих хранилищ создан `scripts/run_stage3_tcp_abort_provider.py` с **новыми** ephemeral `postgres:17-alpine` и SILO container, отдельным DB/bucket/prefix, пустым store attestation и проверкой cleanup; текущий статус **CODE, WINDOWS NOT RUN**. Проверки S3 intent/replay после сетевой ошибки, SQL конкуренции, orphan объектов, concurrent 128MiB и 4vCPU/8GiB/SSD остаются в плане. [Нормативный чек-лист](stage3_transfer_cancellation.md); [протокол испытаний](acceptance.md).

---

# Два режима хранения — требования и состояние

> **Уточнение учебного проекта (18.11.2026):** PostgreSQL — основная реляционная СУБД для сдачи и тестов на чистой БД; SQLite — разработка/локальные тесты, S3/SILO — независимая альтернативная реализация. Наличие 16 бизнес-таблиц, 2 таблиц probe и индексов — только схема, а не готовый CRUD/seed. Подробности: [course_requirements.md](course_requirements.md), [roadmap.md](roadmap.md).


## SQL

- `STORAGE_MODE=sql` и `DATABASE_URL=sqlite:///...` или `postgresql+psycopg://...`.
- SQLAlchemy 2.x; Alembic `0001_initial` при старте (`AUTO_MIGRATE=true`).
- 16 бизнес-таблиц (`domains`, `projects`, `assets`, `asset_blobs`, `asset_previews`, `project_assets`, `classes`, `annotation_sets`, `annotation_revisions`, `image_labels`, `object_annotations`, `datasets`, `dataset_versions`, `dataset_items`, `jobs`, `audit_events`) и 2 технические проверочные таблицы. Версия Alembic хранится в `schema_migrations`.
- Файлы в `asset_blobs.data` и `asset_previews.data` (LargeBinary/BLOB/BYTEA), никогда не во временном каталоге как постоянный источник.
- Статус provider = `sqlite` или `postgresql`.

## S3

- `STORAGE_MODE=s3` и S3_*; SQL не нужен, `DATABASE_URL` игнорируется.
- Schema marker: `<prefix>/system/schema.json`. В дальнейшем `records/<entity_type>/<uuid>.json`, `blobs/sha256/ab/<sha256>` и `previews/<asset_uuid>/thumb.webp`.
- Для текущей проверки: временные `system/probes/<uuid>.json/.bin`, которые удаляются после чтения.
- S3 не поддерживает кросс-объектные ACID-транзакции, поэтому на следующих этапах — порядок записей, неизменяемые ревизии, обнаружение сиротских объектов и один writer.
- Не допускать распределённой конкурентной записи до реализации/проверки соответствующего протокола.

## Обновления и перенос

- Схема SQL эволюционирует через новые ревизии Alembic. Не редактируйте старую миграцию при обновлениях.
- Миграция данных SQL↔S3 и SQLite↔PG **не реализована на этапе 1**, запланирована на этапе 6. Простая смена `DATABASE_URL` или `STORAGE_MODE` не переносит данные.
- Примерные параметры облачного S3 не подтверждены на конкретном поставщике: проверка сейчас ориентирована на MinIO и тестовый SDK.

## Практическое переключение на Windows

Полная инструкция — [storage_switching.md](storage_switching.md). Локальная конфигурация хранится в `config/storage-profiles.local.json` (вне Git); `.env` обновляется скриптом, backend перезапускается. Используются PostgreSQL на 5433 и SILO (S3 API) на 9000. Автоматическая проверка настоящих контейнеров и frontend: `scripts\test_storage.cmd`.
