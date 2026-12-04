> **Актуально 04.12.2026:** Stage 0–5 ACCEPTED / MERGED на рабочем ПК. PR #6 merged, master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`; fresh 14/14 на `d762679495908a8fab2b7e30a4d7fbfe5583df1e`. [Приёмка](stage5_acceptance.md). Stage6 [план](stage6_implementation_plan.md) — PLANNED / NOT RUN. TARGET/CI/CD Stage6.5 NOT RUN.

# Постоянные хранилища Image Dataset Manager: создание, проверка и резервное копирование

> **Для итоговой работы курса:** демонстрационное постоянное хранилище — PostgreSQL; SQLite допустим для локальной разработки/тестов, S3/SILO — дополнительный специализированный режим. Создание базы не является проверкой пользовательского CRUD/seed; эти функции и Asset приняты. Дорожная карта: [roadmap.md](roadmap.md), матрица: [course_requirements.md](course_requirements.md).


**Windows / PyCharm, Python 3.12, Docker Desktop; приняты Stage 0–5.** Это руководство описывает **рабочие локальные хранилища** приложения, которые сохраняют данные между запусками. Это не инструкция по развёртыванию защищённого публичного production-сервера. Работают каталог, Asset, annotations, dataset versions и оба GUI; SQL head 0007_dataset_publication.

**Внимание:** `scripts/test_stage3_closeout.cmd --full` создаёт **отдельные временные контейнеры и volumes** и очищает их после теста. Для создания и использования постоянных хранилищ применяйте `scripts/switch_*.cmd`. Переключение между SQLite, PostgreSQL и S3 **не переносит данные**.

## 1. Что выбрать

| Хранилище | Команда | Постоянное расположение данных | Зависимости |
|---|---|---|---|
| SQLite | `.\scripts\switch_sqlite.cmd` | `data/idm.sqlite3` | Python; Docker не нужен |
| PostgreSQL 17 | `.\scripts\switch_postgres.cmd` | Docker volume `idm-postgres-data`, контейнер `idm-postgres` | Docker Desktop (Linux containers), порт Windows `127.0.0.1:5433` |
| S3/SILO | `.\scripts\switch_s3.cmd` | Docker volume `idm-minio-data`, контейнер `idm-minio` | Docker Desktop, S3 API `127.0.0.1:9000`, консоль `127.0.0.1:9001` |

SQL хранит и метаданные, и бинарные данные **в одной БД** (BLOB/BYTEA). S3 хранит объекты и JSON в bucket без обязательной SQL-базы. Каждое хранилище независимо.

## 2. Подготовка на новом компьютере

Откройте PowerShell **в корне проекта** `Dataset_manager`.

1. Установите Python 3.12, Git и, если нужен PostgreSQL или S3, Docker Desktop. Для SQLite Docker не требуется. Для двух интерфейсов также нужен Node.js; порядок установки описан в [first_run_windows.md](first_run_windows.md).
2. Однократно настройте окружение:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
   ```

3. Проверьте наличие `.venv\Scripts\python.exe` и `.env`. В `.env` задайте индивидуальный `API_TOKEN` длиной не менее 12 символов. Генерация:

   ```powershell
   .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

4. **Перед первым созданием PostgreSQL или S3** подготовьте приватный профиль (это не создаёт контейнеры):

   ```powershell
   .\.venv\Scripts\python.exe .\scripts\storage_profiles.py init
   ```

   Откройте `config/storage-profiles.local.json`, задайте **собственные** пароли в `postgres.database_url` и `s3.secret_key`. Шаблон `config/storage-profiles.example.json` содержит демонстрационные учётные данные — не используйте их для настоящих данных. Для PostgreSQL проще генерировать пароль с символами `A-Z`, `a-z`, `0-9`, `_`, `-`, чтобы не требовалось URL-кодирование в `database_url`. Если используете другие спецсимволы, кодируйте пароль как часть URL. Проверьте адреса, имена контейнеров и volumes.

   ```json
   {
     "sqlite": {"database_url": "sqlite:///./data/idm.sqlite3"},
     "postgres": {
       "database_url": "postgresql+psycopg://idm:ВАШ_URL_БЕЗОПАСНЫЙ_ПАРОЛЬ@127.0.0.1:5433/idm",
       "container": "idm-postgres", "image": "postgres:17-alpine", "volume": "idm-postgres-data"
     },
     "s3": {
       "endpoint_url": "http://127.0.0.1:9000", "bucket": "image-dataset-manager",
       "region": "us-east-1", "access_key": "idm-local",
       "secret_key": "ВАШ_УНИКАЛЬНЫЙ_СЕКРЕТ", "prefix": "idm/v1",
       "container": "idm-minio",
       "image": "pgsty/silo:RELEASE.2026-11-12T00-00-00Z",
       "volume": "idm-minio-data"
     }
   }
   ```

   Этот JSON — **образец структуры**, а не файл для замены уже настроенного профиля. Не меняйте пароли действующих контейнеров простым редактированием JSON: учётные данные уже созданного сервиса при этом не меняются.

**Секреты и данные:** `.env`, `config/storage-profiles.local.json` и `data/` исключены из Git. Ни токены, ни базы, ни резервные копии нельзя добавлять в репозиторий. Защитите доступ к Docker и рабочему компьютеру. Резервные копии следует хранить **также вне компьютера/его основного диска** (желательно в зашифрованном хранилище).

## 3. SQLite: создать, проверить, сохранить

### 3.1. Создание

```powershell
.\scripts\switch_sqlite.cmd
```

Скрипт выберет SQLite в `.env`, запустит управляемый backend и выполнит проверку API. При `AUTO_MIGRATE=true` SQLAlchemy/Alembic применит `0001_initial`: появятся 16 предметных таблиц, две технические таблицы диагностики и таблица `schema_migrations`. Файл БД: `data/idm.sqlite3` относительно корня проекта. Не путайте его с `sqlite-data` Docker-volume из временной Compose-матрицы.

### 3.2. Проверка структуры

```powershell
Test-Path .\data\idm.sqlite3
@'
import sqlite3
c = sqlite3.connect('file:data/idm.sqlite3?mode=ro', uri=True)
print('integrity:', c.execute('PRAGMA quick_check').fetchone()[0])
print('migrations:', c.execute('SELECT version_num FROM schema_migrations').fetchall())
print('tables:', [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")])
c.close()
'@ | .\.venv\Scripts\python.exe -
```

Ожидается `True` для `Test-Path`, `integrity: ok`, непустая версия схемы и таблицы `projects`, `assets`, `datasets`, `schema_migrations` и др. Если файл отсутствует, не создавайте пустую БД вручную вместо проверки — сначала проверьте `.env`, рабочий каталог и лог backend.

### 3.3. Консистентная резервная копия SQLite

Используйте SQLite Backup API вместо обычного `Copy-Item` работающей базы: это учитывает незавершённые транзакции и WAL.

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
New-Item -ItemType Directory -Force .\data\backups\sqlite | Out-Null
if (-not (Test-Path .\data\idm.sqlite3)) { throw 'SQLite database not found' }
.\.venv\Scripts\python.exe -c "import sqlite3,sys; a=sqlite3.connect('file:data/idm.sqlite3?mode=ro',uri=True); b=sqlite3.connect(sys.argv[1]); a.backup(b); b.close(); a.close()" ".\data\backups\sqlite\idm-$stamp.sqlite3"
```

Проверьте код завершения, размер созданного файла и `PRAGMA quick_check` на копии. Для полного аварийного восстановления отдельно сохраните секреты конфигурации и версию приложения.

### 3.4. Проверка восстановления **без замены рабочей БД**

Остановите управляемый backend, скопируйте архив в **новое имя**, затем проверьте восстановленный файл:

```powershell
.\scripts\stop_managed_backend.cmd
Copy-Item .\data\backups\sqlite\idm-YYYYMMDD-HHMMSS.sqlite3 .\data\idm_restored.sqlite3
.\.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('file:data/idm_restored.sqlite3?mode=ro',uri=True); print(c.execute('PRAGMA quick_check').fetchone()[0]); print(c.execute('SELECT version_num FROM schema_migrations').fetchall()); c.close()"
```

Замените `YYYYMMDD-HHMMSS` реальным именем. Для запуска приложения на восстановленной копии укажите `sqlite:///./data/idm_restored.sqlite3` в `config/storage-profiles.local.json` → `sqlite.database_url` и выполните `switch_sqlite.cmd`. Возврат — верните прежний URL и выполните переключатель повторно. **Не подменяйте файл действующей БД** при работающем backend; отдельное имя исключает конфликт со старыми `-wal`/`-shm`.

## 4. PostgreSQL: создать, проверить, сохранить

### 4.1. Создание

Запустите Docker Desktop, проверьте `docker info`, затем:

```powershell
.\scripts\switch_postgres.cmd
```

Переключатель создаёт или использует контейнер `idm-postgres` (`postgres:17-alpine`), БД `idm`, пользователя `idm`, Docker volume `idm-postgres-data`. Доступ из Windows: `127.0.0.1:5433`; внутри контейнера PostgreSQL слушает `5432`. Backend применяет Alembic при `AUTO_MIGRATE=true`. Если контейнер с этим именем уже существует, скрипт **не меняет** его пароль или volume; при несовпадении конфигурации выдаёт ошибку, не удаляя данные.

### 4.2. Проверка БД и таблиц

```powershell
docker ps --filter "name=idm-postgres"
docker exec idm-postgres pg_isready -U idm -d idm
docker exec idm-postgres psql -U idm -d idm -c "SELECT version_num FROM schema_migrations;"
docker exec idm-postgres psql -U idm -d idm -c "\dt"
```

Должны присутствовать `projects`, `assets`, `asset_blobs`, `asset_previews`, `datasets`, `schema_migrations` и другие таблицы. В `asset_blobs`/`asset_previews` впоследствии хранятся байты изображений, поэтому одних экспортов JSON недостаточно для полного бэкапа.

### 4.3. Логический бэкап PostgreSQL

Команды выполняются при работающем контейнере и установленном Docker. `pg_dump -Fc` создаёт согласованный дамп. На Windows PowerShell 5.1 **не используйте** `docker exec ... pg_dump -Fc > file.dump`: перенаправление может повредить двоичный дамп. Используйте `docker cp`:

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
New-Item -ItemType Directory -Force .\data\backups\postgres | Out-Null
docker exec idm-postgres pg_dump -U idm -d idm -Fc -f /tmp/idm-backup.dump
if ($LASTEXITCODE -ne 0) { throw 'pg_dump failed' }
docker cp idm-postgres:/tmp/idm-backup.dump ".\data\backups\postgres\idm-$stamp.dump"
if ($LASTEXITCODE -ne 0) { throw 'docker cp failed' }
docker exec idm-postgres rm -f /tmp/idm-backup.dump
```

Сохраните `.dump` также вне ПК. Не храните единственную копию в `data/` рядом с той же рабочей базой.

### 4.4. Проверка восстановления в **новую БД**

Замените имя файла на своё. Ни одна команда ниже не удаляет рабочую БД `idm`:

```powershell
docker cp ".\data\backups\postgres\idm-YYYYMMDD-HHMMSS.dump" idm-postgres:/tmp/idm-restore.dump
docker exec idm-postgres pg_restore -l /tmp/idm-restore.dump
docker exec idm-postgres psql -U idm -d postgres -c "CREATE DATABASE idm_restore OWNER idm;"
docker exec idm-postgres pg_restore -U idm -d idm_restore --no-owner --no-privileges /tmp/idm-restore.dump
if ($LASTEXITCODE -ne 0) { throw 'pg_restore failed; inspect the restore database' }
docker exec idm-postgres psql -U idm -d idm_restore -c "SELECT version_num FROM schema_migrations;"
docker exec idm-postgres psql -U idm -d idm_restore -c "\dt"
docker exec idm-postgres rm -f /tmp/idm-restore.dump
```

Выбирайте новое имя базы для каждой пробной реставрации либо заранее очищайте **только специально предназначенную тестовую БД**. Перед запуском backend на восстановленной копии измените `postgres.database_url` в приватном профиле: в конце URL должно быть `/idm_restore`. Нельзя просто сменить `DATABASE_URL` и ожидать переноса данных из SQLite/S3. В production использовать отдельные права и план восстановления.

## 5. S3/SILO: создать, проверить, сохранить

### 5.1. Создание

```powershell
.\scripts\switch_s3.cmd
```

При работающем Docker создаётся или используется контейнер `idm-minio` на образе `pgsty/silo:RELEASE.2026-11-12T00-00-00Z`, с volume `idm-minio-data`. Несмотря на историческое имя контейнера `idm-minio`, сервис — **SILO**, а не образ `minio/minio:latest`.

Backend проверяет/создаёт bucket `image-dataset-manager` и объект `idm/v1/system/schema.json`. Этот JSON содержит версию схемы; в S3-режиме база PostgreSQL/SQLite **не нужна**. Адрес консоли: <http://127.0.0.1:9001>, S3 API: `http://127.0.0.1:9000`.

### 5.2. Проверка содержимого

```powershell
docker ps --filter "name=idm-minio"
docker exec idm-minio silo healthcheck ready
```

В консоли SILO проверьте bucket `image-dataset-manager` и ключ `idm/v1/system/schema.json`. Если они существуют, backend также должен показывать состояние `ready`, режим `s3`, провайдера `s3-compatible`. Для проверки через API запустите `scripts/test_storage.cmd` после выбора S3 (он создаёт и удаляет только временные диагностические объекты в активном bucket).

### 5.3. Полная локальная копия **SILO volume** (оффлайн)

Для локального SILO наиболее прямой способ сохранить всё содержимое хранилища и его служебные данные — остановить запись и архивировать **целый Docker volume**. Это **форматно-зависимая копия конкретного сервиса**, а не универсальный экспорт S3. Работает только для указанного локального volume и совместимой версии SILO; сначала проверьте его имя в `config/storage-profiles.local.json`.

```powershell
.\scripts\stop_managed_backend.cmd
# Если backend запущен вручную из PyCharm — остановите также его.
docker volume inspect idm-minio-data
docker stop idm-minio
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupDir = (New-Item -ItemType Directory -Force ".\data\backups\silo\$stamp").FullName
docker run --rm --mount "type=volume,source=idm-minio-data,target=/source,readonly" --mount "type=bind,source=$backupDir,target=/backup" alpine:3.21 sh -c "cd /source && tar -czf /backup/silo-volume.tar.gz ."
if ($LASTEXITCODE -ne 0) { throw 'SILO volume backup failed' }
docker start idm-minio
```

Файл: `data/backups/silo/<дата>/silo-volume.tar.gz`. Проверьте размер и сохраните архив за пределами компьютера. **Не выполняйте архивирование при активных записях в SILO.**

### 5.4. Проверка восстановления в **новый Docker volume**

Не заменяйте действующий `idm-minio-data` и не удаляйте старый контейнер. Создайте новый volume и распакуйте в него копию:

```powershell
$backupDir = (Resolve-Path '.\data\backups\silo\YYYYMMDD-HHMMSS').Path
docker volume create idm-minio-restored-data
docker run --rm --mount "type=volume,source=idm-minio-restored-data,target=/target" --mount "type=bind,source=$backupDir,target=/backup,readonly" alpine:3.21 sh -c "cd /target && tar -xzf /backup/silo-volume.tar.gz"
if ($LASTEXITCODE -ne 0) { throw 'SILO volume restore failed' }
```

Для отдельного запуска восстановленной копии **остановите** прежний `idm-minio` (освободите порты 9000/9001), затем измените только приватный профиль `s3.container` на `idm-minio-restored`, `s3.volume` на `idm-minio-restored-data`, оставив совместимый образ и исходные учётные данные, и выполните `switch_s3.cmd`. Проверьте bucket и `system/schema.json`. Не запускайте одновременно старый и новый контейнеры на одних и тех же портах. Вернуть исходный сервис можно, восстановив прежний профиль и остановив новый контейнер; **старый volume не удаляйте** до успешной проверки восстановления.

**Альтернативный, переносимый по API вариант:** выгрузка всех S3-объектов через S3 SDK/AWS CLI и обратная загрузка в **новый bucket**. Обычный `aws s3 sync` не сохраняет весь набор служебных свойств, версий и ACL объекта; для полноценного disaster recovery нужны отдельный учёт метаданных/версий и проверенный план восстановления. Автоматизированный канонический бэкап/импорт остаётся Stage 6.

## 6. Проверить приложение после создания или восстановления

Выберите **одно** постоянное хранилище и запустите соответствующий `switch_*.cmd`, затем:

```powershell
.\scripts\test_storage.cmd
```

Ожидаются доступность FastAPI, правильный `mode/provider`, рабочая схема и успешная временная запись/чтение с проверкой SHA-256. React/Playwright проверяется этим тестом; для отдельной проверки PySide6 есть `.\scripts\test_frontend_2.cmd`. Документация команд: [storage_switching.md](storage_switching.md), [testing_guide.md](testing_guide.md).

**Важно:** успешный self-test проверяет базовую работоспособность хранилища, но **не доказывает**, что все пользовательские данные восстановлены. После восстановления дополнительно сравнивайте число записей/объектов, контрольные суммы нескольких реальных файлов, доступность проектов и Asset и версию схемы. Для SQL не копируйте данные вручную между провайдерами.

## 7. Эксплуатация, безопасность и типичные ошибки

- **Не запускайте два backend одновременно на порту 8000.** `switch_*.cmd` управляет только собственным backend; запуск PyCharm нужно остановить самостоятельно.
- **Docker Desktop нужен только PostgreSQL/SILO.** При ошибке `Docker Engine is not running` запустите Docker Desktop. Проверка: `docker info`.
- **Порты и владельцы:** PostgreSQL использует хост-порт `5433`, SILO — `9000` и `9001`. Убедитесь, что порты свободны и сервисы не открыты в публичный Интернет.
- **Секреты:** не публикуйте `.env`, приватный JSON, конфигурации с паролями, команды с реальными секретами и бэкапы. Для постоянного использования задавайте отдельные сложные пароли при **первом** создании сервиса.
- **Существующие контейнеры и volumes:** переключатели не заменяют их при конфликте. Не используйте `docker compose down -v`, `docker volume prune` или `docker rm -v` для рабочих ресурсов без проверенной резервной копии.
- **Миграция схемы:** `AUTO_MIGRATE=true` применяет Alembic к выбранной SQL-БД. Перед обновлением приложения делайте бэкап; не редактируйте уже применённые миграции. Для S3 версия указана в `system/schema.json`.
- **Набор копий:** минимум регулярно создаваемые, независимые по месту хранения копии; периодически проверяйте *восстановление*, а не только наличие архива. Архивы должны быть защищены и доступны при потере ПК.
- **Перенос на второй ПК:** исходный код можно клонировать, но `.venv`, `.env`, рабочие БД и Docker volumes сами собой **не переносятся**. Сначала настройте новое окружение и профили, затем выполните проверенное восстановление из бэкапа.
- **Тестовая матрица CI не заменяет бэкап:** `test_stage3_closeout.cmd --full` проверяет временные ресурсы и очищает их. Она не должна использоваться для создания пользовательской БД.

Смежные документы: [первый запуск](first_run_windows.md) · [управление хранилищами](storage_switching.md) · [структура SQL/S3](storage.md) · [preflight](startup_preflight.md) · [тестирование](testing_guide.md).


## Очистка локальных тестовых хранилищ

Сценарий `scripts\reset_local_storage.cmd --mode sqlite|postgres|s3` без параметров удаления показывает цели, но ничего не изменяет. Необратимое удаление требует явного `--apply --confirm DELETE-LOCAL-<mode>`, свободного порта backend 8000 и строгой проверки SQLite пути либо локального Docker контейнера и volume. Автоматического бэкапа PostgreSQL/S3 нет. Подробности: [local_services.md](local_services.md). Не используйте `docker volume prune` для очистки после тестов: изолированная CI/Compose-матрица уже очищает собственные volumes.

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.
