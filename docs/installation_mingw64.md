# Экспериментальная постоянная установка Windows / Git Bash

Графический автономный вариант описан в [Setup.exe — Windows](installation_setup_windows.md); компиляция и автоматический lifecycle PASS на f79158bd; строгая offline-приёмка открыта.

Ветка stage6.5-distribution. Новая SQLite либо подключение уже инициализированных PostgreSQL/S3, всегда новый каталог установки. Диагностический Windows ZIP lifecycle PASS на f79158bd; полная приёмка NOT_RUN.

Требования: Windows 10/11 x64, Python 3.12 x64, интернет для установки Python-зависимостей. Node.js, Git, PyCharm и Docker не нужны для эксплуатации. Не применять к рабочим данным до приёмки.

1. Получите доверенный новый ZIP, соответствующий .zip.sha256 и, если доступно, RELEASE.md. Проверьте источник. Сумма не доказывает подлинность издателя.
2. Из распакованного каталога этого нового ZIP или checkout этой ветки выполните из Git Bash:

```bash
bash install.sh --archive "/c/path/Dataset_manager-vX.Y.Z.zip" \
  --install-dir "D:/Applications/DatasetManager"
```

Замените пути и имя версии. При наличии ожидаемого полного SHA можно добавить --commit SHA. Без --install-dir выбирается LOCALAPPDATA/DatasetManager. Целевой каталог не должен существовать. В случае ошибки он сохраняется для диагностики, автоматического удаления нет.

3. Дождитесь INSTALL PASS. В постоянном каталоге создаются versions/<версия>/.venv, state/.env, state/data/idm.sqlite3, installation.json, start.cmd, start_desktop.cmd, start_both.cmd, start_backend.cmd, status.cmd и stop.cmd.
4. Из постоянного каталога в Git Bash запустите:

```bash
./start.cmd
```

Менеджер запустит backend, дождётся readiness и откроет браузер. Консоль не нужно оставлять открытой. При штатном запуске браузер автоматически обменивает одноразовый билет; при отказе доступна ручная авторизация.

Из того же каталога доступны команды:

| Команда | Назначение |
|---|---|
| ./start_web.cmd | Backend + React |
| ./start_desktop.cmd | Backend + PySide6 |
| ./start_both.cmd | Backend + оба клиента |
| ./start_backend.cmd | Только backend |
| ./status.cmd | Состояние управляемого backend |
| ./stop.cmd | Штатное завершение backend |
| ./shortcuts.cmd | Создать ярлыки текущего пользователя |

Повторный запуск использует существующий готовый backend этой установки; другой процесс на порту 8000 не останавливается. Команда stop закрывает backend, но не окна браузера и Qt. Если фоновые задания не завершились в пределах 90 секунд, остановка остаётся в процессе, принудительное завершение запрещено. Журналы — state/logs/backend-*.log и desktop-*.log. Desktop автоматически обменивает свой билет; при отказе доступен диалог подключения. Не публикуйте токен. Команда shortcuts создаёт ярлыки Web, Desktop, Both и Stop в меню «Пуск» и Both на рабочем столе; существующие ярлыки с другой целью не заменяются. Внутри используется штатный Windows PowerShell через COM, вводить команды PowerShell не нужно. Для новой SQLite-установки со стабильным dispatcher доступны [backup, update и restore_copy](upgrade_and_rollback.md) с ограничением одинаковой схемы. Удаление и восстановление SQLite из проверенной копии описаны в [инструкции](uninstall_and_reinstall.md). Не копируйте .venv в другое место.

## Локальная проверка разработчиком

```bash
./.venv/Scripts/python.exe -m unittest discover -s scripts -p 'test_windows_install_gate.py' -v
./.venv/Scripts/python.exe -m unittest discover -s scripts -p 'test_installed_lifecycle_gate.py' -v
./.venv/Scripts/python.exe -m unittest discover -s scripts -p 'test_installed_shortcuts_gate.py' -v
./.venv/Scripts/python.exe -m unittest discover -s scripts -p 'test_installed_security_gate.py' -v
./.venv/Scripts/python.exe -m pytest backend/tests/unit/test_production_web.py backend/tests/unit/test_distribution_state_root.py -q
```

Эти сценарии не заменяют установку нового ZIP на чистой Windows. Для сборки кандидата нужен отдельный чистый checkout, зависимости сборки и npm build; см. release_idm.py и существующий workflow. Actions не включать.


## Как собрать новый кандидат локально (без GitHub Actions)

Использовать отдельный чистый checkout ветки stage6.5-distribution. Для сборки, в отличие от эксплуатации, нужны Git, Python 3.12 и Node.js/npm подходящих версий. В Git Bash из корня нового checkout:

```bash
py -3.12 -m venv .venv
./.venv/Scripts/python.exe -m pip install "pip==26.3.1"
./.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt -r frontend_2/requirements.txt
./.venv/Scripts/python.exe -m pip check
npm --prefix frontend ci --no-audit --no-fund
npm --prefix frontend run build
./.venv/Scripts/python.exe scripts/release_idm.py build ../idm-distribution-out
```

Архив будет иметь имя Dataset_manager-candidate-<short SHA>.zip; рядом появятся .zip.sha256 и RELEASE.md. Не перезаписывайте прежний артефакт. Из доверенного checkout запускайте install.sh с --archive, указывающим на новый архив. Перед запуском любого установочного кода из скачанного архива следует проверить его происхождение и SHA-256. Историческая сборка CI до этапа F.2 не поддерживает новый механизм. Эта инструкция пока не подтверждена реальным запуском Windows.

## Подключение существующего PostgreSQL или S3/SILO

Вне Git и каталога загрузок подготовьте приватный JSON, ограничьте доступ к нему. Не указывайте пароли в командной строке и не коммитьте профиль. Примеры формата (значения — заполнители, не рабочие credentials):

```json
{"storage":"postgres","host":"127.0.0.1","port":5433,"database":"idm","username":"YOUR_USER","password":"YOUR_PASSWORD","sslmode":"disable"}
```

```json
{"storage":"s3","endpoint":"https://s3.example.invalid","bucket":"idm-data","prefix":"idm/v1","region":"us-east-1","access_key":"YOUR_ACCESS_KEY","secret_key":"YOUR_SECRET_KEY"}
```

Для удалённого PG нужен verify-full и доверенный корневой сертификат; HTTP допускается только для loopback S3. Серверы должны быть уже запущены, схема PG — 0010_history_compat, S3 — существующий совместимый bucket/prefix. Инсталлятор не создаёт их и не запускает Docker. Подтвердите, что другие писатели остановлены (нормальная работа приложения включает восстановление журналов).

```bash
bash install.sh --archive "/c/path/Dataset_manager-vX.Y.Z.zip" \
  --install-dir "D:/Applications/DatasetManager" \
  --storage-profile "D:/Private/idm-profile.json" --confirm-exclusive-storage
```

Проверка существующего хранилища не запускает реальные фоновые задания и не применяет миграции. Она не заменяет функциональный тест записи. Пока не использовать рабочие данные до приёмки. Приватный исходный JSON храните отдельно под контролем доступа или удалите самостоятельно после установки. Каталог state защищается ACL текущего пользователя и SYSTEM; это не шифрование на диске.

### Проверка пути (CD-01)

Новые версии общего установщика требуют короткий локальный каталог: путь `install-dir/versions/<version>` не длиннее 110 UTF-16 units (запас для `.venv` и вложенных файлов PySide6); пути членов ZIP также проверяются. Например `D:/IDM`. Пробелы и кириллица поддерживаются, CMD-метасимволы и redirected paths отклоняются. Политика консервативна и не меняет настройки Windows. Старый установленный updater может не иметь этого guard; не применять прежние версии к длинным каталогам. При update нового кода проверка пути и подготовка кандидата выполняются до резервной копии, а backup остаётся обязательным до trial и переключения receipt.

### Журнал установки

После успешной предварительной проверки в новом install-dir создаётся `install-report.json`. В нём текущий этап, PASS/FAIL, время, SHA и версия, тип ошибки/код возврата без токенов и содержимого `.env`. При отказе preflight каталоги не создаются; смотрите сообщение консоли/Setup. При прерывании процесса возможен RUNNING, не считайте его успешной установкой. `installation.json` — единственный commit point успешного smoke; при сбое финальной записи отчёта возможен warning с действующим receipt. Не отправляйте state и необезличенные логи pip. Старые partial roots не удаляются автоматически.

### Отдельный каталог данных (CD-01)

Для нового релиза с поддержкой format 2 можно использовать `--data-dir "D:/IDM-data"` вместе с `--install-dir "C:/IDM"`. Оба каталога новые; родитель data-dir уже существует. Путь не должен пересекаться с программой или быть ссылкой/перенаправлением. При отсутствии параметра остаётся совместимый `install-dir/state`. В отдельном state находятся .env, data/idm.sqlite3, runtime locks, config, logs и backups. Данные защищаются ACL перед записью секретов; receipt содержит абсолютный путь и state_id, ownership marker связывает его с code root. Не переносить каталог вручную; повторная установка — новый data-dir из verified backup. Для format 2 деактивация сохраняет root/uninstalled.json и полностью внешний state. Windows diagnostic gate PASS на f79158bd; подробное evidence и строгий gate открыты.

### Выбор клиентов и storage mode

Новые ZIP installer flags: `--clients web|both` (default both), `--storage-mode sqlite|postgres|s3|auto` (default auto), `--storage-profile`, `--confirm-exclusive-storage`, `--data-dir`. Web-only не устанавливает PySide6. Existing PG17/SILO должны быть инициализированы и доступны; тип профиля сверяется до записи state. Существующие установки без client_mode считаются both. Не менять client_mode вручную.
