# Image Dataset Manager

**Этап:** 1 (каркас приложения, независимые SQL/S3-хранилища, два frontend и тестовая инфраструктура).  
**Состояние документации:** 17.11.2026 · **Совместимость:** Windows / PyCharm, Python 3.12, Node.js, Docker Desktop.

**Image Dataset Manager** — приложение для управления датасетами изображений. В одном проекте находятся сервер и два независимых клиента:

```text
Dataset_manager/
├── backend/                  Python / FastAPI / SQLAlchemy / Alembic / boto3
├── frontend/                 React / TypeScript / Vite / Playwright
├── frontend_2/               Python / PySide6 (настольный интерфейс)
├── infra/                    Docker Compose: SQLite, PostgreSQL, S3/SILO
├── scripts/                  Установка, переключение и тесты
├── config/                   Примеры профилей хранения
├── docs/                     ТЗ, архитектура, инструкции, приёмка
├── .run/                     Переносимые Run/Debug конфигурации PyCharm
└── .env.example              Образец локальных настроек
```

Оба интерфейса общаются **только с REST API FastAPI** и могут работать одновременно. Сервер выбирает один из автономных вариантов хранения:

| Режим | Бинарные данные и метаданные | Внешняя зависимость |
|---|---|---|
| SQL / SQLite | В SQLite (в том числе BLOB) | Не требуется |
| SQL / PostgreSQL | В PostgreSQL (в том числе бинарные данные) | PostgreSQL |
| S3 / SILO | Объекты S3 и JSON-метаданные | S3-совместимое хранилище; **SQL не требуется** |

В первой версии есть диагностика хранилищ и заготовка предметной модели. **CRUD проектов, загрузка пользовательских изображений, галерея, разметка и экспорт** относятся к следующим этапам; наличие таблиц/каталогов не означает, что эти функции уже реализованы. **Переключение хранилища не переносит данные между ними.**

## С чего начать

<details>
<summary><strong>Новый компьютер / первое клонирование проекта</strong></summary>

В PowerShell из корня проекта:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
.\scripts\fix_portability.cmd
```

После установки задайте `API_TOKEN` в `.env`, выберите `.venv\Scripts\python.exe` в PyCharm и запустите SQLite:

```powershell
.\scripts\switch_sqlite.cmd
```

Основной React-клиент запускается через `.\scripts\start_frontend.cmd`, настольный PySide6 — через `.\scripts\start_frontend_2.cmd`.

**Полная пошаговая инструкция с примерами, адресами, настройками и устранением ошибок:** [Установка и первый запуск на Windows](docs/first_run_windows.md).

</details>

<details>
<summary><strong>Проект уже установлен: запуск и тесты</strong></summary>

Переключение хранилища (выберите **одну** команду):

```powershell
.\scripts\switch_sqlite.cmd
.\scripts\switch_postgres.cmd
.\scripts\switch_s3.cmd
```

Проверка текущего запущенного backend и React (Vite включится автоматически):

```powershell
.\scripts\test_storage.cmd
```

Полная автономная проверка **SQLite + PostgreSQL + S3/SILO, Docker Compose, React и PySide6**:

```powershell
.\scripts\test_stage1_matrix.cmd
```

**Все режимы тестирования с ожидаемыми результатами и пояснениями:** [Руководство по тестированию](docs/testing_guide.md). **CI на GitHub:** [Проверка GitHub Actions](docs/github_actions.md).

</details>

## Локальные сервисы

| Компонент | Адрес / запуск |
|---|---|
| FastAPI REST API | `http://127.0.0.1:8000` |
| Swagger/OpenAPI | `http://127.0.0.1:8000/docs` |
| React/Vite | `http://127.0.0.1:5173` / `scripts\start_frontend.cmd` |
| PySide6 | Отдельное окно / `scripts\start_frontend_2.cmd` |
| PostgreSQL локального профиля | `127.0.0.1:5433` (внутри контейнера `5432`) |
| S3/SILO | API `127.0.0.1:9000`, консоль `127.0.0.1:9001` |

`127.0.0.1` — **сетевой адрес компьютера**, а не абсолютный файловый путь. Проект можно размещать на разных дисках и под разными именами папок. На каждом ПК создавайте **свои** `.venv`, `.env` и локальные профили, не переносите их из другого компьютера.

## Что протестировано, а что ещё ожидает подтверждения

**По предоставленным журналам на Windows:** обычные локальные переключатели SQLite, PostgreSQL и S3/SILO выполняли диагностику `api=passed`, `sha256_valid=true`. В каждом профиле успешно проходили 23 Python-теста и 1 React/Playwright E2E. Для PySide6 подтверждены 8 тестов и обычный запуск окна. В последующих сборках проверялись расширенные Python-тесты и исправления переносимости.

**Последняя подтверждённая приёмка на Windows:** `test_stage1_matrix.cmd` успешно выполнил 46 backend-тестов, 8 desktop unit/GUI-тестов и полные отдельные Compose-прогоны SQLite, PostgreSQL, S3/SILO (React/Playwright + PySide6 + проверка сохранности S3-объекта). **GitHub Actions** после push/PR пока необходимо проверить. Наличие файлов тестов и workflow само по себе не равнозначно PASS. Запуск на втором ПК выявил конфликтующие `.run` и некорректный глобальный `python`; для них подготовлен `fix_portability.cmd`, но повторный результат на втором ПК ещё не получен.

Точные статусы и история: [статус этапа 1](docs/stage1_status.md), [отчёт о проверках](docs/verification_report.md), [критерии приёмки](docs/acceptance.md).

## Документация

| Файл | Содержание |
|---|---|
| **[docs/first_run_windows.md](docs/first_run_windows.md)** | **Установка с нуля, PyCharm, API_TOKEN, запуск трёх компонентов, переключение хранилищ, ошибки** |
| **[docs/testing_guide.md](docs/testing_guide.md)** | **Все автотесты: unit, React E2E, PySide6, Compose-матрица, CI, примеры PASS/FAIL** |
| [docs/portability.md](docs/portability.md) | Перенос исходников между ПК, починка Run/Debug XML и `.venv` |
| [docs/storage_switching.md](docs/storage_switching.md) | Хранилища, контейнеры, локальные профили и управление backend |
| [docs/stage1_matrix.md](docs/stage1_matrix.md) | Техническое описание изолированной Docker Compose-матрицы |
| [docs/github_actions.md](docs/github_actions.md) | Проверка GitHub Actions, список jobs, просмотр ошибок и повторный запуск |
| [docs/frontend_2.md](docs/frontend_2.md) | Устройство и функции PySide6-клиента |
| [docs/architecture.md](docs/architecture.md) | Архитектура, назначение модулей и границы слоёв |
| [docs/api.md](docs/api.md) | Доступные маршруты FastAPI |
| [docs/TZ_Image_Dataset_Manager_v1.0.md](docs/TZ_Image_Dataset_Manager_v1.0.md) | Исходное техническое задание |

## Безопасность при переносе и запуске

Файлы `.env`, `config/storage-profiles.local.json`, содержимое `data/`, `.venv/` и `node_modules/` **не должны коммититься**. Секретный `API_TOKEN`, пароль PostgreSQL и ключи S3 должны оставаться локальными. Перед публикацией журнала удаляйте из него секреты. Изменение текущего режима хранения не перемещает файлы/записи и не заменяет полноценные backup/restore или миграцию данных.

## Preflight при запуске Backend (FastAPI)

При запуске из PyCharm, `scripts\start_backend.cmd` и `scripts\switch_*.cmd` теперь выполняется общая проверка выбранного хранилища. SQLite не зависит от Docker; локальные PostgreSQL и S3/SILO могут автоматически запускать **свои проверенные** остановленные контейнеры; удалённые подключения Docker не вызывают. Неисправность Docker или подключения показывается коротким сообщением без длинного traceback. Подробное описание, `.env`-параметры, сценарии и ошибки: [docs/startup_preflight.md](docs/startup_preflight.md).
