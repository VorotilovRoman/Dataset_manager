## Stage 3-I PySide6 Windows: первый запуск и исправление импортов

**Реальный Windows-журнал с проверенной версией `a9f24e1f0bbb18c827d6a444199eaf88d4218e44` (30.11.2026):** `scripts/test_stage3_qt_three_providers.cmd` запущен. Guarded runner unit **5/5 PASS**, изолированные HTTP Asset tests **4/4 PASS**, Qt gallery/widget tests **4/4 PASS**, весь desktop PySide6 suite **28/28 PASS**, а отдельный `scripts/test_backend.cmd` **305 passed / 22 skipped за 66.97s**. Но реальный Qt E2E **FAILED TO START на первом провайдере SQLite**: после успешного запуска одноразового SQLite/Uvicorn, дочерний `python scripts/run_stage3_qt_gui_case.py` завершился `ModuleNotFoundError: No module named 'frontend_2'`. На PostgreSQL17 и SILO/S3 тестовая программа ещё **не переходила**. Это проблема sys.path дочернего runner, а не доказанная ошибка backend или Qt. Финальные Stage3-I Qt PASS-маркеры отсутствуют. Позитивная общая регрессия backend не означает E2E PASS.

**Исправлено и закоммичено в `stage3` после этого журнала, но Windows повторно ещё НЕ ПРОВЕРЕНО:** `run_stage3_qt_provider_e2e.py` запускает дочерний Qt через `python -m scripts.run_stage3_qt_gui_case` при `cwd=ROOT`, что сохраняет корень репозитория в Python import path; файл напрямую по абсолютному пути больше не исполняется. Добавлен отдельный новый unit-тест, который проверяет точную команду запуска и импортную доступность Qt-модуля из корня проекта, не обращаясь к Docker/Qt. Убраны хрупкие ожидания временной строки статуса после загрузок (её заменяет асинхронный refresh): сценарий проверяет актуальные элементы галереи, отсутствие дублирования Asset, а также реальный предупреждающий Qt MessageBox о повреждённом batch-файле. Новых тестовых результатов на исправленном SHA ещё нет. Теперь **ожидается 6/6 dedicated unit** и **306 passed / 22 skipped стандартного backend** только при успешном следующем Windows-прогоне — это ПРОГНОЗ, а не факт.

**Открыто:** повторный запуск PySide6 SQLite, PostgreSQL17 и SILO/S3 в Windows, затем отдельные HTTP cancel/timeout, глубокие S3 fault injection, SQL concurrency/security, одновременные 128 МиБ, целевой профиль 4 vCPU/8 ГБ и итоговый Stage3-I. React Chromium tri-provider ранее реально PASS. GitHub Actions отключены, не запускались; `master` не изменялся.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# Dedicated unit + PySide6 baseline + three fresh SQLite/PG17/SILO E2E:
.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw 'PySide6 Stage 3-I three-provider E2E FAIL' }
# Independent full backend regression:
.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw 'Backend regression FAIL' }
```

PASS принимается **только** при наличии всех трёх `STAGE 3-I PYSIDE6 ... ISOLATED LIVE GALLERY E2E PASSED` плюс финального `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED` и успешной очистки временных ресурсов. Не отмечать E2E успешным по одному `305 passed` или `306 passed`.

---

## Stage 3-I — реальный PySide6 E2E, новая автоматизация (30.11.2026)

**Статус: РЕАЛИЗОВАНО В КОДЕ, Windows E2E ЕЩЁ НЕ ЗАПУСКАЛСЯ (30.11.2026).** В ветке `stage3` созданы `scripts/run_stage3_qt_provider_e2e.py`, `scripts/run_stage3_qt_gui_case.py`, `scripts/test_stage3_qt_three_providers.cmd`, `backend/tests/unit/test_stage3_qt_provider_e2e_runner.py` (5 новых защитных unit-тестов). Старые результаты React E2E SQLite/PG/SILO **PASS** и backend **300 passed / 22 skipped** на SHA `cf95c08e81a69385064b7de609e4d42b95a0da8c` остаются принятыми. После 5 новых unit тестов ожидается **305 passed / 22 skipped**, но это ПРОГНОЗ, не измеренный результат.

Новый .cmd сначала запускает `scripts/test_stage3_qt.cmd`, затем настоящие offscreen PySide6 MainWindow и QThread через HTTP на трёх **независимых временных хранилищах**: SQLite, PostgreSQL 17 Docker и SILO/S3 Docker. Для каждого запуска создаются случайный loopback порт, новый Uvicorn, временный токен, новая БД или уникальный S3 bucket/prefix, контейнеры только `--rm` без томов; до любой записи проверяются пустота и ожидаемый provider, после теста обязательно закрываются принадлежащие runner процессы/контейнеры и очищается временная директория. Действующие Compose/БД/S3 не используются. Не запускать GitHub Actions.

В UI проверяются настоящий клик загрузки PNG, WebP-preview с иконкой, ImageDialog/zoom/reset, потоковое скачивание оригинала и SHA-256, поиск, фильтры MIME, повторная привязка без дублирования, batch с испорченным файлом, HTTP 401 и отказ соединения с последующим восстановлением. Создание проектов и link/unlink выполняются реальным REST ApiClient, после чего галерея проверяет отображение межпроектной связи и сохранность оригинала: в ней самой кнопок link/unlink нет. Отключение UI при задержанном реальном HTTP-запросе проверяет подавление устаревшего callback и освобождение QThread, **не физическую отмену запроса**. Выбор файла/путь сохранения и модальное предупреждение подменяются только в Qt-диалогах для автоматизированного offscreen-прогона; backend и HTTP настоящие.

**Пока OPEN:** фактический Windows-прогон этого PySide6 сценария на всех трёх хранилищах, истинное прерывание HTTP upload/download, полная Stage3-I матрица, расширенные S3 faults, SQL concurrency/security, параллельные 128 МиБ и целевой хост 4 vCPU/8 ГБ. Не считать новый код автоматически PASS.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# PySide6 / Qt + Docker Desktop, только временные DB/контейнеры
.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw 'PySide6 three-provider E2E FAILED' }
.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw 'Backend regression FAILED' }
```

Ожидаемые маркеры: `STAGE 3-I PYSIDE6 SQLITE ISOLATED LIVE GALLERY E2E PASSED`; `STAGE 3-I PYSIDE6 POSTGRESQL17 ISOLATED LIVE GALLERY E2E PASSED`; `STAGE 3-I PYSIDE6 REAL SILO/S3 ISOLATED LIVE GALLERY E2E PASSED`; итоговый `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED`. Эти маркеры пока **не получены**.

---

# Второй независимый frontend: PySide6 (Desktop)

## Назначение и границы

В одном корневом проекте PyCharm сосуществуют два самостоятельных клиента:

- `frontend/` — основной веб-интерфейс **React / TypeScript / Vite**;
- `frontend_2/` — дополнительный настольный интерфейс **Python / PySide6 (Qt Widgets)**.

Оба обращаются к **одному** backend FastAPI (`/api/v1`) по HTTP. Никаких импортов из `backend/app`, прямых соединений с SQLite/PostgreSQL/S3 или дублирования бизнес-логики. Новый клиент не заменяет React и не меняет действующие API, БД, Docker и конфигурации хранения.

Схема:

```text
frontend (React)  ── HTTP/JSON + Bearer ──┐
                                        ├── FastAPI /api/v1 ── StorageBackend ── SQLite / PostgreSQL / S3
frontend_2 (PySide6) ─ HTTP/JSON + Bearer ┘
```

## Реализованные возможности: этапы 1 и 2.6

| Операция | React | PySide6 | API |
|---|---|---|---|
| Обзор и будущие разделы | Да | Да | — |
| Подключение по токену | Да | Да | `Authorization: Bearer` |
| Текущий режим/провайдер/счётчики | Да | Да | `GET /api/v1/storage/status` |
| Диагностика JSON/бинарных данных/SHA-256 | Да | Да | `POST /api/v1/storage/self-test` |
| Отображение ошибок подключения | Да | Да | HTTP 401/403/503 |
| Работа с SQL/S3 без переписывания UI | Да | Да | Общий API |
| **Domain/Project/Class CRUD** | Да | Да | Общие `/api/v1/domains`, `/projects`, `/classes` |
| Поиск, фильтры и пагинация | Да | Да | `limit`, `offset`, `q`, `sort` |
| Безопасные конкурентные изменения | Да | Да | `If-Match`, 409/412 |

**Каталог Domain/Project/Class уже реализован** в обоих интерфейсах. Галерея изображений, аннотации, датасеты и экспорт остаются будущими модулями. В текущей версии **не реализованы** загрузка изображений, разметка или переключение режима прямо из GUI. Для смены активного хранилища используйте существующие скрипты `scripts/switch_*.cmd` и затем нажимайте «Обновить» в окне PySide6.

## Установка и управление

Из корня проекта, с интерпретатором `.venv/Scripts/python.exe`:

```powershell
.\scripts\setup_frontend_2.cmd  # единожды для установки PySide6
.\scripts\switch_postgres.cmd  # либо switch_sqlite.cmd, switch_s3.cmd
.\scripts\start_frontend_2.cmd
```

В PyCharm можно использовать **Frontend 2 (PySide6)** из `.run/Frontend_2_PySide6.run.xml`. Текущий React остаётся доступен через `scripts/start_frontend.cmd`. Оба интерфейса можно запускать одновременно, так как PySide6 использует нативное окно и **не занимает порт 5173**.

Авторизация: диалог принимает адрес backend и `API_TOKEN`. Кнопка «Взять токен из .env» **явно** читает локальный корневой `.env`; ничего не сохраняет на диск и не показывает токен открытым текстом. Токен отправляется только как Bearer-заголовок HTTP. Для удалённого API требуется HTTPS; обычный HTTP допускается только на localhost.

При отсутствии backend интерфейс остаётся доступен и предлагает повторное подключение. Сетевые запросы выполняются в QThread, поэтому GUI остаётся отзывчивым.

## Проверки

```powershell
.\scripts\test_frontend_2.cmd
```

- Модульные и контрактные тесты HTTP: методы/пути/заголовки, JSON, обработка 401, отключённый сервер, запрет небезопасного URL.
- GUI-тест без настоящего backend: Qt запускает окно в `offscreen`, подключается к временному HTTP-серверу, показывает `sql/sqlite`, нажимает кнопку диагностики и проверяет полученный SHA-256.
- Smoke-тест GUI: проверка создания и закрытия окна.

Для приёмки на Windows дополнительно выполните ручную диагностику в PySide6 для SQLite/PostgreSQL/S3 после выбора соответствующего скрипта. **Существующий `test_storage.cmd` продолжает проверять React**, так как это самостоятельный набор браузерных тестов. Проверки PySide6 не добавляются в него автоматически, чтобы не требовать Qt при обычном тестировании веб-части.

## Приёмка предметного CRUD — этап 2.6

На Windows и в GitHub Actions принят живой PySide6 CRUD на временных SQLite, PostgreSQL 17 и S3/SILO. Проверены создание и изменение Domain/Project/Class, `412` при устаревшей ревизии без перезаписи, `409` при связанном Domain, архивирование Class, логическое удаление Project и удаление свободного Domain. GUI обращается к REST через `ApiClient` и фоновые `QThread`, не к БД напрямую.

```powershell
.\scripts\test_frontend_2.cmd       # unit + GUI на тестовом HTTP
.\scripts\test_stage2_catalog.cmd  # все реальные одноразовые хранилища, React + Qt
```

Код этапа 2.6 принят в feature-ветке; этап 2.7 и PR № 2 остаются открытыми. [Протоколы](acceptance.md).

## Цветовая палитра и Qt

Общее оформление программы задано пользовательским QSS в `frontend_2/app/ui/theme.py` для сходства с React. **Выбор цвета класса штатный:** `QColorDialog.getColor()` в `catalog_page.py`; отдельного самописного диалога палитры нет. Системный вид QColorDialog зависит от платформы и Qt, а глобальная QSS может влиять на его элементы.

## Расширение после этапа 2.6

Добавлять новые endpoints сначала в backend с устойчивыми DTO/JSON-контрактами, затем делать независимые view/presenter-реализации в `frontend/` и `frontend_2/`. Не использовать одну общую UI-библиотеку для React и PySide6. Общий уровень — REST API/OpenAPI, включая аутентификацию, валидацию и формат ошибок.
