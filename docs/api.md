> **02.12.2026 — Stage 3 Closeout ACCEPTED (development host), 9/9 PASS** на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`. Backend 416 passed/22 skipped, PySide6 51/51, Qt stability 8/8, React 12/12 выполненных E2E, live gallery обоих GUI на всех трёх хранилищах, seed 3/3, 1000 PNG и 2×128 МиБ на каждом, Git audit 1512 blobs PASS. Функциональный объём Stage 3 принят в испытанных границах; TARGET/CI/CD — обязательный Stage 6.5, NOT RUN. [Протокол и ограничения](stage3_closeout.md). Следующий функциональный этап — Stage 4. Исторические записи ниже сохраняются для трассировки SHA.

## Stage 3-I — новый пакет S3 TCP + PostgreSQL SHA race (01.12.2026)

**Последний фактический Windows PASS: SHA `bac3fe1736976480801b06a3eba51502286c0d08`** — `test_stage3_i_integrity_parallel.cmd --full` завершился полностью: 12/12 SQLite contracts, 17/17 S3 fake faults, 5/5 PostgreSQL17 real, 6/6 SILO real, три provider × **2 одновременных разных 128MiB TIFF**, SHA/link/dedup/cleanup; backend **344 passed / 22 skipped**. Измерены uvicorn peak RSS SQLite **729,46 МиБ**, PG17 **651,16 МиБ**, SILO **426,47 МиБ** и времена **2,836 / 21,956 / 9,336 с**. Тестовый хост имеет 24 CPU, **не** целевую конфигурацию 4 vCPU / 8 ГиБ / SSD.

**СЛЕДУЮЩИЙ CODE COMMITTED / WINDOWS NOT RUN:** `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — настоящий socket cut **backend↔S3** посреди 128MiB `PUT` и `GET`, 503 fail-closed, restart/recovery, 0 phantom/orphan и повторный SHA; PostgreSQL17 **8 конкурентных клиентов с одинаковым SHA**, ровно один глобальный Asset и корректные links/audits, негативная авторизация/SQL query, `EXPLAIN (ANALYZE, BUFFERS)` без искусственного требования `Index Scan`. Добавлены **19 unit tests**; backend ориентир **363 passed / 22 skipped**, не проверен на Windows. Остаются target hardware 4vCPU/8GiB/SSD и расширенные cross-transaction S3/SQL fault matrices. Старые `NOT RUN` ниже относятся к предыдущим коммитам, не к `bac3fe1`. `master` и GitHub Actions не трогать. [Актуальный план](stage3_i_s3_tcp_pg_race.md).

---

## Stage 3-I — фактическая приёмка параллельных 128 МиБ (Windows, 01.12.2026)

**ACCEPTED на SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` — 12/12 SQLite SQL contracts, 17/17 S3 fault contracts, real PG17 5/5, real SILO 6/6, parallel runners 7/7 unit и 2 × 128 МиБ **на каждом из трёх хранилищ** (SHA, два независимых Asset/link, dedup, cleanup), backend **344 passed / 22 skipped**. Циклы SQLite/PG17/SILO **2,836 / 21,956 / 9,336 с**, пик RSS отдельного uvicorn **729,46 / 651,16 / 426,47 МиБ**. **Проверено на Windows-хосте с 24 логическими CPU; не аттестовано на 4 vCPU / 8 ГиБ / SSD.**

**Остаётся OPEN:** реальный TCP-обрыв между backend и SILO непосредственно при 128MiB S3 PUT/GET + restart/replay/orphan; расширенная PostgreSQL race/security/EXPLAIN матрица; ограниченная целевая аппаратная конфигурация. Новые проверки не считать PASS до запуска. Предыдущие `CODE/NOT RUN` ниже — история других SHA. `master` и GitHub Actions не менять. [Подробный план](stage3_i_parallel_128.md).

---

## Stage3-I — HTTP/TCP принят, параллельный REST NFR следующий (01.12.2026)

Windows SHA `518db73`: TCP/GET cancellation+SHA 3 providers PASS, HTTP 23/23, backend 334/22. Новый batch двух одновременных разных TIFF 128MiB по SQLite/PG17/SILO и subsequent dedup/status проверки — **WINDOWS NOT RUN**. API endpoints и контракт не менялись, клиентская отмена не равна серверному rollback. [План](stage3_i_parallel_128.md).

---

## Stage 3-I — HTTP GET/POST polling, server REST unchanged (01.12.2026)

Windows SHA `9e240db`: Docker PASS, HTTP 14/15 (GET cancel FAIL), всё последующее NOT RUN. Новый клиентский `TransferControl.wait_for_body_data` делает короткий `select()` до чтения GET/POST response, отличает idle timeout от total deadline. `assets.py`: `Connection: close`, корректная проверка `HTTPResponse.isclosed()`, HTTP Content-Length перед `.part`, SHA и атомарная замена. **CODE / WINDOWS NOT RUN**, прогноз 23 HTTP, 48 PySide6. Серверная схема REST и StorageRepository не менялись. [План](stage3_i_batch_plan.md).

---

## Stage 3-I — зафиксированный SQLite original GET cancellation FAIL (30.11.2026)

На SHA `91139c2` Docker PASS, TCP safety 11/11, POST без полного тела, lost-201 и concurrent dedup PASS, но **SQLite GET cancel FAIL** и при `--full`, и `--local`; следующие REST/SQL/S3 проверки не выполнялись. Это пока не доказывает дефект серверного REST: клиентский `download_original` обновлён до `HTTPResponse.read1(CHUNK)` с проверкой cancellation после полученных фрагментов, а runner синхронизирован с входом в чтение тела. Новые тесты многомегабайтного original SHA и отмены **не подтверждены Windows**. REST contract и server-side StorageRepository не менялись. [План](stage3_i_batch_plan.md).

---

## Stage 3-I — preflight Docker без изменения REST API (01.12.2026)

Windows SHA `4835689`: `--full` остановился **до тестов** на Docker preflight; это не REST/SQL/S3 FAIL, причину доступности daemon старый `cmd | findstr` не раскрывает. Новый Python preflight и Docker-free `--local` реализованы, Windows NOT RUN. Схема API и серверная бизнес-логика **не менялись**. Настоящий PG17 cancelled GET FAIL на прежнем `014c8b7` остаётся открытым до нового прогона; SILO/S3 также не проверен на новом SHA. [План и команды](stage3_i_batch_plan.md).

---

## Stage 3-I — GET cancel PostgreSQL FAIL и расширенный HTTP integrity gate (01.12.2026)

**Факт Windows SHA `014c8b7`:** SQLite HTTP/TCP весь PASS; PG17 incomplete POST и lost 201/dedup PASS, но отмена длительного GET **FAIL**; SILO не выполнялся; backend 319/22 PASS. Контракт REST не изменялся. Новый клиент PySide6 теперь удерживает сокет HTTP/1.0-ответа за пределами `HTTPConnection.sock`, поддерживает deadline в blocking recv и независимый watchdog для slow-drip; реальные тесты теперь включают concurrent duplicate upload, short GET body и timeout. **CODE / WINDOWS NOT RUN** после изменений. Проверки consistency PG/S3 должны выполняться заново; клиентский cancel не гарантирует rollback server POST. [Текущий план](stage3_i_batch_plan.md).

---

## Stage 3-I — фактическая REST-согласованность при TCP-разрывах (01.12.2026)

Windows SHA `1d44ae3`: SQLite REST `POST /api/v1/projects/{project_id}/assets` с неполным multipart **не создал** видимого Asset; потеря ответа после успешного 201 разрешается `GET` каталога без потери SHA и без второго link при повторе; прерванный `GET /api/v1/assets/{asset_id}/file` не повреждает существующий файл, при повторе SHA совпадает. TCP safety 4/4, backend 314 pass/22 skip. Аналогичный реальный PG17/SILO/S3 gate **подготовлен в коде, WINDOWS NOT RUN** (`scripts/test_stage3_tcp_abort_three_providers.cmd`). REST-схема и бизнес-маршруты не изменялись; отмена клиента не эквивалентна транзакционному rollback. [План](stage3_transfer_cancellation.md), [приёмка](acceptance.md).

---

## Stage 3-I — TCP cancellation, серверный commit и REST-семантика (01.12.2026)

Windows на `f859ac9` подтвердил клиентские отмены, Qt/React gallery на SQLite/PG17/SILO и backend 310/22. REST API **не менялся**. Код нового изолированного теста `scripts/run_stage3_tcp_abort_sqlite.py` проверяет, что незавершённый multipart POST не публикует Asset, а после уже подтверждённого сервером POST и потерянного ответа каталог восстанавливается до одного Asset/link с исходным SHA, а повторная отправка дедуплицируется. GET original после клиентского TCP abort должен сохранять прежний файл и не оставлять `.part`. **Новый runner пока CODE / WINDOWS NOT RUN**; провайдерная parity и реальный 128MiB fault остаются OPEN. [План](stage3_transfer_cancellation.md).

---

## Stage 3-I — клиентская отмена бинарного HTTP (01.12.2026)

Новые Cancel и deadline **не меняют REST API**: `POST /projects/{id}/assets[/batch]`, `GET /assets/{id}/file` и MIME/422 сохраняются. PySide6 прекращает свой `HTTPConnection`, React использует `AbortSignal` в `fetch`. Клиентская отмена и timeout **не гарантируют** rollback успешно завершённого POST: после отказа требуется новый GET каталога и проверка SHA доступного оригинала. Новый код ещё НЕ ПРОВЕРЕН Windows E2E; реальный TCP failure/transaction parity остаётся отдельным P0. [Нормативный план](stage3_transfer_cancellation.md).

---

# API v1 — Stage 2 Domain/Project/Class и Stage 3 Asset API (прошлая 3-provider GUI приёмка завершена)

**Base path:** `/api/v1` · JSON · Swagger UI `/docs` · `Authorization: Bearer <API_TOKEN>` на `/storage/*`.

| Method | Path | Auth | Назначение |
|---|---|---|---|
| GET | `/health/live` | Нет | Проверка жизни процесса |
| GET | `/health/ready` | Нет | Проверка состояния активного хранилища |
| GET | `/storage/status` | Bearer | Режим, провайдер, версия схемы, счётчики |
| POST | `/storage/self-test` | Bearer | JSON + binary roundtrip + SHA и очистка |

Ответ состояния:

```json
{
  "mode": "sql",
  "provider": "sqlite",
  "state": "ready",
  "schema_version": 1,
  "records_count": 0,
  "blobs_count": 0,
  "details": {"binary_location": "sql_largebinary", "engine": "sqlite"}
}
```

Запрос с ошибкой:

```json
{"error": {"code": "HTTP_401", "message": "Invalid or missing API token", "details": {}}, "request_id": "..."}
```

## План следующих ресурсов

Domain/Project/Class REST-каталог уже реализован в рабочей ветке для SQLite, PostgreSQL и S3/SILO. Загрузка `assets`, аннотации, датасеты, задания и экспорт запланированы на этапы 3–6. Системные URL этапа 1 остаются прежними.

## Требования курса: ресурсный CRUD (реализован в `master`)

Инфраструктурный `POST /storage/self-test` не считается предметным CRUD. Для итоговой работы обязательны работающие маршруты проектов (они уже есть в [ТЗ](TZ_Image_Dataset_Manager_v1.0.md), и реализованы отдельно в `backend/app/api/v1/catalog.py`):

| Method | Путь | Семантика | Успех / ошибки |
|---|---|---|---|
| GET | `/projects?limit=20&offset=0` | Пагинация `{items,total,limit,offset}` | 200 / 422 |
| POST | `/projects` | Создать проект | 201 / 409 / 422 |
| GET | `/projects/{id}` | Просмотр | 200 / 404 |
| PATCH | `/projects/{id}` | Изменить поля | 200 / 404 / 409 / 422 |
| DELETE | `/projects/{id}` | Логическое удаление | 204 / 404 |
| POST | `/projects/{id}/assets` | Загрузить изображение | реализация этапа 3 |
| GET | `/assets` | Поиск, фильтрация и пагинация | реализация этапа 3 |

Ресурс — существительное, действие — HTTP-метод; 201 для создания, 204 для удаления без тела, 404 для неизвестной сущности, 409 для конфликта, 422 для недопустимых параметров. Для медленных заданий — 202 с `job_id`; API строго версионируется `/api/v1`. Подробный план: [roadmap.md](roadmap.md), критерии: [course_requirements.md](course_requirements.md).

Клиентам React/PySide6 запрещено обращаться к БД напрямую; сеть должна обрабатывать таймауты/статусы/JSON. Пример `notify-gateway` из лекции иллюстрирует разделение на модули, но не является архитектурой, которую нужно копировать в FastAPI.

## Stage 3 — SQL single-file Asset REST принят, batch и request-body guard реализованы без Windows PASS

**Реализовано и подтверждено 7/7 Windows SQL API-тестами (15.31 s):** `POST /projects/{project_id}/assets` — один JPEG/PNG/TIFF/WebP файл `multipart/form-data` с полем `file`, опционально `display_name`; `201` если создана новая связь, `200` при повторе, `Location`/`X-Content-SHA256`. `GET /assets/{asset_id}` — технические метаданные; `GET /assets/{asset_id}/file` — подлинные bytes и исходный MIME; `GET /assets/{asset_id}/thumbnail` — отдельный WebP; `DELETE /projects/{project_id}/assets/{asset_id}` — 204, не удаляет оригинал. Для каждого запроса требуется Bearer. **SQL SQLite тестировано; PostgreSQL репозиторий отдельно 2/2 PASS, PostgreSQL HTTP пока не тестировано; S3 AssetRepository отсутствует → 503**, без скрытой SQL-БД. Проверка максимального размера файла внутри сервиса срабатывает **после** multipart parser; pre-parse body-size, batch, нагрузка и полная регрессия backend после API-коммита остаются открытыми.

**Полный будущий контракт FR-003/010–016:**

**Фактические файлы начального REST-среза:** `backend/app/api/v1/assets.py`, `schemas/assets.py`, `backend/app/services/assets_service.py`; интеграция через `app/main.py`, **7/7 Windows PASS** интеграционных HTTP-тестов `backend/tests/integration/test_asset_api.py` через `scripts/test_stage3_api.cmd`. Общий backend после этого коммита ожидает полный лог. Маршруты list/filter/link-known/PATCH и пакетная загрузка пока **не реализованы**. Подробный контракт и acceptance: [stage3_implementation_plan.md](stage3_implementation_plan.md).

**Новый batch API (код в `stage3`, Windows acceptance ожидается):** `POST /projects/{project_id}/assets/batch`, `multipart/form-data` с повторяемым полем `files`. HTTP 200: `{project_id, total, success, failed, items:[{index,filename,status,asset?,asset_created,link_created,error?}]}`; статусы `created`, `linked`, `already_linked`, `error`. Превышение `max_batch_files` (по умолчанию 20) или `max_batch_bytes` (512 MiB) — общий HTTP 413 до записи Asset. Отдельные ошибки файлов входят в элементы, остальные файлы сохраняются. `UploadBodyLimitMiddleware` контролирует encoded body до парсинга и не доверяет `Content-Length`, используя файл-spool. Лимит дополнен `max_http_multipart_overhead_bytes` (1 MiB) для multipart boundaries/headers. **Пока тесты этого среза не подтверждены и реальный S3 Asset API отсутствует.**
## Stage 3-E — Asset-каталог (SQL implementation; Windows tests PENDING)

**GET** `/api/v1/assets` и `/api/v1/projects/{project_id}/assets` — оба используют `{items,total,limit,offset}`, где каждый элемент: `{asset, project_id, display_name, added_at}`; `asset` — прежний `AssetRead`, без бинарных данных. `GET /assets` дополнительно принимает опциональный `project_id`.

**Фильтры/сортировка:** `limit` 1–100, `offset` неотрицателен, `q` Unicode casefold по оригиналу и (только внутри проекта) по `display_name`, `mime_type` из JPEG/PNG/TIFF/WebP, `created_from/created_to` ISO datetime, `sort` из `created_at` (default `-created_at`), `original_filename`, `byte_size`, `mime_type`, для проектного списка ещё `added_at`. Всегда применяется `id ASC` для равных ключей, `total` после фильтров до `limit/offset`. 422 при неверном поле sort/MIME/date, 404 при неизвестном/удалённом Project. SQL COUNT/SELECT не читают source/preview BLOB.

**POST** `/api/v1/projects/{project_id}/assets/{asset_id}` с JSON `{"display_name":"optional.png"}` или `{}`: 201 для новой связи, 200 для существующей, 404 если Asset/Project неизвестен, 422 для некорректного имени; исходные bytes и SHA не меняются, другая связь остаётся неизменной. Для поддержки Unicode добавлена миграция `0003_asset_search` с backfill старой SQLite/PostgreSQL и двумя индексами. Исторические миграции не редактировались.

**Статус:** код и тесты добавлены в `stage3`, но новые тесты ещё **NOT RUN** на Windows; S3 Asset API продолжает отвечать 503 до реализации S3 repository. Фильтры по `class_id`/`annotation_state` до Stage 4 отсутствуют и **не эмулируются**.

## Stage 3-D — автономный S3 Asset API (код подготовлен, Windows NOT RUN)

На выбранном `storage_mode=s3` теперь создаётся отдельный S3 AssetRepository. **Те же** `/api/v1/projects/{id}/assets`, `/assets/batch`, `/assets`, `/projects/{id}/assets`, `/assets/{asset_id}/file`, `/assets/{asset_id}/thumbnail`, `POST /projects/{id}/assets/{asset_id}`, `DELETE /projects/{id}/assets/{asset_id}` используют единый `AssetService`. Исходный файл и превью в независимых S3 blobs; метаданные и M:N связи в S3 JSON; нет SQL engine.

**Ограничения:** single-writer процесс на bucket/prefix, remote S3 multi-object операции **не ACID**; durable journal, post-write verification, 503 на неоднозначный результат, replay после рестарта. Возможны orphaned staging blobs, GC отложен. Существующая схема S3 v1 не меняется. **Новые тесты и real MinIO endpoint ещё не запускались на Windows.** Старые формулировки «S3 Asset API 503» ниже — исторический статус до этого S3-кода.

## Stage 3-D — границы приёмки S3 Asset

**Подтверждено Windows на `db4ee30`:** in-memory S3 Asset contract+HTTP 17/17 и Asset API 27/27, backend 232 passed / 14 skipped; S3 original+preview+UUID metadata, SHA dedup, journal recovery и 503 fail-closed работали в `MemoryS3Client`. Реальный S3/SILO/MinIO пока **NOT RUN**. В `scripts/test_stage3_minio.cmd` добавлен отдельный безопасный приёмочный сценарий с временным контейнером, случайным loopback портом и реальным boto3; требуется фактический Windows лог. S3 ACID multi-object не обещается, single writer остаётся ограничением.

## Stage 3 — единый REST-паритет Asset четырёх изолированных профилей (проверка ожидается)

Новый общий тест `tests/support/asset_rest_parity.py` выполняет одинаковые запросы и проверки для SQLite, MemoryS3, PostgreSQL17 и настоящего S3/SILO. Набор контрактов: single upload/batch, repeat SHA, project attach/unlink, metadata, original bytes+SHA, WebP, PNG/16-bit TIFF, Unicode/project-name filter, MIME, stable pagination, 401/404/415/422. Тесты не изменяют поведение API и используют только случайные временные хранилища. **Новый parity gate ещё NOT RUN на Windows**. Отдельно ранее подтверждены real MinIO 3/3 и полный backend 236 passed/17 skipped.

## Stage 3-F — React Asset API-клиент

React обращается к `GET /assets` и `GET /projects/{id}/assets` для server paging/search/MIME/sort, `POST /projects/{id}/assets` или `.../batch` через `FormData`, а превью и исходные файлы `GET /assets/{id}/thumbnail|file` получает **только fetch с Bearer Authorization**. Browser `<img src="/api/v1/assets/...">` не используется, т.к. не передаст Bearer token; вместо него короткоживущие `blob:` URL, которые отзываются при unmount. Исходные TIFF **не перезаписываются**: viewer показывает WebP-превью, загрузка — оригинал. Во всех режимах SQLite/PG/S3 используются одни методы API, без специализированных запросов по провайдеру.

**Статус:** Backend REST parity ACCEPTED Windows (29 API, 238 passed/19 skipped). UI код Stage 3-F реализован, **TypeScript/Vite build + Playwright ещё НЕ ПРОВЕРЕНЫ на Windows**, не объявлять готовым.

## Историческая детализация этапа 2 (до слияния с `master`)

**Промежуточное состояние ветки `feature/stage2-catalog-crud`:** 15 маршрутов Domain/Project/Class подключены к SQL и автономному S3. Выполнены SQLite/PostgreSQL тесты и S3 CRUD/REST/restart/fault-injection. Для S3 действуют ограничения one-writer и отсутствие ACID между несколькими объектами; при неопределённом исходе записи — 503 и обязательное восстановление перед повтором. **Этап 2 ещё не готов к слиянию в `master`: seed 2.4 и оба GUI (React 2.5, PySide6 2.6) приняты; финальная приёмка 2.7 не завершена.**

**Подэтап 2.4 — ACCEPTED 22.11.2026:** CLI `python -m app.cli seed --namespace ... --projects 10 --dry-run` и `--apply --confirm-provider sqlite|postgresql|s3-compatible` проверен на трёх реальных хранилищах (Windows 105/8 backend, Qt 12, Compose 3/3, Playwright 3/3, CI 4/4). Создание 3 Domain / 10 Project / 30 Class, идемпотентность, audit, чужие записи и перезапуск — PASS. Подробности: [seed.md](seed.md), [протокол](acceptance.md). Это **не** API endpoint и не приёмка двух GUI.

**Историческая контрольная точка 2.2–2.3:** Windows и GitHub Actions подтвердили реальный S3/SILO CRUD, ETag, пагинацию, restart и REST-паритет. **Позже, 22.11.2026:** seed (2.4) и оба предметных GUI (React 2.5, PySide6 2.6) приняты в feature-ветке. Итоговая приёмка 2.7 ещё не завершена.

**Этап 2.3 — ACCEPTED 21.11.2026:** единый контракт проверен параметризованным набором `test_catalog_rest_parity.py` (SQLite, S3 и реальная PostgreSQL в CI). API документирует ошибки через `CatalogErrorResponse`, CORS открывает `ETag`, `Location`, `X-Request-ID` и принимает `If-Match`; живой REST-каталог проверен в каждом Compose-профиле. Windows: 4/1 REST, 94/7 backend, PySide6 12, Compose/Playwright 3/3, S3 persistence PASS. [CI 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44637940328), PostgreSQL REST 5 passed. Это не приёмка seed и предметных GUI.

**Таблица ниже описывает общий реализованный REST-контракт SQL/S3; seed реализован отдельной CLI-командой, не REST-маршрутом; оба предметных GUI приняты 22.11.2026.**

Нормативный рабочий документ — [stage2_implementation_plan.md](stage2_implementation_plan.md). Этот раздел показывает **целевой** контракт, а не фактический OpenAPI сервера. Реализованные системные URL выше остаются без изменений.

| Группа | Методы и ресурсы | Особенности |
|---|---|---|
| Предметные области | `GET/POST /domains`; `GET/PATCH/DELETE /domains/{id}` | Иерархия, циклы запрещены, DELETE только без дочерних областей и проектов |
| Проекты | `GET/POST /projects`; `GET/PATCH/DELETE /projects/{id}` | Глобальный slug, мягкое удаление, фильтр по domain |
| Классы проекта | `GET/POST /projects/{id}/classes`; `GET/PATCH/DELETE /classes/{id}` | Уникальный code в проекте, цвет #RRGGBB, kind=image/object/both, DELETE = архивирование |

**Единый контракт:** Bearer Token; UUID; `201 Created + Location`, `204 No Content`, стандартные `200/401/404/409/422/503`; `ETag` для чтения, обязательный `If-Match` для изменения или удаления (`428` отсутствует условие; `412` устаревшая версия). Для предметных конфликтов уникальности — `409`. Ответы об ошибках — существующий объект `error + request_id`; никакого текста SQL или S3 credentials.

**Списки:** `{items,total,limit,offset}`, `limit` 1–100, `offset >= 0`, фильтры `q`, `domain_id`/ `parent_id`, `sort` из белого списка, вторичная сортировка `id`. `total` вычисляется после фильтрации, до пагинации. Классы поддерживают `include_inactive`. Серверная нормализация Unicode-поиска должна давать одинаковый результат на PostgreSQL/SQLite/S3.

**Семантика:** повторный POST с занятым slug/code → 409; DELETE удалённого Project → 404; архивный Class остаётся доступен через `GET /classes/{id}`. Публичное создание и изменение классов не позволяют переносить объект в другой проект. Содержимое недоступного ресурса не раскрывается. Проверки ссылок и конфликтов выполняются на уровне сервисов и хранилищ.

Доменная схема уже присутствует в SQL, но новая ревизия Alembic `0002` должна добавляться только для реальных новых полей/индексов. Начальная `0001_initial` не изменяется. S3 реализует тот же REST-контракт независимо от SQL.

**Граница следующего этапа:** `POST /projects/{id}/assets`, загрузка бинарных изображений, `GET /assets`, миниатюры, дедупликация и UI-галерея запланированы на этап 3.


## React CRUD — этап 2.5 (ACCEPTED 22.11.2026)

React использует 15 общих REST-маршрутов Domain/Project/Class для SQLite, PostgreSQL 17 и S3/SILO. Для PATCH/DELETE передаётся `If-Match: "rev-N"`; 412 не перезаписывается автоматически. Успешный DELETE Project логический, Class архивируется. Живые Playwright E2E подтвердили 3/3 профиля, 9/9 сценариев: CRUD, поиск/серверную пагинацию на 21 проекте, конфликт ревизии и 409 при связанных Domain. Windows backend 105/8 и PySide6 12/12 (диагностика), [GitHub Actions 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45026607179). Это не означает готовность предметного PySide6 UI 2.6.


## PySide6 CRUD — этап 2.6 (ACCEPTED 22.11.2026)

Независимый клиент `frontend_2` использует `ApiClient` и те же Domain/Project/Class REST-маршруты, что React, без прямого доступа к SQL или S3. Запросы выполняются через QThread, списки и формы доступны в Qt. Изменение/удаление отправляют `If-Match: "rev-N"`; `412` не приводит к повторному сохранению устаревшей ревизии, связанному Domain возвращается `409`, Project удаляется логически, Class архивируется. Windows `scripts/test_stage2_catalog.cmd`: 20/20 PySide6, 9/9 Playwright, 3/3 Compose и 3/3 живых Qt CRUD, backend 105/8, seed/restart PASS. [GitHub Actions — 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45031980072). Это приёмка 2.6, не всего этапа 2; 2.7 и PR пока открыты.

## Stage 3 Closeout: additive Asset v1 contract

Все маршруты требуют Bearer token; существующие AssetRead, file, thumbnail и upload не меняют JSON-контракт.

| Метод | Путь | Результат |
|---|---|---|
| GET | /assets/{id}/display | PNG первого кадра в исходном пиксельном размере, временный verified stream, оригинал не изменён |
| GET | /assets/{id}/memberships | {items:[{project_id,project_name,display_name,added_at}]} активные проекты |
| GET | /assets/{id}/metadata | {asset_id,description,revision}, ETag "rev-N" |
| PATCH | /assets/{id} | {"description":"..."} или null, If-Match "rev-N"; 200 и новая ревизия, 428 при отсутствии условия, 412 stale, 422 неправильные поля/значения |
| GET | /assets/{id}/integrity | {ok,asset_id,sha256,memberships}, 503 при повреждении |
| GET | /admin/assets/integrity?limit=5&offset=0 | {items:[{asset_id,ok,code}],total,limit,offset,ok}, limit 1..10; только read-only active Assets |

Дата фильтров — UTC; created_from/created_to включительно. Принадлежности изменяются существующими POST/DELETE /projects/{id}/assets/{asset_id}; повтор attach идемпотентен. PATCH описания не меняет SHA, original_filename или исходные факты; без произвольных ключей. Readiness/status возвращают 503 при dirty S3. Для полной диагностики сирот и job-based scan см. Stage 6. См. [Closeout](stage3_closeout.md).
