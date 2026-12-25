# Полная регрессия master

Сначала [проверьте версию](testing_guide.md#обязательная-проверка-версии-перед-тестированием). Остановитесь при несовпадении SHA, незакоммиченных изменениях или ошибке команды.

## Единственная команда полного прогона

```powershell
git switch master
git pull --ff-only origin master
git rev-parse HEAD
git status --short
.\scripts\test_master_full.cmd
```

Windows, Python 3.12 (py launcher или python), Git, Docker Desktop Linux Engine, доступ к пакетным репозиториям и registry, достаточно свободного места в TEMP и Docker disk. Не нужны существующая .venv, node_modules или рабочая БД. Не запускать другие тесты одновременно. Проверка выполняется в отдельных клонах. Требует чистый master, origin/master совпадает с HEAD, полную Git history. Остановка/ошибка не считается PASS.

Скрипт ищет Node.js 24.19.0 с npm и Docker CLI в PATH и стандартных каталогах Windows. Если нужной версии Node.js нет, используется ZIP из `%LOCALAPPDATA%\IDM-Tools` или загрузка с nodejs.org. После проверки SHA-256 Node.js распаковывается во временный каталог. Системный PATH не меняется.

### Если Docker Desktop ещё не запущен

В Git Bash можно разрешить запуск локального Docker Desktop на время проверки. После проверки Desktop останется запущенным.

```bash
IDM_MASTER_START_DOCKER=1 ./scripts/test_master_full.cmd && bash scripts/check_mvp.sh --confirm-disposable
```

Без параметра проверка ожидает готовности движка и сообщает, если Desktop остановлен. Работающий Desktop не перезапускается. Нужны локальный контекст Docker Desktop и режим Linux containers. При заданных DOCKER_HOST, DOCKER_CONTEXT или DOCKER_TLS_VERIFY проверка останавливается до обращения к движку. При ошибке сохраните строки с `[Docker]` и `[STAGE3-I DOCKER FAIL]`.

### Если порт 8000 занят

Для проверки обновления и отката нужен свободный `127.0.0.1:8000`. Версия `ca9084d` работает только на этом порту. При ошибках Windows 10013 и 10048 скрипт показывает PID и имя процесса, если они доступны, и ждёт до пяти минут. Если безопасно, закройте указанное приложение штатно. Проверка продолжится автоматически. Если порт зарезервирован системой, используйте отдельную тестовую ВМ.

Для повторной проверки дистрибутива на том же коммите в Git Bash выполните `bash scripts/check_mvp.sh --confirm-disposable` в одноразовом профиле.

## Девять обязательных внешних групп

1. Preflight и автономные тесты сценария, Node/npm, Docker Compose и Linux Engine.
2. Чистый checkout 1 (из local Git objects текущего master, не копирование рабочей папки).
3. Установка 1 штатным setup_windows.ps1.
4. Проверка установки 1: isolated .venv, pip check, portability, npm build, npm ls, actual headless Chromium, Qt offscreen widget, полный список Python versions.
5. Чистый checkout 2, независимо от первого.
6. Установка 2.
7. Проверка установки 2.
8. Сравнение Python interpreter/package versions двух независимых установок.
9. Полная функциональная регрессия на второй установке: все прежние 71 группы Stage0–6, на том же master SHA, включая три фактических Compose-профиля с clean Docker build --no-cache --pull, чистыми volumes, реальными API, seed и обоими GUI. Включены все принятые provider/capacity/large image/annotation/dataset/job/export/backup/restore/recovery/network regression gates. Невыполненная обязательная группа или отсутствие ожидаемого marker/JUnit => FAIL.

Встроенный отчёт требует ровно 71/71, master branch, tested/verified SHA, отсутствие blocked/timeout/stream errors и clean-build markers sqlite/postgres/s3. Внешние девять — группы, а не замена 71 тестовой группы.

## Изоляция и воспроизводимость

Два независимых временных клона, caches npm/Chromium раздельны, pip cache disabled. Не копируются .env, .venv, node_modules, data или приватные profiles, application/test env overrides не передаются. .env создаётся из шаблона только в disposable clone. Сохраняются системные/proxy settings, но не PIP/Node test overrides. npm ci использует обязательный package-lock вместо npm install. Существующие provider runners создают собственные случайные ports, контейнеры/volumes и очищают только их. Docker images могут остаться в локальном cache; никакого prune. При полном PASS удаляются только созданные work clones и caches; при FAIL сохраняются для диагностики. Тайм-аут не доказывает cleanup.

Версии Python-пакетов проверяются по [ограничениям](../../backend/constraints.txt) в каждом чистом клоне и между установками. Базовые образы Docker закреплены по digest. [Четыре проверки master](https://github.com/VorotilovRoman/Dataset_manager/blob/master/docs/extended/DEVELOPMENT.log) описывает границы воспроизводимости. Этот запуск не заменяет TARGET, визуальную приёмку, отдельную проверку upstream MinIO и CI/CD.

## Доказательства
Ожидается MASTER FULL GATE PASS - OWNER LOG REVIEW REQUIRED. Из напечатанного LOG DIRECTORY прислать только master_full.log и summary.json (включает установленный Python snapshot и nested functional_summary). При прерывании — progress.json и log. Нет необходимости присылать developer data, резервные копии, изображения, .env или консоль отдельно.
