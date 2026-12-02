> **Актуально 02.12.2026:** Stage 0–3 приняты на рабочем ПК, Closeout 9/9 на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026 (`f35746ed4efc965c013a22035f121eb29989d331`). TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. [Прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/local_services.md).

# Локальные сервисы: порты, безопасный рестарт и очистка тестовых баз

Инструкция для Windows PowerShell в корне `Dataset_manager`. Команды диагностики ничего не останавливают и не удаляют. Конфигурация запуска React/Vite в PyCharm — **`.run/Frontend.run.xml`**, раздел **Python → Frontend (Vite)**. [Переносимость](portability.md).

## 1. Поиск занятых портов

| Порт | Сервис |
|---|---|
| 5173 | React/Vite (Node.js) или Docker frontend |
| 8000 | FastAPI/Uvicorn |
| 5433 | PostgreSQL 17 Docker |
| 9000 | SILO S3 API |
| 9001 | SILO console |

```powershell
.\scripts\manage_services.cmd -Action status
Get-NetTCPConnection -LocalPort 5173 -State Listen | Select-Object LocalAddress,LocalPort,OwningProcess
Get-Process -Id 30640
Get-CimInstance Win32_Process -Filter 'ProcessId=30640' | Select-Object Name,ExecutablePath,CommandLine
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'
docker compose ls
```

PID `30640` — только пример конкретного запуска. После завершения процесса этот PID может получить другая программа. Устанавливайте владельца порта каждый раз заново. Если на 5173 уже доступен http://127.0.0.1:5173 с интерфейсом приложения, второй Vite запускать не нужно.

PyCharm: остановите соответствующую Run/Debug конфигурацию через Stop. Терминал: Ctrl+C. Это предпочтительный штатный способ завершения Vite; автоматическое завершение процесса скриптом после проверки принадлежности проекту может быть принудительным, а не мягким. Не запускайте произвольный `Stop-Process -Id 30640 -Force`, не подтвердив командную строку и владельца.

## 2. Управление конкретными сервисами проекта

```powershell
.\scripts\manage_services.cmd -Action status
.\scripts\manage_services.cmd -Action stop -Service frontend
.\scripts\manage_services.cmd -Action stop -Service backend
.\scripts\manage_services.cmd -Action restart -Service frontend
.\scripts\manage_services.cmd -Action restart -Service backend
.\scripts\manage_services.cmd -Action stop -Service postgres
.\scripts\manage_services.cmd -Action stop -Service s3
.\scripts\manage_services.cmd -Action restart -Service postgres
.\scripts\manage_services.cmd -Action restart -Service s3
```

`frontend` останавливает только Node/Vite, сопоставленный с расположением текущего проекта. `backend` останавливает только backend, запущенный штатным переключателем, и проверяет `data/runtime/backend.pid`. Если порт принадлежит неизвестному процессу, команда отказывается завершать его. У PyCharm backend останавливайте Run/Debug вручную.

Для PostgreSQL и S3 скрипт сверяет контейнер с приватным локальным профилем (образ и том данных); команда stop не удаляет данные. `restart -Service all` намеренно запрещён. Перед рестартом базы остановите backend, чтобы не прерывать операции.

```powershell
.\scripts\manage_services.cmd -Action stop -Service all
```

Остановка all имеет смысл только для подтверждённых сервисов проекта. Если среди найденных процессов есть неизвестный, команда остановится с ошибкой. Docker compose/чужие контейнеры не затрагиваются.

## 3. Сброс настоящих локальных тестовых баз

**ВНИМАНИЕ: необратимое удаление.** Это НЕ временные volumes тестовой CI/Compose-матрицы. Удаляться могут постоянные `data/idm.sqlite3`, `idm-postgres-data`, `idm-minio-data`. Убедитесь, что там нет нужных данных. Инструкция по резервному копированию: [database_setup.md](database_setup.md). PostgreSQL и S3 автоматически не архивируются.

Остановите backend (включая PyCharm или Docker), завершите другие подключения. Порт 8000 должен быть свободен. Дополнительная проверка порта — страховка, но не доказательство отсутствия иных клиентов.

Сначала dry-run, ничего не удаляет:

```powershell
.\scripts\reset_local_storage.cmd --mode sqlite
.\scripts\reset_local_storage.cmd --mode postgres
.\scripts\reset_local_storage.cmd --mode s3
```

Проверьте выведенный путь SQLite или имя контейнера, образ, порт и Docker volume. Пароли и токены не печатаются.

Только после этого — явное подтверждение для ОДНОГО хранилища:

```powershell
.\scripts\reset_local_storage.cmd --mode sqlite --apply --confirm DELETE-LOCAL-sqlite
.\scripts\reset_local_storage.cmd --mode postgres --apply --confirm DELETE-LOCAL-postgres
.\scripts\reset_local_storage.cmd --mode s3 --apply --confirm DELETE-LOCAL-s3
```

* SQLite: удаляется только разрешённый файл БД непосредственно в `data/` и соответствующие WAL/SHM; небезопасные пути и символьные ссылки запрещены.
* PostgreSQL: только проверенные `idm-postgres` + `idm-postgres-data`; S3/SILO: только `idm-minio` + `idm-minio-data`. Проверяются локальный адрес, закреплённый образ, том и порт. Несовпадение или чужие контейнеры — отказ.
* Конфигурации `.env` и локальные профили остаются прежними. Docker volumes других сервисов и данные на удалённых хостах не затрагиваются.

Для создания новой пустой схемы затем запустите только нужный переключатель:

```powershell
.\scripts\switch_sqlite.cmd
.\scripts\switch_postgres.cmd
.\scripts\switch_s3.cmd
```

Команды перечислены как варианты, не обязательно выполнять все три подряд. Docker Desktop нужен для PostgreSQL/SILO.

**Не используйте** `docker system prune`, `docker volume prune`, `docker compose down -v` или `docker volume rm -f` в качестве замены проверки. При `RESET REFUSED` сначала изучите конфигурацию и резервные копии; не обходите защиту вручную.

## 4. Разделение с тестовой матрицей

`scripts/test_stage2_catalog.cmd` и `scripts/test_stage2_seed.cmd` создают **изолированные одноразовые** Compose-проекты и самостоятельно очищают их. Для таких прогонов не нужно сбрасывать локальную постоянную БД. Скрипты локального reset предназначены только для явно выбранной разработчиком очистки постоянных тестовых данных.

## 5. Тема и QColorDialog в PySide6

Оформление `frontend_2/app/ui/theme.py` — пользовательский QSS, использующий фиксированные цвета, отступы и стили виджетов для визуального сходства с React. Это не системная палитра Windows. Но выбор цвета класса выполнен стандартным Qt `QColorDialog.getColor()` в `frontend_2/app/ui/catalog_page.py`: отдельной самописной палитры цветов нет. Глобальный QSS может визуально влиять на Qt-виджеты, включая цветовой диалог. Штатный диалог QColorDialog сохранён.


## 6. Автозапуск Docker Desktop только для тестовой матрицы

Официальная утилита Docker Desktop поддерживает `docker desktop status`, `docker desktop start` и `docker desktop stop` (Windows). Для матрицы реализованы отдельные **необязательные** параметры:

```powershell
.\scripts\test_stage2_catalog.cmd --start-docker
.\scripts\test_stage2_catalog.cmd --start-docker --stop-started-docker
```

Первый вариант запускает Docker Desktop только после проверки, что Linux Engine недоступен и Desktop остановлен. При наличии `docker desktop status/start` используется штатный CLI; если Desktop CLI отсутствует, но установлен `Docker Desktop.exe`, скрипт проверяет отсутствие работающих Docker Desktop-процессов и запускает официальное GUI-приложение. **При резервном GUI-запуске автоматическое выключение отключено**, даже если передан `--stop-started-docker`. Второй вариант пытается выключить Docker Desktop только после успешной матрицы и только при подтверждённом запуске через Desktop CLI, если Linux Engine активен и в Docker больше нет работающих контейнеров. При неудачной матрице Desktop остаётся включённым для диагностики. Запущенный до проверки Docker Desktop никогда не выключается тестовым сценарием.

Флаги запрещены для дистанционного Docker host, нестандартного контекста и Windows container mode. При невозможности безопасно завершить Docker Desktop скрипт пишет предупреждение и оставляет его работающим. Никакой `taskkill`, `Stop-Process -Force`, `docker volume prune` или `wsl --shutdown` для этого не применяется.

Если `docker compose version` выполняется, а `docker info` сообщает ошибку `dockerDesktopLinuxEngine`, это означает, что доступен CLI, **но не Engine**. Новая проверка запускается до модификации тестовых ресурсов и сообщает эту причину. Для ручной диагностики используйте:

```powershell
docker desktop status
docker context show
docker info --format '{{.OSType}}'
docker ps
```

Документация команд: https://docs.docker.com/desktop/features/desktop-cli/


## 7. Долгий первый запуск Docker Desktop

На Windows Docker Desktop может открыть окно до готовности Linux Engine/WSL2. Не нужно повторно запускать Desktop, если он уже загружается. В тестовой матрице запросы `docker info` проверяются повторно до настраиваемого срока, а не обрываются при первом внутреннем 15-секундном таймауте.

```powershell
.\scripts\test_stage2_catalog.cmd --start-docker --docker-startup-timeout 600
```

По умолчанию предусмотрено **360 секунд** (настраиваемо 15–900). Если Docker Engine не запустился к концу ожидания, тесты ещё не начинаются и приложение остаётся работать. Проверка после неудачи: `docker info --format '{{.OSType}}'`. При получении `linux` запускайте матрицу снова. В режиме старого Desktop CLI запуск через GUI не подразумевает автоматическую остановку.
