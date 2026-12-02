> **Stage 3 Closeout (02.12.2026): CODE / WINDOWS NOT RUN.** Реализован пакет исправлений по замечаниям заключительного аудита: единый verified stream, SQLite incremental write, S3 bounded spool/readiness, full-resolution first-frame display, принадлежности/даты/описание/целостность в обоих GUI и расширенная регрессия. Предыдущие 9/9 на 10d7f5f относятся к прежнему коду. Проверка: `scripts/test_stage3_closeout.cmd --full`. TARGET и CI/CD остаются на Stage 6.5. [Реализация и ограничения](stage3_closeout.md).

> **02.12.2026 — актуальное решение:** Stage 3 development-host regression **ACCEPTED 9/9** (tested SHA 10d7f5f), функциональная аттестация с открытыми замечаниями. По решению владельца TARGET перенесён в обязательный [предрелизный этап MVP](mvp_pre_release_plan.md) вместе с CI/CD; нормативные требования сохранены, TARGET NOT RUN. [Заключительный аудит и остаток работ](stage3_final_audit.md). Исторические статусы ниже относятся к своим SHA, а не к текущим задачам.

## Stage 3-I — новый пакет S3 TCP + PostgreSQL SHA race (01.12.2026)

**Последний фактический Windows PASS: SHA `bac3fe1736976480801b06a3eba51502286c0d08`** — `test_stage3_i_integrity_parallel.cmd --full` завершился полностью: 12/12 SQLite contracts, 17/17 S3 fake faults, 5/5 PostgreSQL17 real, 6/6 SILO real, три provider × **2 одновременных разных 128MiB TIFF**, SHA/link/dedup/cleanup; backend **344 passed / 22 skipped**. Измерены uvicorn peak RSS SQLite **729,46 МиБ**, PG17 **651,16 МиБ**, SILO **426,47 МиБ** и времена **2,836 / 21,956 / 9,336 с**. Тестовый хост имеет 24 CPU, **не** целевую конфигурацию 4 vCPU / 8 ГиБ / SSD.

**СЛЕДУЮЩИЙ CODE COMMITTED / WINDOWS NOT RUN:** `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — настоящий socket cut **backend↔S3** посреди 128MiB `PUT` и `GET`, 503 fail-closed, restart/recovery, 0 phantom/orphan и повторный SHA; PostgreSQL17 **8 конкурентных клиентов с одинаковым SHA**, ровно один глобальный Asset и корректные links/audits, негативная авторизация/SQL query, `EXPLAIN (ANALYZE, BUFFERS)` без искусственного требования `Index Scan`. Добавлены **19 unit tests**; backend ориентир **363 passed / 22 skipped**, не проверен на Windows. Остаются target hardware 4vCPU/8GiB/SSD и расширенные cross-transaction S3/SQL fault matrices. Старые `NOT RUN` ниже относятся к предыдущим коммитам, не к `bac3fe1`. `master` и GitHub Actions не трогать. [Актуальный план](stage3_i_s3_tcp_pg_race.md).

---

## Stage 3-I — фактическая приёмка параллельных 128 МиБ (Windows, 01.12.2026)

**ACCEPTED на SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` — 12/12 SQLite SQL contracts, 17/17 S3 fault contracts, real PG17 5/5, real SILO 6/6, parallel runners 7/7 unit и 2 × 128 МиБ **на каждом из трёх хранилищ** (SHA, два независимых Asset/link, dedup, cleanup), backend **344 passed / 22 skipped**. Циклы SQLite/PG17/SILO **2,836 / 21,956 / 9,336 с**, пик RSS отдельного uvicorn **729,46 / 651,16 / 426,47 МиБ**. **Проверено на Windows-хосте с 24 логическими CPU; не аттестовано на 4 vCPU / 8 ГиБ / SSD.**

**Остаётся OPEN:** реальный TCP-обрыв между backend и SILO непосредственно при 128MiB S3 PUT/GET + restart/replay/orphan; расширенная PostgreSQL race/security/EXPLAIN матрица; ограниченная целевая аппаратная конфигурация. Новые проверки не считать PASS до запуска. Предыдущие `CODE/NOT RUN` ниже — история других SHA. `master` и GitHub Actions не менять. [Подробный план](stage3_i_parallel_128.md).

---

## Stage3-I — архитектура parallel NFR и состояние проверок (01.12.2026)

Предыдущий полный Windows `--full` на SHA `518db73` **PASS**: HTTP, Qt, React, TCP ×3; одиночные 128MiB+1/413/SHA ×3; backend 334/22. Новый `run_stage3_i_parallel_nfr.py` — два barrier-синхронизированных разных 128MiB POST и одновременно два GET, проверка distinct Asset/link/sha и repeat dedup; отдельные disposable backend/provider, metrics uvicorn CPU/peak RSS, fail-closed cleanup. **CODE / WINDOWS NOT RUN**. Установленный 4vCPU/8GiB/SSD target не симулируется, S3 mid-128MiB TCP outage и SQL races остаются OPEN. [План](stage3_i_parallel_128.md).

---

## Stage 3-I — отменяемый HTTP socket polling на Windows (01.12.2026)

Факт `9e240db`: 14/15 HTTP, cancelled HTTP/1.0 GET FAIL, дальнейшие E2E не выполнялись. Новый `TransferControl` сохраняет socket, запрашивает через `select.select` readiness с шагом до 100 мс и проверяет отмену до `getresponse()` и каждого `read1()`; раздельно ограничивает idle timeout и общий watchdog deadline, учитывает SSL pending. GET/POST `Connection: close` для полного опустошения BufferedReader, `isclosed()` перед следующим polling, проверка Content-Length/SHA до записи. **Windows NOT RUN**, ожидается 23 HTTP/48 PySide6. [План](stage3_i_batch_plan.md).

---

## Stage 3-I — корректная отмена потокового HTTP тела на SQLite (30.11.2026)

Журнал `91139c2`: Docker Linux Engine READY, 11/11 TCP guards, три SQLite POST/concurrent dedup проверки PASS, **original GET cancel FAIL** ещё до PG17/SILO. Причина окончательно не установлена. Новый клиентский `HTTPResponse.read1(CHUNK)` отдаёт уже доступные байты вместо ожидания полного 1 МиБ, даёт больше точек `TransferControl.check()`; `mark_reading_body()` синхронизирует live TCP отмену с фактической фазой чтения; ошибки классифицируются по потоку, коду и длительности. Socket shutdown/watchdog сохранены. Новый код **WINDOWS NOT RUN**; серверная архитектура, REST, SQL/S3 адаптеры не менялись. [План](stage3_i_batch_plan.md).

---

## Stage 3-I — независимый Docker preflight и локальный GUI gate (01.12.2026)

Windows SHA `4835689`: остановка `--full` **до старта тестов**, прежний CMD `docker info | findstr` подавлял ошибку; это не доказательство поломки Docker Engine или приложения. В новом runner `scripts/stage3_docker_preflight.py` использован `subprocess.run` с аргументами без shell, отчётливо различаются CLI missing, daemon unavailable, Windows container mode, timeout и unexpected output. `--local` запускает изолированные SQLite TCP + локальные Qt + React Chromium SQLite + backend без Docker; `--full` сохраняет строгий Linux Engine gate для PostgreSQL/SILO и 128MiB boundary. 8 новых guards, Windows NOT RUN. REST, StorageRepository, рабочие базы и тома не менялись. [Крупный план](stage3_i_batch_plan.md).

---

## Stage 3-I — фиксация отключённого response socket и крупная тестовая матрица (01.12.2026)

Проблема: после `getresponse()` у HTTP/1.0 `Connection: close` `HTTPConnection.sock` может быть `None` при активном `HTTPResponse.read()`; отмена Qt worker не прерывала I/O до socket timeout. На Windows SHA `014c8b7` этим симптомом завершилась реальная PG17 fault-матрица; серверные incomplete POST и lost-201 reconciliation прошли. В новом `TransferControl.track_socket()` сохраняется socket после GET request / POST endheaders и перед чтением ответа; `cancel()` делает shutdown именно удержанного socket; общее ограничение времени применяется к блокирующему recv, а watchdog прерывает даже slow-drip поток, сбрасывающий socket timeout. Добавлены delayed HTTP/1.0 tests, truncated GET/deadline и реальная concurrent dedup для всех 3 provider TCP; единая матрица Qt+React+backend+NFR (explicit `--full`). **Новый код не проверен Windows.** Следующие крупные пакеты: S3 intent/recovery и PG security/races, parallel 128MiB и ограничения ресурсов. [Текущий архитектурный/испытательный план](stage3_i_batch_plan.md).

---

## Stage 3-I — real TCP fault provider extension (01.12.2026)

Проверена на Windows реальная SQLite HTTP передача с оборванным multipart POST, потерянным ответом после успешного commit и прерванным GET: **PASS SHA `1d44ae3`**, backend 314/22. **Новый код, ещё не принятый:** `scripts/run_stage3_tcp_abort_provider.py` запускает *отдельный* `postgres:17-alpine` или SILO/MinIO `docker run --rm` с ephemeral 127.0.0.1 портами, отдельным Uvicorn и уникальным bucket/prefix, повторно проверяет все три сценария через client HTTP и TCP proxy; жёсткий empty-store preflight и fail-closed cleanup. Никаких изменений общего REST или SQL/S3 адаптера. Новый provider gate имеет статус **CODE, WINDOWS NOT RUN**. Следующий архитектурный риск — реальный S3 intent/journal interruption и восстановление при restart, SQL races/security и параллельная NFR-05 на 128 МиБ. [План](stage3_transfer_cancellation.md).

---

## Stage 3-I — HTTP cancellation подтверждена на Windows; серверная TCP-согласованность — следующий gate

Для проверенного SHA `f859ac9`: PySide6 socket cancellation/timeout + React AbortController успешно прошли локальные тесты и 3-provider GUI E2E; backend 310 passed / 22 skipped. Теперь в `scripts/run_stage3_tcp_abort_sqlite.py` добавлен **отдельный fail-closed одноразовый** SQLite backend + тестовый TCP proxy для двух границ POST (обрыв multipart до завершения тела и потеря ответа после успешного commit), проверок GET/SHA/дедупликации и остановки клиента посреди оригинального GET. Proxy никогда не подключается к рабочему профилю: новый порт, token, SQLite-файл и отдельное подмножество путей. **Скрипт ещё не выполнялся на Windows, его результаты не являются доказательством отказоустойчивости.** Дальше PG17 SQL race, SILO intent/recovery и нагрузка 128MiB на целевой системе. [Критерии приёмки](stage3_transfer_cancellation.md).

---

## Stage 3-I — управление отменой бинарных передач (новый код, 01.12.2026)

**Архитектурное изменение находится только в клиентах; server REST/SQL/S3 contracts не менялись.** У PySide6 отдельный `frontend_2/app/api/transfer.py::TransferControl` управляет `HTTPConnection`, shutdown активного сокета, событием отмены и deadline. `GalleryPage` инвалидирует поздние Qt callbacks, а `ImageDialog` предоставляет Cancel непосредственно в модальном окне. У React индивидуальные `AbortController` управляют POST и GET original; при unmount Viewer загрузка оригинала отменяется. После отмены download целевой файл не заменяется без проверки SHA, temp `.part` удаляется. Отмена POST — **клиентская**, не гарантирует rollback в SQL/S3; необходим отдельный server reconciliation/fault runner. Новый код **WINDOWS NOT RUN**. [Подробный план и NFR](stage3_transfer_cancellation.md).

---

# Архитектура и размещение модулей

## Stage 3-D — автономный AssetRepository в S3 (историческое описание раннего среза)

В режиме `storage_mode=s3` FastAPI использует `S3Backend` и независимые `S3CatalogRepository` и `S3AssetRepository`. Оба компонента **разделяют один RLock в процессе**; другой экземпляр сервера для того же bucket/prefix как второй writer **не поддерживается**. Никакие SQLite или PostgreSQL для S3 Asset не открываются. Оригинал immutable SHA-keyed binary object, preview отдельный WEBP, metadata/link/audit JSON в том же bucket.

В отличие от SQL ACID-транзакции, S3 использует **write-ahead intent для метаданных/ссылки/audit после staging проверенных binary объектов**. Сбой после intent → fail-closed до restart/replay, конфликт при recovery не переписывается безусловно. Сбой до intent оставляет невидимые для API orphan staged objects; garbage collection ещё не разработан. Публикация в RAM index происходит только после удаления intent, source/preview при чтении хэшируются. Новый код и его fake fault tests **не имеют Windows PASS; real MinIO отдельный обязательный gate**.


```text
frontend (React/TS) ───┐
                       ├── REST /api/v1 ──> FastAPI routers
frontend_2 (PySide6) ──┘
                                             │
                                      application services
                                             │
                                   storage/contracts (ports)
                                        ╱             ╲
                                SQLBackend          S3Backend
                                SQLite/PG           SILO/S3 API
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
- `storage/s3`: автономный `catalog_repository.py` — JSON, RAM-индекс, revision, журнал, восстановление и ограничения one-writer.
- `storage/migration`: канонический перенос на этапе 6.
- `imaging`: чтение изображений / метаданные / миниатюры (этап 3).
- `exports`: YOLO export (этап 6).
- `jobs`: очередь задач (этап 6).
- `frontend/src/features`: модули основного веб-интерфейса React/TypeScript.
- `frontend_2/app/api`: самостоятельный Python HTTP-клиент для `/api/v1`, без импорта backend.
- `frontend_2/app/ui`: нативные Qt Widgets, QThread для фоновых HTTP-запросов.

Общими для двух frontend остаются только **FastAPI + OpenAPI-контракт**. Клиенты не обращаются к SQL/S3 напрямую и не используют общий UI-код. Настольный frontend запускается независимо от браузера и Vite, см. [frontend_2.md](frontend_2.md).

## Правила следующего этапа

1. Идентификаторы UUIDv4, метки даты в UTC, оригиналы неизменяемы.
2. Каталог хранит только metadata, binary загружается отдельно.
3. Функциональные контрактные тесты должны выполняться с SQL и S3 без изменений.
4. При S3 источник истины — bucket. In-memory индекс является восстановимым кэшем.
5. Для SQL бинарные данные остаются в той же СУБД, что и metadata.
6. Промышленный многопроцессный S3-writer, DICOM, ML — за рамками MVP.

## Актуальное решение для Stage 3 — PLAN ONLY (29.11.2026)

Stage 2 Domain/Project/Class принят по Windows и находится в `master`; ранние записи о незавершённой feature-ветке **ниже — исторические**. Следующий этап не переписывает существующие контроллеры и storage-адаптеры, а расширяет ту же границу `REST → Application Services → ports → SQL | автономный S3` для Asset, BinaryStore и ProjectAsset связей. SQL хранит BLOB в той же БД; S3 хранит JSON+blobs+previews только в bucket и использует существующий one-writer journal/recovery. `0001`/`0002` неизменяемы; новая миграция — только для действительно недостающих полей. React и PySide6 общаются только с REST, независимо. Подробный [план Stage 3](stage3_implementation_plan.md) содержит контракт, угрозы и проверочную матрицу; **код Stage 3 ещё не реализован**.

## Историческое состояние архитектуры после принятого этапа 1.1

- Оба frontend запускаются независимо и работают с **одним** REST API. React остаётся основным web UI; PySide6 — дополнительный desktop UI. Общая библиотека UI между ними не предполагается.
- Функции этапа 1 ограничены системными статусами и диагностикой. Предметные сервисы проектов, изображений и аннотаций ещё не реализованы, даже если SQL-таблицы для них существуют.
- `storage/contracts` содержит начальные интерфейсы диагностического хранения. Полные интерфейсы `CatalogRepository`, `AssetRepository`, `AnnotationRepository`, `DatasetRepository` и др. необходимо формализовать и реализовать поэтапно, начиная с этапа 2.
- Этап 1.1 принят на `master` (`cbafa69`), 4/4 job GitHub Actions SUCCESS, полная Windows-матрица PASS. Отдельно задокументированы [статус инфраструктуры](stage1_status.md), [приёмка](acceptance.md) и [desktop frontend](frontend_2.md).
- Выбранный провайдер переключается скриптами и перезапуском backend; обе GUI используют активный провайдер. Синхронизация/миграция пользовательских данных между провайдерами пока не реализована.

## Реализованная декомпозиция хранения каталога этапа 2 (GUI/seed ещё в плане)

Полный порядок разработки и проверки — [stage2_implementation_plan.md](stage2_implementation_plan.md).

```text
React / PySide6
       |
  /api/v1 (Bearer + Pydantic DTO + standard HTTP errors)
       |
   CatalogService (domain validation, pagination, revision, transaction semantics)
       |
   CatalogRepository (typed interface, no ORM/boto3)
       +--------------------------+
       |                          |
 SQLCatalogRepository      S3CatalogRepository
 PostgreSQL / SQLite       S3/SILO JSON + rebuildable RAM index
 transactions, FK,         one-writer, revision checks,
 UNIQUE, CHECK             recovery/compensation protocol
```

- Каталог этапа 2: `Domain` (иерархия), `Project` (мягкое удаление), `Class` (архивирование). SQL-таблицы уже существуют, но предметные маршруты и репозитории пока отсутствуют.
- Новые свойства `revision` и при необходимости `name_search` реализуются **новой миграцией Alembic `0002`**; историческая `0001_initial` зафиксирована. Для S3 номер версии отдельного JSON-документа и номер схемы хранилища не смешивать.
- Публичное поведение — одинаковое для SQL/S3: `GET/POST/PATCH/DELETE`, пагинация, фильтры, `If-Match`/ETag, уникальность, корректный 404/409/412/422/428; различия внутренней атомарности отражаются в адаптерах и тестах.
- Сервисная логика не импортирует SQLAlchemy или boto3; React/PySide6 не читают базу и bucket напрямую.
- Массовая загрузка файлов, галерея, побайтное хранение оригиналов и глобальная дедупликация остаются задачами **этапа 3**.

## Closeout architecture changes

SQL/S3 implement AssetRepository.open_verified_original and check_ready, metadata and membership methods. SQLite blobopen writes/reads, S3 verified disk spool, PostgreSQL read spool and fresh BYTEA parameter; no hybrid store. User description/version in SQL image_metadata JSON updated via revision CAS + audit transaction; S3 optional user_metadata in Asset document, asset_metadata durable intent with immutable-field comparison and audit replay. Old records null/rev1. Display PNG first-frame derived on demand in imaging, never stored as canonical image. [Limitations](stage3_closeout.md).
