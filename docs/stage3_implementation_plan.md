> **Stage 3 Closeout (02.12.2026): CODE / WINDOWS NOT RUN.** Реализован пакет исправлений по замечаниям заключительного аудита: единый verified stream, SQLite incremental write, S3 bounded spool/readiness, full-resolution first-frame display, принадлежности/даты/описание/целостность в обоих GUI и расширенная регрессия. Предыдущие 9/9 на 10d7f5f относятся к прежнему коду. Проверка: `scripts/test_stage3_closeout.cmd --full`. TARGET и CI/CD остаются на Stage 6.5. [Реализация и ограничения](stage3_closeout.md).

> **02.12.2026 — актуальное решение:** Stage 3 development-host regression **ACCEPTED 9/9** (tested SHA 10d7f5f), функциональная аттестация с открытыми замечаниями. По решению владельца TARGET перенесён в обязательный [предрелизный этап MVP](mvp_pre_release_plan.md) вместе с CI/CD; нормативные требования сохранены, TARGET NOT RUN. [Заключительный аудит и остаток работ](stage3_final_audit.md). Исторические статусы ниже относятся к своим SHA, а не к текущим задачам.

---

## Stage 3-I — реальный S3-store TCP и PostgreSQL SHA race (01.12.2026)

**Принятый Windows SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** 12/12 SQLite contracts, 17/17 S3 fake faults, 5/5 real PG17, 6/6 real SILO, 2 × 128 МиБ parallel на каждом из трёх storage с SHA/dedup/cleanup, **344 passed / 22 skipped** backend; backend uvicorn peaks SQLite/PG/SILO **729,46 / 651,16 / 426,47 МиБ** (на хосте с 24 CPU, **не** 4 vCPU/8GiB/SSD).

**Новый CODE / WINDOWS NOT RUN:** `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — обрывы **backend→S3 PUT** и **S3→backend GET** на теле 128MiB, 503/fail-closed/restart/orphan/SHA; PG17 8 настоящих concurrent contenders на одном SHA, 1 Asset и корректные links/audits, негативная auth/SQL search, `EXPLAIN (ANALYZE, BUFFERS)` и индексы. **19** новых unit-tests, backend ориентир **363/22** (не проверено Windows). Нет автоматического merge и Actions. Сохраняющиеся ниже старые `NOT RUN` — история прежних SHA. [План](stage3_i_s3_tcp_pg_race.md).

---

## Stage 3-I — результаты Windows parallel 128 МиБ приняты (01.12.2026)

**Точный проверенный SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` PASS. SQLite contracts **12/12**, S3 fake faults **17/17**, PG17 real **5/5**, SILO real **6/6**, unit параллельной передачи **7/7**, на каждом из 3 storage одновременно отправлены и загружены **два разных файла по 128 МиБ** (SHA, 2 Asset/link, dedup, cleanup), backend **344 passed / 22 skipped**. Исторический пик RAM uvicorn SQLite/PG17/SILO **729,46 / 651,16 / 426,47 МиБ**, времена циклов **2,836 / 21,956 / 9,336 с**; target 4vCPU/8GiB/SSD **НЕ аттестован**.

**Незакрыто:** physical TCP abort между uvicorn и S3 во время 128MiB PUT/GET, journal/replay/orphan validation; PG17 dedup concurrency, SQL negative security и EXPLAIN; после них target 4vCPU/8GiB/SSD gate. Старые `CODE/WINDOWS NOT RUN` ниже относятся к прежним SHA и сохранены как история. [План](stage3_i_parallel_128.md). `master`/Actions не менять.

---

## Актуальная приёмка и следующий крупный пакет — 01.12.2026

**ACTUAL Windows SHA `518db73ce4722df5eda49b3ef9772105c8945048`:**
`test_stage3_i_extended_matrix.cmd --full` **PASS от начала до конца**:
Docker Linux, HTTP **23/23**, PySide6 **48/48**, Qt live E2E и React Chromium E2E **по 3/3 SQLite/PG17/SILO**, реальные TCP abort/commit-reconciliation **3/3 providers**, backend **334 passed / 22 skipped**, отдельные SQLite/PG17/SILO **128 МиБ +1 байт/413 + SHA**, SQLite HTTP 16 МиБ/8 клиентов/6 TCP closes, PostgreSQL real rollback и SILO real integration fault/restart-replay. Команда выдала `STAGE 3-I EXTENDED FULL EXISTING NFR05 BOUNDARY MATRIX PASSED`. Старые FAIL и «WINDOWS NOT RUN» ниже — **история прежних SHA**, не текущая неисправность.

**NEXT CODE COMMITTED / WINDOWS NOT RUN:** `scripts/run_stage3_i_parallel_nfr.py` — два **разных** 128 МиБ TIFF отправляются одновременно и затем одновременно скачиваются на SQLite/PostgreSQL17/SILO; проверяются SHA-256, каталог, ссылки, dedup повтора, CPU/peak RSS uvicorn, disposable cleanup. Новые **10 unit guards**, общее число backend ожидается **344 passed / 22 skipped** (не измерено). Главный следующий gate — `scripts/test_stage3_i_integrity_parallel.cmd --full`: SQL/S3 fault/recovery + parallel три провайдера + backend regression, **без повторного запуска уже принятого React/PySide6**. Старый `test_stage3_i_extended_matrix.cmd --full` **не проверяет** одновременные 128 МиБ. Отдельный план: [parallel 128 МиБ и метрики](stage3_i_parallel_128.md). Подтверждение именно целевой системы **4vCPU/8ГиБ/SSD**, настоящих S3 mid-transfer outages при 128 МиБ и полной SQL race/security matrix остаётся **OPEN**. Нельзя переносить PASS с прошлой версии на новые скрипты. `master` и GitHub Actions без изменений.

---

**Актуализация исправления после Windows FAIL (01.12.2026; NEW CODE / WINDOWS NOT RUN):** помимо короткого `select()` перед GET/POST заголовками и блоками `HTTPResponse.read1()`, добавлен **тайм-аут сетевого простоя** на каждом ожидании (`max(1.0, client.timeout)`) независимо от полного deadline `TransferControl`. Иначе новый polling мог бы неограниченно ожидать незаконченный ответ при общем лимите 300 с; существующий тест с `client.timeout=0.2` должен по-прежнему выдавать `TRANSFER_TIMEOUT` без повреждения файла. Новые тесты также проверяют TCP readiness, Windows cancellation, HTTP/1.1 `Connection: close`, корректное завершение `HTTPResponse.isclosed()` после точного Content-Length, несовпадение длины каталога и HTTP, отсутствие заголовков GET, и idle timeout на `socketpair`. **Текущий прогноз: 23 HTTP-теста, 5 Qt gallery, всего 48 PySide6; backend 334 passed / 22 skipped**, но ни один новый PASS на Windows пока не получен. Предыдущий проверенный SHA `9e240db` — **14/15 HTTP (1 FAIL)**; ни три провайдера, ни backend/NFR на нём не запускались из-за fail-fast. [Единый план](docs/stage3_i_batch_plan.md) (для документа из `docs/`: [план](stage3_i_batch_plan.md)). `master` и Actions не трогать.

## Stage 3-I — Windows GET cancellation: 14/15, новый poll-before-read пакет (01.12.2026)

**ACTUAL Windows SHA `9e240db7fdee2f360dbad647dc39cdbb0e5a8a1e`:** актуальная ветка `stage3`, чистый worktree, Docker Linux Engine READY. В `scripts/test_stage3_i_extended_matrix.cmd --full` на первом быстром HTTP-наборе **14 passed / 1 failed (10.66 с)**: `AssetApiTests.test_cancel_stalled_http10_original_without_waiting_for_socket_timeout` → `AssertionError: HTTP/1.0 read ignored immediate cancel`. Это подтверждённый регрессионный сбой **на Windows**, а не доказательство отказа Docker/SQL/S3. Дальнейшие real TCP, PostgreSQL17, SILO/S3, PySide6 Qt/React GUI, backend regression и 128 МиБ **НЕ ЗАПУСКАЛИСЬ** на этом SHA (fail-fast). Ранее проверенный SQLite GET FAIL на `91139c2` — отдельный исторический журнал.

**Новый крупный исправляющий срез в `stage3`, пока CODE COMMITTED / WINDOWS NOT RUN:** перед блокирующим `HTTPResponse.getresponse()` и `HTTPResponse.read1()` добавлено ожидание готовности сокета посредством `select.select` с коротким интервалом и проверкой `TransferControl.cancel()` / абсолютного deadline. Это не полагается на немедленное пробуждение Windows `recv()` после `shutdown()` из другого потока. GET/POST явно передают `Connection: close`: тогда buffered body можно дочитать до серверного EOF даже если приватный `HTTPResponse.fp` буферизовал часть байтов после заголовков. Перед повторным polling проверяется `response.isclosed()`, чтобы не вызывать `select()` на уже закрытом сокете после полного `Content-Length`. Дополнительно проверяется, что объявленная сервером длина оригинала совпадает с размером из каталога **до создания `.part`**; прежняя атомарная замена файла, SHA, `TRANSFER_CANCELLED` и `TRANSFER_TIMEOUT` сохранены.

**Новые тесты:** ещё 7 HTTP проверок — быстрый cancel во время `select`, сокет стал читаемым, HTTP/1.1 multi-MiB full SHA и `Connection: close`, HTTP/1.1 stalled-body cancel, отказ при неверном Content-Length без изменения файла, cancel во время ожидания заголовков и timeout ожидания заголовков. Ориентир нового Windows прогона **23 HTTP + 5 Qt = 48 PySide6** (старый проверенный SHA имел 14/15). Backend ожидается **334 passed / 22 skipped** из ранее добавленных guard-tests, но на текущем новом коде эти числа **НЕ ИЗМЕРЕНЫ**. **Уточнение покрытия:** реальный TCP GET и все три storage providers требуют отдельной E2E-валидации даже при успешных локальных тестах.

**Один крупный gate после обновления:** `scripts/test_stage3_i_extended_matrix.cmd --full` при достаточных ресурсах (внутри сначала 22 быстрых HTTP, затем TCP+Qt+React по 3 профилям, backend и существующие тяжёлые 128 МиБ boundary). При обнаружении нового FAIL скрипт прерывается и следующие этапы честно считаются NOT RUN. Для отладки без Docker — явный `--local`, который **не** подтверждает PostgreSQL/SILO. Следующие незакрытые этапы: SILO/S3 intent/recovery и SQL race/security, *параллельные* 128 МиБ, 4vCPU/8GiB/SSD, сводная Stage 3-I. `master` и GitHub Actions не изменять.


---

## Stage 3-I — последний Windows журнал: SQLite GET cancel FAIL, Docker PASS (SHA `91139c2`)

**Фактический журнал `Вставленный текст(20261130-233754).txt`:** точный SHA `91139c2a45df7a14e0c484810806b35229f3644f`, ветка `stage3` актуальна, Docker Desktop **4.99.0**, Linux Engine **29.9.3** (`desktop-linux`); новый Python preflight **PASS**. Полная матрица `--full` выполнила **11/11 TCP guard PASS (1.61 с)**, затем SQLite real incomplete POST **PASS**, lost HTTP 201 response / catalogue+SHA/dedup **PASS**, два одновременных duplicate POST/one Asset/link **PASS**, но **FAIL `Cancelled real backend GET did not stop correctly`**. Реальные truncated GET и timeout после этого шага **не выполнялись**, PostgreSQL17/SILO TCP, PySide6 GUI ×3, React ×3, backend regression и 128 МиБ **не запускались из-за fail-fast**. Повтор `--local` дал **6/6 SQLite TCP guards PASS (1.27 с)** и тот же **SQLite GET FAIL** до локальной Qt/React/backend. **Нельзя переносить на этот SHA** старые 319/22 backend, 34/34 GUI или заявлять Docker unavailable.

**Следующий большой кодовый пакет в `stage3`, пока WINDOWS NOT RUN:** `download_original()` теперь получает оригинал через `HTTPResponse.read1(CHUNK)` с проверкой отмены между реально полученными фрагментами, а не `read(CHUNK)`, которое может ждать 1 МиБ; `TransferControl` сигнализирует именно переход клиента к чтению тела. Live TCP runner ожидает этот сигнал перед cancel, а если GET снова не прервался, выводит `thread_alive`, `codes`, `other_errors`, `cancelled`, `elapsed` вместо недиагностируемого FAIL. Добавлены тесты сигнализации состояния, полной SHA-проверки оригинала больше 2 МиБ и отмены большой неполной передачи; единую матрицу предваряет быстрый HTTP набор, чтобы не создавать дорогие контейнеры при локальном регрессионном сбое. **Прогноз:** 15 local HTTP tests, 5 Qt gallery tests, всего 40 PySide6; backend 334 passed/22 skipped — **НЕ фактические результаты**.

**Ближайший единый Windows gate:** `git pull --ff-only origin stage3`, `git rev-parse HEAD`, затем `scripts/test_stage3_i_extended_matrix.cmd --full` при наличии ресурсов (или `--local` для частичной диагностики). Full по-прежнему покрывает 3-provider TCP, PySide6, React, backend и opt-in существующие 128 МиБ boundary. Никакой PASS для исправленной отмены не объявлять до реального Windows-журнала. Следующие пакеты остаются **OPEN**: глубокий S3 intent/replay/recovery, SQL concurrency/security, *одновременные* 128 МиБ, 4 vCPU/8 ГиБ/SSD и итоговая Stage 3-I. `master` не изменять, GitHub Actions не запускать.

---

## Stage 3-I — крупный пакет после Docker preflight BLOCKED (01.12.2026)

**Последний Windows-прогон (01.12.2026, SHA `4835689d26558e2cee72abe2f7e349fe315a9601`):** `git pull --ff-only` без изменений, `git status --short` пустой. `scripts/test_stage3_i_extended_matrix.cmd --full` остановился **на Docker preflight до первого теста**: `[STAGE3-I MATRIX FAIL] Docker Desktop Linux Engine unavailable.` Реальная доступность Engine **не установлена**: прежний CMD использовал `docker info --format "{{.OSType}}" 2>nul | findstr ...`, скрывая ошибку и смешивая выход Docker с состоянием фильтра. **Никаких новых PASS/FAIL функциональных тестов на SHA `4835689` нет.** Это не доказывает поломку кода или PG17/SILO.

**Исправление в новой ветке `stage3`:** `scripts/stage3_docker_preflight.py` вызывает `docker info --format {{.OSType}}` через `subprocess` без shell/pipes, различает отсутствие CLI, daemon failure, Windows containers, timeout, unexpected output; `scripts/test_stage3_i_extended_matrix.cmd` теперь поддерживает `--local` (SQLite real TCP + PySide6 local + React SQLite Chromium + backend без Docker) и прежние default/`--full` (3-provider; `--full` дополнительно 128 МиБ boundary/HTTP stress). Добавлены **6 unit-тестов Docker preflight и 2 unit-теста матрицы**; новые изменения **CODE COMMITTED / WINDOWS NOT RUN**. Прогноз полной backend-регрессии после всех предыдущих добавлений: **331 passed / 22 skipped**, не измерено. Исторический реальный PG17 cancelled GET FAIL на SHA `014c8b7` остаётся **OPEN** до повторного реального прогона; изменения TCP socket/watchdog, 38 ожидаемых PySide6 тестов пока не приняты.

**Правило безопасности:** `--local` никогда не подтверждает PG17/SILO, 128 МиБ на трёх хранилищах или полную Stage 3-I. При ошибке Docker команда `--full` должна завершаться с ненулевым кодом и понятной диагностикой; не переключаться на `--local` неявно. Рабочие БД/Compose/volumes/buckets не изменять. `master` и GitHub Actions не затрагивать.

**P0 ближайшего прогона:** подтвердить новый Python preflight без ложного отказа, затем 3-provider TCP/Qt/React/backend + по выбору opt-in 128 MiB. При фактически отсутствующем Docker выполнить `--local` для SQLite/Qt/Chromium/backend, затем повторить full отдельно после запуска Linux Engine. I-2 (S3 intent/replay, SQL concurrency/security), I-3 (parallel 128 МиБ), I-4 (4vCPU/8GiB/SSD, 1000 Assets) остаются открыты. [План крупными пакетами](stage3_i_batch_plan.md).

---

## Stage 3-I — крупный пакет I-1: socket fix + расширенная матрица (01.12.2026)

**ОТЧЁТ Windows SHA `014c8b7`:** SQLite TCP PASS; PostgreSQL incomplete POST и lost-201-reply/dedup PASS, **cancelled original GET FAIL**; SILO NOT RUN; 9/9 runner guard PASS, backend 319/22 PASS. **Исправление готово, но WINDOWS NOT RUN:** удержание HTTP/1.0 response socket, 4 транспортных теста, включая slow-drip total deadline watchdog, усиление реального TCP runner: параллельные повторные POST/dedup, truncated GET и deadline; отдельный общий скрипт для TCP ×3, Qt ×3, React ×3 и backend, с `--full` для 128MiB boundary. Завершённые прежние Qt/React E2E оставлены историческими. **После этого** делать одним крупным I-2: SQL concurrency/security + SILO intent/restart/faults; I-3: настоящий concurrent 128 MiB и измерения; I-4: 4vCPU/8GiB/SSD, 1000 Assets, consolidated acceptance. [Канонический план задач/команды](stage3_i_batch_plan.md). Не переводить новый SHA в PASS по наличию кода.

---

## Stage 3-I — SQLite real TCP ACCEPTED; PostgreSQL17 и SILO/S3: новый изолированный provider fault runner (01.12.2026)

**Факт Windows / проверенный HEAD `1d44ae3b032845f467a95038da640e158f23f773`:** clean worktree и `git pull --ff-only`; `scripts/test_stage3_tcp_abort_sqlite.cmd` — **4/4 safety unit PASS (0.76 с)**, `STAGE 3-I SQLITE REAL TCP FAULT AND COMMIT RECONCILIATION PASSED`, финальный `STAGE 3-I SQLITE REAL TCP FAULT GATE PASSED`. Три положительных сценария: (1) незавершённый multipart POST с реальным обрывом сокета → **нет phantom Asset**; (2) backend подтвердил POST/201, клиентский ответ потерян → **GET сверка SHA, один Asset/link и дедупликация повтора**; (3) остановленный посреди GET поток и клиентский cancel → **сохранность destination и .part cleanup, byte-exact recovery**. Полная backend regression на этом SHA: **314 passed / 22 skipped (58.28 с)**. Это **ACCEPTED только для SQLite и размера около 3 МиБ**, не для полной NFR-05 матрицы 128 МиБ.

**Новый следующий код, ещё без Windows PASS:** `scripts/run_stage3_tcp_abort_provider.py` с обязательным `--provider postgres|s3` и `scripts/test_stage3_tcp_abort_three_providers.cmd`. Сценарий повторяет три принятых TCP-инварианта на **реальном PostgreSQL 17** и **SILO/S3**: каждый запускается в отдельном `docker run --rm` с уникальными identity/token, локальным Uvicorn, случайными 127.0.0.1 портами, пустой DB/bucket attestation и обязательной проверкой остановки контейнера, сервера и удаления временной папки. Новый `backend/tests/unit/test_stage3_tcp_abort_provider.py` содержит **5 новых fail-closed safety tests**, их ещё **НЕ запускали**. Ожидаемый backend `319 passed / 22 skipped` — только арифметический прогноз, не результат прогона. Если какой-либо provider/cleanup FAIL, итоговый PASS запрещён.

**Решение по проекту:** Stage 3-I остаётся **OPEN** для live PG17/SILO TCP, S3 intent/recovery faults, конкурентности SQL и параллельных 128 МиБ с ограничением 4 vCPU/8 ГиБ/SSD. До этого прошедшие Qt и React трехпровайдерные галереи 3/3 для каждой и локальная отмена 14/14 + desktop 34/34 остаются подтверждёнными для их ранее проверенного SHA. Не выполнять GitHub Actions; `master` не менять.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
git status --short

# Сначала проверка контейнерного движка Linux
docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0) { throw "Docker Engine unavailable" }

# Guard tests + реальный SQLite + PostgreSQL 17 + SILO/S3 TCP
.\scripts\test_stage3_tcp_abort_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw "Stage3 TCP three-provider gate FAILED" }

# Полная backend-регрессия после добавления 5 guard-тестов
.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw "Backend regression FAILED" }
```

**Протокол следующей приёмки:** приложить весь журнал с точным SHA; 9 защитных тестов двух TCP runner, *три* provider PASS-маркера, общий `STAGE 3-I REAL TCP THREE-PROVIDER FAULT AND COMMIT RECONCILIATION PASSED`, 319/22 backend — только если фактически получено, подтверждение cleanup Docker/temp. При любом FAIL исправить код и добавить тест; старые подтверждения не заменяют текущий прогон. Затем разрабатывать отдельные S3 intent/rollback injection, PostgreSQL security/concurrency, 128 МиБ parallel NFR с метриками и целевым железом.

---

## Stage 3-I — следующий P0: настоящий TCP-разрыв с одноразовым SQLite backend (код 01.12.2026)

**Предыдущая Windows-приёмка:** SHA `f859ac94d31d624b14dadeaa67e8f7dae74797d8`, локальный HTTP/Qt **14/14 PASS**, desktop PySide6 **34/34 PASS**, Qt E2E SQLite/PG17/SILO **3/3 PASS**, React Chromium E2E SQLite/PG17/SILO **3/3 PASS**, backend **310 passed / 22 skipped**. Эти результаты полностью зафиксированы ниже и не потеряли силу для проверенного SHA.

**Новый код после этого Windows-журнала, не проверенный на Windows:** `scripts/run_stage3_tcp_abort_sqlite.py` и Windows-wrapper `scripts/test_stage3_tcp_abort_sqlite.cmd`. Скрипт запускает **только собственный disposable SQLite backend с отдельными портом/token/DB**; проверяет обрыв реального неполного multipart POST, отсутствие видимого Asset, намеренную потерю клиентом ответа после подтверждённого серверного commit, последующий GET-каталог и SHA-256, повторную загрузку без второго Asset/link, а также настоящий GET оригинала через управляемый TCP-proxy с обрывом, сохранностью ранее существовавшего destination, удалением `.part` и успешной повторной загрузкой. `backend/tests/unit/test_stage3_tcp_abort_runner.py` содержит **4 новых fail-closed safety unit теста** (только код, PASS ещё не измерен). Новый backend-regression ориентир **314 passed / 22 skipped**, исключительно прогноз; не приписывать новому SHA ранее подтверждённые 310/22.

**Сейчас:** новый SQLite TCP/reconciliation gate = **CODE COMMITTED / WINDOWS NOT RUN**. После его фактического PASS разрабатывать/проверять реальный interruption на PG17 и SILO/S3, в том числе восстановление S3 intent и SQL rollback, затем параллельные 128 МиБ и 4 vCPU/8 ГиБ/SSD. **Полный Stage 3-I = OPEN.** Указанные сценарии не подтверждают реальный 128 MiB mid-transfer до фактического отдельного NFR прогона.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
git status --short
.\scripts\test_stage3_tcp_abort_sqlite.cmd
if ($LASTEXITCODE -ne 0) { throw "SQLite real TCP abort/reconciliation FAILED" }
.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw "Backend regression FAILED" }
```

Испытательный скрипт не подключается к существующей БД, не использует текущие S3 bucket или Docker volume, а временная директория удаляется только после остановки собственного backend. Сохранить полный журнал и точный SHA. GitHub Actions по решению владельца не запускать, `master` не менять.

---

## Stage 3-I — Windows acceptance отмены/тайм-аутов и обеих GUI-матриц (30.11.2026, `f859ac94d31d624b14dadeaa67e8f7dae74797d8`)

**Фактический источник:** Windows-журнал `Вставленный текст(20261130-224004).txt`; `git status --short` пуст, `git pull --ff-only origin stage3` без изменений, точный `git rev-parse HEAD` указан выше; Python 3.12.10, pytest 9.2.0, AnyIO 4.16.0 и httpx2 2.16.2.

| Испытание | Фактический результат |
|---|---|
| Новые HTTP отмена/timeout + Qt UI (`pytest test_assets_api.py test_gallery_ui.py`) | **14/14 PASS, 6.51 с** |
| Локальные PySide6 HTTP | **9/9 PASS, 4.954 с** |
| PySide6 Qt gallery/UI | **5/5 PASS, 0.354 с** |
| Весь PySide6 suite | **34/34 PASS, 12.900 с**; повтор в полном Qt script **34/34 PASS, 13.348 с** |
| Qt runner guards | **9/9 PASS, 0.39 с** |
| Нативный Qt MainWindow E2E на изолированных SQLite, PostgreSQL17 и SILO/S3 | **3/3 PASS**, точный маркер `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED` |
| React runner safety | **4/4 PASS** и **10/10 PASS** |
| Chromium `assets.spec.ts`, SQLite/PG17/SILO-S3 | **1/1 PASS для каждого провайдера**, финальный `STAGE 3-I REACT THREE-PROVIDER ISOLATED BROWSER E2E PASSED` |
| Backend full regression | **310 passed / 22 skipped, 55.77 с** |

**Решение:** локальная клиентская отмена/тайм-ауты и повторная функциональная 3-provider GUI-регрессия на проверенном SHA — **ACCEPTED по имеющейся матрице**. В SQLite Chromium тесте возник временный Windows file lock, подтверждён успешный cleanup со второй попытки; ложного PASS при persistent lock нет.

**Что НЕ принято:** browser controlled-route отмена и PySide6 delayed-loopback доказывают client abort, но **не доказывают** серверную согласованность при реальном обрыве 128 MiB multipart POST, намеренном TCP RST в середине реального GET/PUT, отсутствие невидимых orphan stage objects на SILO и пределы времени/RSS/CPU в 4vCPU/8GiB. Следующие P0 — одноразовый реальный SQLite backend + TCP interruption до/после commit и SHA/reconciliation, затем PG17/SILO с proxy faults. P1 — S3 recovery/intent, SQL races/security и parallel 128 MiB на целевом железе. **Полный Stage 3-I остаётся OPEN.** GitHub Actions выключены по решению владельца, `master` не изменялся.

---

## Stage 3-I — актуальный план: cancel/timeout бинарного HTTP (01.12.2026)

**Новый код опубликован, Windows NOT RUN.** В PySide6 реализованы отдельный `TransferControl`, завершение активного socket, deadline, атомарный verified download и управление отменой в Gallery/ImageDialog. В React добавлены `AbortController` для загрузки и оригинала, кнопки отмены, deadline; серверный REST-контракт не изменялся. Подготовлены local delayed GET/POST, Qt и Chromium route-stall тесты (последний не доказывает настоящий TCP fault). **Ближайший P0:** Windows локальный набор + React/Qt 3 provider E2E + backend. **Далее:** реальный streaming TCP cancel до/после commit и reconciliation, S3 intent/recovery, PostgreSQL race/security, concurrent 128 MiB, ограниченный 4vCPU/8GiB/SSD и consolidated Stage3-I. Все ранее закрытые NFR-04/PG verified-GET и GUI E2E сохраняют только свой проверенный SHA. [Подробное ТЗ с матрицей и скриптами](stage3_transfer_cancellation.md). Запрещено переводить новый срез в PASS по наличию тестового кода.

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

## Stage 3-I — подтверждённый MIME query defect и исправление PySide6 URL

**Фактически выполненный Windows-прогон — `2026-11-30 21:22`, SHA `bfc13b687fb48b1060cf01d250748aa7d0880dd0` (журнал `Вставленный текст(20261130-212216).txt`):** диагностические unit-тесты runner **8/8 PASS** (дважды), HTTP PySide6 **4/4 PASS**, Qt локальные **4/4 PASS**, весь `frontend_2` **28/28 PASS**, отдельная backend регрессия **308 passed / 22 skipped (54.07s)**. Live PySide6 E2E на SQLite **FAIL**; PostgreSQL 17/SILO не запускались. Диагностика: `connected=True busy=False list=0 rows=0 project_matches=True workers=0 backend_asset_total=HTTP_422`, статус UI: `Ошибка проверки данных (422): Unsupported MIME type`. Фраза `backend_asset_total=HTTP_422` возникла при **GET списка** через клиент, а не доказывает отказ самого POST-запроса.

**Корневая причина подтверждена анализом исходного кода.** `frontend_2/app/api/assets.py::list_assets()` формировал параметры `q=` и `mime_type=` даже без выбранных фильтров; PostgreSQL/SQLite SQL AssetRepository и независимый SILO/S3 AssetRepository строго отвергают переданный пустой MIME фильтр с `422 INVALID_MIME_FILTER`. Поэтому первоначальная загрузка списка после подключения и refresh после загрузки могли завершаться HTTP422, независимо от действительного успеха PNG POST. Сервер правильно проверяет входные фильтры: **его контракт не ослаблялся**.

**Коммиты после журнала (изменения в `stage3`, ещё НЕ прогнаны на Windows):** PySide6 `list_assets()` больше не сериализует пустые необязательные `q` и `mime_type`; выбранный `image/png` и непустой UTF-8 поиск сериализуются как прежде. В `frontend_2/tests/test_assets_api.py` новый тест HTTP-запросов к локальному fake-server проверяет обе версии URL; в `backend/tests/unit/test_stage3_qt_provider_e2e_runner.py` новый тест проверяет отсутствие пустых параметров в генерируемом URL; в `backend/tests/integration/test_asset_api.py` новый реальный SQLite ASGI contract-тест доказывает, что **отсутствующий** MIME параметр работает для обоих эндпоинтов Asset-каталога, а **явно пустой `mime_type=`** по-прежнему отклоняется 422. Таким образом добавлено **2 новых теста в стандартную backend регрессию +1 тест в frontend_2**. Новые **прогнозные**, а не подтверждённые итоги: Qt runner **9/9**, весь PySide6 **29/29**, backend **310 passed / 22 skipped** при отсутствии других изменений. Испытание live Qt SQLite/PG17/SILO по-прежнему **OPEN** до получения полного Windows PASS-маркера для каждого провайдера.

**Открытые направления:** PySide6 3-provider E2E, настоящая отмена HTTP в GUI, глубокая S3 fault-injection, SQL concurrency и security, одновременные 128 МиБ, 4vCPU/8GiB/SSD, Stage3-I consolidated FULL matrix. Ранее принятые React Chromium E2E и функциональные PostgreSQL/SILO NFR-05 сохраняют статусы PASS. GitHub Actions отключены по решению владельца; `master` не менялся.

**Следующие действия:** проверить контракт на SQLite, затем Qt MainWindow только SQLite, потом PostgreSQL17 и реальный SILO. Если новые E2E дефекты проявятся, исправлять по диагностике и не переводить полный Stage3-I в PASS преждевременно. Затем продолжить отмены Qt/React HTTP, S3 faults, SQL race/EXPLAIN/security, concurrent 128MiB и итоговую Stage3-I матрицу.

---

## Stage 3-I PySide6 — фактический PNG upload gate FAIL, следующий Windows прогон диагностический

**Windows-испытания 30.11.2026 на точном SHA \`0c832b2345bf48820ba60f6ec20f38d30e9ebc7a\` (присланный журнал \`Вставленный текст(20261130-204951).txt\`):** \`git pull --ff-only\` прошёл; PySide6 runner safety **6/6 PASS за 0.38 с**, HTTP Asset transport **4/4 PASS**, локальный Qt Gallery/MainWindow **4/4 PASS**, полный набор \`frontend_2\` **28/28 PASS за 9.963 с**; независимая полная backend регрессия **306 passed / 22 skipped за 53.99 с**. Дочерний Qt теперь действительно импортировал \`frontend_2\`, а SQLite backend запущен на временной БД. Однако **сквозной PySide6 SQLite E2E FAIL** на этапе ожидания PNG после клика «Загрузить изображения»: \`AssertionError: PySide6 E2E: Qt gallery did not upload genuine PNG\`. Поэтому до PostgreSQL17 и SILO/S3 тест **не дошёл**. В логе нет результата HTTP upload или снимка состояния галереи: он **не позволяет установить**, произошёл ли сбой POST, потеря ответа QThread или ошибка обновления UI. Нет основания считать GUI-матрицу принятыми по успешно прошедшим unit или backend tests.

**Новая диагностическая реализация после этого журнала — коммит в \`stage3\`, НЕ ПРОВЕРЕНА на Windows:** изменён \`scripts/run_stage3_qt_gui_case.py\` и добавлен чистый \`scripts/stage3_qt_e2e_diagnostics.py\`. При неуспешной загрузке тест теперь показывает, совпадает ли выбранный проект, состояние \`_busy\`/\`_connected\`, число элементов GUI и \`_rows\`, число ещё активных QThread, ограниченный и очищенный от токенов текст статуса, а также **фактический total Asset** из API выбранного проекта на одноразовой тестовой БД. При явной ошибке UI возвращает FAIL сразу, без полного ожидания 35 секунд; при тайм-ауте печатает тот же диагностический снимок. Не изменяет рабочий HTTP-клиент, UI, базу данных или критерии PASS, не делает автоматических повторных POST. Два новых безопасных unit-теста проверяют редактирование секретов и однострочное ограничение длины диагностики. **Ожидается 8/8 runner units и 308 passed/22 skipped backend только если новый запуск пройдёт; не путать с последними реально измеренными 6/6 и 306/22.**

**Что означает новая диагностика:** \`backend_asset_total=1, list=0\` — HTTP запись, вероятно, состоялась, а проблема в UI-refresh/событиях; \`backend_asset_total=0\` и \`ui_status='Ошибка: …'\` — искать отказ HTTP/клиента; \`busy=True\` и ненулевые workers после тайм-аута — смотреть незавершённый QThread и сетевой тайм-аут. Это диагностические ориентиры, **не установленные причины**. Следующий шаг — повторить сначала **только SQLite**, приложить напечатанный диагностический снимок; лишь затем запускать полную матрицу PostgreSQL17/SILO и принимать Stage3-I. Функциональные React 3-provider и PostgreSQL/SILO NFR-05 остаются принятыми независимо. GitHub Actions отключены; \`master\` не менялся.

**Открытая работа:** по новому журналу определить, был ли HTTP Asset создан в SQLite; устранить доказанную причину, добавить тест под неё, после SQLite PASS выполнить PostgreSQL17/SILO live GUI; затем отмены/тайм-ауты HTTP в Qt/React, S3 fault-injection, SQL concurrency/security, параллельные 128 МиБ, 4vCPU/8GiB и единый Stage3-I acceptance script. Не менять статус на PASS до фактического прогона.

---

### Stage 3-I Qt cross-project link: обязательный JSON body исправлен

**Дополнительная профилактическая коррекция, НЕ проверенная Windows:** в новом Qt E2E вызов POST `/projects/{project_id}/assets/{asset_id}` для межпроектной связи теперь передаёт пустой JSON `{}`. REST endpoint объявляет обязательное тело `AssetLinkRequest` (его поле `display_name` необязательно); POST без тела потенциально получает HTTP 422 и прерывает ещё не пройденную часть теста. Уточнение внесено после фикса импортов. Ожидаемый backend count остаётся **306 passed / 22 skipped**, но до следующего Windows-прогона это только прогноз. Это не новое свидетельство PASS.

## Stage 3-I: PySide6 Windows tri-provider E2E — import bug fixed, rerun pending

**Реальный Windows-журнал с проверенной версией `a9f24e1f0bbb18c827d6a444199eaf88d4218e44` (30.11.2026):** `scripts/test_stage3_qt_three_providers.cmd` запущен. Guarded runner unit **5/5 PASS**, изолированные HTTP Asset tests **4/4 PASS**, Qt gallery/widget tests **4/4 PASS**, весь desktop PySide6 suite **28/28 PASS**, а отдельный `scripts/test_backend.cmd` **305 passed / 22 skipped за 66.97s**. Но реальный Qt E2E **FAILED TO START на первом провайдере SQLite**: после успешного запуска одноразового SQLite/Uvicorn, дочерний `python scripts/run_stage3_qt_gui_case.py` завершился `ModuleNotFoundError: No module named 'frontend_2'`. На PostgreSQL17 и SILO/S3 тестовая программа ещё **не переходила**. Это проблема sys.path дочернего runner, а не доказанная ошибка backend или Qt. Финальные Stage3-I Qt PASS-маркеры отсутствуют. Позитивная общая регрессия backend не означает E2E PASS.

**Исправлено и закоммичено в `stage3` после этого журнала, но Windows повторно ещё НЕ ПРОВЕРЕНО:** `run_stage3_qt_provider_e2e.py` запускает дочерний Qt через `python -m scripts.run_stage3_qt_gui_case` при `cwd=ROOT`, что сохраняет корень репозитория в Python import path; файл напрямую по абсолютному пути больше не исполняется. Добавлен отдельный новый unit-тест, который проверяет точную команду запуска и импортную доступность Qt-модуля из корня проекта, не обращаясь к Docker/Qt. Убраны хрупкие ожидания временной строки статуса после загрузок (её заменяет асинхронный refresh): сценарий проверяет актуальные элементы галереи, отсутствие дублирования Asset, а также реальный предупреждающий Qt MessageBox о повреждённом batch-файле. Новых тестовых результатов на исправленном SHA ещё нет. Теперь **ожидается 6/6 dedicated unit** и **306 passed / 22 skipped стандартного backend** только при успешном следующем Windows-прогоне — это ПРОГНОЗ, а не факт.

**Открыто:** повторный запуск PySide6 SQLite, PostgreSQL17 и SILO/S3 в Windows, затем отдельные HTTP cancel/timeout, глубокие S3 fault injection, SQL concurrency/security, одновременные 128 МиБ, целевой профиль 4 vCPU/8 ГБ и итоговый Stage3-I. React Chromium tri-provider ранее реально PASS. GitHub Actions отключены, не запускались; `master` не изменялся.

**Следующее действие:** выполнить строго повторный Windows-прогон исправленного runner с SQLite→PostgreSQL17→SILO; при наличии нового дефекта сообщить фазу/ошибку и исправить код. **Не считать PySide6 3-store E2E закрытым.** После него — реальная отмена HTTP в GUI, дополнительные fault-injection/S3 integrity, SQL race и resource stress, затем общая матрица Stage3-I.

---

## Следующий gate Stage 3-I — реальный PySide6 GUI E2E на SQLite, PostgreSQL17 и SILO

**Статус: РЕАЛИЗОВАНО В КОДЕ, Windows E2E ЕЩЁ НЕ ЗАПУСКАЛСЯ (30.11.2026).** В ветке `stage3` созданы `scripts/run_stage3_qt_provider_e2e.py`, `scripts/run_stage3_qt_gui_case.py`, `scripts/test_stage3_qt_three_providers.cmd`, `backend/tests/unit/test_stage3_qt_provider_e2e_runner.py` (5 новых защитных unit-тестов). Старые результаты React E2E SQLite/PG/SILO **PASS** и backend **300 passed / 22 skipped** на SHA `cf95c08e81a69385064b7de609e4d42b95a0da8c` остаются принятыми. После 5 новых unit тестов ожидается **305 passed / 22 skipped**, но это ПРОГНОЗ, не измеренный результат.

Новый .cmd сначала запускает `scripts/test_stage3_qt.cmd`, затем настоящие offscreen PySide6 MainWindow и QThread через HTTP на трёх **независимых временных хранилищах**: SQLite, PostgreSQL 17 Docker и SILO/S3 Docker. Для каждого запуска создаются случайный loopback порт, новый Uvicorn, временный токен, новая БД или уникальный S3 bucket/prefix, контейнеры только `--rm` без томов; до любой записи проверяются пустота и ожидаемый provider, после теста обязательно закрываются принадлежащие runner процессы/контейнеры и очищается временная директория. Действующие Compose/БД/S3 не используются. Не запускать GitHub Actions.

В UI проверяются настоящий клик загрузки PNG, WebP-preview с иконкой, ImageDialog/zoom/reset, потоковое скачивание оригинала и SHA-256, поиск, фильтры MIME, повторная привязка без дублирования, batch с испорченным файлом, HTTP 401 и отказ соединения с последующим восстановлением. Создание проектов и link/unlink выполняются реальным REST ApiClient, после чего галерея проверяет отображение межпроектной связи и сохранность оригинала: в ней самой кнопок link/unlink нет. Отключение UI при задержанном реальном HTTP-запросе проверяет подавление устаревшего callback и освобождение QThread, **не физическую отмену запроса**. Выбор файла/путь сохранения и модальное предупреждение подменяются только в Qt-диалогах для автоматизированного offscreen-прогона; backend и HTTP настоящие.

**Пока OPEN:** фактический Windows-прогон этого PySide6 сценария на всех трёх хранилищах, истинное прерывание HTTP upload/download, полная Stage3-I матрица, расширенные S3 faults, SQL concurrency/security, параллельные 128 МиБ и целевой хост 4 vCPU/8 ГБ. Не считать новый код автоматически PASS.

**Последовательность:** выполнить трёхпровайдерный Qt тест; сохранить исходный SHA, 5 unit результатов и полный backend; при сбое исправить и повторить. После успешной приёмки продолжить настоящий cancel/timeout для Qt/React, расширенный S3 fault injection, конкуренцию PostgreSQL, стресс больших файлов и единую матрицу Stage3-I.

---

## Stage 3-I React tri-provider E2E — ACCEPTED Windows, PySide6 и итоговая матрица OPEN (30.11.2026)

Новый пользовательский Windows-журнал на `cf95c08e81a69385064b7de609e4d42b95a0da8c` подтвердил: `scripts/test_stage3_react_three_providers.cmd` **PASS**, новый provider runner **4/4 unit PASS**, изолированный React SQLite runner **10/10 unit PASS**, один Chromium `assets.spec.ts` **PASS для каждого** SQLite, PostgreSQL17 и настоящего SILO/S3 (Playwright 1.6/1.5/1.5 секунды), общий финальный маркер `STAGE 3-I REACT THREE-PROVIDER ISOLATED BROWSER E2E PASSED`; backend **300 passed / 22 skipped (17.68s)**. Временный SQLite лок Windows освобождён на второй попытке cleanup, а все провайдерные тесты выдали финальные PASS-маркеры с обязательной очисткой. Считать закрытым React browser gallery E2E для трёх провайдеров, но не полный Stage 3-I.

**Актуальный ближайший план:** (1) PySide6 GUI + его реальный HTTP Asset client — три изолированных хранилища с полным create/upload/list/search/preview/original SHA/link/unlink; (2) проверка UI отмены загрузки/скачивания и сетевых ошибок/тайм-аутов React и Qt; (3) дополнительные S3 fault injection по фазам, orphan/index/corruption; (4) SQL concurrency/dedup и security-матрица; (5) параллельные 128 МиБ, temp space/handles и 4 vCPU/8 ГБ; (6) Stage 3-I единая регрессия Stage 1/2/3 + очистка. Не повторять уже принятую React tri-provider галерею при отсутствии изменений. Старые отметки `NOT RUN` в истории документа относятся к версии до `cf95c08` и не являются текущим статусом. GitHub Actions не запускать.

---

## Stage 3-I initial React E2E tri-provider code published, Windows execution OPEN

After verified PostgreSQL 128MiB RAM optimization, added `scripts/run_stage3_react_provider_e2e.py` + `scripts/test_stage3_react_three_providers.cmd` to exercise the **same actual Playwright `assets.spec.ts`** on **SQLite (existing runner), real disposable PostgreSQL17, real disposable SILO**. Includes four unit safety checks; two new providers validated before browser against direct HTTP and Vite proxy, correct mode/provider/empty catalog, and S3 exact ephemeral bucket/prefix. Vite and Uvicorn have random 127.0.0.1 ports and new credentials, Docker uses disposable --rm/no volume, and cleanup is mandatory. **Code committed NOT RUN Windows**; full backend regression expected 300 passed/22 skipped if clean, not yet observed. Next: run tri-provider React cmd, inspect Playwright UI and S3/PG data safety, fix any failures; then implement equivalent native PySide6 real-provider gallery and cancellation/error matrix. Remaining S3 deep fault injection, SQL/security stress, target 4vCPU/8GiB and Stage3-I all-up gate remain OPEN. Actions off.

---

## Stage 3-H completed observed gate — PG 128MiB verified streaming RSS optimization Windows PASS (30.11.2026)

**Observed latest tested SHA `bc281fede0b094d8714840b52fd09f1994dfb997`:** PostgreSQL 4MiB smoke and 128MiB full HTTP upload/GET SHA/+1 HTTP413/unchanged SQL counts PASS; independent real PostgreSQL 5/5 integration PASS twice (including BLOB corruption 503, temp disk ENOSPC 507 and no legacy whole-BYTEA GET). New full 128MiB PG HTTP GET **1.897s, 67.48MiB/s**; upload 9.440s. Peak Uvicorn WS after GET **365.26MiB**, down from prior **1115.27MiB** (−750.01MiB, −67.25%) measured on same Windows host. Current GET added no new *lifetime peak* after the 365.26MiB pre-GET high-water; do not claim zero allocations. PG Docker current 171.8MiB, not container peak; DB 141.11MiB. SILO independent live 6/6 tests PASS and backend total **296 passed / 22 skipped**. Conclude PG single-client memory issue is mitigated, not that resource stress/full Stage3-H are finished.

**Next: Stage 3-G/I UI three-provider end-to-end**: isolated React Chromium Asset UI and PySide6 gallery/transport on fresh SQLite/PostgreSQL17/real SILO, independent app services, full create/upload/preview/search/download/SHA/membership/dedup/error/cancel flows. Existing React browser E2E only isolated SQLite; PySide6 offscreen UI and local HTTP transport are not combined as three-store E2E. Follow this with actual server-side network interruptions, deeper S3 fault injection, SQL race/EXPLAIN, concurrent 128MiB + temp disk/handles + target 4vCPU/8GiB/SSD, then Stage3-I all-regression matrix. GitHub Actions remain off.

---

## Stage 3-H: PostgreSQL 128MiB high RSS observed; bounded-SQL-chunk GET implemented

Windows 2026-11-30, tested SHA 106c9c8965ec64ba999d211f307b15a9b3b34020: both PostgreSQL17 and real SILO/S3 passed 4MiB smoke and full exact 128MiB (134217728 bytes) RGB TIFF upload HTTP 201, +1 byte rejected HTTP 413, SHA256 verified upon full GET, one Asset and no additional SQL rows/S3 records or blobs after rejection. Original SHA c21d9549d5f8949cd7dca0f40f7a63f87fe3b8cef18b71da9f9ecd08a2a2281d. PG atomic rollback suite 4/4 PASS and real SILO integration 6/6 PASS including client-injected GET/PUT EndpointConnectionError and restart/recovery; NOT physical interruption of a 128MiB transfer. Full backend regression 296 passed / 21 skipped in 17.45s. Host Windows 11, 24 logical CPUs; standard 4vCPU/8GiB/SSD not evidenced.

Actual 128MiB measurements: PG upload 9.535s, uvicorn process peak WS after POST 346.86MiB, before GET 364.23MiB, after GET 1115.27MiB (new lifetime high-water +751.05MiB), end WS 603.26MiB, CPU total 8.766s, DB 141.11MiB, provider Docker one-time snapshot 173.3MiB. SILO upload 3.471s, uvicorn peak after POST 254.66MiB, before GET 254.66MiB, after GET 341.24MiB (+86.58MiB), end WS 84.74MiB, CPU total 1.703s, data 128.22MiB, provider Docker one-time snapshot 223MiB. Docker memory metrics are current snapshots, NOT container peaks. Lifetime peak delta is not a direct allocation count.

Interpretation: NFR-05 functional 128MiB cap, 413, immutable SHA and no mutation PASS on observed Windows host for PG/SILO, but PostgreSQL original GET at ~1.09GiB for a single 128MiB object is a resource/scalability warning; this did NOT breach a separately specified numerical RSS limit, as none exists. Multi-client and constrained-resource acceptance remains OPEN.

POST-LOG UPDATE COMMITTED IN stage3, NOT RUN Windows: verified PG BYTEA original GET now uses up-to-1MiB SQL substring(data FROM offset FOR length) reads on one connection into an owned SpooledTemporaryFile (1MiB RAM, then disk). Entire size and SHA checked before HTTP 200, 503 for corrupt BLOB, 507 for temp ENOSPC, source closed on completion or ASGI cancellation. SQLite verified streaming preserved, S3 legacy GET unchanged. One new guarded real PostgreSQL integration case tests full-BYTEA old-read avoidance, valid bytes, corrupt original 503, temp disk 507 and cleanup; expected PG dedicated test selection 5 versus previously 4. Full backend regression would become 296 passed / 22 skipped only if new test is skipped without PG opt-in and all other tests pass. These are predictions, NOT observed results. SQL substring can repeatedly detoast on PG server, so lower uvicorn RSS might cost extra PG CPU/I/O and slower GET. No new performance claim until 128MiB Windows rerun.

Remain OPEN: real large-transfer TCP outages, parallel 128MiB GET/POST, temp-disk/handle metrics, constrained 4vCPU/8GiB, multi-provider UI E2E and full Stage3-I. GitHub Actions disabled by user; master unchanged.

Next validation: run the existing disposable PG 4MiB smoke, PG --full 128MiB re-measurement, full backend regression and SILO acceptance. Compare peak WS, CPU, duration, DB resource usage; retain Stage3-H resource gate OPEN until measured. Next projects: real React/PySide6 3-provider E2E, S3 faults/SQL concurrency/security, 4vCPU/8GiB, Stage3-I matrix.

---

## Stage 3-H — NFR-05 PostgreSQL17 + SILO/S3 128MiB runners CODE READY, Windows gate NOT RUN (30.11.2026)

**Stage 3-H source updated only in `stage3`:** dedicated `scripts/run_stage3_h_postgres_large.py` + `scripts/test_stage3_h_postgres_large.cmd` and `scripts/run_stage3_h_s3_large.py` + `scripts/test_stage3_h_s3_large.cmd`. Each defaults to isolated 4MiB and requires explicit `--full` for a real **128MiB uncompressed RGB TIFF**. Reuses bounded 1MiB multipart and original GET SHA flow from previously Windows-accepted SQLite NFR-05. Each creates a brand-new `--rm` PostgreSQL17 or pgsty/SILO container on 127.0.0.1 dynamic port, a unique dedicated DB or S3 bucket/prefix, and independent uvicorn; verifies the storage is empty before any payload and cleans only its owned resources. Does not call developer Compose, alter work databases, use user images or GitHub Actions. These new tests are **NOT RUN Windows**; prior PostgreSQL/SILO 1000-Asset NFR-04 Windows PASS remains accepted independently.

**PostgreSQL17 NFR-05 gates:** HTTP 201 for exactly 128MiB; recorded asset SHA, dimensions and immutable download SHA; explicit 413 `IMAGE_TOO_LARGE` for 128MiB+1; read-only direct SQL counts `assets/asset_blobs/asset_previews/project_assets/audit_events` stable before/after rejected upload; complete catalogue exactly one asset; actual uvicorn peak Working Set and CPU before POST/after POST/before GET/after GET; one-shot Docker stats/database footprint; backend healthy; process/container/temp cleanup required to print full PASS. A separate **`scripts/test_stage3_postgres.cmd`** is invoked by the CMD as an independent disposable PG test suite, including `test_postgres_stage3_atomic_asset_rollback` (injected audit failure rollback of Asset/BLOB/preview/link). **HTTP 413 no-mutation is not a substitute for true SQL transactional rollback; both are checked separately.**

**SILO/S3 NFR-05 gates:** exact 128MiB HTTP 201, SHA-verified original, real separate WebP thumbnail, 128MiB+1 HTTP413, unchanged S3 records/blobs and one Asset, backend CPU/RSS, one-shot Docker stats/footprint and owned-resource cleanup. Its CMD subsequently invokes **`scripts/test_stage3_minio.cmd`** with a second fresh live SILO. Two new live S3 tests simulate `EndpointConnectionError` on original GET (expected 503 integrity error, later successful GET with matching SHA) and original PUT (expected 503 write-uncertain, same process fail-closed, restart/replay and safe retry). They patch the S3 client while a **real SILO server** is used; these are NOT real TCP disruptions during 128MiB PUT/GET. Transport faults injected at every writing phase, true network outages and 128MiB parallel load are still OPEN.

**New test file counts, not results:** PostgreSQL runner 5 unit cases; S3 runner 3 unit cases; live SILO accepted suite +2 opt-in integration cases. Assuming no other test changes, full backend should become **296 passed / 21 skipped** if green, but this is **not measured** and tests of real SILO are skipped unless invoked through its guarded disposable acceptance runner. Run separate smoke per provider then explicit full with ample host/Docker disk, and full backend; require exact SHA and PASS markers before claiming new sub-gates. Next: GUI E2E three providers, remaining S3 fault matrix, security/SQL concurrency, constrained resources and 3-I full test matrix.

---

## Stage 3-H — real PG17 + SILO 1000-Asset NFR-04 Windows PASS; move to NFR-05 / provider faults (30.11.2026)

**Windows tested SHA `5a823747e70ca07fc958e5deaaa5144b2dda0cfd`:** isolated 5-Asset PostgreSQL smoke PASS p95 **16.818ms**, 5-Asset real SILO smoke PASS p95 **12.670ms**, both 8/8 provider unit tests PASS. Explicit full PostgreSQL17 **1000/1000** unique real 1MiB PNGs + pagination + 2 original SHA/preview checks, 5 warmups, 30 first-page GETs (50/page): p50 **18.299ms**, p95 **20.329ms**, max **20.456ms**; uvicorn peak WS **105.58MiB**, CPU **22.391s**, 65.689s wall, DB **1065.09MiB**. Explicit full SILO/S3 same 1000/1000 and integrity: p50 **12.746ms**, p95 **13.956ms**, max **14.014ms**; uvicorn peak WS **97.50MiB**, CPU **31.875s**, 115.506s wall, data **1074.95MiB**. Both meet NFR-04 observed-host p95 cap 2s. Complete backend **287 passed/19 skipped**. Docker provider memory is only current snapshot PG **227MiB**, SILO **371.7MiB** — not container peak; observed host 24 logical CPUs rather than specified 4vCPU/8GiB/SSD. Source and temporary data removed by runner; no production storage touched.

**Mark 3-H NFR-04 per-provider completed on observed Windows host:** SQLite accepted previously, PG17 and real SILO newly accepted. Keep **whole Stage 3-H OPEN** for provider-specific **NFR-05 exact 128MiB +1 HTTP413, SHA, GET memory/perf** (SQLite has earlier evidence; PG/S3 still need separate tests), provider fault-injection and restart while under stress, concurrent large downloads and temp-disk/handle budgeting, constrained hardware, Stage 3-I full React/PySide6/three-provider matrix. No premature overall ACCEPTED. Separate course 2.8-E own topic was confirmed with teacher by project owner, so mark that portion CLOSED; public Git/LMS open, no GitHub Actions.

---

## Stage3-H PG17/SILO benchmark status — Windows runner typo fixed, benchmark pending

Tested Windows SHA `4b11c6b8182aa967135c68e4cbbd5f6a9ceac0dd`: new benchmark runner unit tests **6/6 PASS**, backend **285 passed/19 skipped**, but BOTH provider smoke and full commands **did not start**. Cause: both .cmd files invoked missing `scripts/run_stage3_provider_load.py` instead of actual `scripts/run_stage3_h_provider_load.py`. No actual DB/container/image work, load latency, SHA-verified PNG run or p95 was performed by these four invocations. Keep PG17/SILO NFR-04 **OPEN**; functional provider parity accepted earlier and unaffected.

Fixed entrypoints in both wrappers with early file-existence checks and two new parameterized unit cases; new code **NOT RUN Windows**. Predict 8 runner tests and 287 backend passed/19 skipped if green; do not claim success yet. Gate: run PG17 5-Asset smoke + real SILO 5-Asset smoke first, check cleanup; then explicit `--full` 1000 Assets each. Requirements remain p95 first-page of 50 Assets <= 2000ms with >=30 measurements, source/preview SHA, pages and resource counters on observed host; target 4vCPU/8GiB hardware, provider NFR-05 and Stage3-I remain OPEN. No GitHub Actions.

---

## Stage 3-H current handoff — real PostgreSQL17 / SILO NFR-04 1000-Asset runner implemented, Windows validation OPEN

Functional parity SQL/S3 passed on Windows at `dbb3641`, and Git HTTPS credentials were repaired successfully on `prodis` (independent `git ls-remote` and `pull --ff-only` returned without errors). **New benchmark code on `stage3`, NOT RUN Windows:** two isolated Docker provider runners using identical `run_stage3_load.run_load` genuine PNG 1MiB+ dataset + SHA, catalogue completeness, 5 warmups and >=30 first-page 50-Asset latency samples. Acceptance threshold remains NFR-04 first-page **p95 ≤ 2.0 s**. Default safe 5-Asset smoke; full load requires explicit `--full` and >=1000 actual unique Assets. Each provider is an ephemeral Docker `--rm` container (PG17 or SILO) and separate Uvicorn, loopback-only random ports and unique token/DB or bucket/prefix; starting if nonempty or mismatched storage fails closed. No Compose, existing containers, named volumes, working database or bucket touched. Six unit tests verify size/opt-in/empty provider/S3 identity/loopback and Docker guard; tests NOT RUN Windows. Backend process CPU/RSS is measured; Docker provider only current snapshot, not peak. CSV is not created.

**Acceptance sequence:** (1) 5-Asset PostgreSQL smoke and 5-Asset SILO smoke; (2) explicit 1000-Asset PG and SILO NFR-04 full runs on enough disk; (3) 128MiB NFR-05 original limit/resources by provider, real backend S3 interruption/DB rollback faults and storage integrity; (4) 4vCPU/8GiB/SSD and full Stage3-I Qt/React 3-store matrix. No false NFR pass claims until each Windows log is supplied. The local backend full regression count should increase from 279 to 285 if all new 6 unit tests pass; **not verified**. Existing SQLite Stage3-H acceptance stays valid. GitHub Actions remain disabled.

---

## Stage 3 latest — REAL PostgreSQL17 and SILO functional parity sub-gates verified (30.11.2026)

**Windows log tested `dbb3641307a93513ef18de0549bec50012547c71`:** SQLite + fake S3 REST **2/2 passed**, isolated PostgreSQL 17 Asset acceptance **4/4 passed (9 deselected)**, isolated SILO runner **4/4 passed**, real SILO Asset acceptance **4/4 passed**, container cleanup observed. SILO checks include restart, unknown-write recovery and 503, absent original integrity 503, and full Asset REST parity. The uploaded text does not include the top-level `STAGE 3 ASSET REST FOUR-PROVIDER PARITY PASSED` line; do not claim that specific marker was printed. Sub-gates are nevertheless documented as PASS. **Do not equate these functional tests with Stage3-H PG/S3 load/performance NFR or full Stage3-I**.

GitHub connector independently confirms `VorotilovRoman/Dataset_manager` exists as a **private** repository with current user pull/push access. Local `git pull` saying `Repository not found` is an independent *local Git credential/permission/remote-rewrite* issue, NOT repository nonexistence; compare local SHA against independently fetched remote head. Next operational step: inspect `git remote -v`, `gh auth status -h github.com`, `git config --show-origin --get-all credential.helper`, and establish a valid GitHub login for local Git. GitHub Actions stay off.

Remaining development: provider-specific load/128MiB and p95/RSS/CPU, constrained hardware, S3 fault/restore under load and Stage3-I React/PySide6 live matrix.

---

## Stage 3-H CURRENT — SQLite live TCP fault/concurrent GET accepted Windows; next PostgreSQL 17 and real S3 (30.11.2026)

**Accepted on SHA `ec7d3edef74d2577373f09200c40aeed6c52ffa5`:** `test_stage3_h_http_faults.cmd` 4/4 unit and 4MiB smoke PASS (3 client TCP closes / 4 simultaneous verified SHA GETs / recovery PASS, 111.12MiB peak Working Set), `--full` also 4/4 unit and 16MiB live-socket PASS (6 closes / 8 simultaneous verified SHA GETs / recovery PASS, 156.25MiB peak). In both: 1 immutable Asset, no residual named temp files, backend alive. Full backend 279 passed / 19 skipped. These are REAL client socket close checks, **not definitive evidence of ASGI-side cancellation nor open anonymous handle counts**. The final user log shows a second smoke invocation only up to its startup line; no conclusion can be drawn about that last run. Earlier accepted results stand. `git pull` reports `Repository not found`; local tested HEAD matched the published commit but automatic remote sync remains BROKEN.

**SQLite sub-gates now evidenced:** NFR-04 1000 real Asset catalogue p95 < 2s on measured Windows host; NFR-05 exact 128MiB file size/+1 413 and SHA intact; POST preview optimization; bounded Python-memory verified `sqlite3.blobopen` GET with tempfile spool; simulated ASGI cancellation/cleanup; injected ENOSPC HTTP 507 and 4-reader parity; now real client TCP close and 4/8 concurrent HTTP SHA/availability/recovery. These do not certify constrained 4vCPU/8GiB/SSD resources or concurrent 128MiB transfers. Stage 3-H overall still OPEN.

**Next provider-focused acceptance:** existing `scripts/test_stage3_parity.cmd` covers identical Asset REST scenario (SQLite + fake S3) plus disposable real PostgreSQL17 and real S3-compatible SILO containers. Run it on Windows with Docker Desktop if image availability permits; it uses random 127.0.0.1 ports, no named volumes, no existing databases/buckets/Compose. This is an initial correctness/parity gate, **not** by itself a PG/S3 1000-Asset NFR or memory test. Then profile each real provider under explicitly isolated real uploads and source integrity, including S3 failures/restarts/orphans. Record hardware, measured p50/p95, CPU/RSS, bucket/DB usage and cleanup; do not treat skipped PostgreSQL/S3 tests in ordinary backend regression as proof. Keep 3-I full Windows React + Qt live 3-provider matrix OPEN. GitHub Actions off.

---

## Stage 3-H current handoff — Windows ENOSPC/parallel reader PASS; live TCP abort/concurrent HTTP probe next

**Latest Windows evidence on `49957165e1008924391e6337fc33dafe89c12851`**: 16 Asset API integration tests PASS, including temp-spool disk-full 507 (spool allocation and write) and four concurrent SQLite BLOB reads, 5 large-upload runner unit tests PASS, 4MiB isolated HTTP smoke PASS and complete backend **275 passed / 19 skipped**. The 128MiB boundary was **not rerun in this log** (accepted on earlier Windows evidence). The `git pull` repository-not-found message is a credential/remote access problem; local HEAD identifies exactly what was tested but not a successful fetch. SQLite Stage3-H fault-injection and concurrent reader sub-gates accepted on this Windows host; **Stage 3-H overall OPEN**.

**New implementation (NOT RUN Windows):** independent `scripts/run_stage3_http_faults.py` with `scripts/test_stage3_h_http_faults.cmd`. Real 127.0.0.1 Uvicorn + fresh temporary SQLite and random port/token. Default 4MiB original, 3 TCP closes after partial body, 4 concurrent GET sockets, checks SHA/length for all and subsequent recovery GET, single Asset, and checks for named backend-temp files. Explicit `--full` increases to 16MiB, 6 closes and 8 concurrent GETs; never uses a developer's running server or database. Four unit tests cover profile opt-in, socket closure and digest checks. **Expected 279 backend passed / 19 skipped only after Windows confirmation.** Real socket-close detection at server-side ASGI cancellation depends on timing; test does not prove an orphan-handle-free system, measure temp-disk and OS handles separately for that. Avoid altering DB schema, SQL/S3 parity or disabled Actions.

**Next after this gate:** staged parallel 128MiB GET with disk capacity/handle profiling, fault injection on active server, PostgreSQL 17 and real S3/SILO parity/load, constrained 4vCPU/8GiB acceptance, remaining Stage3-G Qt live workflows, then Stage3-I full matrix.

---

## Stage 3-H current — cancellation/128MiB SQLite Windows PASS; ENOSPC and concurrent-reader tests pending Windows

**Observed on local SHA `b5ea67fb5b10f9e78ee9863a0f5b3f0b2cd8ddf9`:** verified SQLite download + simulated cancellation API integration **13/13 PASS**, 4MiB smoke and exact 128MiB boundary original/thumbnail/SHA **PASS**, 5/5 runner units PASS; complete backend **272 passed, 19 skipped**. 128MiB uvicorn peak Working Set after POST **470.21MiB**, after GET **470.21MiB**, GET added **0.0MiB to previous lifetime peak**, current after GET **344.59MiB**, baseline **81.45MiB**. This means cancellation wrapper was exercised and no new high-water mark at GET; it is NOT a claim of zero RAM allocation or evidence of production TCP interruption handling on real sockets. Legacy `git pull` repository-not-found credential issue separate from identical tested local SHA.

**Implemented next (NOT RUN Windows):** `SQLAssetRepository.open_verified_sqlite_original` now classifies temp-spool ENOSPC/EDQUOT/Windows disk-full as HTTP 507 `TEMP_STORAGE_FULL`, other temporary I/O errors as HTTP 503 `TEMP_STORAGE_UNAVAILABLE`; preserves 503 `ASSET_INTEGRITY_ERROR` for genuinely damaged/missing database BLOB. It cleans up temporary files on allocation/write/seek failure before HTTP 200 and does not modify original Asset. Three new tests check both disk-full creation/write failures and four simultaneous verified reads of same source (distinct correctly closed spool objects), plus normal HTTP GET. Test uses injected failures in fresh temporary SQLite, not working storage. Expected backend **275 passed/19 skipped** and 16 asset HTTP tests if all new cases pass; this is a predicted count only, pending Windows. Route OpenAPI response list extended with 507. No migrations, PG/S3 changes, or Actions.

**Next risks (OPEN):** real network disconnect/cancellation with uvicorn and client-side socket close, parallel HTTP GET and bounded temp-disk capacity per concurrent request, actual PG17/S3/SILO parity/performance, security and corruption/fault recovery, standard 4vCPU/8GiB/SSD NFR, then Stage3-I. Until tested, do not claim Stage3-H fully accepted.

---

## Stage 3-H current handoff — verified SQLite GET Windows PASS, cancelled GET cleanup awaiting verification

**Windows run at `40ff648c465917e3ce5ebf83bf2bed39bf271466`:** `test_asset_api.py` **10/10 PASS**, large-file runner **5/5 PASS**, 4MiB smoke and 128MiB full TIFF exact-size/+1 HTTP 413/unchanged SHA **PASS**; full backend **269 passed, 19 skipped**. For 128MiB original, actual uvicorn peak Working Set **470.72MiB after POST and 470.72MiB after GET**, pre-GET high-water **470.72MiB**, GET added **0.0MiB to process lifetime peak**, current working set after GET **344.67MiB**. Old full-BLOB HTTP GET high-water was **599.82MiB**: **129.10MiB lower peak (21.5%)** with verified SQLite `blobopen` + disk spool. This 0.0MiB is *high-water difference*, not an isolated RAM allocation measurement. No claim for standard 4vCPU/8GiB host, concurrent load, PG17/S3 or end-to-end streaming without temp disk.

**New implemented Stage 3-H fault-resilience slice (NOT RUN on Windows):** verified SQLite streaming response class explicitly closes the temp spool on completion or ASGI cancellation (including before the first generator chunk). Three new ASGI-level test instances check normal completion, abort at response headers, abort on body send. No schema change or PG17/S3 change; expect backend **272 passed/19 skipped only if full regression succeeds**. Verify GET checksum/length and no leaked tempfile on interrupted transfer, followed by 128MiB resource test; later real socket disconnect/parallel transfers and temp-space exhaustion tests are still required. PostgreSQL/S3 performance, backend security/fault injection and Stage 3-I full matrix remain OPEN.

---

## Stage 3-H — EXIF test fixed Windows, SQLite verified GET streaming slice pending Windows (30.11.2026)

**Latest observed Windows SHA `30da85b`:** `test_image_inspection.py` **27/27 PASS**; full backend **266 passed/19 skipped**. This accepts the RGB-preview regression correction and retains prior NFR-05 upload-boundary acceptance. The 128MiB pre-GET optimization profile previously showed HTTP POST peak **470.49MiB**, after GET-phase peak **599.82MiB**; that second snapshot also included the +1-byte rejection step, so it was not a perfectly isolated GET measurement.

**Implemented next (NOT RUN Windows):** SQLite-specific `sqlite3.blobopen` incremental BLOB read, verified 1MiB-chunk tempfile spool and SHA/size check before HTTP 200; SQLite only uses `StreamingResponse` with Content-Length. Roll-to-disk avoids a whole-large-original `bytes` in Python during GET but uses additional temp space and disk I/O. Three new SQLite real HTTP tests: streamed equality, corrupted equal-length BLOB 503 before headers, missing BLOB 503; legacy PostgreSQL and S3 paths remain unchanged. Load runner now records peak RSS directly before GET, then GET-only incremental peak. These changes are not benchmarked yet: no RSS improvement or full regression PASS claim until Windows run. The effective full test count is expected to increase from 266 to 269, subject to actual test results.

**Next after SQLite evidence:** measure 4/16/64/128MiB actual peak GET delta, inspect PostgreSQL bytea incremental access options and S3 object streaming with abort/cancellation integrity guarantees; do not silently alter the provider contract, schema or read-after-write behavior. Stage3-H security/fault and PG17/S3 acceptance plus Stage3-I remain OPEN.

---

## Stage 3-H Windows preview memory results and test-fix handoff (30.11.2026)

**Measured on SHA `16f136692fadc6fa05606522dd7674dbb661c233`:** actual uvicorn peak during POST for TIFF 4/16/64/128MiB respectively **106.56 / 134.66 / 278.51 / 470.49MiB**; baseline-to-peak changes **+24.85 / +53.18 / +197.00 / +389.20MiB**. Previous 128MiB POST peak **596.98MiB**; optimization improved by **126.49MiB (~21.2%)**. GET of 128MiB still increases lifetime peak to **599.82MiB**. All four size tests passed file-limit+1 rejection, one-Asset, original SHA, with each case isolated. **NFR-05 file size/correctness accepted for SQLite on observed host; bounded-memory SQL upload/download and multi-provider load remain OPEN.** 4vCPU/8GB/SSD standard fixture not checked.

**Regression test issue:** new test `test_large_rgb_tiff_resizes_before_exif_copy_and_preserves_source` failed: monkeypatch of shared PIL.ImageOps captured internal full-resolution calls in addition to application's 128×43 preview call. Windows showed **26 passed/1 failed** in image inspection, **265 passed/1 failed/19 skipped** backend. Corrected test isolates `thumbnail_module.ImageOps` binding; unchanged production preview path. **Corrective commit NOT RUN Windows yet; DO NOT mark backend green.** Run `.\\.venv\\Scripts\\python.exe -m pytest backend\\tests\\unit\\test_image_inspection.py -v` followed by `.\\scripts\\test_backend.cmd`. Resource focus: SQL repository `read_original` reads full BLOB and routes construct byte Response; review provider-aware incremental GET/SHA on SQLite/PG without weakening corruption verification or SQL/S3 parity. 3-H security/fault and 3-I open.

---

## Stage3-H CURRENT — Windows 128MiB file gate and 4MiB smoke accepted; memory tuning in progress (30.11.2026)

**New evidence on `31cf89c1e573074ef54208ef0b62978b6660d824`:** large-upload unit **5/5 PASS**, 4MiB isolated SQLite smoke **PASS** including 413 on 4MiB+1, original SHA and one catalog Asset; 128MiB full exact-boundary TIFF **PASS**, 413 on 128MiB+1 and immutable source verified; full backend **263 passed, 19 skipped**. Baseline→peak uvicorn process WS: **81.55→109.64MiB** (+28.10) for 4MiB, **81.58→596.98MiB** (+515.40) for 128MiB, after POST WS 342.26MiB, after GET 343.52MiB, peak after GET 599.53MiB. The roughly 4x peak-to-input ratio at 128MiB motivates tuning but does not prove a leak. NFR-05 original cap and data integrity are observed PASS on this 24-logical-CPU Windows host; stream-safe bounded backend RAM and PG/S3 parity **remain OPEN**.

**New implementation, NOT RUN Windows:** fast thumbnail path for large 8-bit RGB images: reduce first, then apply EXIF transpose at thumbnail resolution; no unnecessary full-size `convert('RGB')`. Other modes (16-bit TIFF, palette, alpha) and small RGB retain existing path. Three deterministic regression tests for transform input dimension, EXIF-6 orientation/preview parity, immutable input and small-image behavior. No database schema changes. The load runner now accepts an explicitly opt-in intermediate resource probe: `--profile --size-mib 64` (1..127 MiB permitted with profile; >16 requires profile; `--full` always 128MiB). Distinct isolated process/SQLite for each run, p95 NFR-04 unchanged. **No Windows memory measurements exist for this optimization yet.**

**Next acceptance:** run existing 5 dedicated tests and full backend regression, then collect separate 4MiB, 16MiB, 64MiB and 128MiB runs with identical seed and physical Windows host; use `backend_resources.baseline_working_set_mib`, `peak_rss_added_during_upload_mib` and `peak_rss_mib_after_upload`, compare with above before values. The 128MiB run is heavier (~600MiB on pre-optimization code), verify free resources. If optimized peak remains high, profile the SQL `source.read()` path, preview EXIF/decoder and HTTP/SQL BLOB serialization as independent stages before changing SQL transactions. Must preserve sha/dedup/read-after-write, 16bit depth, EXIF and SQL/S3 consistency. No default CSV export. PostgreSQL17, S3 and fault/security tests, Stage3-I full acceptance still OPEN.

---

## Stage 3-H current handoff — 128MiB SQLite NFR-05 binary integrity PASS; smoke limit bug corrected (Windows 30.11.2026)

**Windows evidence on `125a54efcc1c771edd0fa4db6d10d7d0712e114c`:** four large-upload runner tests PASS and full 128MiB uncompressed RGB TIFF success, SHA/size/original byte equivalence, exactly 128MiB+1 byte returned **413 IMAGE_TOO_LARGE**, one stored Asset only. Measured uvicorn PID 29472 peak Working Set **597.11MiB after valid POST; 600.13MiB after GET**, upload wall 1.103s, isolated SQLite 128.38MiB, CPU 1.0s. Backend **262 passed, 19 skipped**. Despite exact boundary success, original 4MiB smoke failed only because it retained default **128MiB server cap**; 4MiB+1 is below 128MiB. The runner now explicitly configures `MAX_UPLOAD_BYTES` to test file size (4MiB smoke or 128MiB full), adds a real HTTP regression at 1MiB+1, and records baseline/peak-delta RSS; these new changes **NOT RUN Windows**. Expected standalone suite now 5 tests. Never claim the previous smoke passed.

**NFR-05 work not fully closed:** 128MiB means configurable original-file limit, not an RSS ceiling. ~600MiB actual peak working set is a real resource-pressure observation. SQL source upload `source.read()` materializes entire BLOB and GET returns materialized bytes, although the test client sends/receives chunks; request middleware and inspector use bounded spool files. Pillow decode/preview and SQL driver/Response likely add buffers, but exact per-stage allocations are not measured. Planned actions: (1) measure baseline and peak deltas at 4/16/64/128MiB, (2) review/optimize preview decode-first/resize policies with 16-bit/EXIF pixel-fidelity regression, (3) refactor provider-specific SQL BLOB write/read using bounded buffers without compromising transactionality, SHA/size, idempotency, or PG compatibility, (4) rerun 128MiB regression with resource evidence on specified 4 vCPU/8GiB/SSD. Do not change storage schema 0001/0002 in place or claim SQL provider fully stream-safe. PostgreSQL17, real S3/SILO, negative/fault tests, Qt live 3-store gate and Stage3-I remain OPEN.

---

## Stage3-H current acceptance — SQLite p95 and uvicorn resource counters confirmed Windows (30.11.2026)

**Windows result `eab74ae38168e1e64c17bed31960b6ec18a17e53`:** 10 dedicated runner tests PASS, 1000 genuine 1MiB SQLite Asset upload + all pages + SHA/WebP PASS; first page 50, 5 warmups, 30 samples **p50=13.449ms p95=16.845ms max=16.999ms** vs NFR-04 2000ms threshold. OS PID sampling works (uvicorn PID 24772): **102.82MiB peak Working Set**, **96.92MiB final**, **24.344s CPU**, load duration **49.442s**, disposable SQLite footprint **1018.16MiB**. Backend **258 passed/19 skipped**. Previous 4.18MiB/0s counters on redirector are historical/invalid. **SQLite observed gate PASS**; not tested on prescribed 4vCPU/8GiB/SSD and no PG17/S3 load inference.

**Next NFR-05 slice implemented but NOT RUN Windows:** `scripts/run_stage3_large_upload.py` with disposable SQLite/uvicorn on random loopback port; synthetic **real 8-bit RGB TIFF exactly 128MiB**, generated in 1MiB file chunks; streaming multipart POST, original sha256/download stream, +1 byte negative 413 with no phantom asset; OS process resources sampled after valid POST and after large GET separately. `scripts/test_stage3_h_large_upload.cmd` runs four safety/generator tests plus default 4MiB smoke, explicit `--full` performs 128MiB test. Disk preflight, bounded cleanup, redacted diagnostics; optional JSON only, not CSV. Note **NFR-05 128MiB means upload original size, not a backend RSS threshold**; 128MiB file and RSS resource metrics are two separate observations. Do not claim RAM O(1) for SQL BLOB or "NFR-05 PASSED" until actual Windows result. Full 3-H still OPEN pending PG17/S3, security, fault/recovery, realistic memory scaling and controlled platform conditions; Stage3-I full matrix OPEN.

### Windows NFR-05 commands

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
.\scripts\test_stage3_h_large_upload.cmd
# Only after smoke PASS and verifying sufficient space/resources:
.\scripts\test_stage3_h_large_upload.cmd --full
.\scripts\test_backend.cmd
```

---

## Stage 3-H STATUS — SQLite p95 accepted; invalid Windows RAM/CPU sample corrected in code, pending rerun

**Windows evidence on `6122aace`**: runner 8/8 PASS; 1000/1000 genuine 1MiB PNG Asset and catalogue pagination PASS; 30 HTTP first-page 50-object samples after 5 warmups p50 12.258ms, p95 **13.442ms** (NFR ≤2000ms), max 13.854ms; SQLite footprint 1018.16MiB; backend regression 256 passed / 19 skipped. **Do not accept reported peak working set 4.18MiB or CPU time 0.0s over 49.909s as real uvicorn resource figures.** On Windows, venv's `Scripts/python.exe` may be a redirector that starts base Python with a different PID; the old sampler measured the redirector.

**Corrective implementation (new code NOT RUN Windows):** start real interpreter directly with `__PYVENV_LAUNCHER__` preserving the venv, following CPython multiprocessing, and check `Popen.pid` in a real child-process test. Require positive resource CPU delta for the resource fields to be marked valid. Two added tests bring runner suite to **10 expected tests**. Next Windows gate: verify new PID, positive CPU, credible peak RSS (do **not** impose 128MiB threshold on this 1MiB/image catalogue test), successful safe cleanup; run backend regression. Later independent 128MiB upload RSS test, 4vCPU/8GiB/SSD profiling, real PG17/S3, security/faults and Qt live workflows remain OPEN. Stage3-I cannot close yet.

---

## Stage 3-H CURRENT status — SQLite first-page 50 NFR PASSED Windows, resource instrumentation pending

**Recorded Windows result, SHA `0286afc5fc9a1173c3221ffeebea79314dbace67` (30.11.2026):** runner unit **6 passed**, 5-image and 20-image isolated SQLite smoke **PASS**, then real 1000/1000 distinct 1MiB PNG uploads and page integrity checks **PASS**. After 5 warmups, 30 HTTP requests for first 50 Asset: nearest-rank p50 **12.601ms**, p95 **13.980ms**, max **14.020ms**, norm p95 <= **2000ms**. Two original SHA256 and WebP previews checked. Marker `STAGE 3-H SQLITE CATALOG NFR-04 PASSED`. The previous network failure on an older diagnostic version is historical; no backend fault root cause established. Machine reported 24 logical CPU, therefore no claim for prescribed 4-vCPU/8GiB/SSD benchmark. This closes only observed SQLite NFR-04 first-page sub-gate, not full 3-H acceptance.

**Next implemented slice (new code, NOT RUN on Windows):** standard-library process resource snapshots from Windows PSAPI / Linux procfs during isolated uvicorn workload (peak/current working set, CPU delta); wall-time and SQLite file/sidecar footprint are added to the existing JSON result. Two new unit tests. Existing upload/benchmark behavior unchanged; `scripts/test_stage3_h_load.cmd` should now execute **8 runner tests**, then its 5-image smoke. Verify data/format and full benchmark before accepting measurements. CPU/RSS with a separate 128MiB file remains OPEN; PostgreSQL17 and live MinIO/S3 and S3 orphan/fault recovery remain OPEN. Stage3-G real Qt API E2E and Stage3-I full 3-store matrix remain OPEN.

**Windows commands after synchronising branch:** `.\scripts\test_stage3_h_load.cmd` then optionally explicit `.\scripts\test_stage3_h_load.cmd --full`. To save evidence as JSON, pre-create reports directory and run `.\.venv\Scripts\python.exe scripts\run_stage3_load.py --full --report-json reports\stage3_h_sqlite_resources.json`. The runner does **not** create CSV. Do not mistake the short smoke for a load benchmark; keep new metrics as unverified until measured.

---

## Stage 3-H Windows evidence / diagnostic corrective action — 30.11.2026

`stage3` at `4fa9520`: Stage3-H smoke successfully uploaded 5 genuine PNGs, p50=11.989 ms, p95=13.188 ms across 5 samples (NOT an NFR sample). Full 1000+ test failed before the first 100-upload progress marker with opaque `Isolated HTTP request failed`; actual failing index/backend status unknown. Separate backend regression 252 passed, 19 skipped, clean local Git tree. The new diagnostic commit adds bounded/redacted backend traceback, status+phase/index, per-10 progress and 2 negative tests, but is **NOT RUN Windows**. Until a full run actually uploads 1000 images, validates all pages and measures p95 on 30+ samples, **NFR-04 remains OPEN**. Do not treat smoke p95 as measured load performance. Next: `scripts/test_stage3_h_load.cmd`, then ` .venv\Scripts\python.exe scripts\run_stage3_load.py --count 20 --iterations 5`, then `scripts/test_stage3_h_load.cmd --full`; report root exception details and backend return code, without exposing credentials. Independently pending: 3-G live GUI integration/Qt shutdown safety, 3-H real PostgreSQL/S3, CPU/RSS, NFR and fault injection; 3-I full matrix. Stage 2.8 Actions remains disabled by project decision.

---

## Current Stage 3 handoff — Windows Qt accepted locally; Stage 3-H first slice pending measurements

**Stage 3-G local gate**: user Windows log confirms 4/4 HTTP asset tests, 4/4 offscreen Qt gallery tests, complete PySide6 suite 28/28, and backend 248 passed/19 skipped. Full live Qt E2E on SQLite/PostgreSQL/S3, thread cancellation/close lifecycle, attach/unlink, integrity jobs are still open; local test PASS is not full 3-G acceptance.

**Stage 3-H implementation slice:** `scripts/run_stage3_load.py` creates an isolated temporary SQLite, locally managed uvicorn and token; requires empty SQLite attestation; uploads real deterministic 1–10 MiB unique PNG originals, verifies source SHA and preview, traverses every catalogue page with no duplicate/missing IDs, then measures first-page GET (limit=50) after 5 warmups and computes nearest-rank p50/p95/max. `scripts/test_stage3_h_load.cmd` runs 4 safety/data tests then 5-Asset smoke; explicit `--full` runs >=1000 files and >=30 measured requests and exits nonzero for p95 > 2 s. JSON output only with explicit `--report-json`; no CSV. This implementation **has not been tested on Windows yet** and must not be presented as a load PASS.

**Acceptance still required:** run on specified 4 vCPU/8 GiB/SSD; record CPU/RSS and actual provider/storage size separately; perform independent PostgreSQL17 and live S3/SILO load, verify original BLOB/S3 GET budget, 128 MiB RSS, negative security/fault injection, Qt live E2E for all providers; Stage 3-I full matrix remains OPEN. Existing historical sections below preserve past as-of-commit statuses only.

### Windows verification command (isolated, no Docker)

```powershell
 git switch stage3
 git pull --ff-only origin stage3
 .\scripts\test_stage3_h_load.cmd
 # Only after checking available free disk (>=3.5 GiB for default 1000 x 1 MiB):
 .\scripts\test_stage3_h_load.cmd --full
 .\scripts\test_backend.cmd
```

---

# Этап 3 — изображения, глобальные Asset, каталог, превью и два клиента

**Статус документа:** IN PROGRESS. 3-A/B/C/D/E REST accepted. 3-F React ACCEPTED Windows: Vite build, 10 runner unit + 1 Chromium E2E, cleanup retry2 success; backend 248 passed/19 skipped twice. 3-G Qt gallery code prepared but Windows NOT RUN; 4 HTTP+4 Qt tests pending. Stage2 React regression, 3-H load, 3-I full matrix, 2.8-C/D/E/F remain OPEN; prodis Git pull auth issue unresolved.
**Дата актуализации:** 30.11.2026 · **Рабочая ветка:** `stage3` (от `master` @ `d15245b`) · **Подтверждено Windows:** SQL/S3 Asset REST с одинаковыми контрактами четырёх тестовых профилей. **Stage 3 целиком не принят**, пока не проверены оба GUI, нагрузки/NFR и 3-I.  
**Область:** FR-003, FR-010–FR-016, UC-02/03/08/11, NFR-01–07/09/10 из [ТЗ](TZ_Image_Dataset_Manager_v1.0.md); согласование с [дорожной картой](roadmap.md), [архитектурой](architecture.md), [API](api.md) и [итоговым заданием](course_requirements.md).

> **Важно:** `ACCEPTED Windows` означает проверенный код/тесты и приложенный Windows-журнал для конкретного SHA ветки `stage3`; это **не** означает merge в `master` или окончательную приёмку Stage 3. Merge/release — отдельные гейты. Не закрывать CI/CD и пункты 2.8 без собственного подтверждения.

## 0. Текущее состояние Stage 3 в `stage3` (30.11.2026)

| Подэтап | Состояние | Подтверждение / открытый gate |
|---|---|---|
| **3-A** Image domain, inspector, preview | **ACCEPTED Windows** | PNG/JPEG/TIFF/WebP, 16-bit, SHA source, лимиты, unit+backend |
| **3-B** Single/batch upload, HTTP body gate | **ACCEPTED Windows** | multipart, partial errors, 413 before parse, исходные bytes, auth |
| **3-C** SQL Asset SQLite/PostgreSQL | **ACCEPTED Windows** | Global SHA dedup, BLOB, preview, M:N links, migrations 0001→0003 |
| **3-D** автономный S3 Asset | **ACCEPTED для проверенных контрактов** | Fake 8 fault points + настоящий SILO: restart/replay/503/integrity |
| **3-E** Asset catalogue | **ACCEPTED Windows** | Unicode q, MIME, stable pages, 2/3 SELECT query budget, 4-provider REST parity |
| **3-F** React gallery | **ACCEPTED Windows** | Vite+tsc, 10 runner unit, 1 Chromium, temp SQLite deleted, backend 248/19 |
| **3-G** PySide6 gallery | **CODE READY; NOT RUN Windows** | 4 HTTP + 4 offscreen UI tests, stream original/download, independent gallery |
| **3-H** NFR/perf/security | **PARTIAL / OPEN** | 1000+ реальных Asset, p95, 128MiB RSS, сеть и GC orphan S3 |
| **3-I** финальная Windows матрица/приёмка | **OPEN** | полная триада SQL SQLite/PG/S3, оба GUI, эксплуатационная документация |

**Последний подтверждённый backend SHA:** `0550c89bfb4eb79478798bcc6097facf6bb82504` — SQLite+MemoryS3 parity **2 passed**; реальная PostgreSQL17 **4 passed**; реальный S3/SILO **4 passed**; all Asset REST **29 passed**; backend **238 passed / 19 skipped / 44.20 s**. Временные контейнеры завершены корректно. Новая React галерея появилась *после* этого результата и пока не прошла сборку/браузерный тест.

**Следующее действие:** production build уже PASS; запустить `scripts/test_stage3_react_browser.cmd` для автоматической изолированной SQLite + Vite + Chromium проверки. Затем реализовать отдельную PySide6 галерею (3-G) и провести тесты нагрузки/безопасности (3-H). Оставить учебные 2.8-C/D/E/F открытыми.

---

### Stage 3-F — самостоятельный Windows React E2E без использования рабочего хранилища (код готов, NOT RUN)

**Подтверждено:** `scripts/test_stage3_react.cmd` PASS Windows: Vite v6.4.6, 1585 modules, 7.40 s после `tsc -b`. Статическая сборка и проверка типов приняты; **Playwright ещё не выполнялся**.

**Новые файлы:** `scripts/run_stage3_react_e2e.py`, `scripts/test_stage3_react_browser.cmd`, `backend/tests/unit/test_stage3_react_e2e_runner.py` (4 безопасных unit tests). Дополнен `frontend/tests/e2e/assets.spec.ts`: фактически загруженное WebP-превью должно декодироваться в браузере, а скачанный оригинальный PNG — иметь точно те же bytes. Script `test_stage3_react.cmd` теперь указывает безопасный новый runner вместо ручного запуска через текущий backend.

**Свойства runner:** использует исключительно временный SQLite `sqlite:///<TemporaryDirectory>/assets-test.sqlite3`, новый случайный Bearer token, самостоятельные uvicorn и Vite на случайных loopback-портах (НЕ 8000/5173), `LOCAL_DOCKER_AUTOSTART=false`, `STORAGE_MODE=sql`. Прежде чем разрешить Playwright, проверяет `mode=sql`, `provider=sqlite`, `records_count=0`, `blobs_count=0` через HTTP Vite proxy с новым токеном; не переиспользует существующие процессы, не работает с .env текущей среды и закрывает только созданные процессы. При непрохождении любого шага нет финального PASS. Playwright Chrome должен быть установлен, иначе отдельный `cd frontend; npx playwright install chromium`.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_react_browser.cmd
.\scripts\test_backend.cmd
```

**Ожидается, НЕ измерено:** четыре runner unit теста PASS, один E2E React gallery PASS, backend около **242 passed / 19 skipped**. Browser UI 3-F станет ACCEPTED по этому набору только после фактического Windows лога и независимого прогона Stage 2 React smoke (без мутации рабочего каталога).

### Stage 3-F — исправление блокировки browser runner после Windows-лога (NOT RUN после правок)

**Подтверждено:** `test_stage3_react_browser.cmd` — 4 unit passed, затем `TimeoutError: timed out` до Playwright; Vite 6.4.6 127.0.0.1:1117 ready и SQLite migrations 0001→0003. `test_backend.cmd` — **242 passed / 19 skipped**, полный лог без pytest failure. Unit PASSED не означает завершённую браузерную приёмку.

**Причина, ограниченная данными:** в исходном скрипте `_verify_proxy` делал одиночный авторизованный вызов Vite proxy через `urlopen(timeout=2)`; его сетевой тайм-аут был fatal. Точный источник задержки (первый status-запрос backend или Vite proxy) не наблюдался в логе из-за отсутствия фазовых меток. Новый скрипт проверяет **direct protected backend status до Vite**, затем **protected Vite proxy status**; оба используют до 45 секунд ограниченных повторов с интервалом 0.5 с при временных проблемах соединения. Любая подтверждённая опасная конфигурация немедленно FAIL. Конфигурацию `.env` и рабочие порты/процессы runner не трогает.

**Тестовые добавления:** 3 unit-теста к прежним 4 — transient timeout retry без пропуска attestation; fail-closed при nonempty/wrong backend и HTTP 401; отказ, если собственный Vite завершился. CMD больше не объявляет Chromium вероятной причиной при любой ошибке, вместо этого предлагает читать `phase=...`. **После нового кода результаты пока NOT RUN.**

**Следующая проверка:**
```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_react_browser.cmd
.\scripts\test_backend.cmd
```

Ожидается 7 safety unit PASS, 1 Chromium Playwright PASS, backend ~245 passed / 19 skipped. При ошибке предоставить строки `phase=...`, указанный `last transient error` и хвосты backend/Vite. Не указывать E2E ACCEPTED до реального PASS.

### Stage 3-F — браузерный тест прошёл, удаление временной SQLite не прошло (patch NOT RUN)

На cb5a4a1 подтверждено 7 safety-unit PASS, 1 Chromium Playwright PASS / 9.2s, backend 245 passed/19 skipped / 40.04s. Прямой backend status и Vite proxy проверены; Playwright протестировал upload, WebP, download, search, batch. Но WinError 32 в TemporaryDirectory exit после остановки серверов сделал итоговый CMD неуспешным. Источник файловой блокировки по логу не идентифицирован.

Патч: только после остановки обоих процессов очистка test-only папки в системном Temp выполняется с 12 ограниченными retry для временных Windows locks. Неудача очистки выдаёт явный код 1; неожиданные директории удалять запрещено. Три новых unit-теста на transient/permanent lock и безопасность пути. Новый код ещё не проверен Windows.

Команды:
```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_react_browser.cmd
.\scripts\test_backend.cmd
```
Ожидаем 10 unit + 1 Playwright, backend около 248 passed/19 skipped. Пока это не фактическая приёмка.

### Stage 3-G — самостоятельная PySide6 Asset Gallery (код готов; Windows NOT RUN)

frontend_2/app/api/assets.py реализует REST-страницы с серверным поиском, WebP-превью до 4 MiB, потоковую multipart загрузку с одним/несколькими файлами и потоковое скачивание оригинала в временный файл с проверкой SHA-256/byte_size перед атомарной публикацией. Лимиты клиента: 128 MiB на файл, 512 MiB batch, 100 файлов; окончательное ограничение у backend.

frontend_2/app/ui/gallery_page.py: Qt карточки и превью, общий и проектный каталог, имя в проекте, MIME/sort/q, серверная пагинация 20, viewer zoom/pan/reset включая среднюю кнопку, скачивание original без перекодирования (для TIFF WebP-preview). Используются существующие background QThread MainWindow; Qt не открывает SQL/S3 и не зависит от React. MainWindow добавляет Галерею в навигацию и сохраняет вкладки этапа 2.

4 local HTTP fixture tests + 4 Qt offscreen widget tests добавлены. Новый scripts/test_stage3_qt.cmd выполняет их, полную Qt regression и smoke. **NOT RUN Windows**, 3-G нельзя закрывать до результатов. Следующий gate — реальная Qt проверка с изолированными SQLite, PG17, S3, затем Stage3-H NFR.

Для диагностики git pull на prodis: git remote -v; git log -1 --format=%H; gh auth status; git ls-remote origin refs/heads/stage3. Не включать токены в логи.

## Архив промежуточных реализаций и Windows-проверок

*Материалы ниже сохраняют историю, старые статусы NOT RUN/IN PROGRESS являются состоянием на дату соответствующего коммита и **не заменяют текущую таблицу**.*

### Windows — восстановление `.venv` и повтор unit-проверок (обязательно перед Stage 3-C)

В присланном логе команда установки `pip install -r backend/requirements-dev.txt` без `PYTHONNOUSERSITE=1` сочла Pillow установленным в пользовательском каталоге. Поэтому прямой `pytest` увидел Pillow, а защищённый `test_backend.cmd` его не обнаружил. В `stage3` preflight дополнен проверкой расположения `PIL` и `python_multipart` **внутри `.venv`** и не допускает ложный `DEPENDENCIES PASS`.

```powershell
git fetch origin
git switch stage3             # ветка уже есть; --track не применять
git pull --ff-only origin stage3
.\scripts\fix_test_dependencies.cmd
.\.venv\Scripts\python.exe -m pip check
.\scripts\test_stage3_unit.cmd
.\scripts\test_backend.cmd
```

**Фактически получено 29.11.2026:** `No broken requirements found.`, `DEPENDENCIES PASS`, `31 passed` unit и `174 passed, 11 skipped` backend — по предоставленному журналу. Этот подпункт проверки окружения **закрыт по Windows**. Новый SQL 3-C и его миграционная/PG проверка добавлены позже и ещё **не проходили на пользовательской машине**. `master` не изменяется.

### Stage 3-C — первый SQL-срез ACCEPTED Windows (SQLite + PostgreSQL 17)

**Файлы:** `backend/app/storage/sql/asset_repository.py`, расширение `domain/assets.py`, provider-neutral `storage/contracts/repositories.py`; SQLite-migrated тесты `backend/tests/contract/test_sql_asset_repository.py`, специализированные PostgreSQL 17 тесты в существующем защищённом `test_postgres_stage2_catalog.py`. `scripts/test_stage3_sql.cmd` запускает SQLite с `PYTHONNOUSERSITE=1`.

**Реализовано:** при создании одной записи проверяется активный Project, подтверждается SHA-256 исходных bytes, выполняется SQL-транзакция вставки глобального Asset, оригинального `LargeBinary`, WebP Preview, M:N связи и аудита. Повторное содержимое не создаёт новый Asset/Blob; повторная связь идемпотентна; другая Project-связь создаётся независимо. Отвязка удаляет **только связь**, оригинал доступен второму проекту. Чтение оригинала сверяет checksum/size; повреждённые/отсутствующие данные дают безопасную ошибку; preview хранится отдельно. Обрабатывается конкурентный конфликт уникальности SHA/ProjectAsset в транзакции. Старые Alembic `0001/0002` не меняются, файловый/S3 fallback отсутствует.

**Фактические Windows-тесты 29.11.2026:** SQLite `test_stage3_sql.cmd` **8 passed / 4.15 s** с реальной Alembic `0001→0002`; полный backend до API **182 passed / 13 skipped / 22.34 s**; отдельный PostgreSQL runner `test_stage3_postgres.cmd` **2 passed, 9 deselected / 3.15 s** на настоящей временной PostgreSQL 17. Контейнер динамически создан, readiness PASS, удалён собственным скриптом; маркер `STAGE 3-C POSTGRESQL ASSET ACCEPTANCE PASSED`. **Первый SQL-контракт 3-C принят**. Ранее неудачная ручная попытка PG из-за остановленного контейнера остаётся только историей. **Ограничения:** большой BLOB/RSS и конкурентные race-load tests ещё открыты; это не вся полнота Stage 3-C по NFR.

**Windows-команды после обновления ветки:**

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_sql.cmd
.\scripts\test_backend.cmd
```

**Команда PostgreSQL:** `scripts/test_stage3_postgres.cmd` — **PASS по Windows: 2 passed, 9 deselected / 3.15 s**, с однократным тестовым PG-контейнером и автоматической очисткой. Полный файл тестов можно повторить через `--all-postgres`, но он не требуется для принятия этого первого SQL-среза. PostgreSQL 17 работает без SQL/S3 гибридного режима.

### Stage 3-B/C — первый защищённый REST-срез (код подготовлен; Windows API PASS ожидается)

**Новая реализация:** `backend/app/services/assets_service.py` — приложение без SQL/HTTP-зависимостей, создаёт PreparedImage и WebP Preview, делегирует запись единому `AssetRepository`; `backend/app/api/v1/assets.py` — авторизованные REST-маршруты; `api/v1/schemas/assets.py` — строгие ответные Pydantic DTO. В `app/main.py` для SQL создаётся `SQLAssetRepository`, для S3 бинарный порт пока отсутствует и маршруты отвечают **503**. Сохранение атомарное в уже принятом SQL-адаптере; если транзакция не завершена — 201 не выдаётся.

**Реализованная на этом шаге часть:** одиночный multipart `POST /projects/{project_id}/assets` с заголовком SHA, ответом Asset/created flags и 201 при новой связи или 200 при повторной; `GET /assets/{id}` карточка; `GET /assets/{id}/file` с исходным MIME/bytes/SHA; `GET /assets/{id}/thumbnail` с WebP; `DELETE /projects/{id}/assets/{asset_id}` только удаляет связь. Во всех маршрутах действует Bearer auth и согласованные JSON-ошибки с request_id. Исключается имитация поддержки S3 без AssetRepository.

**Контрактные проверки (Windows, 29.11.2026):** `backend/tests/integration/test_asset_api.py` — **7 passed / 15.31 s**, с реальной мигрированной SQLite (пользовательский лог после `0aedeea`). Проверены one-file multipart, глобальная дедупликация, source fidelity, 16-bit TIFF, auth, bad MIME/filename, OpenAPI и S3 fail-closed 503. **Backend regression после данного API-коммита не подтверждена: журнал заканчивается командой `scripts/test_backend.cmd`, результата нет.** 7 API PASS не означает S3 upload или PostgreSQL HTTP parity.

**Открыто до полного 3-B/3-C/3-D:** безопасный суммарный request-body лимит ДО multipart-декодирования, multi-file batch и частичные ошибки, расширенное API link/list/PATCH, защита от больших изображений и RAM-benchmark, полная S3-персистентность, REST parity трёх профилей и GUI. Эту реализацию нельзя объявлять `STAGE 3 FULL MATRIX PASSED`.
### Stage 3-B — pre-multipart body limit + batch endpoint (реализован код; Windows тесты ожидаются)

- `backend/app/api/upload_body_limit.py` — ASGI обработчик ограничивает **encoded HTTP body до разбора multipart**. Он не доверяет `Content-Length`: при его отсутствии считает реально поступившие чанки, при объявленном превышении немедленно отвечает 413. Ограниченный по RAM временный spool очищается на выходе; накопленные bytes не передаются в DB до прохождения проверки размера всего тела. Область действия — только POST asset upload paths. CORS и request_id сохраняются через стек middleware.
- `Settings.max_http_multipart_overhead_bytes` (по умолчанию 1 MiB) учитывает headers/boundaries поверх ограниченного объёма файла(ов); single лимит: file + overhead, batch: batch bytes + overhead. Существующее ограничение отдельного файла в ImageInspector остаётся обязательным. Это не потоковое сохранение прямо в DB: промежуточный spool необходим, а SQL LargeBinary и RAM/RSS на 128 MiB ещё должны быть измерены.
- `POST /api/v1/projects/{project_id}/assets/batch` с `files: list[UploadFile]` — вначале проверяет `max_batch_files` и сумму фактических размеров против `max_batch_bytes`, **без частичной записи при превышении глобальных лимитов**. После этого отдельный AssetService upload на файл; валидные элементы сохраняются, ошибки валидации и отсутствующих ресурсов возвращаются в `items[]`, другие элементы продолжаются. Глобальный SHA dedup и проектные связи сохраняют прежний контракт. Пакет НЕ является одной SQL-транзакцией; это намеренно отдельные транзакции по каждому изображению.
- `backend/tests/integration/test_asset_batch_api.py`: 8 новых тестов, в том числе mixed success/fail, 16-bit TIFF, duplicate SHA, file count, total bytes, ранний HTTP 413 и direct ASGI тесты с чанками без Content-Length. В `test_image_settings.py` добавлена проверка нового лимита. **Проверка на пользовательской Windows после нового коммита ещё не поступила; не заявлять PASS заранее.**

**Следующая команда:** `python -m pytest backend/tests/integration/test_asset_batch_api.py -v -s`, затем `scripts/test_stage3_api.cmd` (**теперь 15 API-тестов: 7 старых + 8 batch**) и `scripts/test_backend.cmd`. Ожидаемые 8 новых тестов — не измеренный факт. Открытые ограничения: multipart parser metadata/field limits FastAPI/Starlette должны выдерживать злоумышленные запросы; 128 MiB RSS/performance и реальные API PostgreSQL/S3, streaming output/GET, 1000 assets не проверены.

### Stage 3-E — первый SQL-каталог Asset, нормализованный поиск и M:N attach (PENDING)

**Рабочие файлы:** `backend/migrations/versions/0003_asset_search.py`, дополнения `storage/sql/models.py`, `storage/sql/asset_repository.py`, `domain/assets.py`, `storage/contracts/repositories.py`, `services/assets_service.py`, `api/v1/assets.py`, `schemas/assets.py`. Начальные REST-контракты: `GET /assets`, `GET /projects/{id}/assets`, `POST /projects/{id}/assets/{asset_id}`. Для поиска по Unicode нормализуются исходное имя и проектное display_name; новые индексы и backfill нужны в SQL, но **0001/0002 не меняются**.

**Поведение:** `GET /assets` с `limit/offset/q/sort/project_id/mime_type/created_from/created_to`; проектный route с собственным `display_name`, `added_at`; `total` до пагинации, `id ASC` tie-break. Allowed sort `created_at/original_filename/byte_size/mime_type` и `added_at` только внутри Project, prefix `-` означает descending. Глобальный результат остаётся глобальным, даже если связь из одного Project удалена; мягко удалённые Asset исключаются. Attach existing UUID не копирует источник/preview, сохраняет независимое имя Project и пишет audit в одной транзакции; повтор link идемпотентен. S3 Asset сейчас корректно 503; полноценный SQL/S3 паритет отложен до 3-D.

**Необходимые тесты:** SQLite миграция 0002→0003 на **непустой** БД с сохранёнными BLOB/ссылками; поиск Unicode, буквальные SQL-wildcard символы, MIME/date, archive/soft delete, стабильная сортировка, страницы 1/20/100, global SQL statement budget **2** и project **3** (включая проверку проекта). Проверка `before_cursor_execute` обязана показать отсутствие `asset_blobs/asset_previews` в запросах списка. Сценарий PostgreSQL 17 включает новый поиск/attach и весь тестируемый upgrade до head 0003. Это **не** 1000 реальных Asset или измерение p95 — они остаются отдельным gate 3-H.

**Windows-команды (после нового коммита):**
```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_catalog.cmd
.\scripts\test_stage3_api.cmd
.\scripts\test_backend.cmd
.\scripts\test_stage3_postgres.cmd
```
Ожидается 13 специализированных catalog/SQLite SQL-тестов, 24 HTTP-теста, полный backend без регрессий и **3** dedicated PG tests. **Ни один из новых результатов пока не получен.** Не объявлять 3-E ACCEPTED без этих результатов; учесть, что 2.8-D GitHub Actions по-прежнему отложен.

### Stage 3-D — автономный S3 original/preview/Asset-links (новый код, ещё NOT RUN)

**Модули:** `storage/s3/asset_repository.py` (самостоятельный `AssetRepository`, RAM metadata index), общий `S3CatalogRepository._lock` для последовательной записи Catalog и Asset в одном процессе; `main.py` запускает `S3Backend.initialize → S3CatalogRepository.initialize → S3AssetRepository.initialize` и передаёт адаптер в существующий `AssetService`. Никакой SQL fallback и новых версий `system/schema.json`. Сохраняются существующие S3 Domain/Project/Class документы.

**Ключи S3:** `blobs/assets/<sha256>` содержит неизменяемые исходные bytes, `blobs/previews/<asset_uuid>/thumb.webp` — WebP, `records/assets/<asset_uuid>.json` — технические метаданные и SHA, `records/asset_links/<project_uuid>/<asset_uuid>.json` — проектная связь с display_name и active/tombstone, `records/audit/<uuid>.json` — отдельные create/link/unlink события, `system/assets/transactions/<uuid>.json` — journal intent. `GET/list` не открывают blob во время получения страниц, но `read_original/read_thumbnail` проверяют контрольные суммы.

**Гарантии/ограничения:** source sha подтверждается повторным потоковым чтением, S3 staging original/preview проверяется после записи и до видимости metadata; durable intent обеспечивает идемпотентное восстановление частичной записи метаданных/ссылки/аудита при рестарте. После неопределённого исхода операция и каталог fail-closed (503). Нет распределённой блокировки, **только один writer process per bucket/prefix**. Pre-journal отказ может оставить orphan binary object; удаление таких объектов пока не делать автоматически. Нельзя объявлять транзакции S3 ACID. Отсутствуют real MinIO tests/производительность больших uploads и GC.

**Тестирование:** `scripts/test_stage3_s3.cmd` ожидает 17 tests, параметризованные 8 fault-injection failures/recovery и HTTP S3 parity на MemoryS3Client (это не реальная S3). `scripts/test_stage3_api.cmd` ожидает 27 tests (24 базовых + 3 новых HTTP S3). `scripts/test_backend.cmd` ожидает около 232 pass/14 skipped. **Ни один из этих новых запусков пока не получен от Windows.** При несовпадении выводов исследовать реальный traceback, не помечать 3-D ACCEPTED. После локального fake PASS — добавить настоящий изолированный MinIO/S3 bucket и проверить restore/read-after-write/fault recovery, а также parity с PostgreSQL/SQLite. Далее 3-F/3-G (React/PySide6), 3-H load+security, 3-I полная матрица.

### Stage 3-D — реальный SILO/MinIO, изолированный приёмочный gate (код готов; Windows NOT RUN)

**Baseline для сравнения:** S3 fake+HTTP 17/17 PASS, общий Asset API 27/27 PASS, backend 232 passed/14 skipped на `db4ee30`. **Это не живой Docker/S3.**

**Новая реализация тестового окружения:** `scripts/run_stage3_minio_acceptance.py` стартует контейнер **только** с `pgsty/silo:RELEASE.2026-11-12T00-00-00Z`, `--rm -d`, без volume и Compose, случайный `127.0.0.1::9000`, временный root access/secret, случайный bucket `idm-stage3-minio-<uuid12>`. Ожидание `silo healthcheck ready` + HTTP `/minio/health/ready`; запуск только целевого pytest-файла в отдельном процессе; `docker stop` исключительно созданного CID через `finally`. Отсутствие Docker/неготовность сервера/падение pytest/неподтверждённая очистка => runner FAIL. Не удаляет рабочие контейнеры, БД, S3 bucket или образы; образ может быть загружен Docker при первом запуске.

**Контракт в `backend/tests/integration/test_real_minio_asset.py`:** 3 теста с обязательной переменной-разрешением от runner и проверкой endpoint `http://127.0.0.1:<dynamic>`, bucket ID и одноразовых credentials. Проверяет реальные S3 API (`boto3`), multi-file batch с ошибкой, SHA dedup в одном проекте, cross-project link, 16-bit TIFF byte-exact, отдельный WebP, Unicode query, новый экземпляр API со свежим boto3 клиентом, прочность после unlink, 503 при точечно внедрённой ошибке client PUT после durable intent, reboot/replay, 503 на пропавший исходный объект. **Не** проверяет реальную сетевую потерю связи на разных фазах и 2+ writer в одном bucket/prefix, они остаются недопустимыми/открытыми.

**Проверки Windows:** `scripts/test_stage3_minio.cmd` сперва запускает 4 unit-теста runner на mocked Docker, затем реальную S3 приёмку 3/3 в создаваемом Docker. После него `scripts/test_backend.cmd` для новой регрессии (ожидается примерно **236 passed / 17 skipped**, так как 3 live tests вне runner skipped). **Статус новых тестов — NOT RUN**, не заменять ожидаемые результаты фактическими. После подтверждения: provider parity SQL SQLite + PostgreSQL17 + настоящий S3, browser/desktop UI, perf/GC/NFR.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_minio.cmd
.\scripts\test_backend.cmd
```

### Stage 3-D/E — один Asset REST контракт на SQLite, PG17, S3 fake и real SILO (код готов, Windows NOT RUN)

**Подтверждённая отправная точка:** ранее 3-E SQL каталог 13/24/215 и PG17 3 PASS; S3 mock 17, Asset API 27, backend 232/14 PASS; **настоящий SILO** 4 safety-unit + 3 live boto3 tests PASS; общий backend 236 passed / 17 skipped. Следующий набор тестов ни в одном из этих прогонов не участвовал.

**Общий сценарий:** `backend/tests/support/asset_rest_parity.py::exercise_asset_rest_parity` без условий по провайдеру выполняет один и тот же Asset REST-скрипт: создание 2 проектов, одиночная загрузка PNG, глобальная SHA-дедупликация, batch с валидными и невалидными изображениями, 16bit TIFF byte-for-byte, WebP preview, повторный attach из проекта в проект без копирования источника, Unicode `q` по исходному и проектному имени, MIME filters, детерминированная сортировка/offset/limit, 401/404/415/422 с единым JSON-контрактом, unlink только связи, сохранение оригинала. Дополнительный тест `test_asset_rest_parity.py` запускает его на временной мигрированной SQLite и MemoryS3Client. PostgreSQL17 запускает тот же сценарий в `test_postgres_stage2_catalog.py` внутри одноразового контейнера + уникальной schema; real SILO — в `test_real_minio_asset.py` внутри одноразового bucket + новой среды. Везде одинаковая логика утверждений; UUID/date различаются и не сравниваются буквально.

**Runner:** `scripts/test_stage3_parity.cmd` объединяет 2 локальных теста, `scripts/test_stage3_postgres.cmd` (ожидается **4 passed/9 deselected**) и `scripts/test_stage3_minio.cmd` (4 unit + **4 real S3 passed**). Ни один из runners не трогает рабочие Compose, volumes, bucket, SQLite/Postgres; авария любого этапа не печатает общий маркер PASS. После parity запустить `scripts/test_stage3_api.cmd` (ожидается **29 passed**) и `scripts/test_backend.cmd` (ожидается примерно **238 passed / 19 skipped**, потому что PG/SILO outside opt-in пропускаются). **NOT RUN до нового пользовательского журнала.**

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_parity.cmd
.\scripts\test_stage3_api.cmd
.\scripts\test_backend.cmd
```

### Stage 3-F — React-галерея изображений (реализован первый UI-срез, тесты пока NOT RUN)

**Новые модули:** `frontend/src/features/assets/AssetsPanel.tsx` (главная галерея, viewer, preview), `frontend/src/shared/api/assets.ts` (типизированные REST функции, FormData/authorized Blob GET), `frontend/src/shared/types/assets.ts` (DTO), обновлены `frontend/src/app/App.tsx` и `styles.css`. Галерея стала активным элементом Sidebar/Overview вместо Stage 3 заглушки; React остается главным фронтендом, PySide6 — отдельным будущим frontend_2.

**Пользовательский поток:** выбрать проект или глобальную выборку → фильтр MIME/поиск `q` / сортировка / server pagination 20 → просмотр карточек WebP через авторизованный fetch, transient `blob:` URLs → загрузка одиночного `file` либо пачки `files` через multipart и итог по каждому файлу → Viewer по щелчку (PNG/JPEG/WebP original, 16bit TIFF visual WebP preview) → мышиный zoom/pan/reset → скачивание **исходного байтового файла**. Bearer token никогда не помещается в URL, исходные blob URLs освобождаются при размонтировании, сетевые ошибки видимы пользователю. Global список доступен без выбранного Project, загрузка требует Project.

**Приёмка — НЕ ПРОВЕДЕНА:** `scripts/test_stage3_react.cmd` вызывает `npm ci` при отсутствии node_modules и `npm run build` (TypeScript strict + Vite). Playwright `frontend/tests/e2e/assets.spec.ts` проверяет с реальным API upload/search/private preview/zoom/download, partial batch errors и проектную фильтрацию. Он принудительно `test.skip`, пока `IDM_E2E_STAGE3_ISOLATED=1` не установлен, чтобы не записывать контентно-адресуемые бессрочные BLOB в рабочую базу: **запускать только на изолированной временной базе/bucket с `IDM_E2E_TOKEN`, API и Vite**. Нужен лог Windows `npm run build`, браузерного теста и регрессии прежних React Stage 2 E2E. UI 3-F нельзя закрывать до фактического PASS.

**Следующий UI-срез:** доступность, детальная производительность при 20 previews, пустые/ошибочные состояния, возможный attach existing Asset в UI. Qt 3-G, 1000 assets throughput, 128MiB memory, S3 cleaning, 3-H/3-I остаются независимыми задачами.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_react.cmd
# Только после запуска временных API/Vite и установки IDM_E2E_STAGE3_ISOLATED=1:
# cd frontend; npx playwright test tests/e2e/assets.spec.ts
```

## 1. Цель, границы, требования и конечный результат

**Цель:** пользователь в React и независимо в PySide6 создаёт/выбирает Project, загружает JPEG/PNG/TIFF/WebP (в том числе 16-битный TIFF), получает карточку/миниатюру, ищет изображения, привязывает один Asset к нескольким проектам, скачивает **байтово неизменный** оригинал и безопасно удаляет только связь. Всё работает по **единому REST v1** на SQLite, PostgreSQL 17 и автономном S3/SILO; данные сохраняются после перезапуска.

**Результат Stage 3:** работающий, проверенный на трёх хранилищах Asset API, просмотр/галерея в обоих GUI, доказательства SHA-256/дедупликации/целостности, корректные ошибки, поиск и пагинация на ≥1000 **действительно загруженных, доступных** изображениях, независимая обработка неудач в пачке и измеренная производительность. Минимальные 20+ разнообразных примеров включают PNG, JPEG, WebP, TIFF и 16-bit TIFF. Статус «есть таблица/кнопка» не считается выполнением.

**Граница:** формальная полнота FR-014 по фильтрам класса/состояния аннотаций станет достижимой только после Stage 4. На Stage 3 обязательны фильтры по проекту, имени, MIME и дате; `class_id` и `annotation_state` честно обозначать как отложенные, с OpenAPI/422 либо однозначным поддерживаемым пустым режимом. Не делать в Stage 3 рисование bbox, image multi-label, ревизии разметки, split/dataset-version, YOLO-экспорт, полноценный SQL↔S3 transfer, многопроцессную запись в S3. Это Stage 4–6. Однако нельзя принимать решения, которые лишают будущие ревизии и опубликованные DatasetVersion ссылочной целостности. **Учебные пункты 2.8 и релиз 3.5 остаются отдельным треком.**

### 1.1. Трассировка требований

| ТЗ | Обязательный результат Stage 3 | Приёмочное доказательство |
|---|---|---|
| FR-003 | Привязка существующего Asset к Project без копии, отвязка без повреждения других связей | SQL/S3 test: 2 проекта → 1 оригинал → удалить 1 связь → второй проект и blob живы |
| FR-010 | Один/несколько файлов, проверка фактического формата, частичные ошибки | Реальный multipart, 20+ видов/кейсов, batch mixed-success |
| FR-011 | Исходные bytes не меняются; SHA, width, height, channels, bit depth, MIME | Оригинал download ≡ upload byte-for-byte и SHA |
| FR-012 | SHA-256 уникален глобально; повторная загрузка не создаёт второй оригинал | Повторы в одном/разных проектах, гонки SQL, S3 single-writer |
| FR-013 | Отдельная миниатюра; 16-bit нормализуется **только в копии просмотра** | 16-bit roundtrip bytes и независимый thumbnail |
| FR-014 | Каталог/галерея с фильтрацией, стабильной сортировкой, `total/limit/offset` | 1000 объектов, «без повторов/пропусков» и фиксированные SQL budgets |
| FR-015 | Карточка/полноразмерный просмотр, zoom/pan, принадлежности, download | React Playwright + живой Qt GUI, оригинал идентичен |
| FR-016 | Сверка ссылок/записей с оригиналами и диагностика отсутствующих объектов | Integrity-read/check на SQL/S3, broken/missing/orphan в тестах |
| UC-02/03/08/11 | Создание и загрузка / поиск / переиспользование / восстановление после сбоя | Сквозные e2e и инъекция отказа |
| NFR-04/05 | 1000 изображений, p95 ≤ 2 с для первой страницы из 50 после прогрева; файл по умолчанию ≤128 МиБ | Условия и замеры отдельно в `reports`, не подменять хронометраж временем pytest |
| NFR-06/07 | Проверка токена, валидатор формата, лимиты, request_id, без секретов | Негативные API/security тесты и redacted логи |

## 2. Аудит исходной базы и неизменяемые архитектурные решения

### 2.1. Что уже существует (не считать готовой функцией)

- В `backend/app/storage/sql/models.py` и исторической `0001_initial` присутствуют `assets`, `asset_blobs`, `asset_previews`, `project_assets`; индекс `ix_assets_created_at`. Бизнес REST загрузки и бинарное хранилище **не реализованы**. Схему нельзя создавать повторно только ради Stage 3.
- `backend/app/storage/contracts/repositories.py` содержит **заготовки** `AssetRepository` (`get_asset`) и `BinaryStore` (`put/open`), но не полный API, операции связи, превью или транзакционные гарантии.
- `SQLBackend` содержит Engine/Alembic и диагностические probe-бинарные операции; **probe ≠ Asset API**.
- `S3Backend` умеет probe-объекты, а `S3CatalogRepository` реализует Domain/Project/Class с RAM-индексом, durable-intent journal и single-writer; **Asset, связи, previews пока отсутствуют**. Stage 3 должен переиспользовать согласованный write/recovery механизм, а не вводить несовместимый второй writer.
- `backend/app/api/v1/catalog.py` обслуживает 15 маршрутов предметного каталога, `app/main.py` создаёт хранилище в lifespan. Asset service/API следует добавить отдельными модулями и интегрировать через существующую фабрику/DI, без SQL в router.
- `frontend/src/app/App.tsx` содержит отключённый пункт «Галерея», `frontend_2/app/ui/main_window.py` — аналог. Клиенты работают через REST; `frontend_2/app/api/client.py` сейчас ориентирован на JSON-ответы с ограничением чтения, поэтому **бинарное скачивание/загрузку выполнить отдельными потоковыми методами**.
- Принятые `0001_initial` и `0002_stage2_catalog` запрещено редактировать, сливать или пересоздавать.

### 2.2. Архитектурная схема Stage 3

`React / PySide6 → /api/v1/assets + /projects/{id}/assets → AssetService / ImageInspector / ThumbnailService → AssetRepository + BinaryStore + ProjectAssetRepository → SQL | S3`.

- DTO, правила dedup, metadata parsing, ошибки и политики ссылки находятся в `domain`/`services`/`imaging`; там **нет** SQLAlchemy, boto3, Qt, React.
- Поставщики SQL/S3 реализуют один и тот же функциональный контракт; сервис не обнаруживает тип хранилища через `if storage == ...`.
- Все постоянные бинарные данные и метаданные в SQL-профиле хранятся **только** в выбранной SQLite/PostgreSQL (`LargeBinary`/`BYTEA`), в S3-профиле — **только** в bucket (`blobs/sha256`, `records/assets`, `records/project_assets`, `previews`). SQL+S3 hybrid запрещён.
- В S3 допустим **один пишущий процесс** на bucket/prefix, с документированным журналом, восстановлением RAM-индекса и ограничениями многоключевой атомарности. Не заявлять ACID для S3.
- Исходный файл и рассчитанный SHA — глобально неизменяемые свойства Asset. `project_assets.display_name` — **контекст конкретного проекта**: одинаковый оригинал может показываться под разными именами. Изменение display name не должно менять `original_filename` и SHA.
- Отвязка проекта не равна физическому удалению оригинала. Для будущих опубликованных версий не допускать разрушительного `DELETE` глобального Asset. Garbage collection только отдельной, безопасной процедурой этапа 6 после проверки всех ссылок.
- Поддержка S3 равнозначна SQL в API; выключенный MinIO не должен автоматически переводить систему в SQL-профиль или создавать скрытую SQL-БД.

### 2.3. Миграции и схема

1. Инвентаризировать реальные constraints/defaults/индексы исторической `0001` и `0002` в SQLite/PostgreSQL; проверить nullable/unique/FK. Не использовать `create_all` как замену Alembic.
2. Для `PATCH /assets/{id}` следует определить **разрешённые изменяемые пользовательские поля** и optimistic concurrency. Технические `sha256`, размеры, depth, original filename и bytes изменять нельзя. **Плановое решение:** отдельные пользовательские metadata/description и `revision` с `ETag`/`If-Match`; если текущей схеме полей не хватает, **новая** `0003_asset_metadata` с backfill из существующих Asset, без изменения `0001/0002`.
3. Если дополнительных полей/индексов не потребуется, **не создавать фиктивную миграцию `0003`** только ради номера. Каждую новую constraint/index сопроводить реально используемым SQL-запросом и `EXPLAIN`.
4. Уникальность `assets.sha256` и PK пары `project_assets(project_id, asset_id)` обеспечивают SQL dedup/link; конкурентная гонка должна ловиться `IntegrityError` и приводить к повторному чтению существующего Asset, а не в 500/дубликаты.
5. Проверять два пути: миграция **чистой** PostgreSQL и upgrade **непустой 0002** с Domain/Project/Class; запись и связанный audit атомарны в `engine.begin()`. На SQLite — также включённые FK, rollback, новый и исторический каталог без потерь.

## 3. Контракт API v1 — утвердить до реализации GUI

**База:** `/api/v1`, bearer token, UUID, Unicode, UTC, JSON snake_case. Все существующие Domain/Project/Class маршруты и коды ошибок остаются совместимыми. В колонке «Состояние» все маршруты ниже — **запланированы**, не реализованы.

| Метод и маршрут | Контракт и результат | Плановая реализация |
|---|---|---|
| `POST /projects/{project_id}/assets` | `multipart/form-data`: `file` или `files`; возвращает Asset/link/duplicate info. Для одного нового link 201+Location, для уже существующей связи повторного запроса 200; **batch** 200 с `items[]` и status/error по каждому | 3-B–3-D |
| `POST /projects/{project_id}/assets/{asset_id}` | Привязать известный Asset, 201 при новой связи; 200 при существующей, 404 если project/asset не найден | 3-D |
| `DELETE /projects/{project_id}/assets/{asset_id}` | Отвязать, 204 при успехе; повторное удаление — согласованно 404; исходный blob не удалять | 3-D |
| `GET /assets` | `{items,total,limit,offset}`; `limit` 1–100, `offset` ≥0, `sort` whitelist + `id` tie-break, `project_id`/`q`/`mime_type`/`created_at`/`class_id`/`annotation_state` | 3.4 (см. временно отложенные фильтры) |
| `GET /assets/{asset_id}` | Immutable технические поля + разрешённые пользовательские метаданные, проектные принадлежности; 200/404, ETag revision | 3-E |
| `PATCH /assets/{asset_id}` | Только разрешённые user-fields, обязательный `If-Match`: 200+новый ETag, 428 если отсутствует, 412 stale, 422 invalid; никогда не меняет оригинал | 3-E |
| `GET /assets/{asset_id}/file` | Подлинный байтовый оригинал, `Content-Type`, `Content-Length` (если известно), checksum ETag или `X-Content-SHA256`, безопасный `Content-Disposition`; 200/404/503 | 3-C, 3-E |
| `GET /assets/{asset_id}/thumbnail` | Детерминированная preview (например WebP), безопасный тип/кеширование, 200/404/503; отсутствие превью не означает потерю оригинала | 3.2–3-E |
| `GET /projects/{project_id}/assets` | Проектный список с project-specific `display_name`, same page contract; **дополнительная согласованная проекция**, не заменяет глобальный `GET /assets` | 3-E |
| `POST /admin/integrity-check` / `GET /jobs/{id}` | Минимальная диагностическая проверка metadata→blob→link/preview и доступный результат, работа через Job API при долгом проходе | 3.6; полноценный GC и перенос отложены до Stage 6 |

**Уточнение совместимости:** список фильтров `class_id` и `annotation_state` предусмотрен FR-014, но соответствующие данные появятся в Stage 4. На Stage 3 **не эмулировать** работу фильтра без реализованных связей: либо корректно документированный пустой/«unassigned» режим, либо честная `422 UNSUPPORTED_FILTER` до включения Stage 4; окончательный вариант фиксируется контрактным тестом и OpenAPI до открытия GUI. `q` ищет имена/метаданные, `project_id` применяется к связям.

**Идемпотентность:** фиксируем повторный upload через `sha256` и уникальную Project↔Asset связь: повтор тех же bytes в том же Project не создаёт ни blob, ни второй link; в другом Project создаёт только новую связь. Для неопределённого исхода S3-клиент сначала читает ресурс/список, а не вслепую дублирует запись. `Idempotency-Key` можно поддержать дополнительно, но он **не заменяет** SHA-256. Контракт повторов и статусов 200/201/409 должен быть одинаковым у SQL и S3 и зафиксирован тестами до React/PySide6.

**Batch:** запрос с несколькими файлами не должен завершаться целиком из-за одного битого изображения; HTTP 200 с `items[{filename, status, asset_id?, reused?, error?}]` и счётчиками `success/failed`. Для одного файла — классический 201/200/4xx. Размер общей пачки и количество файлов **предварительно** ограничить (предложение: 20 файлов, 512 МиБ суммарно); параметризовать, тестировать, не считывать тело без ограничения. Если подходящий async Job действительно необходим для больших пакетных операций, `202 + job_id` внедрять как отдельный проверяемый подэтап; не объявлять фоновую обработку реализованной без worker/lifecycle.

**Ошибки:** 400 malformed multipart, 401 no auth, 404 project/asset/link, 409 business/dedup conflict, 412/428 revision, 413 per-file/request size, 415 неразрешённый/подменённый формат, 422 metadata/dimensions, 500 unexpected without secret leak, 503 backend/recovery; `request_id` и безопасный `error.code` во всех JSON-ошибках. OpenAPI с multipart и бинарными ответами, CORS, авторизация и тесты обязательны.

## 4. Данные, поток загрузки и отказоустойчивость

### 4.1. Единый upload pipeline

1. HTTP auth/проект/лимиты → безопасная декодировка `multipart` с контролем фактических bytes (не доверять `Content-Length`, названию и MIME от клиента).
2. По мере чтения чанков считать SHA-256 и фактический размер. Для повторного чтения/валидации использовать временный **непостоянный** spool; чистить его при всех вариантах выхода, включая cancellation.
3. Проверить магические сигнатуры, фактическое декодирование Pillow, размер/frames, pixel count/decompression bomb, допустимые MIME. Неверная суффикс/фактический MIME — явный отказ; никакого shell-вызова по имени файла и path traversal.
4. Создать canonical `AssetMetadata`: `sha256`, `byte_size`, `mime_type`, `width/height`, `channels`, `bit_depth`, `image_metadata` (без секретов/произвольных опасных EXIF) и id UUIDv4. Формат оригинала и технические поля неизменяемы.
5. Проверить существующий SHA → при совпадении использовать глобальный Asset и не заменять оригинальный файл. Новая проектная связь создаётся независимо от повторной загрузки. Дополнительно проверять физическую целостность при чтении/диагностике.
6. Для нового оригинала записать canonical bytes, метаданные и ссылку через атомарный/восстанавливаемый протокол (`SQL` vs `S3` ниже); успех HTTP **только** после готовности для чтения.
7. Сформировать отдельно preview из декодированной копии; отказ preview должен быть либо безопасной ошибкой с откатом до публикации, либо явно задокументированным состоянием «preview pending», восстанавливаемым повтором (решение/тест обязательны до принятия 3.2).
8. Сформировать единый результат `created/reused/already_linked` с явным destination и checksum; журнал без исходных bytes, токенов, реальных паролей или путей из пользовательского окружения.

### 4.2. Форматы, 16-bit и превью

- **Принимаются:** JPEG/JPG, PNG, TIFF/TIF, WebP по **фактическому формату**, а не расширению. Пакет с неверным форматом отказать на уровне одного элемента.
- **Технические метаданные:** width/height >0, channels, bit-depth определять по режиму/кодеку, не выводить 8 бит по виду preview; при TIFF с несколькими frames сохранить исходные bytes и зафиксировать `frame_count`, для preview использовать первый кадр с явной подписью. Нельзя тихо отбрасывать страницы исходного TIFF.
- **16-bit TIFF/PNG:** байтовый исходник не менять; для thumbnail рассчитывать отдельную визуальную 8-bit нормализацию (с документированным алгоритмом и тестом для постоянного/почти постоянного снимка, чтобы не было деления на ноль). Нельзя в процессе превью перезаписывать source или его SHA.
- **Цвет:** сохранить информацию о режиме/ориентации; EXIF orientation может применяться **только** к preview для корректного UI с указанием факта преобразования. ICC/EXIF не должны попадать в HTML без экранирования.
- **Миниатюра:** детерминированный вариант `thumb.webp` (например 320 px по длинной стороне без upscaling), сохранённый независимо от оригинала; не генерировать thumbnail каждый раз при каждом GET. Требования кеширования, rotation, background прозрачности и небезопасного metadata фиксировать тестами.
- **Ограничения:** default max file **128 МиБ**, защитный max decoded pixels и число frames настраиваемы; тесты file-size edge, decompression bomb, truncated image, invalid dimensions, MIME spoofing. Размер decoded image не определяется только bytes файла.
- **Потоковость:** SHA и входное чтение — чанками. В SQL `LargeBinary` драйвер может материализовать целый binary-value в памяти при INSERT/SELECT: **не обещать O(1) RAM** на этом пути. Измерить peak RSS при 128 МиБ и использовать bounded spool/специальный DB streaming лишь если текущая схема/драйвер не проходит acceptance. SQL source-of-truth остаётся SQL, не temp disk.
- **Массовые операции:** CPU-bound decode/preview не выполнять долгой синхронной работой в event-loop; разделить I/O и worker/thread, ограничить одновременную обработку и гарантировать отмену/cleanup.

### 4.3. Целостность, дедупликация и отказы

| Ситуация | SQL | Автономный S3 |
|---|---|---|
| Новый SHA | В одной транзакции предметные записи/связь/audit, binary в SQL | Blob по sha256 immutable → asset JSON → link JSON/audit, durable intent и восстановление |
| Повторный SHA | UNIQUE `assets.sha256`; при гонке повторно прочитать выигравшую строку | RAM-index SHA + single-writer lock + проверка существующего object и checksum |
| Повторная связь | PK пары; не добавлять вторую запись | Canonical ключ по Project/Asset; безопасный idempotent повтор |
| Сбой после blob, до link | SQL rollback без видимых частичных записей | Не публиковать link, пометить orphan/pending, recovery/diagnostics |
| Отказ в середине batch | Независимые транзакции успешных элементов; ошибка одного не отменяет остальные | Независимые intent/commit единицы, dirty/recovery при неопределённом состоянии |
| Рестарт backend | Все данные читаются из той же SQL | RAM-index пересобирается из JSON, проверяет связность и незавершённые intents |
| Удаление project link | Удалить только связку и audit; blob в общем каталоге | Удалить только JSON-связь; глобальные asset/blob сохранять |
| Missing/corrupt original | 503/structured error, integrity report | 503/structured error, recovery/verification без переключения на SQL |

**Обязательно:** S3 fault-injection после каждой фазы записи (blob/asset/link/preview/audit/restart), сеть недоступна, JSON испорчен, index stale; endpoint не должен выдавать 201, если успешный read-after-write не обеспечен. Существующий Stage 2 journal нельзя ломать; сохранить Stage 2 S3 tests. Атомарность S3 ограничена протоколом, не SQL ACID.

## 5. Детальный порядок реализации — подэтапы 3-A…3-I (этап 3.5 курса — отдельный)

| Код | Подэтап | Предпосылка / результат | Выходной gate |
|---|---|---|---|
| **3-A** | Аудит, контракт, fixtures | Схема, DTO, полная таблица ошибок, 20+ файлов, design decisions/лимиты | Architecture + contract tests design одобрены |
| **3-B** | Domain/Services + upload | ImageInspector, SHA/size parser, batch error handling, safe temp cleanup, API multipart | Unit/HTTP negative tests PASS на SQLite |
| **3-C** | BinaryStore SQL, metadata, previews | SQLite/PostgreSQL source-of-truth BLOB, thumbnails, download, immutable SHA | Byte-for-byte, 16bit, migration, rollback SQL tests PASS |
| **3-D** | S3 Asset/link + dedup/recovery | S3 original/records/RAM index/write intent, M:N and cross-profile parity | S3 fault tests, restart, 3 providers parity PASS |
| **3-E** | Каталог и поисковые API | GET list/card, filters, stable sort and pages, 1000-row/asset test, indexes/EXPLAIN | Query-count & API contract PASS |
| **3-F** | React-галерея | Upload progress/errors, thumbnails, filters, modal/card zoom-pan, download | Browser Playwright live API across 3 stores PASS |
| **3-G** | PySide6-галерея + integrity | UI upload/view, binary ApiClient, QThread, safe diagnostics | Qt offscreen + live Qt API across 3 stores PASS |
| **3-H** | Performance/security/reliability | p95 2 s/50, RSS, corrupt files, S3 injected faults, auth limits, 1000 assets | Measured evidence and recovery PASS |
| **3-I** | Итоговая Windows acceptance и docs | 3 provider full matrix, old Stage 1/2 regression, docs/OpenAPI/README | `STAGE 3 FULL MATRIX PASSED`, logs + SHA + Docker cleanup |

### 3-A — уточнение контрактов, архитектуры и тестовых данных

**Задачи:** инвентаризация `0001/0002`, DTO, ACL bearer, статусы batch/idempotency, MIME matrix, поле `revision`/ETag, политика пользовательских метаданных, orphan/preview recovery, интерфейсы `AssetRepository`/`BinaryStore`/`ProjectAssetRepository`, factory/backend lifetime, идентичность SQL/S3. Реестр поддерживаемых фильтров зафиксировать в `docs/api.md` до GUI. Задать тестовые значения configurable limits и определить, чем измеряется p95.

**Тестовые материалы:** каталог fixture generator (не копировать картинки пользователей в Git); не менее 20 разных **валидных изображений** по форматам/modes и некорректные: truncated JPEG, spoofed MIME, random bytes, 0-byte, bomb-size header, duplicates, unicode/опасные имена, 16-bit near-black/constant TIFF, EXIF rotation, TIFF с несколькими frames. В тестах создавать содержимое в `tmp_path` или disposable bucket с предсказуемым SHA. Для проверки «реальных» файлов — отделённый лицензированный/пользовательский набор, не включать приватные изображения в Git.

**Выход:** Markdown архитектуры, контракты DTO и таблица решений, тест-матрица без предположений «пройдено».

### 3-B — безопасная загрузка и бизнес-сервис

**Предложенные модули:** `backend/app/domain/assets.py`, `backend/app/services/assets_service.py`, `backend/app/imaging/inspection.py`, `backend/app/api/v1/assets.py`, `backend/app/api/v1/schemas/assets.py`, новые методы `storage/contracts`. Добавить Pillow + `python-multipart` в версионированные dependencies (учесть незавершённый 2.8-C lock/constraints). Config: `max_upload_bytes=128MiB`, batch count/aggregate, decoded pixels, timeout; не записывать чувствительные данные в лог.

**Тесты:** upload one/batch, SHA computed over original bytes, chunk boundaries 0/1/limit/limit+1, unsupported/corrupt, auth 401, unsafe filename traversal, duplicate detection, mixed batch retains successes, no temp leaks on throw/cancel; service tests с fake-port без SQL/S3; OpenAPI `multipart` и 400/413/415/422.

**Приёмка:** единый validation result, стабильная семантика повторной загрузки, все ошибки корректны и безопасны; никаких реальных PII/credential fixtures.

### 3-C — SQL binary + технические метаданные и превью

**Модули:** `storage/sql/asset_repository.py`, `storage/sql/binary_store.py`, `imaging/thumbnail.py`, возможно `0003_asset_metadata.py` только если нужен реальный additive DDL. Использовать уже существующие `assets`/`asset_blobs`/`asset_previews`/`project_assets`. Превью хранится в SQL, не файловой папке; download всегда возвращает оригинальные bytes.

**Тесты:** новые SQLite и PostgreSQL миграции (clean/upgrade existing `0002`; backfill; historical snapshots unmodified), FK/UNIQUE/rollback, binary byte-equivalence for all image modes, concurrent same-SHA upload (один Asset/blob), metadata immutability/ETag 412, orphan impossibility after failed transaction, RAM probe 128MiB, restart. SQL каталог не должен читать большие BLOB при page list.

**Приёмка:** SQL-профиль полностью автономен без S3, 16-bit TIFF не меняется, связка и binary — согласованы.

### 3-D — автономный S3 и проектные связи

**Модули:** `storage/s3/asset_repository.py` + binary/preview adaptors, общая journal/integrity/rebuild логика без второго независимого writer/другой модели восстановления. S3 object keys из ТЗ: `blobs/sha256/ab/<sha256>`, `previews/<asset_id>/thumb.webp`, `records/assets/<uuid>.json`, `records/project_assets/<project_id>/<asset_id>.json`. UUID/link/revision/source bytes совместимы с SQL API.

**Тесты:** уронить запись на каждом шаге до/после публикации link, повтор upload после restart, восстановление SHA index, валидность JSON schema, один writer с thread race, S3 body/stream close, read after restart, отсутствующий blob/preview и запрет работы при `CATALOG_RECOVERY_REQUIRED`. Проверка `no PostgreSQL / no SQLite` при активном S3; не объявлять cross-process safety.

**Приёмка:** SQL/S3 parity по API и ошибкам с одним URL, у S3 нет скрытой SQL-зависимости и нет потерянных/дублирующих оригиналов.

### 3-E — каталог, поиск, фильтры и 1000 объектов

**Реализация:** `GET /assets` и `GET /projects/{id}/assets`, карточка, метаданные/принадлежность, частичная выборка только metadata/preview URL. Определить допустимые `sort` (например created_at/name/size и `-`) и устойчивый tie-break по ID. `total` после фильтров до limit/offset. Поиск `q` по нормализованным display names/filenames, MIME, проекту, дате; классы/annotation-state — только при готовности Stage 4 или явно документированная неготовность.

**SQL:** фильтр по Project↔Asset через `JOIN`/`EXISTS` с защитой от повторяющихся строк; count отдельным агрегатом, page запросом без BLOB; разом получить нужные project/preview данные, не делать N+1. Использовать индекс `ix_assets_created_at` под реально реализованную сортировку; проверить `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` для PostgreSQL 17, при необходимости новая миграция индекса, без лишних дубликатов.

**S3:** восстановленный RAM индекс, фильтрация/порядок/offset без `list_objects_v2` на каждом запросе, обновление index после commit; тест 1000 активов, restart index rebuild, поиск и стабильная page parity.

**Тесты:** набор **1000 действительно записанных Asset** (не 1000 фальшивых metadata rows), duplicate SHA, 2 проекта, 50/100 page, total, offset boundary, same timestamp ties, filter interactions, no repeated/omitted IDs, no BLOB read during list. SQLAlchemy event-counter на 1/20/100/1000: запросы остаются **ограниченными** на page и зависят от конечного числа JOIN/batch, не от N; конкретный бюджет закрепить после первой измеренной реализации. S3 проверять количество обращений к bucket и скорость rebuild, не сравнивать SQL statement count с S3.

**Приёмка:** поведение списков/поиска идентично для SQLite/PostgreSQL/S3; не утверждать p95 по синтетическому unit-тесту.

### 3-F — React

**Файлы:** `frontend/src/features/assets/*`, `frontend/src/shared/api/assets.ts`, `frontend/src/shared/types/assets.ts`, `frontend/src/app/App.tsx`. Отключённый пункт «Галерея» сделать рабочим **только** после проходящего API contract.

**UI-сценарии:** выбор Project → dropzone/выбор файлов → прогресс, размер, счётчики dedup/failed → каталог с filters/sort/limit → карточка → zoom/pan (с правильным fit и reset) → download immutable original → привязать Asset к другому проекту/отвязать. Не выводить оригинальные bytes в JSON и не подгружать 1000 originals ради карточек. Сохранять filter/page при возврате. Отменять fetch при размонтировании, освобождать ObjectURL, не сохранять API_TOKEN постоянно.

**Тесты:** component/unit для состояния ошибок, mock REST contract, Playwright **живой** FastAPI на SQLite/PostgreSQL/S3 с загрузкой, 16-bit preview, 409/412, плохим файлом, повторным SHA, search/pagination. Проверка исключения токена/файла из URL и консольных логов.

**Приёмка:** UC-02/03/08 выполняются из браузера без Swagger, desktop не обязателен на этом шаге.

### 3-G — PySide6 и проверка целостности

**Файлы:** `frontend_2/app/api/client.py` (добавить методы binary/multipart, **не** читать двоичные файлы через ограниченный JSON reader), `frontend_2/app/ui/assets_page.py`, отдельный viewer/thumbnail widget и интеграция в `main_window.py`. Использовать существующий Qt стиль и QThread; IO/decode не блокирует GUI.

**UI:** выбор Project, multi-select upload, прогресс/отмена, список ошибок, thumbnails/просмотр с fit/zoom/pan, download в явно выбранный путь, включение asset в другой проект, unlink, фильтры/пагинация, выбор исходного/preview, показ bit-depth. Кнопки отдельных операций, без «сделать всё».

**Integrity:** минимальный неблокирующий диагностический проход по Asset→blob, sha256, links, previews, orphan count. **Не удалять автоматически** orphan: очистка и полный канонический перенос относятся к Stage 6. Для долгих проверок нужен `202`/`job_id`, сохранённый job/result или чётко ограниченный синхронный маршрут с тестом таймаута.

**Тесты:** offscreen Qt UI/unit, fake server, живой PySide6 REST CRUD upload/preview/download на трёх хранилищах; битые bytes, закрытие окна во время запроса, QThread lifecycle, отмена и таймаут, корректный файл на диске и сравнение SHA.

**Приёмка:** пользователь проходит полный Stage 3 workflow в независимом PySide6 без SQL/S3 SDK в клиенте.

### 3-H — производительность, защита, аварии

**Нагрузка:** 1000 Asset с оригиналами по **1–10 МиБ** на тестовом профиле, 4 vCPU/8 ГБ RAM/SSD/локальный MinIO, состояние после прогрева RAM index. Сформировать load generator с настраиваемым числом/размером и seed для детерминизма; не складывать гигабайты в Git, не копировать пользовательский набор в коммит. Сравнивать SQL SQLite/PostgreSQL и S3 отдельно, но по одной спецификации HTTP/результата.

**Цель NFR-04:** GET первой страницы **50** объектов **p95 ≤2 секунды** после прогрева. Записать число прогонов, p50/p95/max, CPU/RSS, размер БД/бакета, provider, OS/hardware, SHA и сырые машинно-читаемые данные **только по явному флагу** (не создавать CSV по умолчанию). Отсутствие чтения original BLOB из каталога подтвердить счётчиками SQL и логами S3. Измерить upload 128 МиБ отдельно; p95 относится к page query, не к upload/download.

**Безопасность:** unauthorized 401, неверный/отсутствующий MIME, fake PNG, zip-bomb/over-sized decoded image, path traversal, malicious filename, markdown/HTML injection metadata, excessive body/file count/size, 404 чужой link, 412/428 stale metadata, timeouts/cancel. Токены, пароли и локальные абсолютные пути не должны попадать в log/repo.

**Fault injection:** падение worker во время SHA spool, повреждённая preview, прерванный S3 put, перезапуск между asset/link/audit, недоступность MinIO, конкурентный SQL dedup. После успеха — read-after-write, после ошибки — нет опубликованной повреждённой связи, повтор безопасен. Весь старый каталог Stage 2 должен работать.

**Приёмка:** конкретные метрики, FAIL если NFR не достигнута; не подменять измерение словами «быстро» или PASS без load logs.

### 3-I — итоговая регрессия Stage 1–3 и протокол

**Новые планируемые скрипты** (пока отсутствуют): `scripts/test_stage3_assets.cmd` + `scripts/stage3_assets_matrix.py`. Использовать стиль существующих `test_stage1_matrix.py`/`test_stage2_catalog.cmd`: изолированные Compose проекты SQLite/PostgreSQL/S3 на случайных localhost-портах, случайные временные учётные данные, ни одной правки пользовательской `.env`, никогда не останавливать чужие контейнеры/volumes.

**Обязательный прогон:** Python unit/contract, SQLite и **настоящая** PostgreSQL 17, S3 fault/restart, миграции clean + upgrade existing, frontend TypeScript build + Playwright, PySide6 tests + живой Qt, REST parity 3/3, ≥20 образцов, 1000 assets + p95, leak/security, Stage 1/2 regression. Скрипт может иметь `--profile` или `--skip-*` для диагностики, но **PARTIAL** никогда не печатает FULL PASS.

**Критерии маркеров** (появятся только в реализованном скрипте, не сейчас):

~~~text
STAGE 3 BACKEND ASSET CONTRACTS PASSED
STAGE 3 SQLITE ASSETS PASSED
STAGE 3 POSTGRESQL ASSETS PASSED
STAGE 3 S3 ASSETS PASSED
STAGE 3 REACT ASSET E2E PASSED
STAGE 3 PYSIDE6 ASSET E2E PASSED
STAGE 3 PERFORMANCE AND INTEGRITY PASSED
STAGE 3 FULL MATRIX PASSED
~~~

**Протокол в `docs/acceptance.md`:** full `git rev-parse HEAD`, ветка, ОС/Python/Node/Docker, версии зависимостей, проверенные миграции, фактическое количество PASSED/SKIPPED/FAILED, список профилей, HTTP/GUI success, число файлов/объектов, SHA сравнения, p95 с машиной и конфигурацией, предупреждения, fault/restart, очистка Compose, known limitations. Если нет прямого PG или S3 провайдера, нельзя объявлять full Stage 3. **GitHub Actions Issue №3** остаётся самостоятельной задачей и никогда не подменяется локальной Windows матрицей.

## 6. Сводная обязательная матрица тестов и ожидаемых результатов

| ID | Группа | Данные/проверка | Ожидаемый результат | Провайдер |
|---|---|---|---|---|
| ST3-U01 | Инспектор | JPEG/PNG/WebP/TIFF, 16-bit, dimensions/channels | Метаданные корректны, SHA по bytes неизменен | pure unit |
| ST3-U02 | Validation | corrupted, random, oversized 128MiB+1, forged MIME, bomb pixels | 4xx соответствующего типа, без link/остатков spool | pure + API |
| ST3-U03 | Preview | 8-bit RGB/RGBA, 16-bit constant/high dynamic range, orientation | thumbnail декодируется, source bitwise identical | pure + 3 |
| ST3-U04 | Batch | 10 valid, 1 corrupt, 1 duplicate | valid доступны, error изолирована, нет duplicate blob | 3 |
| ST3-SQL01 | Storage | 1 original + 2 project links, unlink | один SHA, один blob, второй link остаётся | SQLite/PG |
| ST3-SQL02 | Transactions | failure after blob/metadata/audit, FK/unique | rollback, нет ложного 201, повтор безопасен | SQLite/PG |
| ST3-SQL03 | Migration | clean `head`, existing `0002`+data, backfill | no data loss, indexes/constraints valid | SQLite/PG |
| ST3-SQL04 | Dedup race | parallel same SHA across 2 projects | один global Asset/blob, обе связи, нет 500 | PG |
| ST3-SQL05 | Query count | 1/20/100/1000, page sizes 1/20/50/100 | bounded SQL, stable order, no BLOB read | SQLite/PG |
| ST3-SQL06 | EXPLAIN | real `GET /assets` filter/order | index applicable, plan recorded, no forced plan claim | PG |
| ST3-S3-01 | Recovery | interrupt blob/asset/link/preview/audit | repair/rebuild, no published broken link | real MinIO |
| ST3-S3-02 | Restart | backend recreation + rebuild RAM index | UUID, SHA, links, previews and pages restored | real MinIO |
| ST3-S3-03 | Independence | sql connection intentionally unavailable | full S3 Asset API works without SQL | real MinIO |
| ST3-API01 | HTTP parity | same image, payload/response, status/errors | functional identity across 3 profiles | 3 |
| ST3-API02 | Security | auth, size, filename, malformed, stale revision | expected 401/404/409/412/413/415/422/428, sanitized body | 3 |
| ST3-API03 | Pagination | 1000 real assets, filters, ties, offsets, total | no duplicates/lost rows, correct total | 3 |
| ST3-REACT | Browser E2E | project→multi upload→gallery→card→download→unlink | user can complete without Swagger | 3 |
| ST3-QT | Live PySide6 | same sequence, threads, progress, cancel | UI responsive, bytes equal, no resource leak | 3 |
| ST3-PERF | NFR-04 | 1000 objects 1–10 MiB, warm page 50 | **p95 ≤2 s** on specified profile, logs with hardware | 3 |
| ST3-INT | Integrity | missing blob, corrupt preview, orphan | deterministic diagnostic, no unsafe deletion | 3 |
| ST3-REG | Regression | Stage 1/2 accepted scenarios | no failed old contracts; new tests counted separately | 3 |

**Ожидаемые значения** — acceptance thresholds, **не фактически полученные измерения**. Не придумывать число passed для нового этапа до запуска; skip PostgreSQL по env flag и локальный mock не заменяют реальную PostgreSQL или S3.

## 7. Карта файлов и минимальные границы ответственности

| Зона | Файлы (план; могут уточняться при реализации) | Обязанность |
|---|---|---|
| Domain | `backend/app/domain/assets.py` | Asset/Link DTO, ошибки и инварианты |
| Application | `backend/app/services/assets_service.py` | Dedup, idempotency, связывание Project/Asset, транзакционная единица |
| Images | `backend/app/imaging/inspection.py`, `thumbnail.py` | Декодер, SHA/metadata, безопасная preview; никакого REST/SQL |
| Contracts | `backend/app/storage/contracts/repositories.py` | Расширить AssetRepository/BinaryStore, контракт ссылок и paging |
| SQL | `backend/app/storage/sql/asset_repository.py`, `binary_store.py` | SQLAlchemy Core, BLOB, FK, audit, indexes |
| S3 | `backend/app/storage/s3/asset_repository.py`, `binary_store.py` | S3 records/blobs/previews, RAM index, journal recovery |
| REST | `backend/app/api/v1/assets.py`, `schemas/assets.py` | Auth, multipart, JSON, streamed binary, status/OpenAPI |
| React | `frontend/src/features/assets/*`, `shared/api/assets.ts` | Gallery, upload progress, viewer, search/filters, download |
| PySide6 | `frontend_2/app/ui/assets_page.py`, `app/api/client.py` | Отдельный desktop workflow, binary client + QThread |
| Migrations | `backend/migrations/versions/0003_*.py` **только при необходимости** | Additive schema; 0001/0002 freeze |
| Tests | `backend/tests/unit/test_image_*.py`, `contract/test_asset_*.py`, `integration/test_asset_*.py`; `frontend/e2e/*`; `frontend_2/tests/*` | SQLite/PG/S3/API/GUI |
| Orchestrator | `scripts/test_stage3_assets.cmd`, `scripts/stage3_assets_matrix.py` | Reproducible isolated FULL/PARTIAL acceptance |

**Не создавать большие монолитные `app.py`/`utils.py`; код распределять по ролям.** При этом небольшие общие методы не копировать в 3 разных адаптера: общий контракт и сервис — один, реализации хранилищ отдельные.

## 8. Гейты приёмки и порядок коммитов в `master`

1. **План согласован и опубликован:** этот документ, ссылки roadmap/README/API/TЗ; статус «PLAN ONLY».
2. **3-A** договорены DTO, ограничения, повторная загрузка, API response schema и тестовый corpus.
3. **3-B–3-E** каждый функциональный slice включает unit + contract + 3-provider tests; не переходить к GUI пока REST parity не готов.
4. **3-F** React получает функциональные e2e и ручной smoke; **3-G** PySide6 то же, без прямых SDK.
5. **3-H** фактический измеренный NFR, сбои/безопасность; все найденные ошибки исправляются до FULL.
6. **3-I** запуск независимой Windows 3-provider матрицы, полный отчёт `acceptance.md`, проверка `git diff --check` и истории, очистка только тестовых Compose-томов. Stage 3 получает `ACCEPTED` **только после** этих доказательств.
7. CI 2.8-D остаётся отложенным Issue №3, но локальный PASS Stage 3 **не** помечает CI зелёным. 2.8-C/E/F остаются открыты, если не закрыты отдельными работами.

**Межэтапная совместимость:** любые изменения публичного API/SQL/формата S3 сопровождаются обратной совместимостью для существующих Domain/Project/Class, миграциями, эксплуатационным протоколом и тестом upgrade. Все операции безопасны для рабочих данных. В `master` — атомарные коммиты по функциональному slice, без переписывания истории.

## 9. Незакрытые задачи Stage 2.8 (не блокируют начало планирования Stage 3)

| Трек | Статус на дату плана | До какого момента обязателен |
|---|---|---|
| **2.8-A:** исправление AnyIO/httpx2, изоляция `.venv` | ✅ ACCEPTED Windows | Регрессия при изменении dependencies |
| **2.8-B:** SQL N+1 на Domain/Project/Class | ✅ ACCEPTED Windows, SQLite/PG 1/20/100 | Дополнить отдельной проверкой Asset в 3-E |
| **2.8-C:** reproducible Python/Node versions, lock/constraints | ☐ Открыто (P1); при введении Pillow/python-multipart поддерживать замороженные зависимости и проверять чистый venv | До воспроизводимого учебного релиза/CI |
| **2.8-D:** итоговый GitHub Actions push/PR, PG migration, lint, tests | ☐ Отложено по [Issue №3](https://github.com/VorotilovRoman/Dataset_manager/issues/3); CI PASS не подтверждён | Обязательный gate учебной оценки 9+ |
| **2.8-E:** согласование собственной темы, публичный Git после audit, LMS | ☐ Внешние действия владельца; не выполнять автоматически | До сдачи преподавателю |
| **2.8-F:** автоматический CD release/deploy после CI | ☐ Открыто | Для учебной оценки 10 |
| Дополнительные тесты исторических SQL constraints | ☐ По необходимости, без переписывания 0001/0002 | При обнаруженном пробеле или изменении схемы |

**Приоритет:** Stage 3 можно разрабатывать параллельно с 2.8-C/E/F, но **не подменять их** функциями датасет-менеджера. В документации требования итогового задания имеют приоритет, лекции дают принципы (слои, REST, SQLAlchemy, миграции), а не повод упрощать архитектуру.

## 10. Правила завершения и формат отчёта

Каждому подэтапу необходима строка `ACTUAL: PASS / FAIL / SKIP / NOT RUN`, commit SHA, тест-команды, environment, реальные expected/actual и подтверждение безопасной очистки. Не использовать заголовки `PASS`, если не было запуска. Ошибки не скрывать и не игнорировать «до следующего этапа» при нарушении целостности. Перед тестами/разработкой не удалять пользовательский bucket, DB или Docker volume. Если тесту нужны 1000 изображений, генерация должна происходить в **одноразовом** хранилище с контролем диска и времени.

**Исторический критерий полной аттестации (норматив не ослаблен):** `ACCEPTED (Windows, 3 profiles)` возможно только когда реализованы FR-003/010–016, оба GUI, bytes fidelity, binary SQL/S3, restart/fault, 1000 assets, p95 на заданной конфигурации и полная матрица; отсутствие одного ключевого пункта → `PARTIAL` с явно указанными блокерами.

**Источники:** [ТЗ](TZ_Image_Dataset_Manager_v1.0.md), [дорожная карта](roadmap.md), [курсовые критерии](course_requirements.md), [структура/лекции](lecture_alignment.md), [протокол прошлых этапов](acceptance.md), [руководство тестирования](testing_guide.md).
