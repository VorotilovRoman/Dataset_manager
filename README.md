# Image Dataset Manager — этап 1

Рабочий **единый проект для PyCharm** с backend (Python/FastAPI), frontend (React/TypeScript) и двумя независимыми режимами постоянного хранения — SQL и S3. Соответствует **этапу 1 «Каркас и два backend»** ТЗ v1.0. Модули этапов 2–6 пока не реализованы; их каталоги созданы заранее.

## Что работает

- FastAPI `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/storage/status`, `/api/v1/storage/self-test`, Swagger `/docs`.
- **SQL-режим**: SQLite или PostgreSQL, метаданные и бинарные данные **только в SQL**. 16 основных таблиц + 2 технические, Alembic.
- **S3-режим**: MinIO или совместимый S3, **без SQL**. Инициализация bucket и `idm/v1/system/schema.json`; все постоянные данные — объекты bucket.
- Защищённый API-токен, структурированный журнал с `request_id`, CORS.
- React-страницы «Обзор» и «Хранилище» с диагностикой; заглушки будущих разделов.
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

## Docker — три полностью независимых профиля

Из **корня проекта** запускать только один профиль за раз. Профили имеют одинаковые порты 8000 и 5173.

**SQLite (не требует S3 и PostgreSQL):**

```shell
docker compose --env-file infra/env.examples/sqlite.env -f infra/compose.yml --profile sql-sqlite up --build
```

**PostgreSQL (не требует S3):**

```shell
docker compose --env-file infra/env.examples/postgres.env -f infra/compose.yml --profile sql-postgres up --build
```

**MinIO/S3 (не требует SQL):**

```shell
docker compose --env-file infra/env.examples/minio.env -f infra/compose.yml --profile s3-minio up --build
```

Frontend: http://localhost:5173 · API: http://localhost:8000/docs · MinIO console (S3-профиль): http://localhost:9001.

Для остановки: `docker compose --env-file <использованный-файл> -f infra/compose.yml --profile <профиль> down`. **Не используйте `down -v`**, если хотите сохранить данные.

## Переключение SQL / S3 без Docker

Для S3-режима запустите MinIO, затем укажите в корневом `.env`:

```dotenv
STORAGE_MODE=s3
S3_ENDPOINT_URL=http://127.0.0.1:9000
S3_ACCESS_KEY=idm-local
S3_SECRET_KEY=change-this-s3-password
S3_BUCKET=image-dataset-manager
```

Перезапустите backend. При S3-режиме `DATABASE_URL` игнорируется, SQL-движок **не создаётся**. Для PostgreSQL укажите `STORAGE_MODE=sql` и `DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/idm`.

**Важно:** смена режима на заполненном приложении **не переносит данные**. Инструмент экспорта/импорта и безопасной миграции — **этап 6**, сейчас разрабатывается инфраструктура и тестовая запись. Не переключайте реальные данные вручную.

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
