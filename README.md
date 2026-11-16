# Image Dataset Manager — этап 1 (React + дополнительный PySide6-клиент)

Рабочий **единый проект для PyCharm** с backend (Python/FastAPI), frontend (React/TypeScript) и двумя независимыми режимами постоянного хранения — SQL и S3. Соответствует **этапу 1 «Каркас и два backend»** ТЗ v1.0. Модули этапов 2–6 пока не реализованы; их каталоги созданы заранее.

## Что работает

- FastAPI `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/storage/status`, `/api/v1/storage/self-test`, Swagger `/docs`.
- **SQL-режим**: SQLite или PostgreSQL, метаданные и бинарные данные **только в SQL**. 16 основных таблиц + 2 технические, Alembic.
- **S3-режим**: MinIO или совместимый S3, **без SQL**. Инициализация bucket и `idm/v1/system/schema.json`; все постоянные данные — объекты bucket.
- Защищённый API-токен, структурированный журнал с `request_id`, CORS.
- React-страницы «Обзор» и «Хранилище» с диагностикой; заглушки будущих разделов.
- Независимый `frontend_2/` на PySide6 (Qt Widgets): тот же REST API, диагностика без браузера.
- CLI проверка записи, чтения и удаления JSON + бинарного объекта; Python tests.

## Открыть проект в PyCharm (Windows)

**Открывайте корневой каталог `Image_Dataset_Manager_Stage1`, НЕ папку `backend`.** Python и frontend остаются внутри одного проекта.

1. Установите Python 3.11+ и Node.js 20.19+ / 22.12+ (для Vite). Нужен npm. Выберите в PyCharm `File → Open` и корневую папку проекта.
2. В PowerShell из корня:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
   ```

   Скрипт создаёт `.env` из `.env.example`, создаёт виртуальную среду `.venv`, устанавливает Python-пакеты и `npm`-зависимости. При первом запуске `npm install` создаёт `frontend/package-lock.json`.
3. В PyCharm выберите интерпретатор **`<проект>/.venv/Scripts/python.exe`**. В `.env` замените `API_TOKEN` на свой секретный токен. Для первого запуска оставьте `STORAGE_MODE=sql` и `DATABASE_URL=sqlite:///./data/idm.sqlite3`.
4. Запустите **Backend (FastAPI)** и **Frontend (Vite)** через конфигурации в `.run/`. Если IDE не распознала их, откройте два терминала и запустите:

   ```powershell
   scripts\start_backend.cmd
   scripts\start_frontend.cmd
   ```

5. Откройте **http://localhost:5173** и введите `API_TOKEN` из `.env`. Далее перейдите в «Хранилище» и нажмите «Запустить проверку».
6. Backend Swagger: **http://127.0.0.1:8000/docs**. Backend `live`: **http://127.0.0.1:8000/api/v1/health/live**.

> В PyCharm Professional доступны настройки React/TypeScript/npm. В Community Edition редактирование TypeScript может быть ограничено, но проект запускается из встроенного терминала.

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

**Исправление 1.2.1:** в HTTP smoke-test исправлен заголовок для загрузки HTML с Vite. Раньше `verify_stack.py` отправлял `Accept: application/json` даже для `/` frontend, и Vite мог ответить не HTML-страницей. Теперь frontend запрашивается с `Accept: text/html`, API по-прежнему проверяется с `application/json`. Если ранее после сообщения `[Frontend] Ready` появлялось `Port 5173 does not serve this project's React/Vite page`, установите обновление и повторите `scripts\test_storage.cmd`. Автозапуск и очистка временного Vite не изменились.

Подробные процедуры переключения, примеры ошибок, настройка разовых паролей и приёмка: **[docs/storage_switching.md](docs/storage_switching.md)** и **[docs/acceptance.md](docs/acceptance.md)**.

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

## Куда добавлять следующий код

- Новые HTTP-маршруты: `backend/app/api/v1`.
- Сценарии/бизнес-логика: `backend/app/services`.
- Общие бизнес-типы: `backend/app/domain`.
- Контракты хранилищ: `backend/app/storage/contracts`.
- SQL и Alembic: `backend/app/storage/sql`, `backend/migrations`.
- S3 JSON и индексы: `backend/app/storage/s3`.
- Работа с изображениями и превью: `backend/app/imaging`.
- Новые экраны: `frontend/src/features/<модуль>`; API-клиент: `frontend/src/shared/api`.
- Функциональные тесты: `backend/tests/contract` (тот же сценарий для SQL и S3).

Не импортируйте `sqlalchemy` или `boto3` в доменные сервисы. Не вызывайте S3/SQL SDK напрямую из frontend. Подробности — `docs/architecture.md`, `docs/storage.md`, `docs/acceptance.md`.

## Безопасность

Примерные ключи и пароли в документации предназначены **только для локального окружения**. Перед публичным развёртыванием смените их, закройте порты, настройте HTTPS, ограничьте CORS. Токен не хранится в браузерном localStorage — только в памяти вкладки. Не публикуйте `.env`.
