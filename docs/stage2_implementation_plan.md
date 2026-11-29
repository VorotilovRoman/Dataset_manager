# Этап 2 — подробный план реализации предметного каталога (Domain / Project / Class)

**Статус (29.11.2026): ЭТАП 2.0–2.7 ПРИНЯТ ПО WINDOWS И ОБЪЕДИНЁН С `master`.** Windows-матрица: backend **140 passed / 8 skipped**, Qt **20/20**, React E2E **9/9**, SQLite/PostgreSQL/S3 **3/3**, seed и S3 persistence PASS. [PR № 2](https://github.com/VorotilovRoman/Dataset_manager/pull/2) **MERGED** коммитом [`a6642fd`](https://github.com/VorotilovRoman/Dataset_manager/commit/a6642fdfc61941bfc91b3100df36cb6094a0528a). **GitHub Actions на финальном коде не подтверждён как PASS** и отложен в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3); требование учебного CI/релиза сохраняется.

**Исходная база этапа 2:** `cbafa69` (`master` после этапа 1.1); **итоговое слияние:** `a6642fd` в `master` (29.11.2026).

**Исходная рабочая ветка:** `feature/stage2-catalog-crud` (история разработки); [PR № 2](https://github.com/VorotilovRoman/Dataset_manager/pull/2) объединён с `master`.

**Родительские документы:** [актуальное ТЗ](TZ_Image_Dataset_Manager_v1.0.md), [дорожная карта](roadmap.md), [API](api.md), [учебные требования](course_requirements.md).

## Исторический протокол реализации (результаты 19–29.11.2026)

| Подэтап | Состояние в ветке | Подтверждение |
|---|---|---|
| 2.0 | ✅ Доменные модели, DTO, правила нормализации и каталог-порт | `test_catalog_contracts.py`, Ruff |
| 2.1 | ✅ ПРИНЯТО 19.11.2026 в feature-ветке; SQL CRUD, миграция `0002`, индексы и backfill | SQLite-контракт и REST, 5 реальных PostgreSQL-тестов (CRUD, миграция 0001→0002, конкурентность, rollback, EXPLAIN), Windows 76 passed / 6 skipped, три Compose-профиля PASS, GitHub Actions 4/4 PASS (`c37edd8`) |
| 2.2 | ✅ ПРИНЯТО 20.11.2026 в feature-ветке: S3 CRUD, JSON, RAM-индексы, one-writer и журнал восстановления | Windows: 13/13 S3-тестов, backend 89 passed / 6 skipped, PySide6 12/12, SQLite/PostgreSQL/S3 Compose 3/3, 3 Playwright, SILO restart/persistence PASS; GitHub Actions 4/4 Success (`8e3c042`) |
| 2.3 | ✅ ACCEPTED 21.11.2026: 15 REST-маршрутов, ошибки HTTP, ETag/If-Match, CORS/OpenAPI, пагинация, сортировка, Unicode-фильтрация, soft-delete/archive, восстановление S3 503 | Windows: REST 4 passed / 1 skipped, backend 94 passed / 7 skipped, PySide6 12, Compose 3/3, Playwright 3/3, S3 restart PASS; GitHub Actions 4/4 Success (`751940e`), PostgreSQL REST CI 5 passed |
| 2.4 | ✅ ACCEPTED 22.11.2026: безопасный CLI seed, `dry-run` / `--apply`, проверка провайдера, сохранность чужих данных, идемпотентность | Windows `test_stage2_seed.cmd`: backend 105/8, Qt 12, Compose 3/3, Playwright 3/3, seed 3/10/30 во всех профилях; [CI 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44961255471) |
| 2.5 | ✅ ACCEPTED 22.11.2026: React Domain/Project/Class CRUD, фильтры, серверная пагинация, формы, ETag-конфликты | Windows: 9/9 Playwright в трёх Docker-профилях, backend 105/8, Qt 12; [GitHub Actions 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45026607179) |
| 2.6 | ✅ ACCEPTED 22.11.2026: PySide6 Domain/Project/Class CRUD, формы, фильтры, пагинация, QThread, revision/If-Match и защита 409/412 | Windows: backend 105/8, Qt 20/20, React E2E 9/9, Compose и живой Qt CRUD 3/3; [GitHub Actions — 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45031980072) |
| 2.7 | ✅ **ACCEPTED по Windows 29.11.2026**, CI перенесён по решению владельца | Backend 140/8, Qt 20/20, React E2E 9/9, Compose SQLite/PG/S3 3/3, seed/ETag/restart PASS; [отложенный CI](https://github.com/VorotilovRoman/Dataset_manager/issues/3) |

**Граница приёмки:** подэтапы **2.0–2.7 приняты по Windows** и включены в `master` посредством [PR № 2](https://github.com/VorotilovRoman/Dataset_manager/pull/2). **CI итогового кода не пройден/не подтверждён**; восстановление и проверка отслеживаются в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3). Данный статус не означает выполнение требований учебного релиза.

### Протокол приёмки подэтапа 2.6 — 22.11.2026

**Подэтап 2.6 — PySide6 CRUD: ACCEPTED (22.11.2026) в `feature/stage2-catalog-crud`.** Windows `scripts/test_stage2_catalog.cmd`: backend **105 passed / 8 skipped**, PySide6 unit+Qt **20/20**, временные SQLite/PostgreSQL 17/S3-SILO Compose **3/3 PASS**, React/Playwright **9/9** (по 3 теста для каждого провайдера), живые Qt диагностика **3/3** и предметный PySide6 CRUD **3/3**. Из GUI через QThread и общий REST API проверены создание и изменение Domain/Project/Class, `If-Match` и отказ `412` при устаревшей ревизии без перезаписи, отказ `409` при удалении Domain с зависимым Project, успешное удаление свободного Domain, архивирование Class, логическое удаление Project. Повторная безопасная seed-матрица (dry-run, 3/10/30 apply, повтор без дублей, аудит, конфликт и restart) **3/3 PASS**; S3 объект и каталог пережили пересоздание backend; временные Docker-контейнеры и volumes удалены, рабочие данные не затронуты. Коммит `2bfbff1`: [GitHub Actions — 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45031980072). **Решение:** принят только подэтап 2.6; весь этап 2 не закрыт до **2.7 (финальная приёмка и проверка PR)**. PR № 2 Draft, `master` не менялся.

### Протокол приёмки подэтапа 2.5 — 22.11.2026

**Подэтап 2.5 — React CRUD: ACCEPTED (22.11.2026) в `feature/stage2-catalog-crud`.** По предоставленному Windows-журналу `scripts/test_stage2_seed.cmd`: **105 passed / 8 skipped** (backend), **12/12** тестов PySide6 (инфраструктура, не предметный CRUD), **3/3** Compose (SQLite, PostgreSQL 17, S3/SILO), **9/9** Playwright (3 на каждый профиль), **3/3** проверок живого PySide6 GUI к диагностике и повторная seed-матрица **3/3**. Playwright подтвердил создание Domain/Project/Class из React, редактирование и `If-Match` с отказом **412** при устаревшей ревизии, архивирование класса, мягкое удаление проекта, фильтрацию и серверную пагинацию на 21 проекте. Удаление Domain, связанного с Project, отклоняется с **409**. Тестовые Docker-контейнеры и volumes очищены. Кодовый коммит `c52d87a`: [GitHub Actions 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45026607179). React CRUD E2E разрешён только в одноразовой Docker-матрице, не на обычной пользовательской базе. **Весь этап 2 не завершён:** впереди **2.6 PySide6 CRUD** и **2.7 итоговая приёмка**; PR № 2 Draft, `master` не затронут.

### Протокол приёмки подэтапа 2.4 — 22.11.2026

**Этап 2.4 — ACCEPTED (22.11.2026), только в `feature/stage2-catalog-crud`.** Windows: `scripts/test_stage2_seed.cmd` — backend **105 passed / 8 skipped**, PySide6 unit **12/12**, SQLite/PostgreSQL 17/S3-SILO Compose **3/3 PASS**, React/Playwright **3/3**, живой PySide6 REST **3/3**. На каждом профиле: `dry-run` без записи, первый `apply` **3 Domain + 10 Project + 30 Class**, повторный `apply` **0 новых записей**, конфликт с чужой записью блокируется, неверный provider отклоняется, audit и сохранность после пересоздания backend подтверждены. Временные контейнеры/тома очищены, локальные базы не затронуты. GitHub Actions на коде `0e3b7b3` — [CI 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44961255471). Пропущенные локальные PostgreSQL-тесты запускаются в изолированном CI. **Следующие задачи:** 2.5 React CRUD, 2.6 PySide6 CRUD, 2.7 итоговая приёмка; весь этап 2 ещё не принят, PR № 2 остаётся Draft, `master` не изменён.

### Новая проверка PostgreSQL (этап 2.1)

В обязательный job GitHub Actions добавлен `backend/tests/integration/test_postgres_stage2_catalog.py`. Тест запускается **только** с `IDM_STAGE2_PG_ACCEPTANCE=1` и `IDM_TEST_POSTGRES_URL`, проверяет точное локальное CI-подключение к `idm_stage1_ci` под `idm_ci`. Каждая проверка создаёт случайную изолированную схему и удаляет **только её**.

Проверяются CRUD с бизнес-ограничениями в реальной PostgreSQL, миграция уже заполненной `0001` в `0002` с сохранением строк, конкурентные PATCH со старой ревизией, атомарный rollback при сбое аудита, работа реальных запросов и `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`. Тест отдельно подтверждает наличие новых индексов; PostgreSQL вправе выбрать прежний уникальный индекс для части запросов, поэтому `EXPLAIN` не должен требовать конкретный индекс при любом плане.

Проверка выполняется в CI до запуска GUI. Её пропуск в локальном `pytest backend/tests` без переменной `IDM_STAGE2_PG_ACCEPTANCE` ожидаем. **PASS подтверждён:** пять PostgreSQL-тестов прошли в обязательном CI, все четыре job GitHub Actions для `c37edd8` имеют `Success`; на Windows повторены 76 passed / 6 skipped, 12 PySide6 tests, SQLite/PostgreSQL/S3 Compose, React/Playwright и сохранность S3-объекта после перезапуска контейнера.

### Протокол приёмки подэтапа 2.1 — 19.11.2026

**Решение: ACCEPTED в рабочей ветке `feature/stage2-catalog-crud`.** Проверены SQLite и PostgreSQL как SQL-хранилища, без изменения пользовательских БД и стабильной ветки `master`.

| Критерий | Доказательство | Статус |
|---|---|---|
| Миграция `0001 → 0002` на заполненной PostgreSQL и SQLite, сохранность и повторный запуск | `test_postgres_stage2_catalog.py`, `test_frozen_initial_migration.py` | PASS |
| Domain/Project/Class SQL CRUD и ограничения | Контрактные SQLite-тесты + PostgreSQL бизнес-тесты | PASS |
| Оптимистическая конкурентность | Параллельные PostgreSQL PATCH с одинаковой исходной ревизией: одна успешная запись, один 412 | PASS |
| Атомарность транзакций | Искусственный сбой аудита, rollback данных и ревизий | PASS |
| Составные индексы и планы | Проверка индексов и `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`; индекс для Class может быть выбран существующий `uq_class_project_code` | PASS |
| CI на `c37edd8` | [GitHub Actions](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44537201288), 4/4 Success | PASS |
| Windows полная регрессия | 76 passed / 6 skipped, 12 PySide6, три Compose-профиля, 3 Playwright, S3 persistence | PASS |

**Историческая область протокола ограничена 2.1.** Последующие S3 (2.2), seed (2.4), React (2.5), PySide6 (2.6) и контроль (2.7) затем приняты по Windows; полный этап 2 объединён с `master`. PR № 2 остаётся черновиком до полного завершения этапа 2. SQL-проверки в CI работают с изолированными временными схемами и не затрагивают рабочие базы.

### Протокол реализации и приёмки 2.2 — S3/SILO (ACCEPTED, 20.11.2026)

**Код:** `backend/app/storage/s3/catalog_repository.py`. Данные `Domain / Project / Class` сохраняются исключительно в S3-объектах `records/{domains,projects,classes}/{uuid}.json`. Для удалённых Domain используются tombstone-записи; для Project — `deleted_at`; для Class — `is_active=false`. Схема `system/schema.json` остаётся версии 1; SQL, SQLite и PostgreSQL не запускаются.

**Индекс:** после запуска сканируются S3-ключи, проверяются JSON-документы, уникальность slug/code, ссылки FK-подобного типа и отсутствие циклов в Domain; RAM-индексы пересоздаются без локальной БД. Повреждённые документы не перезаписываются автоматически — запуск завершается ошибкой.

**Запись:** однопроцессный режим **один пишущий backend на один bucket/prefix**; `RLock` только для потоков внутри процесса. Глобальная многопроцессная блокировка и распределённые транзакции отсутствуют. Выключена возможность безопасной многопроцессной записи, если самостоятельно запустить несколько экземпляров — так делать нельзя.

**Журнал:** для каждой мутации создаётся объект `system/catalog/transactions/{uuid}.json` с до/после, далее пишутся основной документ и объект аудита `records/audit/{uuid}.json`, после подтверждения журнал удаляется и публикуется RAM-кэш. При неопределённой ошибке запись блокируется (`503 CATALOG_WRITE_UNCERTAIN`); клиент не должен автоматически повторять POST, пока состояние не будет проверено после восстановления. На следующем старте выполняется идемпотентное воспроизведение одного незавершённого намерения. Неожиданные конфликтующие записи и несколько журналов блокируют запуск для ручного разбора. Это **не ACID** и не двухфазный коммит S3.

**Тесты:** `backend/tests/contract/test_s3_catalog.py` (уникальность, связи, ревизии, конкурентность, поиск, сортировка, 4 точки отказа записи, восстановление и повреждение JSON), `backend/tests/integration/test_s3_catalog_api.py` (реальный HTTP с boto3-совместимой in-memory заглушкой), `scripts/test_stage1_matrix.py --profile s3` (живой SILO, REST CRUD и сохранение Domain/Project/Class при пересоздании FastAPI). Финальная пользовательская Windows-матрица также успешно выполнена 20.11.2026.

### Доказательства приёмки S3/SILO (20.11.2026)

| Контроль | Результат |
|---|---|
| S3-контрактные и S3 REST-тесты | 13 passed |
| Все backend-тесты на Windows | 89 passed, 6 skipped (отдельные PostgreSQL-тесты запускаются в CI) |
| PySide6 unit/GUI | 12 passed |
| SILO Compose: реальные Domain/Project/Class, PATCH/ETag и пагинация | PASS |
| Пересоздание только FastAPI: S3-объект и Domain/Project/Class сохранились | PASS |
| Полная Windows-матрица SQLite/PostgreSQL/S3 | 3/3 PASS, Playwright 3/3 |
| Изолированная очистка тестовых Docker-проектов | PASS |
| GitHub Actions, последний кодовый коммит `8e3c042` | [4/4 Success](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44558333836) |

**Историческое решение на 20.11.2026: 2.2 ACCEPTED в `feature/stage2-catalog-crud`.** После этого 2.3–2.7 приняты по Windows и весь этап 2 объединён с `master`. На тот момент PR № 2 оставался Draft. Никакого слияния в `master` не выполнено.

**Эксплуатационные ограничения:** только один пишущий backend на bucket/prefix, без распределённой блокировки и без ACID между S3-объектами. После неопределённого исхода записи требуется восстановление по журналу и чтение фактического состояния до повторения POST. Повреждённые данные не исправляются автоматически. Эти ограничения сохраняются после приёмки.

### Протокол реализации и приёмки 2.3 — единый REST-контракт (ACCEPTED, 21.11.2026)

**Код:** `backend/app/api/v1/catalog.py`, `schemas/catalog.py`, `app/main.py`. Все 15 маршрутов Domain/Project/Class реализованы через один FastAPI router и `CatalogRepository` для SQLite, PostgreSQL и автономного S3/SILO. Система авторизации Bearer, DTO Pydantic, `ETag: "rev-N"`, `If-Match`, `Location`, единый `request_id` и `error` не зависят от хранилища. Ошибки 401/404/409/412/422/428/503 описаны в OpenAPI с отдельным DTO. CORS принимает `If-Match` и открывает браузеру `ETag`, `Location`, `X-Request-ID`.

**Контрактные проверки:** `backend/tests/integration/test_catalog_rest_parity.py` запускает одинаковый REST-сценарий на SQLite и S3 Memory, а в специальном PostgreSQL CI — в случайной изолированной схеме `idm_stage1_ci`. Проверяются валидность полей, недопустимый UUID, уникальность, иерархия и циклы Domain, URI Location, Unicode-поиск, фильтры, сортировки, `items/total/limit/offset`, пустой PATCH, stale revision, отсутствие If-Match, запрещённый sort, архивный Class, soft-deleted Project и OpenAPI/CORS. Отдельный S3 HTTP-тест проверяет 503 на неопределённом исходе записи и восстановление после перезапуска.

**Реальная матрица:** `scripts/test_stage1_matrix.py` выполняет предметный HTTP CRUD/ETag/pagination на **каждом** Compose-профиле: SQLite, PostgreSQL и S3. В S3 остаётся дополнительная проверка пересоздания backend и сохранности метаданных.

**Решение (21.11.2026): ACCEPTED в feature-ветке.** Windows: `test_catalog_rest_parity.py` — **4 passed / 1 skipped** (PostgreSQL acceptance включается отдельно в CI); все backend-тесты — **94 passed / 7 skipped**; PySide6 — **12/12**; SQLite/PostgreSQL/S3 Compose — **3/3 PASS**; Playwright — **3/3 PASS**; реальные Domain/Project/Class REST/ETag/pagination проверены во всех профилях; S3 JSON и каталог сохранились при пересоздании FastAPI. CI коммита `751940e` — [**4/4 Success**](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44637940328), отдельный PostgreSQL REST-шаг — **5 passed**. Все временные Docker-проекты удалены, рабочие данные не затронуты. Наличие инфраструктурных GUI E2E пока **не означает наличие предметных CRUD-форм** React или PySide6: они запланированы на 2.5 и 2.6. Seed (2.4) тоже отсутствует. PR № 2 остаётся Draft, без слияния в `master`.

## 1. Цель и границы

Ввести **реальную предметную бизнес-логику** вместо пустых модулей: создание и ведение предметных областей (`Domain`), проектов (`Project`) и каталога классов (`Class`) в PostgreSQL, SQLite и автономном S3/SILO через **один REST API**; реализовать соответствующие страницы React и PySide6, безопасный seed и полную матрицу тестирования.

Этап покрывает **FR-001**, **FR-002**, **FR-004**, соответствующие части UC-01/UC-02 и обязательные учебные `GET/POST/PATCH/DELETE`. **FR-003 (привязка изображения), FR-010…FR-016 (загрузка/каталог изображений), галерея, bbox, датасеты и экспорт остаются в этапах 3–6.** В UI этапа 2 допустим проект без изображений; заглушки загрузки не считаются реализованными.

Входной критерий: `cbafa69`, локальная Windows-матрица `48 passed, 1 skipped` и `12 PySide6 passed`, три Compose-профиля и четыре зелёных job GitHub Actions на `master`. Результаты инфраструктурного этапа должны сохраняться неизменными.

## 2. Предметная модель и неизменяемые правила

| Сущность | Уже есть в SQL | Реализовать на этапе 2 | Правило |
|---|---|---|---|
| Domain | `domains(id,parent_id,name,slug,description,created_at)` | Создание, список, карточка, обновление; удаление только неиспользуемой области | Глобально уникальный `slug`, допустимый `parent_id`, отсутствие циклов |
| Project | `projects(id,domain_id,slug,name,description,created_at,updated_at,deleted_at)` | Полный REST CRUD, поиск, пагинация, фильтр, мягкое удаление | `slug` уникален **глобально**, включая мягко удалённые записи; `domain_id` может быть `null` |
| Class | `classes(id,project_id,code,name,color_hex,kind,is_active)` | Список, создание, карточка, редактирование, архивирование | `UNIQUE(project_id, code)`, `kind` из `image/object/both`, архив не удаляет идентификатор |

**Предложенные уточнения контракта (новые, не готовый код):**

- UUIDv4 создаётся приложением; время в UTC, поля API в `snake_case`. Публичные DTO не содержат SQLAlchemy и boto3-типов.
- `slug` — нормализованная ASCII-строка в нижнем регистре (`a-z`, `0-9`, дефис, длина 1–200); имя — непустое после `strip`, до 200 символов; описание — до 2000 символов или `null`. Существующие данные не изменять без проверки совместимости.
- Код класса — до 100 символов из букв ASCII, цифр, `_` и `-`; цвет — `#RRGGBB` (нормализовать к верхнему регистру); `is_active` по умолчанию `true`; `kind` — только `image`, `object` или `both`.
- Предметная область не задаёт формат изображения и может иметь родителя. `parent_id` не может равняться собственному `id` или ссылаться на потомка; проверка цикла — сервис и тест.
- `DELETE /projects/{id}` устанавливает `deleted_at`, но физически не удаляет проект, классы, ссылки и будущие опубликованные версии. Обычный список/GET скрывают такой проект (404 для карточки). Повторное DELETE — 404; повторное создание с тем же `slug` — 409, так как существующий глобальный UNIQUE сохраняется. Восстановление/повторное использование `slug` — отдельное решение, не расширять этот этап.
- `DELETE /classes/{id}` означает архивирование (`is_active=false`), а не физическое удаление: код остаётся занят; карточка архива доступна для чтения, обычный список показывает только активные, `include_inactive=true` включает все. Повторное архивирование — 409 (уже архивирован).
- Удаление Domain — **физическое только при отсутствии** дочерних Domain и любых ссылающихся проектов (включая soft-deleted); иначе 409. Удаление не выполняет каскадных операций. При изменении `parent_id` и удалении обязательна защита от гонок.
- Клиент не может назначать `id`, `revision`, `created_at`, `deleted_at` или `is_active` произвольно при создании; соответствующие поля принадлежат серверу. Изменяемые поля задаются явными DTO.

## 3. REST API (SQL/S3 и оба GUI реализованы; 2.7 принято по Windows)

Все пути имеют префикс `/api/v1`. Все предметные операции требуют `Authorization: Bearer <API_TOKEN>`.

| Метод | Маршрут | Назначение | Успех |
|---|---|---|---|
| GET | `/domains?limit=20&offset=0&q=...&parent_id=...` | Пагинированный список | 200 |
| POST | `/domains` | Создать область | 201 + `Location` |
| GET | `/domains/{id}` | Карточка области | 200 + `ETag` |
| PATCH | `/domains/{id}` | Изменить имя, описание, slug, родителя | 200 + новый `ETag` |
| DELETE | `/domains/{id}` | Удалить неиспользуемую область | 204 |
| GET | `/projects?limit=20&offset=0&q=...&domain_id=...&sort=-created_at` | Поиск и пагинация | 200 |
| POST | `/projects` | Создать проект | 201 + `Location` |
| GET | `/projects/{id}` | Карточка проекта | 200 + `ETag` |
| PATCH | `/projects/{id}` | Изменить допустимые поля | 200 + новый `ETag` |
| DELETE | `/projects/{id}` | Мягкое удаление | 204 |
| GET | `/projects/{id}/classes?limit=20&offset=0&include_inactive=false` | Пагинированный список классов | 200 |
| POST | `/projects/{id}/classes` | Создать класс проекта | 201 + `Location` |
| GET | `/classes/{id}` | Карточка класса (в т.ч. архивного) | 200 + `ETag` |
| PATCH | `/classes/{id}` | Изменить название, цвет, назначение, код | 200 + новый `ETag` |
| DELETE | `/classes/{id}` | Архивировать класс | 204 |

**Согласовать с актуальным ТЗ:** `GET/POST /domains`, `GET/POST/PATCH/DELETE /projects`, `GET/POST /projects/{id}/classes`, `PATCH/DELETE /classes` уже были предусмотрены. `GET/PATCH/DELETE /domains/{id}` и `GET /classes/{id}` — совместимое расширение для целостного UI. **PUT, загрузка файлов и каталоги assets — этап 3 или далее**; учебный CRUD уже покрыт четырьмя методами с PATCH.

**Примеры DTO (предложение):**

```json
POST /api/v1/projects
{"name":"Контроль сварных соединений","slug":"weld-inspection","domain_id":null,"description":"Учебный проект"}
```

```json
HTTP/1.1 201 Created
Location: /api/v1/projects/11111111-2222-4333-8444-555555555555
ETag: "rev-1"

{"id":"11111111-2222-4333-8444-555555555555","name":"Контроль сварных соединений","slug":"weld-inspection","domain_id":null,"description":"Учебный проект","revision":1,"created_at":"2026-11-19T00:00:00Z","updated_at":"2026-11-19T00:00:00Z"}
```

```json
GET /api/v1/projects?limit=20&offset=0
{"items":[{"id":"...","name":"...","slug":"...","revision":1}],"total":1,"limit":20,"offset":0}
```

- Списки: `limit` 1–100, по умолчанию 20; `offset` >=0; `total` — число записей **после фильтрации**, до пагинации. Сортировка по белому списку (`created_at`, `name`, `slug`), обязательный вторичный порядок по UUID/id для стабильности; одинаковая семантика для SQL/S3.
- `q`: поиск по `slug` и названию, правило нормализации Unicode одинаковое в SQL и S3 (например, материализованное NFKC+`casefold` имя, заполняемое при создании/изменении); поведение при русском тексте тестировать в обеих БД, не полагаться на отличающиеся SQL collation/`lower()`.
- Для `PATCH/DELETE` — обязательный `If-Match: "rev-N"`, вычисленный из `revision`. Отсутствующий If-Match — **428**, устаревший — **412** (стандартная семантика HTTP); повторять запрос после нового GET. Для дублей `slug`/`code`, циклов, занятых Domain — **409**. Такой выбор уточняет общий `409`, не меняя конфликт аннотаций будущего этапа.
- В `PATCH` различать отсутствующее поле и явный `null` (очистка description/domain_id); пустое тело — 422; неизвестное поле — 422, а не молчаливое игнорирование.
- 404: отсутствующий или удалённый проект; 401: нет/неверный токен; 422: невалидный UUID/тип/поле; 503: источник истины недоступен. Все ошибки — `{"error":{"code":"...","message":"...","details":{}},"request_id":"..."}`, без секретов. Системные маршруты этапа 1 сохраняют поведение.
- Повторный `POST` с занятым `slug` или `code` возвращает 409 без новых записей. Это документированная семантика повтора; `Idempotency-Key` обязательно предусмотреть позже для длительных заданий/файлов, а не имитировать его в простом CRUD.
- OpenAPI содержит схемы DTO, 200/201/204 и все штатные ошибки, а также `If-Match`/`ETag`. Все операции доступны без прямого доступа frontend к SQL или S3.

## 4. Хранилища и миграции

### 4.1. PostgreSQL / SQLite

1. Не изменять `0001_initial` — он заморожен и прошёл приёмку. Изменение модели вводить только как `backend/migrations/versions/0002_stage2_catalog.py`, `down_revision = "0001_initial"`.
2. Предусмотреть `revision INTEGER NOT NULL DEFAULT 1` для Domain, Project, Class (общая оптимистическая конкурентность SQL/S3); `CHECK(revision >= 1)`. Если нормализованное имя хранится в БД для независимого Unicode-поиска, добавить `name_search` с **безопасным заполнением уже существующих строк** через миграцию и непустым значением при новой записи.
3. Добавить реально обслуживающие запросы индексы, например `projects(domain_id, deleted_at, created_at, id)` и `classes(project_id, is_active, code)`; не дублировать существующие уникальные индексы без анализа. Проверить `EXPLAIN (ANALYZE, BUFFERS)` на тестовом наполнении и зафиксировать назначение минимум двух индексов в README.
4. Переход `0001 → 0002` проверить на существующей SQLite/PostgreSQL с контрольными записями и на пустой PostgreSQL/SQLite. Ни один миграционный шаг не удаляет пользовательские данные и не пересоздаёт базы; `downgrade` проверять только в одноразовой тестовой БД.
5. CRUD-операции выполнять через `engine.begin()` или общий Unit of Work. `IntegrityError` преобразовывать в предметные 409/422 без возврата SQL-текста клиенту. Для конкурентной PATCH использовать условное обновление `WHERE id=... AND revision=expected` и атомарное `revision=revision+1`.
6. Для демонстрации атомарности: изменение основного объекта и связанного `audit_events` (либо явно определённой второй записи) выполняется **в одной транзакции**, проверяется автоматическим тестом инъекции ошибки и полным rollback.
7. PostgreSQL — обязательная эталонная СУБД для учебного CI и демонстрации; SQLite — проверка переносимости. FK в SQLite должны оставаться включёнными.

### 4.2. S3/SILO — полностью независим от SQL

1. Расширить текущий `S3Backend` отдельной реализацией `CatalogRepository`, не включающей SQLAlchemy/SQLite. Источник истины — ключи `records/domains/{uuid}.json`, `records/projects/{uuid}.json`, `records/classes/{uuid}.json`; архив/удаление — `is_active/deleted_at` или tombstones согласно ТЗ. Каждый документ содержит `schema_version`, `id`, `revision` и доменные данные.
2. При старте сканировать ключи `records/`, проверять целостность JSON, строить в памяти индексы `domain_slug`, `project_slug`, `(project_id, code)` и списки по `domain_id`/`project_id`. Индекс — **восстанавливаемый кэш**, не новая обязательная БД. При повреждённом индексе разрешено восстановление из документов; скрытых локальных постоянных БД нет.
3. Единственный пишущий backend-процесс для одного префикса. Внутри него блокировка на запись, проверка уникальности/FK/`revision`, затем запись документа и **только после подтверждения** обновление RAM-индекса. Многопроцессная запись не заявляется и не должна запускаться как будто безопасна.
4. Для составных действий (`entity + audit`) зафиксировать протокол «подготовить данные → записать предварительный документ → опубликовать основную запись → обновить индекс» и компенсацию/восстановление при промежуточном сбое. Нет общей ACID-транзакции по нескольким объектам S3; не обещать её. После HTTP 2xx все связанные ресурсы должны читаться; ошибки/осиротевшие документы выявлять на перезапуске.
5. Не предполагать, что все S3-провайдеры одинаково поддерживают условный `PutObject`. Возможности `IfMatch/IfNoneMatch` проверять отдельно для SILO/MinIO; не использовать поддержку AWS как неподтверждённую гарантию совместимости.
6. Существующий `system/schema.json` версии 1 не удалять/переписывать вслепую. Версию JSON-документа каталога и номер Alembic — **разные версии**; изменение `SCHEMA_VERSION` допускается только с миграцией уже существующего S3-хранилища и тестом обновления. SQL и S3 не должны требовать друг друга.
7. Контрактные тесты проверяют: уникальность, 404/409/412, сортировку/пагинацию, сохранность после перезапуска backend, поведение при ошибке `put_object` и отсутствии SQL.

## 5. Предлагаемое размещение кода

```text
backend/app/
  api/v1/
    domains.py
    projects.py
    classes.py
    schemas/catalog.py                  # Pydantic request/response/list DTO
  domain/catalog.py                    # сущности, enum, нормализация, инварианты
  services/catalog_service.py          # сценарии, проверки, ошибки, без SDK/ORM
  services/seed_service.py
  storage/contracts/repositories.py    # полные Typed Protocol/ABC каталога
  storage/sql/catalog_repository.py
  storage/s3/catalog_repository.py
  storage/factory.py                    # фабрика backend + репозиториев
  cli.py                                # добавить seed
backend/migrations/versions/0002_stage2_catalog.py
backend/tests/unit/test_catalog_validation.py
backend/tests/contract/test_catalog_repository.py
backend/tests/integration/test_catalog_api.py
backend/tests/integration/test_catalog_postgres.py
backend/tests/integration/test_catalog_s3.py
backend/tests/integration/test_catalog_seed.py
frontend/src/features/projects/...
frontend/src/features/domains/...
frontend/src/features/classes/...
frontend_2/app/api/client.py            # расширить единый ApiClient
frontend_2/app/ui/...                   # страницы проектов и классов
frontend/tests/e2e/catalog.spec.ts
scripts/seed.cmd                         # безопасный Windows wrapper
```

Структура — целевая, допускается разумное объединение небольших модулей, но не смешение HTTP, SQL и бизнес-правил. Маршрутизатор только парсит/валидирует HTTP и делегирует сервису; сервис пользуется контрактом; SQL/S3-адаптеры обеспечивают хранение; оба клиента — только HTTP. Нынешний `StorageBackend` и диагностику не ломать.

## 6. Итерации разработки (исторический план, выполнены и объединены)

| Подэтап | Содержание и зависимость | Артефакт для проверки |
|---|---|---|
| **2.0 Контракт и модель** | DTO, предметные ошибки, точные URL/статусы, нормализация полей, `CatalogRepository` и фикстуры. Решить `revision`/`ETag`. | OpenAPI draft, unit-тесты валидации, согласованные SQL/S3 тест-кейсы |
| **2.1 SQL и миграция** | Ревизия `0002`, индексы, SQL-репозиторий, FK, транзакции, мягкое удаление, условные UPDATE. | Чистая и существующая БД; CRUD и rollback на PostgreSQL и SQLite; `EXPLAIN` |
| **2.2 S3-паритет** | S3 JSON-каталог, RAM-индексы, восстановление, блокировки, ревизии, компенсации. | Те же репозиторные тесты, перезапуск/сбой; PostgreSQL выключена |
| **2.3 REST** | API маршруты, DI для активного backend, Pydantic DTO, Bearer, 404/409/412/422/428, ETag/Location, OpenAPI. | Интеграционный полный REST CRUD в трёх профилях, отрицательные кейсы |
| **2.4 Seed и эксплуатация** | `python -m app.cli seed`, `scripts/seed.cmd`, namespace и `--dry-run`, идемпотентность и защита пользовательских данных. | Повторный seed без дублей; независимая проверка после рестарта |
| **2.5 React** | Страницы областей/проектов/классов, формы, фильтры/пагинация, создание/изменение/удаление, обработка конфликта. | Playwright E2E — бизнес-сценарий без Swagger на всех режимах |
| **2.6 PySide6** | Те же действия через общий `ApiClient`; фоновые запросы, кнопки/таблицы, отсутствие зависаний. | Qt fake API tests + live GUI тест с реальным backend в трёх режимах |
| **2.7 Контроль и документация — ACCEPTED (Windows)** | Полная Windows-матрица, README/ТЗ, ревизия PR; GitHub Actions перенесён на следующий этап по решению владельца | Windows PASS и PR № 2 объединён с `master`; обязательная будущая CI-проверка ведётся в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3) |

После каждой итерации: код + unit/integration tests + обновление нужной спецификации; не заменять тест ручной демонстрацией. Допускаются отдельные малые commits внутри одной feature-ветки. В `master` не сливать частичную несовместимую реализацию.

## 7. Seed — безопасное наполнение реальной базы

Целевая CLI из каталога `backend`: `python -m app.cli seed --namespace stage2-demo --projects 10 --dry-run` (только отчёт) и явная команда с `--apply` для записи. Windows wrapper `scripts/seed.cmd` должен проксировать параметры и использовать текущий интерпретатор проекта.

- Сначала проверить готовность выбранного storage и текущую схему; нельзя применять seed к базе с неожиданной ревизией или непредназначенному профилю без подтверждения.
- `namespace` задаёт уникальный префикс `slug`/`code`; создавать несколько Domain, проектов и классов (`image/object/both`), в том числе без Domain. Имена/описания на русском, тест сортировки и поискового `casefold`.
- Повторный запуск в том же namespace безопасен: существующие seed-записи не перезаписываются; чужие одноимённые записи вызывают безопасный конфликт и отчёт, а не удаляются. Лог содержит количество созданных/пропущенных объектов без секретов.
- `--dry-run` ничего не пишет; `--apply` явно показывает целевой `provider` и параметры. Не использовать `down -v`, `metadata.drop_all` или удаление пользовательских volume.
- Не создавать изображения/бинарные данные для stage2 seed: это следующий этап. Для нагрузки на пагинацию допускается `--projects 1000` в **изолированной тестовой** БД.

## 8. React и PySide6: обязательный пользовательский сценарий

1. Подключить существующий токен API и видеть выбранный provider (`sql/sqlite`, `sql/postgresql`, `s3`).
2. Открыть «Проекты» (без заглушки), получить первую страницу и фильтры. Пустое состояние — отдельное сообщение, не ошибка.
3. Создать Domain (или выбрать существующую), создать Project с проверкой формы; перейти к карточке.
4. Изменить имя/описание/Domain. При устаревшем `If-Match` показать конфликт и предложить обновить данные, **не перезаписывать** автоматически.
5. Добавить классы с кодом, цветом и `kind`; изменить класс; архивировать через подтверждение.
6. Удалить проект логически после предупреждения; убедиться, что он пропал из списка и недоступен обычным GET.
7. Перезапустить backend и оба клиента: все ранее созданные/отредактированные записи остаются и отображаются одинаково.
8. Переключение режима **не переносит** данные; активное хранилище отражается явно. Отдельная миграция SQL↔S3 относится к этапу 6.

**React:** переиспользовать общий fetch-клиент, добавить модели TS; запросы и мутации асинхронны, сохранение/отмена доступны отдельно, присутствуют состояния loading/error/empty и подтверждение удаления. Не хранить токен в `localStorage`. **PySide6:** расширить один `ApiClient`; фоновые HTTP операции через существующий `QThread`, не блокировать UI и не открывать БД напрямую.

## 9. Матрица проверок для приёмки

| Группа | Минимальная проверка | Где |
|---|---|---|
| Миграции | Пустая PostgreSQL: `0001 → 0002`; обновление существующей `0001` без потери строк; SQLite аналогично | CI SQL + интеграционные |
| Ограничения | `UNIQUE` Domain/Project slug, `(project_id,code)`, FK, NOT NULL, `CHECK(kind)`, ревизии | SQL, API |
| CRUD | Все заявленные маршруты; 200/201/204, 401, 404, 409, 412, 422, 428 | PostgreSQL + SQLite + S3 |
| Конкурентность | Два клиента читают revision; первый PATCH успешен, второй со старой ревизией отклоняется | SQL/S3 |
| Списки | `limit=1`, `limit=100`, неверные лимиты, стабильный сорт и `total` после фильтров, Cyrillic `q` | SQL/S3, REST |
| N+1 | Количество SQL-запросов на страницу/связанные Domain и классы не растёт линейно с числом проектов; выборка без BLOB | PostgreSQL |
| Индексы | `EXPLAIN` двух прикладных запросов и объяснение в README; не требовать index-scan на микротаблице | PostgreSQL |
| Атомарность | Ошибка между основной записью и audit → SQL rollback, в S3 — детерминированная компенсация/восстановление | SQL/S3 |
| Устойчивость | Остановка/запуск backend не уничтожает Domain/Project/Class; S3 индекс перестраивается | 3 профиля |
| Seed | `dry-run` без записи; `apply` с демонстрационными данными; повторный запуск без изменения чужих записей | PG, SQLite, S3 |
| GUI | React CRUD через Playwright; PySide6 взаимодействует с реальным API; без прямых SQL/S3 зависимостей | 3 профиля |
| Регрессии | `test_stage1_matrix.cmd`, все старые API/health/status/self-test и CI зелёные | Windows + Actions |

### Исходные критерии PASS этапа 2 (Definition of Done; итоговое решение и исключение CI указаны выше)

Исторический чек-лист требований сохранён для трассируемости: незакрытые пункты не следует автоматически считать подтверждёнными вследствие слияния. Итоговая приёмка по Windows и отсрочка CI зафиксированы отдельно.

- [ ] CRUD `Domain/Project/Class` работает через реальные SQL и S3-адаптеры; весь публичный контракт паритетен, за исключением документированных гарантий распределённой записи.
- [ ] `GET/POST/PATCH/DELETE` проектов демонстрируются из **браузера**, не только из Swagger; все изменения сохраняются после перезапуска.
- [ ] `0002` разворачивается на пустой PostgreSQL и существующей `0001`, при этом сохранены пользовательские данные и замороженная `0001`.
- [ ] SQL constraints и атомарность проходят тесты; S3 имеет ограничение one-writer и проверенное восстановление после сбоя.
- [ ] Дубли, циклы, несуществующие ссылки, неверный цвет/`kind`, конфликт ревизии и удалённые записи имеют единые проверяемые статусы.
- [ ] Пагинация/фильтры/сортировка реальны, `total` корректен, N+1 отсутствует; минимум два индекса привязаны к реализованным запросам.
- [ ] Seed безопасен, повторяем, доступен из Python CLI и Windows wrapper.
- [ ] React и PySide6 реализуют самостоятельные действия над проектами и классами; есть E2E на трёх профилях.
- [x] Полная локальная Windows-матрица SQLite/PostgreSQL/S3 и оба GUI PASS (29.11.2026).
- [ ] **CI GitHub Actions перенесён** по решению владельца в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3); зелёных заданий на финальном коммите нет, требование курса сохраняется.
- [ ] README, `docs/api.md`, `docs/course_requirements.md`, архитектура и roadmap отражают **фактический** статус и шаги запуска; отсутствуют секреты.

## 10. Риски и решения до начала кодирования

| Риск | Решение |
|---|---|
| Несовпадение SQL и S3 при каскадных/составных операциях | Доменные проверки в сервисе, единый контракт, S3 one-writer и компенсирующий протокол с fault-injection тестами |
| Включение нового SQL-поля нарушит действующую `0001` | Отдельная `0002` + backfill + upgrade тест на старой БД |
| Неодинаковый поиск русского имени в SQLite/PostgreSQL/S3 | Единая Unicode-нормализация приложения и отдельные contract-тесты |
| Удаление `Project` затронет будущие датасеты/классы | Только мягкое удаление, зарезервированный slug, архивирование класса |
| S3 не имеет SQL-транзакций и распределённой блокировки | Не заявлять многопроцессную запись; поддержка условных S3 запросов зависит от провайдера; проводить тесты с инъекцией сбоев |
| Новый UI сломает диагностику этапа 1 | Новые страницы/роутеры добавлять, старые endpoints сохранять; полная регрессия |
| Ошибки seed повредят рабочие данные | Отдельное namespace, `dry-run`, явный `--apply`, запрет destructive-команд |

**Решение от 29.11.2026:** Stage 2.0–2.7 принят по Windows, а [PR № 2](https://github.com/VorotilovRoman/Dataset_manager/pull/2) объединён с `master` коммитом [`a6642fd`](https://github.com/VorotilovRoman/Dataset_manager/commit/a6642fdfc61941bfc91b3100df36cb6094a0528a). Отсрочка CI не отменяет учебное требование: восстановление/проверка GitHub Actions контролируется в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3). Нельзя утверждать `CI PASS` или готовность к релизу.


### Локальные инструменты (исторический этап подготовки к 2.7)

В проекте три переносимые конфигурации PyCharm, включая [`.run/Frontend.run.xml`](../.run/Frontend.run.xml) (React/Vite через Python launcher), сценарии диагностики/остановки сервисов `scripts/manage_services.cmd` и dry-run/подтверждаемого сброса локальных баз `scripts/reset_local_storage.cmd`. Их границы и команды описаны в [local_services.md](local_services.md). Эти инструменты добавлены после приёмки 2.6; итоговая Windows-матрица 2.7 впоследствии принята. Постоянные пользовательские базы в автоматической матрице удалять запрещено.


### Дополнение к 2.7 — жизненный цикл Docker Desktop на Windows

К изолированной матрице добавлен необязательный `--start-docker` для автоматического запуска остановленного Windows Docker Desktop; `--stop-started-docker` допускает остановку только при явном согласии, после очистки и при отсутствии работающих контейнеров. Уже работающий движок не останавливается. Выполнены unit-тесты логики без настоящего Docker; **на тот момент живой Windows-прогон и CI ещё ожидались; затем Windows-матрица прошла, а CI отложен по решению владельца**. См. [testing_guide.md](testing_guide.md) и [local_services.md](local_services.md).


### Регрессия 2.7 — медленный холодный старт Docker Desktop (29.11.2026)

Получен Windows-журнал полного успешного прогона на готовом Linux Engine: backend 137 passed, 8 skipped; PySide6 20/20; React/Playwright 9/9; SQLite/PostgreSQL/S3 3/3; seed, S3 persistence и очистка временных Compose volumes PASS. При предыдущем холодном старте было преждевременное прекращение ожидания после 15-секундного таймаута одиночного `docker info`. Добавлены повторные опросы до общего лимита 360 секунд (опция `--docker-startup-timeout`, 15–900), корректное различение FULL/PARTIAL независимо от Docker-флагов и unit-тесты. **Это промежуточное состояние** до следующего успешного Windows-прогона 140/8; позднее 2.7 принят по Windows, а CI отложен.

### 2.7 — итоговая Windows-матрица 29.11.2026: PASS (протокол перед решением о слиянии)

Новый предоставленный журнал после исправлений cold-start timeout и маркеров FULL/PARTIAL: `scripts/test_stage2_catalog.cmd --start-docker --docker-startup-timeout 600` — **140 backend passed / 8 skipped**, **23/23 Docker lifecycle/preflight tests**, **20/20 PySide6**, **9/9 React/Playwright**, **3/3 SQLite/PostgreSQL/S3**, `seed` и `S3 persistence` PASS, временные Compose-контейнеры и volumes удалены. Финальные маркеры — `STAGE 2.4 FULL SEED MATRIX PASSED` и `STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED`. [Подробный промежуточный протокол](acceptance.md).

**Незакрытые на момент данного промежуточного протокола условия:** CI на последнем коммите (для `b4e7058` [workflow](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/46264283146) остановился до тестовых шагов), аудит итогового diff/секретов и ручная демонстрация React/PySide6. Владелец затем принял 2.7 по Windows с отсрочкой CI (см. решение ниже), а PR № 2 объединён с `master`. Холодный старт Docker Desktop с новым таймаутом отдельным успешным журналом не подтверждён.


### Окончательное решение по 2.7 (29.11.2026)

**ACCEPTED по Windows** по прямому решению владельца; согласована отсрочка CI в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3). Сохранены все результаты автоматической матрицы, ограничения S3 one-writer и не-ACID, а также факт выполненного слияния PR № 2 в `master` (`a6642fd`). [Протокол](acceptance.md). Исторические пометки `не принято` выше относятся к состоянию на дату соответствующего подэтапа и не отменяют текущего решения.
