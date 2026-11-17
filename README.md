# Image Dataset Manager — состояние после этапа 1 (React + PySide6)

Рабочий **единый проект для PyCharm** с backend (Python/FastAPI), frontend (React/TypeScript) и двумя независимыми режимами постоянного хранения — SQL и S3. Реализована **основа этапа 1 «Каркас и два backend»** ТЗ v1.0, дополненная настольным клиентом PySide6. Три режима хранения и веб-интерфейс проверены на Windows. Предметные операции этапов 2–6 пока не реализованы; для них подготовлены каталоги и первоначальная схема SQL.


## Текущее состояние (17.11.2026)

| Подсистема | Состояние | Подтверждение |
|---|---|---|
| Backend FastAPI | Работает | запуск в PyCharm, HTTP smoke |
| Основной frontend React/TypeScript | Работает | Playwright E2E, по 1 успешному тесту на каждый storage-профиль |
| Дополнительный frontend_2 Python/PySide6 | Работает | запуск окна в PyCharm и из `.cmd`, 8/8 тестов (часть — с тестовым API) |
| SQL / SQLite | Работает | 23/23 pytest, HTTP и 1/1 E2E |
| SQL / PostgreSQL | Работает | 23/23 pytest, HTTP и 1/1 E2E |
| S3 / SILO | Работает | 23/23 pytest, HTTP и 1/1 E2E |

**Важно:** результаты подтверждены предоставленными журналами запуска пользователя. Тесты `23/23` — это набор, запускаемый в каждом профиле, а не 69 уникальных Python-тестов. Два предупреждения зависимостей pytest не препятствуют выполнению.

**Требуют отдельной проверки:** работа S3 при остановленном PostgreSQL и наоборот; запуск всех профилей полного приложения через Docker Compose; диагностика PySide6 на каждом реальном провайдере; CI при push/PR. Это не препятствует началу разработки этапа 2, но не следует считать эти проверки выполненными. См. [статус этапа 1](docs/stage1_status.md) и [протокол проверок](docs/verification_report.md).

## Что работает

- FastAPI `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/storage/status`, `/api/v1/storage/self-test`, Swagger `/docs`.
- **SQL-режим**: SQLite или PostgreSQL, метаданные и бинарные данные **только в SQL**. 16 основных таблиц + 2 технические, Alembic.
- **S3-режим**: S3-совместимый сервер (на Windows проверен **SILO**; AWS S3 и оригинальный MinIO требуют отдельной проверки), **без SQL**. Инициализация bucket и `idm/v1/system/schema.json`; все постоянные данные — объекты bucket.
- Защищённый API-токен, структурированный журнал с `request_id`, CORS.
- React-страницы «Обзор» и «Хранилище» с диагностикой; заглушки будущих разделов.
- Независимый `frontend_2/` на PySide6 (Qt Widgets): тот же REST API, диагностика без браузера.
- CLI проверка записи, чтения и удаления JSON + бинарного объекта; Python tests.

## Открыть проект в PyCharm (Windows)

**Открывайте корневой каталог `Dataset_manager` (или ваше имя папки проекта), НЕ папку `backend` или `frontend_2`.** Python и frontend остаются внутри одного проекта.

1. Установите Python 3.11+ и Node.js 20.19+ / 22.12+ (для Vite). Нужен npm. Выберите в PyCharm `File → Open` и корневую папку проекта.
2. В PowerShell из корня:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
   ```

   Скрипт создаёт локальные `.env` и `.venv`, устанавливает зависимости backend, PySide6 и React, а также Chromium для Playwright. На другом ПК запускайте его **заново**: переносить `.venv` нельзя. При необходимости можно добавить `-SkipChromium` (тогда полноценные браузерные тесты не будут готовы).
3. В PyCharm выберите интерпретатор проекта **`<проект>/.venv/Scripts/python.exe`** (однократно на каждом ПК). Конфигурации `.run` используют `IS_MODULE_SDK=true` и `$PROJECT_DIR$`, а не конкретный путь к Python. В `.env` замените `API_TOKEN` на свой секретный токен. Для первого запуска оставьте `STORAGE_MODE=sql` и `DATABASE_URL=sqlite:///./data/idm.sqlite3`.
4. Запустите **Backend (FastAPI)** и **Frontend (Vite)** через конфигурации в `.run/`. Для `Frontend 2 (PySide6)` предназначена отдельная конфигурация; оба frontend могут работать одновременно. Если IDE не распознала их, запустите через терминалы:

   ```powershell
   scripts\start_backend.cmd
   scripts\start_frontend.cmd
   scripts\start_frontend_2.cmd
   ```

5. Откройте **http://localhost:5173** и введите `API_TOKEN` из `.env`. Далее перейдите в «Хранилище» и нажмите «Запустить проверку».
6. Backend Swagger: **http://127.0.0.1:8000/docs**. Backend `live`: **http://127.0.0.1:8000/api/v1/health/live**.

> В PyCharm Professional доступны настройки React/TypeScript/npm. В Community Edition редактирование TypeScript может быть ограничено, но проект запускается из встроенного терминала.

## Перенос между компьютерами / новый путь проекта (1.4)

Проект переносим: исходные пути вычисляются от корня проекта (`$PROJECT_DIR$` в PyCharm, `%~dp0` в `.cmd`, `$PSScriptRoot` в PowerShell, `Path(__file__)` в Python). **В общих файлах нет путей вида `C:\Users\...`**. Имя каталога, диск, имя пользователя Windows и путь к Python могут быть другими. `127.0.0.1:8000`, `:5173`, `:5433` и `:9000` — **адреса локальных сервисов**, а не пути к файлам; свободность портов проверяется на каждом ПК.

1. Клонируйте репозиторий или перенесите **исходники** в любую папку. **Не копируйте** `.venv/`, `.env`, `.idea/`, `data/`, `node_modules/`, `config/storage-profiles.local.json` с другого ПК. `.run/` переносить можно.
2. Установите Python 3.12 (допускается 3.11+), Node.js/npm и, для S3/PostgreSQL, Docker Desktop. Выполните `powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1` из корня. Скрипт подтянет также PySide6 и Playwright Chromium.
3. На **каждом** компьютере выберите его собственный `.venv\Scripts\python.exe` в настройках Python Interpreter PyCharm. Если после изменения интерпретатора конфигурации запусков по-прежнему выделены красным, переоткройте проект и снова выберите Project Interpreter; не прописывайте путь к старому ПК в XML.
4. Создайте новый локальный `API_TOKEN` в `.env` (`.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"`); при первом переключении выберите `switch_sqlite.cmd`, `switch_postgres.cmd` или `switch_s3.cmd`. Для PostgreSQL/SILO проверьте доступность портов и созданные на **данном ПК** Docker-контейнеры. Docker volumes не переезжают автоматически с кодом.
5. Проверяйте переносимость командой `scripts\fix_portability.cmd`, затем `scripts\test_storage.cmd` или `scripts\test_stage1_matrix.cmd`. Проверка переносимости входит также в `pytest` и GitHub Actions. **Используйте `.venv\Scripts\python.exe` или этот `.cmd`**, а не голую команду `python`: на другом ПК она может ссылаться на несуществующий старый путь.

**Исправление ошибки `PORTABILITY FAIL` с конфигурациями PyCharm:** ранее PyCharm мог создать дополнительные файлы `.run/Backend (FastAPI).run.xml` и `.run/Frontend 2 (PySide6).run.xml` с абсолютным `SDK_HOME`. Теперь `setup_windows.ps1` автоматически сохраняет такие конфликтующие конфигурации в `data/runtime/run-config-backups/` и удаляет дубликаты из `.run`. Для исправления без повторной установки зависимостей достаточно `scripts\fix_portability.cmd`; команда также проверяет результат. Не удаляйте `.run/Backend.run.xml` и `.run/Frontend_2_PySide6.run.xml` — это общие переносимые версии. После исправления переоткройте PyCharm и выберите локальный интерпретатор проекта.

> Переключение хранилища и перенос исходников **не выполняют миграцию данных**. Для переноса датасетов потребуется отдельный экспорт/импорт; работа над ним относится к следующему этапу разработки. Если проект переносится из другой папки **на том же ПК**, старое `.venv` нужно пересоздать, а существующие контейнеры можно использовать после проверки локального профиля.

## Быстрое переключение хранилищ (Windows/PyCharm) — дополнение этапа 1.1

Один проект, один `.env`, три запускаемые команды — **никакого ручного редактирования `.env` при каждом переключении**:

```powershell
scripts\switch_sqlite.cmd
scripts\switch_postgres.cmd
scripts\switch_s3.cmd
```

Скрипты автоматически выбирают профиль, запускают/используют контейнер PostgreSQL (порт **5433**) или SILO (S3 API **9000**, консоль **9001**), при необходимости запускают управляемый backend на 8000 и проверяют активный `provider` через API.

**Перед переключением** остановите backend, который вы запустили вручную из PyCharm (`Ctrl+C`). Переключатель откажется изменять настройки при занятом неизвестным процессом порту 8000. Backend, ранее запущенный самим переключателем, он перезапускает автоматически. Frontend можно запустить вручную через `scripts\start_frontend.cmd`, но для тестов это больше не требуется.

При первом использовании создаётся приватный `config/storage-profiles.local.json` на основе образца и текущего `.env`. **Один раз проверьте** там параметры уже созданных PostgreSQL/SILO контейнеров. Данные и `API_TOKEN` не стираются. Новый образ S3 — **`pgsty/silo:RELEASE.2026-11-12T00-00-00Z`**, вместо недоступного `minio/minio:latest`.

После первоначальной установки Playwright/Chromium проверка одной командой:

```powershell
scripts\test_storage.cmd
```

Она выполняет `pytest`, автоматически запускает **временный Vite**, если frontend ещё не запущен, затем проверяет HTTP **реального** backend и браузерный Playwright-тест с нажатием кнопки в React, настоящим HTTP `POST` и проверкой SHA-256. Если frontend на `5173` уже запущен и принадлежит этому проекту, тест использует его и **не завершает**. Свой временный Vite тест останавливает независимо от результата. Если порт занят другим сервисом — сообщает об ошибке, не отключая чужой процесс.

Backend после `switch_*.cmd` должен работать на `8000`; тестовый сценарий сам backend не переключает и не запускает. Для проверки без браузера: `scripts\test_storage.cmd -SkipBrowser` (HTTP frontend и API всё равно проверяются; Playwright пропускается, поэтому полного E2E PASS нет). Перед первым полноценным запуском установите Chromium: `cd frontend; npx playwright install chromium; cd ..`. Журнал временного Vite — `data/runtime/test-frontend.*.log`. В тестовую процедуру **не входят** автоматический `npm install` и изменение `.env`.

История исправлений HTTP-запросов Vite (v1.2.1) и селектора провайдера Playwright (v1.2.2) приведена в [протоколе проверок](docs/verification_report.md). Оба исправления подтверждены успешными тестами на Windows.

Подробные процедуры переключения, примеры ошибок, настройка разовых паролей и приёмка: **[docs/storage_switching.md](docs/storage_switching.md)** и **[docs/acceptance.md](docs/acceptance.md)**.

## Финальные инфраструктурные тесты этапа 1 — изолированная матрица

Начиная с этапа 1.3 добавлена **полная проверка трёх профилей Docker Compose без переключения рабочего `.env`**: автономность SQL/S3, живой backend, React/Playwright, реальный PySide6 GUI и сохранность объекта S3 после пересоздания backend. Временные контейнеры и volumes изолированы от ваших `idm-postgres`/`idm-minio` и автоматически удаляются.

```powershell
.\scripts\test_stage1_matrix.cmd                    # SQLite + PostgreSQL + S3
.\scripts\test_stage1_matrix.cmd --profile postgres # один профиль
```

Перед первым запуском необходимы Docker Desktop, установленные Python-зависимости обоих frontend и Playwright Chromium. **Не требуется** запускать backend или frontend вручную. Результат реального запуска этой новой матрицы на Windows пока не подтверждён; существующие `test_storage.cmd` и `test_frontend_2.cmd` проверяют другие (уже подтверждённые) сценарии.

CI включён в `.github/workflows/stage1.yml`: push / pull request запускают unit + сборку React и изолированные интеграционные прогоны по всем трём провайдерам. Итог CI считается подтверждённым только после успешных jobs в GitHub Actions. Полная инструкция и критерии — **[docs/stage1_matrix.md](docs/stage1_matrix.md)**.

## Дополнительный независимый desktop frontend — PySide6

Помимо **основного React (`frontend/`)**, теперь предусмотрен **второй клиент на Python/PySide6 (`frontend_2/`)**. Он работает как обычное окно Windows и обращается к тому же FastAPI через REST API; не использует прямой доступ к SQL или S3. React и PySide6 можно запускать одновременно.

```powershell
.\scripts\setup_frontend_2.cmd   # один раз установить PySide6 в .venv
.\scripts\start_frontend_2.cmd   # открыть настольный интерфейс
.\scripts\test_frontend_2.cmd    # тесты HTTP + PySide6 GUI
```

Backend предварительно выбирается и запускается `switch_sqlite.cmd` / `switch_postgres.cmd` / `switch_s3.cmd`. Для подключения в диалоге PySide6 можно ввести токен или явно загрузить его из корневого `.env`. Секрет не сохраняется клиентом. Подробнее: **[docs/frontend_2.md](docs/frontend_2.md)**. Существующий `test_storage.cmd` остаётся отдельной проверкой React.

## Docker Compose (опционально, приложение целиком в Docker)

Три независимых профиля остаются доступными. При обычной разработке в PyCharm лучше использовать переключатели выше и запускать backend/frontend локально. Не включайте одновременно контейнеры API из Compose и локальный backend на одном порту 8000.

```shell
docker compose --env-file infra/env.examples/sqlite.env -f infra/compose.yml --profile sql-sqlite up --build
docker compose --env-file infra/env.examples/postgres.env -f infra/compose.yml --profile sql-postgres up --build
docker compose --env-file infra/env.examples/minio.env -f infra/compose.yml --profile s3-minio up --build
```

В S3-профиле Compose также используется SILO. Для остановки используйте `docker compose ... down` **без** флага `-v` (он уничтожает persistent volumes).

**Важно:** переключение не мигрирует данные из одного хранилища в другое — инструмент переноса предусмотрен на этапе 6.

## Тесты и диагностика

```shell
# из корня, после установки зависимостей
python -m pytest backend/tests -q

# CLI — из папки backend (либо PYTHONPATH=backend)
cd backend
python -m app.cli status
python -m app.cli self-test
```

Под Windows с `.venv` используйте `scripts\test_backend.cmd`. `self-test` создаёт две временные записи, сверяет JSON/байты и удаляет их; пользовательские изображения не затрагиваются.

## Структура проекта и дальнейшее развитие

```text
Dataset_manager/
├── backend/       # Python, FastAPI, сервисы, SQL/S3 адаптеры, Alembic
├── frontend/      # основной React/TypeScript/Vite
├── frontend_2/    # независимый настольный Python/PySide6
├── scripts/       # запуск, переключение профилей, тесты
├── config/        # образец локальных профилей хранения
├── infra/         # Docker Compose
├── docs/          # ТЗ, архитектура, API, проверки, статус этапа
├── .run/          # конфигурации запуска PyCharm
└── .env           # локальные секреты, не коммитить
```

Пока существуют лишь базовая диагностика и подготовленная схема данных; CRUD проектов, каталог, загрузка изображений, аннотации и версии датасетов появятся на следующих этапах. Запланированные маршруты в ТЗ не означают реализованный API.

## Куда добавлять следующий код

- Новые HTTP-маршруты: `backend/app/api/v1`.
- Сценарии/бизнес-логика: `backend/app/services`.
- Общие бизнес-типы: `backend/app/domain`.
- Контракты хранилищ: `backend/app/storage/contracts`.
- SQL и Alembic: `backend/app/storage/sql`, `backend/migrations`.
- S3 JSON и индексы: `backend/app/storage/s3`.
- Работа с изображениями и превью: `backend/app/imaging`.
- Новые экраны React: `frontend/src/features/<модуль>`; API-клиент: `frontend/src/shared/api`.
- Настольные экраны: `frontend_2/app/ui`; desktop HTTP-клиент: `frontend_2/app/api`.
- Функциональные тесты: `backend/tests/contract` (тот же сценарий для SQL и S3).

Для каждого нового API добавляйте тесты на обоих клиентах по возможности; сохраняйте независимость UI. Не импортируйте `sqlalchemy` или `boto3` в доменные сервисы. Не вызывайте S3/SQL SDK напрямую из frontend. Подробности — `docs/architecture.md`, `docs/storage.md`, `docs/acceptance.md`.

## Безопасность

Примерные ключи и пароли в документации предназначены **только для локального окружения**. Перед публичным развёртыванием смените их, закройте порты, настройте HTTPS, ограничьте CORS. Токен не хранится в браузерном localStorage — только в памяти вкладки. Не публикуйте `.env`.
