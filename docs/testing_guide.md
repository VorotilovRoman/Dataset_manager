# Руководство по тестированию

Все команды из корня, локальная .venv, Python 3.12, Node/npm/Chromium; Docker Linux Engine для full. После переноса — fix_test_dependencies.cmd, pip check, fix_portability.cmd. Не запускать матрицы одновременно.

## Обязательная проверка версии перед тестированием

Правило действует для **каждого** запуска тестов: unit, focused, regression, GUI, ручной smoke, проверки ZIP/Setup.exe, повторного запуска и resume. До запуска требуется установить точную идентичность проверяемой версии. Сообщение Git «Already up to date» само по себе недостаточно.

- В любой новой инструкции с консольными командами тестирования первым блоком приводить проверку ветки, полного SHA, ожидаемой версии и состояния рабочего дерева. Указать ожидаемый **полный SHA конкретного пакета**, а не только имя ветки, краткий хеш или «последнюю версию». Если пакет ещё не опубликован, сначала определить ожидаемый SHA, не выдавать неподтверждённую версию за готовую к испытаниям.
- Для тестирования исходников проверять текущий каталог репозитория, ветку (или намеренно выбранный detached HEAD), HEAD и чистоту checkout. Для проверки текущей версии ветки выполнить fetch и сравнить с origin; для исторической версии сверяться с заранее согласованным SHA, не обновлять её автоматически. Pull выполнять только для нужной ветки с --ff-only и после проверки локальных изменений.
- При несовпадении версии, ошибке Git или незакоммиченных изменениях тестирование остановить. Не использовать reset --hard, clean, автоматическое stash или принудительное переключение ветки для устранения несовпадения.
- Для тестов готового дистрибутива проверить версию и исходный commit из manifest.json (ZIP), build-report.json (Setup.exe) или доверенного релизного манифеста, а также фактический SHA-256 файла против заранее известной контрольной суммы. После установки сверить version/commit в installation.json с ожидаемым артефактом. Имя файла и версия локального checkout не доказывают идентичность установленного приложения.
- В журнале тестов сохранять ожидаемую и фактическую версию, полный source SHA, при необходимости runner SHA и previous SHA, состояние checkout, а для ZIP/EXE — SHA-256. При resume сверять именно source SHA исходного прогона, отдельно фиксируя runner SHA; не считать resume проверкой нового кода.
- PASS относится исключительно к проверенной версии/артефакту. Результаты без подтверждённой идентичности не принимать как доказательство приёмки. Для нового SHA требуется соответствующий новый прогон; исторические PASS остаются в истории.

### PowerShell (PyCharm Terminal)

Пример для master; перед выполнением заменить EXPECTED_FULL_SHA на полный SHA, указанный в инструкции к конкретному пакету. Для иной ветки заменить и её имя. Блок остановит дальнейшее выполнение при несовпадении; команды запуска тестов следует давать после него, в том же блоке или после подтверждённого PASS.

```powershell
$expectedBranch = "master"
$expectedSha = "EXPECTED_FULL_SHA"
if ($expectedSha -notmatch '^[0-9a-f]{40}$') { throw "Specify expected full commit SHA" }

git rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0) { throw "Not a Git checkout" }
$branch = git branch --show-current
if ($LASTEXITCODE -ne 0 -or $branch -ne $expectedBranch) { throw "Wrong branch" }
$dirty = git status --porcelain
if ($LASTEXITCODE -ne 0 -or $dirty) { throw "Checkout not clean" }

git fetch origin
if ($LASTEXITCODE -ne 0) { throw "Fetch failed" }
git pull --ff-only origin $expectedBranch
if ($LASTEXITCODE -ne 0) { throw "Pull failed" }
$head = git rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw "Cannot read HEAD" }
$remote = git rev-parse "origin/$expectedBranch"
if ($LASTEXITCODE -ne 0) { throw "Cannot read remote SHA" }
$dirty = git status --porcelain
if ($LASTEXITCODE -ne 0 -or $dirty) { throw "Checkout not clean" }
Write-Host "BRANCH=$branch EXPECTED=$expectedSha HEAD=$head ORIGIN=$remote"
git log -1 --format="%H %s"
if ($LASTEXITCODE -ne 0) { throw "Cannot read commit" }
if ($head -ne $expectedSha -or $head -ne $remote) { throw "Version mismatch" }
Write-Host "VERSION CHECK: PASS"
```

### Git Bash / MINGW64

Для текущей версии ветки действует тот же контракт. Заменить EXPECTED_FULL_SHA на согласованный SHA. Проверки объединены через &&, поэтому запуск теста, добавленный в конец цепочки, невозможен при ошибке.

```bash
EXPECTED_BRANCH="master"
EXPECTED_SHA="EXPECTED_FULL_SHA"
git rev-parse --show-toplevel &&
[[ "$EXPECTED_SHA" =~ ^[0-9a-f]{40}$ ]] &&
BRANCH="$(git branch --show-current)" &&
[ "$BRANCH" = "$EXPECTED_BRANCH" ] &&
DIRTY="$(git status --porcelain)" && [ -z "$DIRTY" ] &&
git fetch origin &&
git pull --ff-only origin "$EXPECTED_BRANCH" &&
HEAD_SHA="$(git rev-parse HEAD)" &&
REMOTE_SHA="$(git rev-parse "origin/$EXPECTED_BRANCH")" &&
DIRTY="$(git status --porcelain)" && [ -z "$DIRTY" ] &&
printf 'BRANCH=%s EXPECTED=%s HEAD=%s ORIGIN=%s\n' "$BRANCH" "$EXPECTED_SHA" "$HEAD_SHA" "$REMOTE_SHA" &&
git log -1 --format="%H %s" &&
[ "$HEAD_SHA" = "$EXPECTED_SHA" ] &&
[ "$HEAD_SHA" = "$REMOTE_SHA" ] &&
echo "VERSION CHECK: PASS"
```

При отсутствии VERSION CHECK: PASS не запускать тесты. Исторические команды ниже сохраняются для воспроизводимости прежних протоколов; перед их использованием также обязателен этот preflight с соответствующей версией. Правило не разрешает запуск GitHub Actions без отдельного согласия владельца.

| Назначение | Скрипт в scripts/ |
|---|---|
| Backend | test_backend.cmd |
| Desktop | test_frontend_2.cmd |
| Qt stability | test_qt_stability.cmd [--full / --isolate] |
| React build | test_stage3_react.cmd |
| Рабочее хранилище smoke | test_storage.cmd |
| Полная проверка master | test_master_full.cmd |

[Регрессия master](master_full_gate.md) включает проверку установки и группы этапа 6. Проверка поставки в [отдельной ветке](test_pc.md) использует собственный сценарий. Для неё замените ожидаемое имя ветки на `stage6.5-distribution`.

## Диагностика по необходимости
- REST: test_stage3_api.cmd, test_stage3_parity.cmd; real PG/S3: test_stage3_postgres.cmd, test_stage3_minio.cmd.
- GUI: test_stage3_qt_three_providers.cmd, test_stage3_react_three_providers.cmd; extended test_stage3_i_extended_matrix.cmd --full.
- Large parallel: test_stage3_i_integrity_parallel.cmd --full; S3 TCP/PG race: test_stage3_i_store_tcp_and_sql_race.cmd.
- Load: test_stage3_h_load.cmd, test_stage3_h_postgres_load.cmd, test_stage3_h_s3_load.cmd (параметры см. скрипты).
- Docker ENGINE_UNAVAILABLE: Docker Desktop, docker version, docker info --format '{{.OSType}}' → linux. Native Qt OK + nonzero exit = FAIL; --isolate. Не отключать Git diff gate и не увеличивать timeout без диагностики.

## TARGET / CURRENT
```powershell
.\scripts\test_stage3_i_resources_current.cmd --full
.\scripts\test_stage3_i_resources_target.cmd --full
```
Для TARGET нужны 4 CPU, 8 ГиБ, SSD и подтверждённые лимиты Docker. Проверки отказов и seed выполняйте только на тестовой БД.
