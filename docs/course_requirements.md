> **Статус на 29.11.2026:** Stage 2.7 принят в feature-ветке по Windows. Доменные REST CRUD/seed, React/PySide6, SQLite/PostgreSQL/S3 проверены полной матрицей (140/8 backend, Qt 20/20, Playwright 9/9, Compose 3/3). **CI GitHub Actions перенесён в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3) и остаётся обязательным для учебной сдачи**. Таблица ниже во многом является исторической оценкой состояния **`master` на 19.11.2026**; её статусы нельзя автоматически интерпретировать как текущую оценку feature-ветки.

# Матрица соответствия условиям итоговой проектной работы (Python web app)

**Актуально на 19.11.2026; код: `master` @ `cbafa69`. Этап 1.1 принят; в master предметный CRUD отсутствует. В рабочей ветке `feature/stage2-catalog-crud` уже реализован SQL-срез Domain/Project/Class, и S3 REST/JSON-каталог с автоматическими тестами; Windows-приёмка S3 выполнена и принята 20.11.2026; seed и оба предметных GUI (React 2.5, PySide6 2.6) приняты 22.11.2026 в feature-ветке; итоговая приёмка 2.7 впереди.** Составлена по условиям итогового проекта, предоставленным заказчиком, и фактически доступным файлам ветки `master`. Таблица **не является утверждением о текущей оценке преподавателя**. Разделы исходного ТЗ по автономному SQL/S3 и расширенному MVP сохранены; университетские критерии для сдачи имеют приоритет по срокам.

**Шкала:** ✅ подтверждено исходным кодом/проверками; ◐ реализовано частично или документально; ❌ ещё отсутствует. Успешная матрица Stage 1 не подтверждает прикладной функционал.

| № | Обязательное требование | Статус | Код/факт | Что требуется для PASS |
|---|---|---|---|---|
| 1 | Python backend (Flask/Django/FastAPI) | ✅ | FastAPI `backend/app/main.py` | Сохранить и показать рабочий REST |
| 2а | Постоянная PostgreSQL/NoSQL (SQLite только dev/test) | ✅ | PostgreSQL `idm-postgres`, Docker volume; S3/SILO отдельно | Учебную демонстрацию вести на PostgreSQL, не только SQLite |
| 2б | Ограничения предметной области на уровне БД | ◐ | FK/UNIQUE/NOT NULL/CHECK в `models.py` | Добавить тесты ограничений и сервисные межтабличные инварианты |
| 2в | Версионные миграции; история не squash; чистая БД | ◐ | `0001_initial_schema.py` заморожена как DDL; чистая PostgreSQL проверяется в CI | Этап 2: новая `0002` только при изменении модели; проверить upgrade существующих данных и новую схему |
| 2г | ≥2 непервичных индекса с назначением в README | ◐ | 8 явных Index; для двух индексов в README уже приведены планируемые GET-запросы | После реализации GET проверить EXPLAIN и обоснование рабочих запросов |
| 2д | Пагинация, отсутствие N+1 | ❌ | Нет прикладных list endpoints | Этап 2: страницы Domain/Project/Class; 3-й этап — каталог изображений; SQL счётчик запросов |
| 2е | Атомарные операции | ◐ | Транзакция для probe, бизнес-операций нет | Сохранение проекта/связей внутри одной SQL-транзакции; для S3 протокол/компенсации |
| 2ж | Seed скрипт/команда | ❌ `master` / ✅ feature-ветка | `app.cli seed`, Windows/Compose 3/3, безопасный dry-run, apply 3/10/30, повтор 0, audit и конфликты; 22.11.2026 ACCEPTED | Слить после завершения 2.5–2.7; для курса показать на PostgreSQL |
| 2з | Раздел README «Хранилище и модель данных» 5–10 строк | ✅ | Раздел добавлен в README: сущности, связи, PostgreSQL/S3, целостность | Актуализировать при появлении предметного CRUD |
| 3 | REST GET, POST, PATCH/PUT, DELETE | ❌ | Только системные GET и POST | Этап 2: реальный CRUD Domain/Project/Class с 401/404/409/412/422/428 и GUI-тестами |
| 4 | Зависимости с версиями | ◐ | `backend/requirements.txt` с диапазонами | Зафиксировать повторяемый набор для CI (constraints/lock) и обновлять сознательно |
| 5 | `.env.example`, секреты в окружении | ✅ | `pydantic-settings`, `.env.example` | Аудит всей истории перед публикацией; CI Secrets для CD |
| 6 | Логичная структура | ✅ | API/services/storage/frontend разделены | Сервисы без ORM/boto3; не дублировать бизнес-логику клиентов |
| 7а | CI: push/PR, зависимости, lint, чистая БД, тесты | ◐ | Stage 1.1 Actions `cbafa69` 4/4 PASS; Ruff `E4,E7,E9,F`, чистая PostgreSQL и тесты уже включены | Добавить бизнес CRUD, seed, ограничения и E2E SQL/S3 в этапах 2–3 |
| 7б | CD для 10/10 | ❌ | Workflow не публикует релиз, не деплоит | Автоматический релиз-артефакт/деплой из `master`, статус и документация |
| 7в | CI/CD secrets в защищённом хранилище | ◐ | Реальные CI секреты не требовались для Stage 1 | Не хранить секреты в YAML; CD secrets GitHub Actions при необходимости |
| 7г | CI-бейдж и описание pipeline в README | ✅ | Бейдж `stage1.yml` и описание текущего CI уже присутствуют | После внедрения CD документировать CD отдельно |
| 8 | Git: публичный repo, чистая история, .gitignore | ◐ | `.gitignore` есть, репозиторий **private** | Добавить `venv/`, аудит истории и только затем открыть repo; ссылка в LMS |
| 9 | Тема «своя» согласована | ? | Подтверждения от преподавателя нет | Получить согласование темы «менеджер датасетов изображений» |

## Приёмка 2.6 (feature-ветка, 22.11.2026)

**Подэтап 2.6 — PySide6 CRUD: ACCEPTED (22.11.2026) в `feature/stage2-catalog-crud`.** Windows `scripts/test_stage2_catalog.cmd`: backend **105 passed / 8 skipped**, PySide6 unit+Qt **20/20**, временные SQLite/PostgreSQL 17/S3-SILO Compose **3/3 PASS**, React/Playwright **9/9** (по 3 теста для каждого провайдера), живые Qt диагностика **3/3** и предметный PySide6 CRUD **3/3**. Из GUI через QThread и общий REST API проверены создание и изменение Domain/Project/Class, `If-Match` и отказ `412` при устаревшей ревизии без перезаписи, отказ `409` при удалении Domain с зависимым Project, успешное удаление свободного Domain, архивирование Class, логическое удаление Project. Повторная безопасная seed-матрица (dry-run, 3/10/30 apply, повтор без дублей, аудит, конфликт и restart) **3/3 PASS**; S3 объект и каталог пережили пересоздание backend; временные Docker-контейнеры и volumes удалены, рабочие данные не затронуты. Коммит `2bfbff1`: [GitHub Actions — 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45031980072). **Решение:** принят только подэтап 2.6; весь этап 2 не закрыт до **2.7 (финальная приёмка и проверка PR)**. PR № 2 Draft, `master` не менялся.

Статусы учебной таблицы выше относятся к принятому `master`, поэтому приёмка в feature-ветке не означает завершение всей учебной работы или автоматически принятую оценку.

## Приёмка 2.5 (feature-ветка, 22.11.2026)

**Подэтап 2.5 — React CRUD: ACCEPTED (22.11.2026) в `feature/stage2-catalog-crud`.** По предоставленному Windows-журналу `scripts/test_stage2_seed.cmd`: **105 passed / 8 skipped** (backend), **12/12** тестов PySide6 (инфраструктура, не предметный CRUD), **3/3** Compose (SQLite, PostgreSQL 17, S3/SILO), **9/9** Playwright (3 на каждый профиль), **3/3** проверок живого PySide6 GUI к диагностике и повторная seed-матрица **3/3**. Playwright подтвердил создание Domain/Project/Class из React, редактирование и `If-Match` с отказом **412** при устаревшей ревизии, архивирование класса, мягкое удаление проекта, фильтрацию и серверную пагинацию на 21 проекте. Удаление Domain, связанного с Project, отклоняется с **409**. Тестовые Docker-контейнеры и volumes очищены. Кодовый коммит `c52d87a`: [GitHub Actions 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45026607179). React CRUD E2E разрешён только в одноразовой Docker-матрице, не на обычной пользовательской базе. **Весь этап 2 не завершён:** впереди **2.6 PySide6 CRUD** и **2.7 итоговая приёмка**; PR № 2 Draft, `master` не затронут.

## Приёмка 2.4 (feature-ветка, 22.11.2026)

**Этап 2.4 — ACCEPTED (22.11.2026), только в `feature/stage2-catalog-crud`.** Windows: `scripts/test_stage2_seed.cmd` — backend **105 passed / 8 skipped**, PySide6 unit **12/12**, SQLite/PostgreSQL 17/S3-SILO Compose **3/3 PASS**, React/Playwright **3/3**, живой PySide6 REST **3/3**. На каждом профиле: `dry-run` без записи, первый `apply` **3 Domain + 10 Project + 30 Class**, повторный `apply` **0 новых записей**, конфликт с чужой записью блокируется, неверный provider отклоняется, audit и сохранность после пересоздания backend подтверждены. Временные контейнеры/тома очищены, локальные базы не затронуты. GitHub Actions на коде `0e3b7b3` — [CI 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44961255471). Пропущенные локальные PostgreSQL-тесты запускаются в изолированном CI. **Следующие задачи:** 2.5 React CRUD, 2.6 PySide6 CRUD, 2.7 итоговая приёмка; весь этап 2 ещё не принят, PR № 2 остаётся Draft, `master` не изменён.

Сведения в таблице требований выше относятся к принятому `master`, поэтому принятие подэтапа в feature-ветке не означает автоматического выполнения всего учебного проекта.

## Приёмка 2.3 (feature-ветка, 21.11.2026)

REST CRUD `Domain / Project / Class` реализован для SQL и S3 через общие 15 маршрутов. Добавлены параметризованные проверки ошибок/валидации/ETag/фильтрации/пагинации/сортировки, OpenAPI и CORS (в т.ч. доступность `ETag` и `Location` для React). PostgreSQL-контракт запускается только в изолированном CI; живой предметный HTTP-сценарий добавлен во все три Compose-профиля. **ACCEPTED 21.11.2026:** Windows REST 4 passed / 1 skipped, backend 94 passed / 7 skipped, PySide6 12, SQLite/PostgreSQL/S3 Docker Compose 3/3, Playwright 3/3, S3 persistence PASS. [CI `751940e`: 4/4 Success](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44637940328), PostgreSQL REST 5 passed. Статус относится только к feature-ветке; `master` остаётся на принятом этапе 1.1. Ещё нужны seed, предметные React/PySide6 и итоговая приёмка этапа 2.

## Протокол этапа 2.2 (рабочая feature-ветка, 20.11.2026)

**ACCEPTED только автономный S3/SILO-каталог.** Windows: 13/13 S3-тестов, backend 89 passed / 6 skipped, 12 PySide6, три Docker Compose профиля и три Playwright PASS. Реальный SILO сохранил объект и Domain/Project/Class после пересоздания FastAPI; `PATCH`/ETag, пагинация и автономность SQL-независимого S3 подтверждены. CI `8e3c042` — [4/4 Success](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44558333836). Основные требования курса в таблице ниже продолжают оцениваться относительно принятой ветки `master` (`cbafa69`) и не становятся автоматически выполненными. Необходимы seed, React/PySide6 предметный CRUD и финальная приёмка этапа 2.

## Протокол этапа 2.1 (рабочая feature-ветка, 19.11.2026)

**ACCEPTED только подэтап SQL-хранилищ 2.1.** На PostgreSQL 17 выполнены пять обязательных бизнес-тестов: CRUD, ограничения, обновление заполненной схемы, конкурентные изменения и EXPLAIN/индексы. SQLite-контракты и REST-интеграция прошли локально; полная Windows-матрица (76 passed / 6 skipped, 12 PySide6, SQLite/PostgreSQL/S3 Compose, три Playwright) — PASS. GitHub Actions для `c37edd8` — 4/4 Success. Доказательства: [подробный план 2.1](stage2_implementation_plan.md), [CI](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44537201288). Статусы общей учебной работы в матрице ниже/выше относятся к принятому `master` и **не превращаются в ✅** до слияния полного этапа 2.

## Обновление дорожной карты (19.11.2026)

- **Этап 1.1 закрыт:** [PR № 1](https://github.com/VorotilovRoman/Dataset_manager/pull/1) слит в `master` (`cbafa69`); все 4 GitHub Actions job — Success, Windows `48 passed, 1 skipped`, 12 PySide6, все три Compose-профиля PASS. Проверки миграции PostgreSQL, Ruff и известные паттерны секретов встроены в CI.
- **Этап 2, статус «В РАЗРАБОТКЕ»:** [stage2_implementation_plan.md](stage2_implementation_plan.md) — проверенный SQL-срез Domain/Project/Class (DTO, Alembic 0002, транзакционный репозиторий, REST и тесты). SQL/S3 REST-паритет 2.3 уже принят в feature-ветке; seed принят на изолированной Windows/CI матрице; React CRUD и его живые E2E приняты; предметный PySide6 CRUD принят по Windows+CI, а итоговая приёмка этапа 2 (2.7) ещё не проводилась; в `master` код этапа 2 пока не слит.
- **Этап 3:** изображения, байтовая идентичность, дедупликация и галерея; эти задачи не смешиваются с CRUD метаданных этапа 2.
- **Этап 3.5:** публичный репозиторий и CD остаются условиями учебной сдачи после проверки истории на секреты и согласования темы.

## 1. Минимальный демонстрационный сценарий курса

1. Открыть React и подключиться к FastAPI по `API_TOKEN`.
2. Создать проект `POST /api/v1/projects` → **201 Created**, обязательные поля валидированы.
3. Получить `GET /api/v1/projects` с `limit=20&offset=0`, `items/total`, без N+1; открыть отдельный проект `GET /api/v1/projects/{id}`.
4. Изменить `PATCH /api/v1/projects/{id}` → 200 и увидеть сохранение после перезапуска backend/PostgreSQL.
5. Проверить ошибку повторного `slug` → 409 и неверных данных → 422.
6. Удалить `DELETE /api/v1/projects/{id}` → 204, проверить повторный GET → 404; сохранить журнал тестов.
7. Загрузить изображения, проверить SHA-256, исходные байты, создание связи с проектом и просмотр каталога с пагинацией.
8. Применить миграции к **чистой PostgreSQL**, выполнить seed, проверить индексы и ограничения.
9. Отправить push/PR → CI запускает линтер, schema bootstrap и backend/UI тесты; при release CD публикует версионированный артефакт (или выполняет деплой).

**Сейчас шаги 2–8 предметной области ещё не реализованы; не использовать этот список как описание текущих возможностей.**

## 2. База данных и два непервичных индекса

В SQL сейчас есть `Domain → Project`, `Project ↔ Asset` через `project_assets`, `Project → Class`, `Project → Dataset → DatasetVersion`, разметка через `AnnotationSet → AnnotationRevision`. Исходники и превью сохраняются в той же SQL-БД как LargeBinary; при S3-режиме в bucket. Рекомендуемый основной учебный backend — PostgreSQL из-за FK, транзакций и стандартных запросов каталога. В SQL ограничения целостности выполняются в БД, межобъектные правила — в сервисах и тестах. Для S3 нет общей транзакции и классических SQL-индексов: JSON-документы плюс восстановимый индекс и порядок публикации/компенсация; при сдаче достаточно подтверждать работу учебного сценария в PostgreSQL, S3 остаётся расширенной особенностью.

Индексы, **уже объявленные в `models.py`**, но ещё не используемые предметными GET-маршрутами:

| Индекс | Планируемый реальный запрос | Проверка после реализации |
|---|---|---|
| `ix_assets_created_at` | `GET /assets?sort=created_at&limit=20&offset=0` | `EXPLAIN` плана сортировки/пагинации |
| `ix_annotation_sets_project_asset` | `GET /projects/{project_id}/assets/{asset_id}/annotation-sets` | Поиск по `(project_id,asset_id)` |
| `ix_datasets_project` | `GET /projects/{id}/datasets` | Список по `project_id` |
| `ix_dataset_items_version_split` | `GET /dataset-versions/{id}` с фильтрацией `split` | Поиск в пределах версии |

До появления запросов не заявлять «индексы оптимизированы». Индексы могут дублироваться с `UNIQUE`; планировать ревизию только после измерений, не уничтожать рабочие данные.

## 3. CI/CD — критерий оценки 9 и 10

**CI (9):** по `push` и `pull_request`, включая PR в `master`: install requirements, `ruff check`, чистая миграция PostgreSQL (не SQLite вместо неё), API CRUD/ограничения/seed, React build/e2e, PySide6 smoke, профильные SQL/S3 проверки. Непрошедший обязательный шаг делает workflow красным.

**CD (10):** после успешного CI и изменения `master` без ручного запуска появляется версионированный релиз-артефакт GitHub Release либо приложение автоматически деплоится; если деплой — схема обновляется в этом процессе, если ZIP — команда миграции задокументирована для развёртывания. Не путать GitHub Actions artifacts/логи тестов с публикуемым релизом. Публичный CI-бейдж в README с указанием workflow.

## 4. Лекция по HTTP/REST — применяемые практики

Занятие 8 МТУСИ: стр. 7 — функции разделять по ответственности, импорт не должен запускать сервер/DB; стр. 9 — избегать циклических импортов; стр. 23 — действия в HTTP-методе, сущности в URL; стр. 24 — коды ответа 2xx/4xx/5xx; стр. 25–26 — `timeout`, проверка статусов, корректная JSON-сериализация и сессии; стр. 29 — FastAPI делает маршрутизацию/валидацию тела. Не копировать учебный `socket`/`http_parser.py` в production.

## 5. Признаки приёмки и источники

- **Код:** `backend/app/api/v1`, `backend/app/services`, `backend/app/storage/{sql,s3}`, `frontend/src`, `frontend_2/app`.
- **Миграции:** `backend/migrations/versions`, `backend/alembic.ini`.
- **Тесты:** `backend/tests`, `frontend/tests/e2e`, `frontend_2/tests`, `scripts/test_stage1_matrix.cmd`.
- **CI/CD:** `.github/workflows/*.yml`, GitHub → Actions/Releases.
- **Документация:** README, [ТЗ](TZ_Image_Dataset_Manager_v1.0.md), [roadmap](roadmap.md), [acceptance](acceptance.md), [database_setup](database_setup.md).

Результат каждого нового этапа должен подтверждаться коммитом, логом PASS, записью/чтением в реальной постоянной базе и демонстрацией в GUI — не просто описанием.
