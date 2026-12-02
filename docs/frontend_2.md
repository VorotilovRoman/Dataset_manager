> **02.12.2026 — Stage 3 Closeout ACCEPTED (development host), 9/9 PASS** на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`. Backend 416 passed/22 skipped, PySide6 51/51, Qt stability 8/8, React 12/12 выполненных E2E, live gallery обоих GUI на всех трёх хранилищах, seed 3/3, 1000 PNG и 2×128 МиБ на каждом, Git audit 1512 blobs PASS. Функциональный объём Stage 3 принят в испытанных границах; TARGET/CI/CD — обязательный Stage 6.5, NOT RUN. [Протокол и ограничения](stage3_closeout.md). Следующий функциональный этап — Stage 4. Исторические записи ниже сохраняются для трассировки SHA.

## Stage 3-I — next: физический SILO TCP fault и PostgreSQL SHA/link race (01.12.2026)

**Windows ACCEPTED SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` PASS: 2 разных × 128 МиБ одновременно на каждом SQLite/PG17/SILO, SHA/dedup/cleanup; 12 SQLite, 17 S3 contracts, 5 PG17, 6 SILO tests PASS, backend **344 passed / 22 skipped**; uvicorn peak RSS **729,46/651,16/426,47 МиБ**, wall **2,836/21,956/9,336 с**. Host 24 CPU, target 4 vCPU / 8 ГиБ / SSD **NOT CERTIFIED**.

**Next CODE COMMITTED / WINDOWS NOT RUN:** новый единый `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — фактический S3 TCP break в теле 128MiB PUT и GET, 503/restart/orphan/sha; PG17 одновременно 8 загрузок одного SHA (same/cross project), проверки количества BLOB/link/audit, 401, SQL injection-safe search, `EXPLAIN (ANALYZE, BUFFERS)` и SHA-index, без недоказанных claims об индексе на двух строках. **19 unit-tests**, ожидаемый backend **363 pass / 22 skip** (не измерено). На следующем SHA каждый PASS требует нового Windows-лога. Дальнейшее OPEN: target environment, S3 многотранзакционный intent/replay, расширенная security/concurrency матрица. Старые статусы ниже — historical SHA. `master`/GitHub Actions не менять. [Приёмочные критерии](stage3_i_s3_tcp_pg_race.md).

---

## Проверенная матрица Stage 3-I / 01.12.2026 — следующий шаг

**Windows SHA `bac3fe1736976480801b06a3eba51502286c0d08` — ACCEPTED:** SQLite contracts 12/12, S3 fake fault 17/17, PostgreSQL17 real 5/5 (+9 deselected), SILO real 6/6, parallel unit 7/7, simultaneous **2 × 128 МиБ** independent POST/GET по SQLite/PG17/SILO с SHA, двумя Asset/link, dedup и подтверждённой очисткой. Backend **344 passed / 22 skipped**; финал `STAGE 3-I EXTENDED INTEGRITY AND PARALLEL 128MIB MATRIX PASSED`. Пик uvicorn RSS: **729,46 / 651,16 / 426,47 МиБ**, время каждого цикла **2,836 / 21,956 / 9,336 с**. Предыдущие оценки `CODE / WINDOWS NOT RUN` ниже **исторические** для SHA до `bac3fe1`.

**Открыто / план:** физический TCP outage между backend и хранилищем SILO во время S3 PUT/GET 128MiB + recovery/orphan; PG17 transaction/concurrency/dedup/negative security/EXPLAIN, затем повтор с ограничением **4 vCPU / 8 ГиБ / SSD**. Host 24 CPU; контейнерные `docker stats` snapshot, не пик. Базовый 2×128МиБ gate повторять без причины не требуется. `master` и GitHub Actions не менять. [Детали и критерии](stage3_i_parallel_128.md).

---

## Stage3-I PySide6 — Windows E2E ACCEPTED, next parallel NFR (01.12.2026)

На проверенном SHA `518db73` клиент HTTP 23/23, Qt gallery 5/5, full PySide6 **48/48** и real MainWindow SQLite/PG17/SILO **3/3 PASS**; отмена GET закрыта проверенными сценариями. Новый `test_stage3_i_integrity_parallel.cmd --full` **не повторяет Qt/React E2E**: отдельные SQL/S3 integrity и concurrent 2×128MiB ×3 providers, ещё WINDOWS NOT RUN. Target 4vCPU/8GiB/SSD OPEN. [План](stage3_i_parallel_128.md).

---

## Stage 3-I PySide6 — HTTP/1.0 GET cancel Windows regression (01.12.2026)

Windows `9e240db`: Docker PASS, локальные HTTP 14/15, `test_cancel_stalled_http10_original_without_waiting_for_socket_timeout` FAIL; real TCP/PG17/SILO/GUI/backend/NFR NOT RUN. Новый `TransferControl` до `getresponse` и `read1` опрашивает socket через short `select`, сохраняя отдельно idle timeout `client.timeout`, абсолютный deadline и manual cancel. GET/POST `Connection: close`; original проверяет `isclosed()`, Content-Length, SHA, `.part` и atomic replace. Новые HTTP/1.1, socketpair, header-hold и mismatch тесты: ожидаются **23 HTTP и 48 PySide6**, новый Windows PASS отсутствует. [План](stage3_i_batch_plan.md).

---

## Stage 3-I PySide6 — real GET body cancellation: фактический отказ и исправление (30.11.2026)

SHA `91139c2`: Docker READY; TCP guards 11/11 PASS, SQLite incomplete POST/lost reply/concurrent dedup PASS, но **SQLite original GET cancel FAIL** и в `--full`, и в `--local`. Последующая матрица не выполнялась. Новый `download_original` использует `HTTPResponse.read1(CHUNK)` и проверку abort после доступного фрагмента, `TransferControl` сигнализирует фазу body read, а TCP runner ожидает её и печатает `thread_alive`/`codes`/`elapsed` при сбое. Тесты дополнены оригиналом >2 МиБ и отменой длинного HTTP/1.0-ответа. **CODE, WINDOWS NOT RUN**; ожидается 15 HTTP + 5 Qt = 40 PySide6, не фактический PASS. [План](stage3_i_batch_plan.md).

---

## Stage 3-I PySide6 — Docker-free regression после preflight blocker (01.12.2026)

На Windows SHA `4835689` команда `--full` остановилась **до тестов** на Docker preflight. Реальный PostgreSQL cancelled GET FAIL на раннем `014c8b7` пока OPEN, а новая версия socket watchdog и ожидаемые 38 desktop PySide6 тестов **WINDOWS NOT RUN**. Новый `scripts/stage3_docker_preflight.py` даёт явную причину ошибки Linux Engine, а `scripts/test_stage3_i_extended_matrix.cmd --local` независимо выполняет SQLite TCP, локальные HTTP/Qt, Chromium SQLite и backend без Docker. `--full` по-прежнему требует настоящую PG17/SILO матрицу; ни `--local`, ни остановка preflight не означают трёхпровайдерный PASS/FAIL. [План](stage3_i_batch_plan.md).

---

## Stage 3-I PySide6 — устранение PG17 cancelled GET зависания (01.12.2026)

Windows `014c8b7`: SQLite TCP PASS, PG17 partial POST/lost response PASS, реальное `Cancelled real backend GET did not stop correctly` **FAIL**, SILO NOT RUN, backend 319/22 PASS. Найдена правдоподобная причина: HTTP/1.0 connection закрывается после заголовков, а ещё читающийся response хранит FD при `HTTPConnection.sock=None`. Новая версия `TransferControl.track_socket` удерживает сам socket и ограничивает `recv` абсолютным deadline; `assets.py` применяется к GET и POST. Добавлены 4 delayed HTTP unit теста, включая watchdog slow-drip с `timeout=25`, реальные short GET/deadline и конкурентные dedup проверки. **Новый Windows PASS не получен**; ожидаются 13 HTTP / 5 Qt, всего 38 desktop tests. [Батч-план](stage3_i_batch_plan.md), [команды](testing_guide.md).

---

## Stage 3-I PySide6 — TCP отказоустойчивость / PG17-SILO next (01.12.2026)

Локальные клиентские socket-cancel/Qt 14/14 и desktop 34/34 ранее PASS; реальный SQLite backend TCP fault/commit-reconciliation Windows SHA `1d44ae3` **PASS**, backend 314/22. Новое расширение переиспользует существующий `run_case()` в `scripts/run_stage3_tcp_abort_provider.py` для PostgreSQL17 и SILO/S3, каждый с изолированными `docker --rm` DB/bucket/портом/token, проверкой чистого провайдера и cleanup. Команда `scripts/test_stage3_tcp_abort_three_providers.cmd`; новые 5 guard tests **WINDOWS NOT RUN**, прогноз backend 319/22. Это тест транспорта+backend, а не новая реализация GUI — повторные Qt GUI E2E уже подтверждены ранее. [Матрица и команды](stage3_transfer_cancellation.md).

---

## Stage 3-I — Windows PASS отмены PySide6 и следующий живой TCP fault (01.12.2026)

Код `TransferControl` и Qt cancel после проверки на SHA `f859ac9`: focused HTTP/Qt **14/14 PASS**, полный desktop **34/34 PASS**, MainWindow E2E SQLite/PG17/SILO **3/3 PASS**. Тесты подтвердили отмену на локальном сервере с задержкой, SHA, целостность ранее существовавшего файла, удаление частичного `.part` и защиту от late Qt callback. **Серверные fault-инварианты не покрыты этим результатом:** опубликован новый `scripts/run_stage3_tcp_abort_sqlite.py` с собственным реальным backend и TCP proxy; сценарии incomplete POST / committed POST lost-reply / GET abort, затем reconciliation/dedup. Новый runner **WINDOWS NOT RUN**; его 4 safety unit также не запускались. Последующие PG17/SILO сценарии и 128MiB concurrency — OPEN. [План](stage3_transfer_cancellation.md).

---

## Stage 3-I PySide6 — отменяемые бинарные передачи (CODE, WINDOWS NOT RUN; 01.12.2026)

`frontend_2/app/api/transfer.py`: thread-safe `TransferControl` + активный `HTTPConnection` + `shutdown/close` + 300s deadline. `assets.py` проверяет abort между блоками; original сохраняется через временный файл, до `os.replace` проверяются SHA/size, `.part` удаляется при ошибке/отмене. `GalleryPage` отключает активную передачу, отсеивает опоздавшие callback, при disconnect/close отменяет запрос; `ImageDialog` содержит отдельные Cancel/Status **внутри модального окна**. GUI предупреждает: клиентская отмена upload не доказывает rollback POST сервером, требуется refresh. Локальные delayed HTTP, timeout и modal тесты добавлены, **Windows PASS пока нет**. Ожидаются 34 desktop tests против прежних 29; после этого Qt E2E на SQLite/PG17/SILO. [Подробный план](stage3_transfer_cancellation.md).

---

## Stage 3-I — PySide6 native gallery E2E ACCEPTED на SQLite / PostgreSQL 17 / SILO-S3 (Windows, 30.11.2026)

**Новый Windows-журнал `Вставленный текст(20261130-220640).txt` (30.11.2026):** `git pull --ff-only origin stage3` — Already up to date; Docker Linux Engine — `docker info --format '{{.OSType}}'` → `linux`. Самостоятельные реальные PySide6 MainWindow/QThread E2E на **PostgreSQL 17** и **SILO/S3** — оба **PASS**, с точными маркерами `STAGE 3-I PYSIDE6 POSTGRESQL17 ISOLATED LIVE GALLERY E2E PASSED` и `STAGE 3-I PYSIDE6 REAL SILO/S3 ISOLATED LIVE GALLERY E2E PASSED`. Объединённый `scripts/test_stage3_qt_three_providers.cmd` дополнительно прошёл: runner safety **9/9 PASS (0.40 s)**, local PySide6 HTTP **5/5 PASS (2.891 s)**, Qt offscreen gallery **4/4 PASS (0.344 s)**, полный `frontend_2` **29/29 PASS (10.827 s)**, после чего **SQLite, PostgreSQL17, SILO/S3 — каждый отдельный live GUI E2E PASS**. Получен финальный точный маркер `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED` и команда завершилась с кодом `0`. Тестовый сценарий включает реальную загрузку PNG, WebP preview, zoom/reset, скачивание оригинала и проверку SHA, поиск/MIME, дедупликацию, batch partial error, HTTP 401/connection refused с восстановлением, межпроектные ссылки и сброс устаревших Qt callbacks. Тестовые одноразовые хранилища и backend завершились с успешной проверкой cleanup, иначе runner не напечатал бы PASS-маркеры.

**Решение:** **Stage 3-G / Stage 3-I PySide6 gallery native E2E — ACCEPTED (Windows, 3 providers) для испытанного сценария.** Ранее принятый React Chromium Asset Gallery E2E на SQLite/PG17/SILO также остаётся PASS. **Полный Stage 3-I проекта — OPEN:** тест подавления устаревших Qt callback не является физическим прерыванием HTTP-загрузки/скачивания; ещё требуются реальные TCP outages и отмены, расширенная S3 fault injection/recovery, конкурентные SQL операции и безопасность, одновременные 128 MiB GET/POST, ограничения 4 vCPU/8 GiB/SSD, затем сводная итоговая матрица. `master` не изменялся; GitHub Actions по решению владельца не запускать. **Граница SHA:** в новом журнале нет `git rev-parse HEAD`; перед испытанием актуальный `origin/stage3` был `d047b19`, предыдущий журнал подтверждал `fd469dd`. Для трассировки точной версии следует записывать `git rev-parse HEAD` при следующем прогоне. Backend 310 passed / 22 skipped — результат **предыдущего Windows-журнала**, в новом журнале backend regression отдельно не запускалась; не приписывать новый прогон всему backend.

```powershell
# Следующий этап: проверить состояние ветки и источник изменения
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
git status --short
# CI/GitHub Actions не запускать; только изолированные тестовые профили
# Команды для текущей принятой Qt матрицы:
.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw 'PySide6 tri-provider E2E FAILED' }
```

---

## Stage 3-I — фактический Windows PASS SQLite PySide6; Docker-blocked PostgreSQL/SILO (30.11.2026)

**Подтверждённый Windows-прогон 30.11.2026 на SHA `fd469dd0b5582c8525b3443f26dfc626e9543479`**, журнал `Вставленный текст(20261130-213706).txt`: чистый `git status --short`, `git pull --ff-only` без новых изменений, `git rev-parse --short HEAD` = `fd469dd`. Совместный pytest для Qt runner + SQLite Asset REST + PySide6 HTTP — **31 passed / 16.14s**; выделенные safety unit Qt runner — **9/9 PASS / 0.40s**; локальные HTTP PySide6 — **5/5 PASS / 2.823s**; Qt gallery/widget — **4/4 PASS / 0.360s**; полный desktop PySide6 — **29/29 PASS / 10.744s**; полная backend regression — **310 passed / 22 skipped / 50.21s**. Отдельный реальный PySide6 `--provider sqlite` — **PASS**, а повторный SQLite внутри `test_stage3_qt_three_providers.cmd` — **PASS**. В обоих случаях получен точный маркер `STAGE 3-I PYSIDE6 SQLITE ISOLATED LIVE GALLERY E2E PASSED`. Проверены upload PNG, WebP preview, zoom, оригинал и SHA, поиск/MIME, dedup, batch error, HTTP 401/connection refused и recovery, cross-project link/unlink, disconnect. **Следовательно, MIME URL fix `4c938d0` и защитные тесты `7560b4b` теперь подтверждены на Windows для SQLite.**

**Граница приёмки:** общий трёхпровайдерный CMD остановился **до запуска PostgreSQL E2E** с `[STAGE3-I QT FAIL] provider=postgres phase=launch new disposable provider: RuntimeError: Docker Engine is not available. Start Docker Desktop and retry.` Реальный PySide6 PostgreSQL17 E2E — **BLOCKED (Docker Engine unavailable)**, SILO/S3 PySide6 E2E — **NOT RUN**. Итогового маркера `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED` **нет**. Не трактовать это как тестовый FAIL приложения или как PostgreSQL/SILO PASS. `master` не менялся, GitHub Actions не запускались. Оставшиеся незакрытые работы: реальные HTTP cancel/outages, глубокие S3 faults/recovery, SQL concurrency/security, параллельные 128 MiB, ресурсная матрица 4 vCPU/8 GiB и consolidated Stage3-I.

```powershell
# После ручного запуска Docker Desktop и готовности Linux Engine:
docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker Engine unavailable' }
# Ожидаемый вывод: linux
.\.venv\Scripts\python.exe scripts\run_stage3_qt_provider_e2e.py --provider postgres
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL17 PySide6 E2E FAIL' }
.\.venv\Scripts\python.exe scripts\run_stage3_qt_provider_e2e.py --provider s3
if ($LASTEXITCODE -ne 0) { throw 'SILO/S3 PySide6 E2E FAIL' }
# Для общего финального маркера после успешных отдельных проверок:
.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw 'Qt tri-provider E2E FAIL' }
```

---

## Stage3-I PySide6 — MIME 422 при пустом фильтре «Все форматы» исправлен в клиенте

**Фактически выполненный Windows-прогон — `2026-11-30 21:22`, SHA `bfc13b687fb48b1060cf01d250748aa7d0880dd0` (журнал `Вставленный текст(20261130-212216).txt`):** диагностические unit-тесты runner **8/8 PASS** (дважды), HTTP PySide6 **4/4 PASS**, Qt локальные **4/4 PASS**, весь `frontend_2` **28/28 PASS**, отдельная backend регрессия **308 passed / 22 skipped (54.07s)**. Live PySide6 E2E на SQLite **FAIL**; PostgreSQL 17/SILO не запускались. Диагностика: `connected=True busy=False list=0 rows=0 project_matches=True workers=0 backend_asset_total=HTTP_422`, статус UI: `Ошибка проверки данных (422): Unsupported MIME type`. Фраза `backend_asset_total=HTTP_422` возникла при **GET списка** через клиент, а не доказывает отказ самого POST-запроса.

**Корневая причина подтверждена анализом исходного кода.** `frontend_2/app/api/assets.py::list_assets()` формировал параметры `q=` и `mime_type=` даже без выбранных фильтров; PostgreSQL/SQLite SQL AssetRepository и независимый SILO/S3 AssetRepository строго отвергают переданный пустой MIME фильтр с `422 INVALID_MIME_FILTER`. Поэтому первоначальная загрузка списка после подключения и refresh после загрузки могли завершаться HTTP422, независимо от действительного успеха PNG POST. Сервер правильно проверяет входные фильтры: **его контракт не ослаблялся**.

**Коммиты после журнала (изменения в `stage3`, ещё НЕ прогнаны на Windows):** PySide6 `list_assets()` больше не сериализует пустые необязательные `q` и `mime_type`; выбранный `image/png` и непустой UTF-8 поиск сериализуются как прежде. В `frontend_2/tests/test_assets_api.py` новый тест HTTP-запросов к локальному fake-server проверяет обе версии URL; в `backend/tests/unit/test_stage3_qt_provider_e2e_runner.py` новый тест проверяет отсутствие пустых параметров в генерируемом URL; в `backend/tests/integration/test_asset_api.py` новый реальный SQLite ASGI contract-тест доказывает, что **отсутствующий** MIME параметр работает для обоих эндпоинтов Asset-каталога, а **явно пустой `mime_type=`** по-прежнему отклоняется 422. Таким образом добавлено **2 новых теста в стандартную backend регрессию +1 тест в frontend_2**. Новые **прогнозные**, а не подтверждённые итоги: Qt runner **9/9**, весь PySide6 **29/29**, backend **310 passed / 22 skipped** при отсутствии других изменений. Испытание live Qt SQLite/PG17/SILO по-прежнему **OPEN** до получения полного Windows PASS-маркера для каждого провайдера.

**Открытые направления:** PySide6 3-provider E2E, настоящая отмена HTTP в GUI, глубокая S3 fault-injection, SQL concurrency и security, одновременные 128 МиБ, 4vCPU/8GiB/SSD, Stage3-I consolidated FULL matrix. Ранее принятые React Chromium E2E и функциональные PostgreSQL/SILO NFR-05 сохраняют статусы PASS. GitHub Actions отключены по решению владельца; `master` не менялся.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD

# 1. Новый контракт MIME и ошибки 422, без Docker:
.\.venv\Scripts\python.exe -m pytest backend\tests\unit\test_stage3_qt_provider_e2e_runner.py backend\tests\integration\test_asset_api.py -v
if ($LASTEXITCODE -ne 0) { throw "MIME contract or runner unit FAIL" }

# 2. Отдельно SQLite, через настоящий offscreen Qt MainWindow:
.\.venv\Scripts\python.exe scripts\run_stage3_qt_provider_e2e.py --provider sqlite
if ($LASTEXITCODE -ne 0) { throw "Qt SQLite E2E FAIL" }

# 3. При успешном SQLite — PySide6 SQLite/PostgreSQL17/SILO:
.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw "Qt three-provider E2E FAIL" }

# 4. Обязательная полная регрессия:
.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw "Backend regression FAIL" }
```

**Приёмка:** `STAGE 3-I PYSIDE6 SQLITE ISOLATED LIVE GALLERY E2E PASSED`, `STAGE 3-I PYSIDE6 POSTGRESQL17 ISOLATED LIVE GALLERY E2E PASSED`, `STAGE 3-I PYSIDE6 REAL SILO/S3 ISOLATED LIVE GALLERY E2E PASSED`, итоговый `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED`, очистка временных DB/Docker и регрессия. Любой неполный набор — **Stage3-I Qt E2E OPEN**.

---

## Stage 3-I PySide6: Windows PNG upload E2E не прошёл, диагностика добавлена

**Windows-испытания 30.11.2026 на точном SHA \`0c832b2345bf48820ba60f6ec20f38d30e9ebc7a\` (присланный журнал \`Вставленный текст(20261130-204951).txt\`):** \`git pull --ff-only\` прошёл; PySide6 runner safety **6/6 PASS за 0.38 с**, HTTP Asset transport **4/4 PASS**, локальный Qt Gallery/MainWindow **4/4 PASS**, полный набор \`frontend_2\` **28/28 PASS за 9.963 с**; независимая полная backend регрессия **306 passed / 22 skipped за 53.99 с**. Дочерний Qt теперь действительно импортировал \`frontend_2\`, а SQLite backend запущен на временной БД. Однако **сквозной PySide6 SQLite E2E FAIL** на этапе ожидания PNG после клика «Загрузить изображения»: \`AssertionError: PySide6 E2E: Qt gallery did not upload genuine PNG\`. Поэтому до PostgreSQL17 и SILO/S3 тест **не дошёл**. В логе нет результата HTTP upload или снимка состояния галереи: он **не позволяет установить**, произошёл ли сбой POST, потеря ответа QThread или ошибка обновления UI. Нет основания считать GUI-матрицу принятыми по успешно прошедшим unit или backend tests.

**Новая диагностическая реализация после этого журнала — коммит в \`stage3\`, НЕ ПРОВЕРЕНА на Windows:** изменён \`scripts/run_stage3_qt_gui_case.py\` и добавлен чистый \`scripts/stage3_qt_e2e_diagnostics.py\`. При неуспешной загрузке тест теперь показывает, совпадает ли выбранный проект, состояние \`_busy\`/\`_connected\`, число элементов GUI и \`_rows\`, число ещё активных QThread, ограниченный и очищенный от токенов текст статуса, а также **фактический total Asset** из API выбранного проекта на одноразовой тестовой БД. При явной ошибке UI возвращает FAIL сразу, без полного ожидания 35 секунд; при тайм-ауте печатает тот же диагностический снимок. Не изменяет рабочий HTTP-клиент, UI, базу данных или критерии PASS, не делает автоматических повторных POST. Два новых безопасных unit-теста проверяют редактирование секретов и однострочное ограничение длины диагностики. **Ожидается 8/8 runner units и 308 passed/22 skipped backend только если новый запуск пройдёт; не путать с последними реально измеренными 6/6 и 306/22.**

**Что означает новая диагностика:** \`backend_asset_total=1, list=0\` — HTTP запись, вероятно, состоялась, а проблема в UI-refresh/событиях; \`backend_asset_total=0\` и \`ui_status='Ошибка: …'\` — искать отказ HTTP/клиента; \`busy=True\` и ненулевые workers после тайм-аута — смотреть незавершённый QThread и сетевой тайм-аут. Это диагностические ориентиры, **не установленные причины**. Следующий шаг — повторить сначала **только SQLite**, приложить напечатанный диагностический снимок; лишь затем запускать полную матрицу PostgreSQL17/SILO и принимать Stage3-I. Функциональные React 3-provider и PostgreSQL/SILO NFR-05 остаются принятыми независимо. GitHub Actions отключены; \`master\` не менялся.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD

# 1. Быстрые проверки диагностического runner:
.\.venv\Scripts\python.exe -m pytest backend\tests\unit\test_stage3_qt_provider_e2e_runner.py -v
if ($LASTEXITCODE -ne 0) { throw "Qt diagnostics unit FAIL" }

# 2. Сначала воспроизвести только SQLite, не тратя время на Docker:
.\.venv\Scripts\python.exe scripts\run_stage3_qt_provider_e2e.py --provider sqlite
if ($LASTEXITCODE -ne 0) { throw "Qt SQLite live E2E FAIL - inspect gallery gate diagnostics" }

# 3. Если SQLite прошёл — вся матрица реального Qt UI с PostgreSQL/SILO:
.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw "Qt three-provider E2E FAIL" }

# 4. Повторная общая регрессия только после исправления выявленных дефектов:
.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw "Backend regression FAIL" }
```

---

## Stage 3-I PySide6 Windows: первый запуск и исправление импортов

**Реальный Windows-журнал с проверенной версией `a9f24e1f0bbb18c827d6a444199eaf88d4218e44` (30.11.2026):** `scripts/test_stage3_qt_three_providers.cmd` запущен. Guarded runner unit **5/5 PASS**, изолированные HTTP Asset tests **4/4 PASS**, Qt gallery/widget tests **4/4 PASS**, весь desktop PySide6 suite **28/28 PASS**, а отдельный `scripts/test_backend.cmd` **305 passed / 22 skipped за 66.97s**. Но реальный Qt E2E **FAILED TO START на первом провайдере SQLite**: после успешного запуска одноразового SQLite/Uvicorn, дочерний `python scripts/run_stage3_qt_gui_case.py` завершился `ModuleNotFoundError: No module named 'frontend_2'`. На PostgreSQL17 и SILO/S3 тестовая программа ещё **не переходила**. Это проблема sys.path дочернего runner, а не доказанная ошибка backend или Qt. Финальные Stage3-I Qt PASS-маркеры отсутствуют. Позитивная общая регрессия backend не означает E2E PASS.

**Исправлено и закоммичено в `stage3` после этого журнала, но Windows повторно ещё НЕ ПРОВЕРЕНО:** `run_stage3_qt_provider_e2e.py` запускает дочерний Qt через `python -m scripts.run_stage3_qt_gui_case` при `cwd=ROOT`, что сохраняет корень репозитория в Python import path; файл напрямую по абсолютному пути больше не исполняется. Добавлен отдельный новый unit-тест, который проверяет точную команду запуска и импортную доступность Qt-модуля из корня проекта, не обращаясь к Docker/Qt. Убраны хрупкие ожидания временной строки статуса после загрузок (её заменяет асинхронный refresh): сценарий проверяет актуальные элементы галереи, отсутствие дублирования Asset, а также реальный предупреждающий Qt MessageBox о повреждённом batch-файле. Новых тестовых результатов на исправленном SHA ещё нет. Теперь **ожидается 6/6 dedicated unit** и **306 passed / 22 skipped стандартного backend** только при успешном следующем Windows-прогоне — это ПРОГНОЗ, а не факт.

**Открыто:** повторный запуск PySide6 SQLite, PostgreSQL17 и SILO/S3 в Windows, затем отдельные HTTP cancel/timeout, глубокие S3 fault injection, SQL concurrency/security, одновременные 128 МиБ, целевой профиль 4 vCPU/8 ГБ и итоговый Stage3-I. React Chromium tri-provider ранее реально PASS. GitHub Actions отключены, не запускались; `master` не изменялся.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# Dedicated unit + PySide6 baseline + three fresh SQLite/PG17/SILO E2E:
.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw 'PySide6 Stage 3-I three-provider E2E FAIL' }
# Independent full backend regression:
.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw 'Backend regression FAIL' }
```

PASS принимается **только** при наличии всех трёх `STAGE 3-I PYSIDE6 ... ISOLATED LIVE GALLERY E2E PASSED` плюс финального `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED` и успешной очистки временных ресурсов. Не отмечать E2E успешным по одному `305 passed` или `306 passed`.

---

## Stage 3-I — реальный PySide6 E2E, новая автоматизация (30.11.2026)

**Статус: РЕАЛИЗОВАНО В КОДЕ, Windows E2E ЕЩЁ НЕ ЗАПУСКАЛСЯ (30.11.2026).** В ветке `stage3` созданы `scripts/run_stage3_qt_provider_e2e.py`, `scripts/run_stage3_qt_gui_case.py`, `scripts/test_stage3_qt_three_providers.cmd`, `backend/tests/unit/test_stage3_qt_provider_e2e_runner.py` (5 новых защитных unit-тестов). Старые результаты React E2E SQLite/PG/SILO **PASS** и backend **300 passed / 22 skipped** на SHA `cf95c08e81a69385064b7de609e4d42b95a0da8c` остаются принятыми. После 5 новых unit тестов ожидается **305 passed / 22 skipped**, но это ПРОГНОЗ, не измеренный результат.

Новый .cmd сначала запускает `scripts/test_stage3_qt.cmd`, затем настоящие offscreen PySide6 MainWindow и QThread через HTTP на трёх **независимых временных хранилищах**: SQLite, PostgreSQL 17 Docker и SILO/S3 Docker. Для каждого запуска создаются случайный loopback порт, новый Uvicorn, временный токен, новая БД или уникальный S3 bucket/prefix, контейнеры только `--rm` без томов; до любой записи проверяются пустота и ожидаемый provider, после теста обязательно закрываются принадлежащие runner процессы/контейнеры и очищается временная директория. Действующие Compose/БД/S3 не используются. Не запускать GitHub Actions.

В UI проверяются настоящий клик загрузки PNG, WebP-preview с иконкой, ImageDialog/zoom/reset, потоковое скачивание оригинала и SHA-256, поиск, фильтры MIME, повторная привязка без дублирования, batch с испорченным файлом, HTTP 401 и отказ соединения с последующим восстановлением. Создание проектов и link/unlink выполняются реальным REST ApiClient, после чего галерея проверяет отображение межпроектной связи и сохранность оригинала: в ней самой кнопок link/unlink нет. Отключение UI при задержанном реальном HTTP-запросе проверяет подавление устаревшего callback и освобождение QThread, **не физическую отмену запроса**. Выбор файла/путь сохранения и модальное предупреждение подменяются только в Qt-диалогах для автоматизированного offscreen-прогона; backend и HTTP настоящие.

**Пока OPEN:** фактический Windows-прогон этого PySide6 сценария на всех трёх хранилищах, истинное прерывание HTTP upload/download, полная Stage3-I матрица, расширенные S3 faults, SQL concurrency/security, параллельные 128 МиБ и целевой хост 4 vCPU/8 ГБ. Не считать новый код автоматически PASS.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# PySide6 / Qt + Docker Desktop, только временные DB/контейнеры
.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw 'PySide6 three-provider E2E FAILED' }
.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw 'Backend regression FAILED' }
```

Ожидаемые маркеры: `STAGE 3-I PYSIDE6 SQLITE ISOLATED LIVE GALLERY E2E PASSED`; `STAGE 3-I PYSIDE6 POSTGRESQL17 ISOLATED LIVE GALLERY E2E PASSED`; `STAGE 3-I PYSIDE6 REAL SILO/S3 ISOLATED LIVE GALLERY E2E PASSED`; итоговый `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED`. Эти маркеры пока **не получены**.

---

# Второй независимый frontend: PySide6 (Desktop)

## Назначение и границы

В одном корневом проекте PyCharm сосуществуют два самостоятельных клиента:

- `frontend/` — основной веб-интерфейс **React / TypeScript / Vite**;
- `frontend_2/` — дополнительный настольный интерфейс **Python / PySide6 (Qt Widgets)**.

Оба обращаются к **одному** backend FastAPI (`/api/v1`) по HTTP. Никаких импортов из `backend/app`, прямых соединений с SQLite/PostgreSQL/S3 или дублирования бизнес-логики. Новый клиент не заменяет React и не меняет действующие API, БД, Docker и конфигурации хранения.

Схема:

```text
frontend (React)  ── HTTP/JSON + Bearer ──┐
                                        ├── FastAPI /api/v1 ── StorageBackend ── SQLite / PostgreSQL / S3
frontend_2 (PySide6) ─ HTTP/JSON + Bearer ┘
```

## Реализованные возможности: этапы 1 и 2.6

| Операция | React | PySide6 | API |
|---|---|---|---|
| Обзор и будущие разделы | Да | Да | — |
| Подключение по токену | Да | Да | `Authorization: Bearer` |
| Текущий режим/провайдер/счётчики | Да | Да | `GET /api/v1/storage/status` |
| Диагностика JSON/бинарных данных/SHA-256 | Да | Да | `POST /api/v1/storage/self-test` |
| Отображение ошибок подключения | Да | Да | HTTP 401/403/503 |
| Работа с SQL/S3 без переписывания UI | Да | Да | Общий API |
| **Domain/Project/Class CRUD** | Да | Да | Общие `/api/v1/domains`, `/projects`, `/classes` |
| Поиск, фильтры и пагинация | Да | Да | `limit`, `offset`, `q`, `sort` |
| Безопасные конкурентные изменения | Да | Да | `If-Match`, 409/412 |

**Каталог Domain/Project/Class уже реализован** в обоих интерфейсах. Галерея изображений, аннотации, датасеты и экспорт остаются будущими модулями. В текущей версии **не реализованы** загрузка изображений, разметка или переключение режима прямо из GUI. Для смены активного хранилища используйте существующие скрипты `scripts/switch_*.cmd` и затем нажимайте «Обновить» в окне PySide6.

## Установка и управление

Из корня проекта, с интерпретатором `.venv/Scripts/python.exe`:

```powershell
.\scripts\setup_frontend_2.cmd  # единожды для установки PySide6
.\scripts\switch_postgres.cmd  # либо switch_sqlite.cmd, switch_s3.cmd
.\scripts\start_frontend_2.cmd
```

В PyCharm можно использовать **Frontend 2 (PySide6)** из `.run/Frontend_2_PySide6.run.xml`. Текущий React остаётся доступен через `scripts/start_frontend.cmd`. Оба интерфейса можно запускать одновременно, так как PySide6 использует нативное окно и **не занимает порт 5173**.

Авторизация: диалог принимает адрес backend и `API_TOKEN`. Кнопка «Взять токен из .env» **явно** читает локальный корневой `.env`; ничего не сохраняет на диск и не показывает токен открытым текстом. Токен отправляется только как Bearer-заголовок HTTP. Для удалённого API требуется HTTPS; обычный HTTP допускается только на localhost.

При отсутствии backend интерфейс остаётся доступен и предлагает повторное подключение. Сетевые запросы выполняются в QThread, поэтому GUI остаётся отзывчивым.

## Проверки

```powershell
.\scripts\test_frontend_2.cmd
```

- Модульные и контрактные тесты HTTP: методы/пути/заголовки, JSON, обработка 401, отключённый сервер, запрет небезопасного URL.
- GUI-тест без настоящего backend: Qt запускает окно в `offscreen`, подключается к временному HTTP-серверу, показывает `sql/sqlite`, нажимает кнопку диагностики и проверяет полученный SHA-256.
- Smoke-тест GUI: проверка создания и закрытия окна.

Для приёмки на Windows дополнительно выполните ручную диагностику в PySide6 для SQLite/PostgreSQL/S3 после выбора соответствующего скрипта. **Существующий `test_storage.cmd` продолжает проверять React**, так как это самостоятельный набор браузерных тестов. Проверки PySide6 не добавляются в него автоматически, чтобы не требовать Qt при обычном тестировании веб-части.

## Приёмка предметного CRUD — этап 2.6

На Windows и в GitHub Actions принят живой PySide6 CRUD на временных SQLite, PostgreSQL 17 и S3/SILO. Проверены создание и изменение Domain/Project/Class, `412` при устаревшей ревизии без перезаписи, `409` при связанном Domain, архивирование Class, логическое удаление Project и удаление свободного Domain. GUI обращается к REST через `ApiClient` и фоновые `QThread`, не к БД напрямую.

```powershell
.\scripts\test_frontend_2.cmd       # unit + GUI на тестовом HTTP
.\scripts\test_stage2_catalog.cmd  # все реальные одноразовые хранилища, React + Qt
```

Код этапа 2.6 принят в feature-ветке; этап 2.7 и PR № 2 остаются открытыми. [Протоколы](acceptance.md).

## Цветовая палитра и Qt

Общее оформление программы задано пользовательским QSS в `frontend_2/app/ui/theme.py` для сходства с React. **Выбор цвета класса штатный:** `QColorDialog.getColor()` в `catalog_page.py`; отдельного самописного диалога палитры нет. Системный вид QColorDialog зависит от платформы и Qt, а глобальная QSS может влиять на его элементы.

## Расширение после этапа 2.6

Добавлять новые endpoints сначала в backend с устойчивыми DTO/JSON-контрактами, затем делать независимые view/presenter-реализации в `frontend/` и `frontend_2/`. Не использовать одну общую UI-библиотеку для React и PySide6. Общий уровень — REST API/OpenAPI, включая аутентификацию, валидацию и формат ошибок.
