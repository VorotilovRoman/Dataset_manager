> **Актуально 02.12.2026:** Stage 0–3 приняты на рабочем ПК, Closeout 9/9 на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026 (`f35746ed4efc965c013a22035f121eb29989d331`). TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. [Прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/startup_preflight.md).

# Предварительная проверка хранилища (preflight)

**Этап 1, дополнение v1.3.3.** Этот документ относится к локальному запуску через PyCharm/`backend/run.py`, `scripts/start_backend.cmd` и скрипты `switch_*.cmd`. Для Docker Compose зависимости сервисов определены в `infra/compose.yml`; контейнерный backend запускается непосредственно через ASGI и не управляет Docker.

## 1. Назначение

Перед запуском Uvicorn общий модуль `backend/app/core/preflight.py` проверяет **активное** хранилище. Он не меняет `STORAGE_MODE` и не переносит данные. При ошибке запуск останавливается с коротким сообщением `[Preflight ERROR] ...` и кодом 2, а не с многократным стеком исключений `boto3`/`psycopg`.

| Активная конфигурация | Что происходит |
|---|---|
| `STORAGE_MODE=sql`, `DATABASE_URL=sqlite:///...` | Не нужны Docker и сеть. Backend запускается напрямую. |
| PostgreSQL, указанный в локальном профиле | Сначала проверка SQL-подключения. Если недоступен, проверка точного совпадения с `config/storage-profiles.local.json`, затем Docker Engine, контейнер и ожидание готовности. |
| S3/SILO, указанный в локальном профиле | Проверка S3 API и bucket. При отсутствии соединения — аналогичная проверка контейнера SILO и ожидание готовности. Отсутствующий bucket может быть создан штатным S3-адаптером при запуске API. |
| PostgreSQL или S3 на удалённом сервере | Проверка подключения без каких-либо Docker-команд и без управления удалённым сервером. |
| Локальный адрес, не совпадающий с приватным профилем | Проверка подключения **без управления Docker**. |

**Важно:** приложение не запускает сам Docker Desktop. Если Docker Engine выключен, надо открыть Docker Desktop вручную; preflight объяснит, что сделать. Это предотвращает неожиданный запуск системного ПО.

## 2. Запуск в PyCharm и через CMD

В PyCharm: конфигурация **Backend (FastAPI)** запускает `backend/run.py` с рабочим каталогом `$PROJECT_DIR$`. В терминале можно запустить ту же цепочку:

```powershell
.\scripts\start_backend.cmd
```

Либо только проверить доступность хранилища **без запуска веб-сервера**:

```powershell
.\.venv\Scripts\python.exe backend/run.py --preflight-only
```

Пример успешного вывода (S3):

```text
[Preflight] S3 endpoint is ready.
```

Для SQLite:

```text
[Preflight] SQLite selected; no Docker required.
```

После успешной проверки при обычном запуске появится `Application startup complete` и API будет доступен по `http://127.0.0.1:8000/docs`.

Нельзя запускать backend одновременно из PyCharm и `switch_*.cmd` на порту 8000. Переключатель обслуживает свой управляемый backend; перед ручным запуском:

```powershell
.\scripts\stop_managed_backend.cmd
```

## 3. Управление контейнерами и безопасность

Docker вызывается **только если одновременно выполняются все условия**:

1. Выбран PostgreSQL или S3, подключение к которому сейчас недоступно.
2. Адрес локальный (`127.0.0.1` / `localhost`) и настройки **точно совпадают** с приватным `config/storage-profiles.local.json` (адрес, порт, учётные данные, bucket и др.).
3. Включён `LOCAL_DOCKER_AUTOSTART` (для PyCharm) либо запущен явный переключатель `switch_*.cmd`.
4. Порт не занят другим отвечающим процессом.
5. При существующем контейнере совпали имя, образ, привязки портов, том данных и параметры пользователя/пароля. Для старых контейнеров, созданных вручную, применяются те же проверки без обязательной метки.

Если контейнер **не существует**, обычный запуск PyCharm по умолчанию его **не создаёт**; вместо этого выводит команду переключателя. `switch_postgres.cmd`/`switch_s3.cmd` могут создать контейнер явно. Можно разрешить создание при обычном запуске опцией `LOCAL_DOCKER_AUTOCREATE=true`.

Программа **никогда** не удаляет, не останавливает и не пересоздаёт посторонние контейнеры, не удаляет Docker volumes и не меняет настройки удалённых сервисов. При обнаружении контейнера с ожидаемым именем, но другой конфигурацией, запуск останавливается, не изменяя его.

Для создания контейнера пароль передаётся Docker через переменные окружения процесса, а не буквальным значением в аргументах командной строки. `.env` и `storage-profiles.local.json` не должны попадать в Git.

## 4. Параметры `.env`

```dotenv
# Local startup mode. SQLite/remote endpoints никогда не запускают Docker.
LOCAL_DOCKER_AUTOSTART=true

# Разрешить создавать недостающий контейнер при запуске из PyCharm.
# По умолчанию: false. switch_*.cmd может явно создавать контейнер.
LOCAL_DOCKER_AUTOCREATE=false

# Сколько секунд ждать готовности выбранного сервиса.
STARTUP_WAIT_SECONDS=30
```

Если параметров нет в старом `.env`, используются значения по умолчанию, указанные выше. Переустанавливать зависимости и удалять базу не нужно.

Чтобы полностью запретить обращение к Docker в ручном запуске:

```powershell
.\.venv\Scripts\python.exe backend/run.py --no-docker
```

Обычные переключатели используют тот же общий preflight до записи нового профиля в `.env`; при ошибке выбранный профиль не применяется. Для проверки без управления Docker имеется опция PowerShell `-NoDocker` у `scripts/switch_storage.ps1`.

## 5. Типичные ошибки

| Сообщение | Действие |
|---|---|
| `Docker Engine is not running` | Откройте Docker Desktop, дождитесь `Engine running`, проверьте `docker info`, затем повторите запуск. |
| `Docker is not installed` | Установите Docker Desktop либо выберите SQLite/удалённое хранилище без управления Docker. |
| `Local container idm-minio is missing` | Для создания: `scripts\switch_s3.cmd`, затем можно запускать PyCharm. |
| `Local container idm-postgres is missing` | Выполните `scripts\switch_postgres.cmd`. |
| `different data volume` / `different port bindings` / `different local credentials` | Это **не тот контейнер**, который ожидался. Проверьте локальный профиль и контейнер командой `docker inspect <имя>`; не удаляйте контейнер и volume без резервной копии. |
| `Port ... is in use` | Освободите порт или исправьте локальный профиль. Чужой процесс автоматически не завершается. |
| `S3 endpoint responded with 403` | Проверьте S3 ключи, bucket и права. Docker не меняется. |
| `PostgreSQL ... authentication/database check failed` | Проверьте пользователя, пароль, базу и `DATABASE_URL`. |
| `did not become ready within ...s` | Изучите `docker logs idm-minio` / `docker logs idm-postgres` либо доступность удалённого хранилища. |

Диагностика не выводит пароли, DSN с паролем или `API_TOKEN`. Для просмотра состояния запущенного backend используйте **React**/ **PySide6**, `/api/v1/health/ready` и штатный storage self-test.

## 6. Проверки после обновления

```powershell
# Без Docker — Python unit/contract/API, в том числе preflight
.\scripts\test_backend.cmd

# Выбранное хранилище + реальный React/Playwright
.\scripts\switch_sqlite.cmd
.\scripts\test_storage.cmd

# Затем при работающем Docker Desktop
.\scripts\switch_postgres.cmd
.\scripts\test_storage.cmd
.\scripts\switch_s3.cmd
.\scripts\test_storage.cmd

# Полная изолированная матрица, включая PySide6
.\scripts\test_stage1_matrix.cmd
```

Для проверки автоматического подъёма **остановленного** локального контейнера не запускайте переключатель перед PyCharm: остановите только нужный контейнер (`docker stop idm-minio`), убедитесь в активном S3-профиле и запустите `Backend (FastAPI)` из PyCharm. Проверьте `docker ps` и диагностику frontend. Не проводите эту проверку одновременно с другими приложениями, использующими тот же контейнер.
