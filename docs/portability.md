# Переносимость Image Dataset Manager между компьютерами

**Редакция:** 17.11.2026. Полный порядок новой установки: [first_run_windows.md](first_run_windows.md). Перечень проверок: [testing_guide.md](testing_guide.md).

## 1. Что можно переносить

В репозиторий входят исходники `backend/`, `frontend/`, `frontend_2/`, `.run/`, `scripts/`, `infra/`, документация и шаблоны конфигурации. Общие Run/Debug XML используют `$PROJECT_DIR$`, командные файлы — расположение самого скрипта. Поэтому проект может находиться на любом диске, в папке с пробелами и под разным именем пользователя Windows.

**На каждом ПК создавать заново:**

- `.venv/` — Python-привязки/исполняемый файл не переносятся между компьютерами;
- `.env` — локальный API-токен и текущие подключения;
- `config/storage-profiles.local.json` — пароли и локальные endpoint;
- `node_modules/` и браузеры Playwright — устанавливаются на целевом ПК;
- `.idea/` — локальные настройки PyCharm;
- `data/`, PostgreSQL/S3 Docker volumes — пользовательские данные; копирование исходников **не мигрирует** БД.

Не коммитить перечисленное в Git. `127.0.0.1` — адрес loopback для локального сервиса, не абсолютный файловый путь.

## 2. Первый запуск на другом ПК

Из корня клонированного проекта:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
```

Установщик создаёт/проверяет локальное `.venv`, ставит backend, PySide6, npm и Playwright Chromium, а также вызывает автоматическое исправление конфигураций PyCharm и проверку переносимости. Выберите **на этом ПК** интерпретатор `<папка проекта>\.venv\Scripts\python.exe` в PyCharm.

Для повторной проверки без переустановки зависимостей:

```powershell
.\scripts\fix_portability.cmd
.\.venv\Scripts\python.exe --version
```

Не используйте голую команду `python`, если она привязана к несуществующему пути. Скрипты проекта сами обращаются к локальному `.venv`.

## 3. Почему на втором ПК возник `PORTABILITY FAIL`

В первом испытании PyCharm создал **дополнительные** профили:

```text
.run/Backend (FastAPI).run.xml
.run/Frontend 2 (PySide6).run.xml
```

В них остался машинно-зависимый `SDK_HOME`. Переносимые конфигурации имели **другие имена**:

```text
.run/Backend.run.xml
.run/Frontend_2_PySide6.run.xml
```

Поэтому первый патч не перезаписал дубликаты. В исправлении 1.3.2 установщик запускает `scripts/repair_run_configs.py`. Он сохраняет конфликтующие конфигурации в `data/runtime/run-config-backups/`, удаляет только дубли общих `Backend (FastAPI)` и `Frontend 2 (PySide6)`, восстанавливает переносимые XML и запускает `check_portability.py`. Другие пользовательские конфигурации он не должен удалять.

**Самостоятельное исправление:**

```powershell
.\scripts\fix_portability.cmd
```

Ожидаемый результат:

```text
[Run configs] Retired duplicate ...; backup: data/runtime/run-config-backups/...
[PORTABILITY PASS] Shared PyCharm configs and launch scripts have no developer-specific paths.
```

Если дубликатов нет, появится `Already portable; no changes needed.`. После исправления перезапустите PyCharm и повторно выберите локальный Project Interpreter.

## 4. Если `.venv` скопировано со старого ПК или повреждено

Сначала попробуйте:

```powershell
.\.venv\Scripts\python.exe --version
```

Если этот исполняемый файл отсутствует/не работает или выдаёт путь к старому ПК, заново запустите:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
```

Установщик пытается распознать неработающее окружение и сохранить его рядом с проектом как `.venv.invalid-<дата>`. Если он ошибочно считает перенесённое окружение работающим, **сначала остановите все Python-процессы проекта**, переименуйте `.venv` вручную (сохранив резервную копию), повторите установщик. Не удаляйте пользовательские `data/`, `.env` и Docker volumes ради пересоздания `.venv`.

## 5. Критерии подтверждения переносимости

1. `fix_portability.cmd` завершился с `PORTABILITY PASS`.
2. Локальный `.venv\Scripts\python.exe` запускается.
3. В PyCharm запускаются `Backend (FastAPI)` и `Frontend 2 (PySide6)` после выбора проектного интерпретатора.
4. `switch_sqlite.cmd` и `test_storage.cmd` выполняются на этом ПК.
5. Для поддержки PostgreSQL/S3 и полной матрицы отдельно проверены Docker Desktop и `test_stage1_matrix.cmd`.

**Статус:** исходный лог второго ПК подтвердил обнаружение ошибки в `.run`, но успешный повторный запуск версии 1.3.2 на втором ПК пока не предъявлен. Не считать переносимость полностью проверенной на втором ПК до фактических PASS.


## Диагностика занятых портов и остановка сервисов

Из корня проекта выполняйте `scripts\manage_services.cmd -Action status`; подробный порядок определения PID, командной строки и безопасной остановки/рестарта описан в [local_services.md](local_services.md). Сброс локальных тестовых баз не связан с обычным перезапуском и требует отдельного dry-run и `--apply --confirm`.
