# Установка и первый запуск Image Dataset Manager на Windows

> **Учебная сдача и дорожная карта:** установка хранилищ по этому руководству завершает только инфраструктуру. Для REST CRUD, seed, индексов и CI/CD см. [roadmap.md](roadmap.md), [course_requirements.md](course_requirements.md). На 18.11.2026 Stage 1 CI прошёл (`015a166`); старые PENDING ниже — исторические записи. Постоянные базы создают `switch_*.cmd`, не `test_stage1_matrix.cmd`.


**Редакция:** 29.11.2026 · **Код проекта:** `master` — этап 1.1; рабочая ветка `feature/stage2-catalog-crud` — этап 2.0–2.7 принят по Windows; GitHub Actions отложен в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3), PR № 2 готов к review.

**Кому предназначено:** разработчику, который впервые клонирует проект в PyCharm на новом ПК или переносит исходники в другую папку.

Это инструкция для **локальной разработки**. Backend — Python/FastAPI, основной интерфейс — React/TypeScript/Vite, дополнительный настольный интерфейс — Python/PySide6. Все три работают в **одном проекте PyCharm**. Оба frontend обращаются к общему REST API; доступа к БД напрямую у них нет.

## 1. Что требуется установить

| Компонент | Для чего | Когда обязателен |
|---|---|---|
| Windows 10/11 + PowerShell 5.1+ | Исполнение `.cmd` / `.ps1` | Для приведённых команд |
| Python **3.12** (поддерживается кодом 3.11+) | FastAPI и PySide6 | Всегда |
| Node.js + npm (**Node 20.19+ или 22.12+**) | React/Vite/Playwright | Для React и всех E2E-тестов |
| PyCharm | Редактирование и конфигурации запуска | Рекомендуется |
| Docker Desktop, режим Linux Containers | PostgreSQL, S3/SILO и изолированная матрица | Для соответствующих проверок; **не нужен для SQLite** |
| Git | Клонирование и публикация | Если проект берётся из репозитория |

Проверить доступность необходимых инструментов в **новом PowerShell**:

```powershell
py -3.12 --version
node --version
npm --version
docker --version
docker compose version
```

Команды Docker можно пропустить при работе только с SQLite. Для Docker-тестов запустите **Docker Desktop** и убедитесь, что `docker info` не выдаёт ошибку соединения с Docker Engine. Если `py` не находится, проверьте установку Python Launcher; установщик проекта также пробует команду `python`.

> Во всех командах ниже терминал должен находиться **в корне проекта** — там, где расположены `backend/`, `frontend/`, `frontend_2/`, `scripts/` и `.env.example`. Примеры **не содержат фиксированного пути** вида `C:\Users\...`.

## 2. Получить проект на новом компьютере

Вариант A — клонировать исходный код:

```powershell
git clone <адрес-вашего-репозитория> Dataset_manager
cd Dataset_manager
```

Замените `<адрес-вашего-репозитория>` реальным URL своего репозитория. Вариант B — скопировать **только исходники** или распаковать архив. Откройте корневой каталог через **PyCharm → File → Open**.

**Не переносить между ПК:** `.venv/`, `.idea/`, `node_modules/`, `.env`, `data/`, `config/storage-profiles.local.json`, Docker volumes. Эти папки и файлы зависят от конкретного ПК или содержат секреты/данные. Общие `.run/`, `scripts/`, `backend/`, `frontend/`, `frontend_2/` копируются.

## 3. Первичная установка одной командой

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
```

Этот установщик:

1. Если нет `.env`, копирует `.env.example` в `.env` (существующий `.env` **не затирает**).
2. Проверяет `.venv`; при отсутствии создаёт его, при явной неисправности сохраняет старую папку как `.venv.invalid-<дата>` и создаёт новую.
3. Исправляет конфликтующие XML-конфигурации PyCharm, создавая резервные копии в `data/runtime/run-config-backups/`.
4. Устанавливает Python-зависимости backend (включая pytest), PySide6 и npm-зависимости React.
5. Загружает Chromium для Playwright.
6. Проверяет переносимость `.run` и общих скриптов.

Ориентиры успешного завершения:

```text
[Run configs] Already portable; no changes needed.
[PORTABILITY PASS] Shared PyCharm configs and launch scripts have no developer-specific paths.
[Setup] Complete. Use this project interpreter in PyCharm:
        <ваша папка проекта>\.venv\Scripts\python.exe
```

Точные версии пакетов и количество установленных зависимостей могут различаться. Предупреждение `npm warn allow-scripts ... esbuild` само по себе не означает провал установки, но при последующей ошибке Vite проверьте разрешённость install-скрипта esbuild.

Для установки **без Chromium** (например, при медленном соединении):

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1 -SkipChromium
```

Тогда **полные браузерные тесты не готовы**. Для их включения позднее:

```powershell
cd frontend
npx playwright install chromium
cd ..
```

> Если глобальный `python` в терминале ссылается на несуществующий интерпретатор, используйте **локальный**: `.\.venv\Scripts\python.exe`. Для проектных скриптов глобальная команда `python` не требуется.

## 4. Выбрать интерпретатор PyCharm

Откройте **File → Settings → Project → Python Interpreter**. Выберите *Existing interpreter*:

```text
<корень проекта>\.venv\Scripts\python.exe
```

На каждом ПК путь будет **свой**. В корневой скрытой папке `.run/` находятся три переносимые конфигурации:

| PyCharm Run/Debug | XML | Запускаемый модуль |
|---|---|---|
| Backend (FastAPI) | `.run/Backend.run.xml` | `backend/run.py` |
| **Frontend (Vite)** (раздел **Python**) | **`.run/Frontend.run.xml`** | `scripts/run_frontend.py` → npm/Vite |
| Frontend 2 (PySide6) | `.run/Frontend_2_PySide6.run.xml` | `frontend_2/run.py` |

Все XML используют `$PROJECT_DIR# Установка и первый запуск Image Dataset Manager на Windows

> **Учебная сдача и дорожная карта:** установка хранилищ по этому руководству завершает только инфраструктуру. Для REST CRUD, seed, индексов и CI/CD см. [roadmap.md](roadmap.md), [course_requirements.md](course_requirements.md). На 18.11.2026 Stage 1 CI прошёл (`015a166`); старые PENDING ниже — исторические записи. Постоянные базы создают `switch_*.cmd`, не `test_stage1_matrix.cmd`.


**Редакция:** 29.11.2026 · **Код проекта:** `master` — этап 1.1; рабочая ветка `feature/stage2-catalog-crud` — этап 2.0–2.7 принят по Windows; GitHub Actions отложен в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3), PR № 2 готов к review.

**Кому предназначено:** разработчику, который впервые клонирует проект в PyCharm на новом ПК или переносит исходники в другую папку.

Это инструкция для **локальной разработки**. Backend — Python/FastAPI, основной интерфейс — React/TypeScript/Vite, дополнительный настольный интерфейс — Python/PySide6. Все три работают в **одном проекте PyCharm**. Оба frontend обращаются к общему REST API; доступа к БД напрямую у них нет.

## 1. Что требуется установить

| Компонент | Для чего | Когда обязателен |
|---|---|---|
| Windows 10/11 + PowerShell 5.1+ | Исполнение `.cmd` / `.ps1` | Для приведённых команд |
| Python **3.12** (поддерживается кодом 3.11+) | FastAPI и PySide6 | Всегда |
| Node.js + npm (**Node 20.19+ или 22.12+**) | React/Vite/Playwright | Для React и всех E2E-тестов |
| PyCharm | Редактирование и конфигурации запуска | Рекомендуется |
| Docker Desktop, режим Linux Containers | PostgreSQL, S3/SILO и изолированная матрица | Для соответствующих проверок; **не нужен для SQLite** |
| Git | Клонирование и публикация | Если проект берётся из репозитория |

Проверить доступность необходимых инструментов в **новом PowerShell**:

```powershell
py -3.12 --version
node --version
npm --version
docker --version
docker compose version
```

Команды Docker можно пропустить при работе только с SQLite. Для Docker-тестов запустите **Docker Desktop** и убедитесь, что `docker info` не выдаёт ошибку соединения с Docker Engine. Если `py` не находится, проверьте установку Python Launcher; установщик проекта также пробует команду `python`.

> Во всех командах ниже терминал должен находиться **в корне проекта** — там, где расположены `backend/`, `frontend/`, `frontend_2/`, `scripts/` и `.env.example`. Примеры **не содержат фиксированного пути** вида `C:\Users\...`.

## 2. Получить проект на новом компьютере

Вариант A — клонировать исходный код:

```powershell
git clone <адрес-вашего-репозитория> Dataset_manager
cd Dataset_manager
```

Замените `<адрес-вашего-репозитория>` реальным URL своего репозитория. Вариант B — скопировать **только исходники** или распаковать архив. Откройте корневой каталог через **PyCharm → File → Open**.

**Не переносить между ПК:** `.venv/`, `.idea/`, `node_modules/`, `.env`, `data/`, `config/storage-profiles.local.json`, Docker volumes. Эти папки и файлы зависят от конкретного ПК или содержат секреты/данные. Общие `.run/`, `scripts/`, `backend/`, `frontend/`, `frontend_2/` копируются.

## 3. Первичная установка одной командой

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
```

Этот установщик:

1. Если нет `.env`, копирует `.env.example` в `.env` (существующий `.env` **не затирает**).
2. Проверяет `.venv`; при отсутствии создаёт его, при явной неисправности сохраняет старую папку как `.venv.invalid-<дата>` и создаёт новую.
3. Исправляет конфликтующие XML-конфигурации PyCharm, создавая резервные копии в `data/runtime/run-config-backups/`.
4. Устанавливает Python-зависимости backend (включая pytest), PySide6 и npm-зависимости React.
5. Загружает Chromium для Playwright.
6. Проверяет переносимость `.run` и общих скриптов.

Ориентиры успешного завершения:

```text
[Run configs] Already portable; no changes needed.
[PORTABILITY PASS] Shared PyCharm configs and launch scripts have no developer-specific paths.
[Setup] Complete. Use this project interpreter in PyCharm:
        <ваша папка проекта>\.venv\Scripts\python.exe
```

Точные версии пакетов и количество установленных зависимостей могут различаться. Предупреждение `npm warn allow-scripts ... esbuild` само по себе не означает провал установки, но при последующей ошибке Vite проверьте разрешённость install-скрипта esbuild.

Для установки **без Chromium** (например, при медленном соединении):

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1 -SkipChromium
```

Тогда **полные браузерные тесты не готовы**. Для их включения позднее:

```powershell
cd frontend
npx playwright install chromium
cd ..
```

> Если глобальный `python` в терминале ссылается на несуществующий интерпретатор, используйте **локальный**: `.\.venv\Scripts\python.exe`. Для проектных скриптов глобальная команда `python` не требуется.

## 4. Выбрать интерпретатор PyCharm

Откройте **File → Settings → Project → Python Interpreter**. Выберите *Existing interpreter*:

```text
<корень проекта>\.venv\Scripts\python.exe
```

, а интерпретатор выбирается настройкой проекта. React запускается как стандартная **Python Run Configuration**, без npm-плагина. Старый тип `js.build_tools.npm` мог отображаться как `Unknown`. Если папка `.run` не видна, включите показ скрытых файлов. [Инструкция по переносимости](portability.md).

При появлении красного крестика у конфигураций выполните:

```powershell
.\scripts\fix_portability.cmd
```

Потом переоткройте PyCharm и снова укажите интерпретатор проекта. Скрипт сохраняет конфликтующие конфигурации перед исправлением; подробности: [portability.md](portability.md).

Проверка локального Python:

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -c "import fastapi, PySide6; print('Backend и PySide6 доступны')"
```

## 5. Создать собственный API-токен

В терминале:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

Откройте **корневой** `.env` и замените значение `API_TOKEN` на полученную строку. Например, форма записи такая (пример ниже не является безопасным ключом):

```dotenv
API_TOKEN=ЗДЕСЬ_ВАШ_СЛУЧАЙНЫЙ_ТОКЕН
STORAGE_MODE=sql
DATABASE_URL=sqlite:///./data/idm.sqlite3
AUTO_MIGRATE=true
```

Токен нужен **для вашего собственного FastAPI**. Не требуется ключ OpenAI или регистрация во внешнем сервисе. **Не отправляйте реальный токен в чат, логи или Git**. Для второго ПК можно создать независимый токен.

## 6. Первый рабочий запуск: SQLite, без Docker

Самый простой вариант:

```powershell
.\scripts\switch_sqlite.cmd
```

Команда выбирает SQLite, обновляет настройки `.env`, запускает управляемый backend на `http://127.0.0.1:8000` и проверяет `/health/ready`, реальный провайдер и запись/чтение. При первом запуске автоматически применяется миграция схемы v1.

Пример ожидаемого вывода (сокращённый):

```json
{
  "ok": true,
  "mode": "sql",
  "provider": "sqlite",
  "schema_version": 1,
  "api": "passed",
  "frontend_http": "skipped",
  "sha256_valid": true
}
```

`frontend_http: skipped` **нормален в переключателе**: React ещё не проверялся. Полный тест frontend выполняется отдельно.

### Запустить React (основной интерфейс)

В PyCharm используйте **Run → Edit Configurations → Python → Frontend (Vite)** или откройте второй терминал:

```powershell
.\scripts\start_frontend.cmd
```

Если порт 5173 уже занят сервером Vite этого проекта, скрипт сообщит его адрес и не запустит второй экземпляр. Для чужого процесса остановка автоматом не выполняется. [Инструкция по портам](local_services.md).

Откройте **http://127.0.0.1:5173/** (или `http://localhost:5173/`). Введите свой API-токен, нажмите «Подключиться», откройте «Хранилище» → «Запустить проверку».

**Ожидаемо:** режим `SQL`, провайдер `sqlite`, состояние «Готово», сообщение «Чтение и запись работают» и SHA-256 из 64 шестнадцатеричных символов.

### Запустить PySide6 (дополнительный интерфейс)

В **третьем терминале** PyCharm:

```powershell
.\scripts\start_frontend_2.cmd
```

Откроется отдельное окно. Адрес backend: `http://127.0.0.1:8000`. Укажите API-токен или явно нажмите «Взять токен из .env». В разделе «Хранилище» выполните диагностику. React для запуска PySide6 **не обязателен**. Оба интерфейса могут быть открыты одновременно.

Swagger / документация API: **http://127.0.0.1:8000/docs**.

### Два способа запуска backend — не одновременно

- **`switch_*.cmd`** — удобный режим: автоматически выбирает хранилище и запускает управляемый backend. Следующее переключение завершает только управляемый сервер.
- **`.\scripts\start_backend.cmd`** или **Run → Backend (FastAPI)** — ручной режим разработки с `uvicorn --reload`. Перед ним остановите управляемый backend:

```powershell
.\scripts\stop_managed_backend.cmd
.\scripts\start_backend.cmd
```

**Не запускайте два backend на порту 8000.** Если backend стартовал в PyCharm вручную, остановите его перед `switch_*.cmd`.

## 7. PostgreSQL и S3/SILO на этом же ПК

Сначала запустите **Docker Desktop** (`docker info` должен работать). Из корня проекта:

```powershell
# PostgreSQL — внешний порт 5433
.\scripts\switch_postgres.cmd

# S3 API — порт 9000, консоль — 9001
.\scripts\switch_s3.cmd

# Вернуться к SQLite
.\scripts\switch_sqlite.cmd
```

Переключатель переиспользует существующий контейнер или создаёт новый. Первый запуск создаёт `config/storage-profiles.local.json` из примера и текущего `.env`. **Проверьте локальные пароли один раз**: при повторном использовании старого контейнера они должны совпадать с реально созданными учётными данными. Пароли могут отличаться между ПК — файл приватный и не должен попадать в Git.

| Команда | `mode/provider` | Внешние сервисы | Данные |
|---|---|---|---|
| `switch_sqlite.cmd` | `sql/sqlite` | Нет | `data/idm.sqlite3` |
| `switch_postgres.cmd` | `sql/postgresql` | Docker PostgreSQL, порт `5433` | Docker volume `idm-postgres-data` |
| `switch_s3.cmd` | `s3/s3-compatible` | Docker SILO, S3 `9000`, console `9001` | Docker volume `idm-minio-data` |

Используемый S3-совместимый образ — `pgsty/silo:RELEASE.2026-11-12T00-00-00Z` (не `minio/minio:latest`). Консоль локального SILO: **http://127.0.0.1:9001**.

**Важное различие:** смена хранилища **не переносит** пользовательские изображения и аннотации из SQLite в PostgreSQL или S3. У каждого режима свои данные. Подробности о паролях, контейнерах и остановке: [storage_switching.md](storage_switching.md).

## 8. Проверка после установки — какие команды запускать

| Цель | Команда из корня | Что потребуется |
|---|---|---|
| Проверить пути и PyCharm | `.\scripts\fix_portability.cmd` | Только локальное `.venv` |
| Проверить Python backend | `.\scripts\test_backend.cmd` | Python-зависимости |
| Проверить PySide6 на тестовом API | `.\scripts\test_frontend_2.cmd` | PySide6; Docker/backend не нужны |
| Проверить текущее хранилище + React | `.\scripts\test_storage.cmd` | Предварительно `switch_*.cmd`, Node/Chromium; Vite стартует автоматически |
| Историческая инфраструктурная матрица этапа 1 | `.\scripts\test_stage1_matrix.cmd` | Docker Desktop, Node/Chromium, Python, PySide6 |
| **Текущая полная матрица этапа 2 (seed + React CRUD + PySide6 CRUD)** | `.\scripts\test_stage2_catalog.cmd` | Docker Desktop, Node/Chromium, Python, PySide6; используются одноразовые базы |

**Для текущей проверки этапа 2 запускайте `test_stage2_catalog.cmd` без ограничения профилей.** Для исторической регрессии этапа 1 используйте `test_stage1_matrix.cmd` без `--skip-*`. Процесс может требовать загрузки Docker-образов и сборки. Отличие обычного теста от полной матрицы, ожидаемые PASS, признаки ошибок и очистка данных подробно описаны в [testing_guide.md](testing_guide.md).

## 9. Если что-то пошло не так

| Проблема | Что проверить/сделать |
|---|---|
| `[PORTABILITY FAIL] ... .run/...` или `Frontend (Vite)` в `Unknown` | `.\scripts\fix_portability.cmd`, переоткрыть PyCharm и выбрать `.venv`; `Frontend (Vite)` должен быть в разделе **Python** |
| `python.exe: системе не удаётся найти путь` | Не используйте старое `.venv`; запустите `setup_windows.ps1`, затем `.\.venv\Scripts\python.exe --version` |
| `Port 8000 is in use` | Остановить backend, запущенный вручную; не запускать управляемый сервер одновременно |
| `Port 5173 is already in use` / `Port 5173 does not serve...` | `manage_services.cmd -Action status`, проверить владельца PID, остановить предыдущий собственный Vite кнопкой Stop/Ctrl+C; см. [local_services.md](local_services.md) |
| PostgreSQL не запускается на 5432 | Локальный профиль по умолчанию использует Windows-порт **5433**, а внутри Docker — 5432 |
| S3 `HeadBucket 403 Forbidden` | Сверить `S3_ACCESS_KEY/S3_SECRET_KEY` локального профиля и контейнера, наличие/доступность bucket |
| `minio/minio:latest` не скачивается | Использовать настроенный в проекте образ SILO; не возвращать устаревший образ |
| PySide6 `Cannot find font directory` | Если GUI открывается и тесты проходят, это предупреждение; отдельно проверить рендеринг шрифтов |
| Нет Chromium Playwright | `cd frontend; npx playwright install chromium; cd ..` |
| `npm warn allow-scripts ... esbuild` | Если Vite/сборка не работает, проверьте `npm approve-scripts` по подсказке npm и повторите установку |

Подробный список ошибок, журналов, ограничения тестов и способы проверки GitHub Actions — в [testing_guide.md](testing_guide.md).

## 10. После успешного развёртывания

- Для ежедневной работы: `switch_<нужный_режим>.cmd` → запустить нужный frontend.
- Для быстрой регрессии: `test_storage.cmd`.
- Перед итоговой приёмкой 2.7: `test_stage2_catalog.cmd` + проверить GitHub Actions и [план этапа 2](stage2_implementation_plan.md).
- Для переноса на другой ПК: клонировать исходники, выполнить **свой** `setup_windows.ps1`, задать **свой** `.env` и `.venv`.

**Актуальный статус feature-ветки:** подэтапы 2.0–2.6 приняты по Windows и CI; 2.7 и слияние PR № 2 ещё не выполнены. Исторические результаты этапа 1 сохранены, но не заменяют проверку текущей версии через `scripts/test_stage2_catalog.cmd`. [Протоколы приёмки](acceptance.md).

## 11. Общая проверка хранилища перед стартом (preflight)

Вместо немедленного подключения `boto3`/`psycopg` из FastAPI запуск через **Backend (FastAPI)** сначала проверяет активный режим `.env`. Для локального PostgreSQL/SILO он может запустить ранее созданный корректный контейнер, а для SQLite не нужен Docker. Если Docker Desktop выключен, получите короткое сообщение `[Preflight ERROR] Docker Engine is not running` — откройте Docker Desktop и повторите запуск.

Проверить только окружение (без веб-сервера):

```powershell
.\.venv\Scripts\python.exe backend/run.py --preflight-only
```

Старый `.env` продолжает работать; опциональные параметры: `LOCAL_DOCKER_AUTOSTART=true`, `LOCAL_DOCKER_AUTOCREATE=false`, `STARTUP_WAIT_SECONDS=30`. Полные правила, ограничения для удалённых подключений и таблица ошибок: [startup_preflight.md](startup_preflight.md).


## 12. Управление локальными сервисами

`manage_services.cmd -Action status` показывает порты 5173/8000/5433/9000/9001 и владельцев процессов. `-Action stop|restart -Service frontend|backend|postgres|s3` работает только с проверенными локальными сервисами. `reset_local_storage.cmd --mode sqlite|postgres|s3` — только предварительный просмотр до явного `--apply --confirm`. Необратимый сброс постоянной тестовой базы не нужен для изолированной Docker-матрицы. [Инструкция](local_services.md).
