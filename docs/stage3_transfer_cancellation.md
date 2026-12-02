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

## Stage 3-I — последнее препятствие: Docker preflight остановил общий прогон (01.12.2026)

**Факт SHA `4835689`:** остановка `test_stage3_i_extended_matrix.cmd --full` на `Docker Desktop Linux Engine unavailable` **до первого теста**. Старый CMD подавлял stderr и использовал `findstr`, поэтому по этому логу нельзя установить точную причину, и никакого нового TCP FAIL или PASS нет. Новый `stage3_docker_preflight.py` исключает CMD pipe и выдаёт диагностику; `--local` выполняет SQLite TCP, Qt, React SQLite и backend без Docker, `--full` остаётся fail-closed Linux Engine gate. Добавлено 6 preflight + 2 matrix guard теста, **ещё NOT RUN**. Приоритет по-прежнему: повторный реальный PG17 cancelled GET и SILO TCP (после прежнего PG17 FAIL `014c8b7`), затем S3 restart/intent, SQL concurrency и parallel 128MiB. [План](stage3_i_batch_plan.md).

---

## Stage 3-I — ТЕКУЩИЙ failure + исправление HTTP/1.0 и крупная матрица (01.12.2026)

**ACTUAL `014c8b7`:** SQLite TCP PASS, PostgreSQL неполный POST/lost-reply PASS, но **real cancelled GET FAIL**: `Cancelled real backend GET did not stop correctly`; SILO NOT RUN; 9 guard PASS, backend **319 pass/22 skipped**. Подтверждение SQLite на раннем SHA `1d44ae3` остаётся действующим. **Новая реализация ещё не проверена:** сохранение TCP socket отдельно от `HTTPConnection.sock` (последний обнуляется на HTTP/1.0 Connection: close при `getresponse`), 4 новых локальных теста, включая slow-drip watchdog (быстрая отмена при большом socket timeout, deadline, stalled POST), расширенные real TCP faults: concurrent dedup, truncated GET и total deadline; единая матрица `scripts/test_stage3_i_extended_matrix.cmd` + opt-in `--full` (boundary 128MiB по трём провайдерам). **Следующие P0:** подтвердить исправление PG17 и SILO, 38 PySide6, backend ориентир 323/22. **I-2:** глубокие S3 restart/intent + SQL races/security; **I-3:** concurrent 128MiB (не путать с boundary); **I-4:** 4vCPU/8GiB/SSD и сводная приёмка. Все прежние «CODE NOT RUN» ниже относятся к прошлым SHA. [Актуальный единый план, тестовые команды и критерии](stage3_i_batch_plan.md).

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

# Stage 3-I — отмена и тайм-ауты бинарных HTTP-передач

**Актуально на 01.12.2026.** Ветка `stage3`; исторический Windows PASS React+PySide6 для SQLite/PostgreSQL17/SILO относится к коду до нового среза. **Новый код подтверждён Windows-логом на SHA `f859ac9`: local + both 3-provider GUI E2E PASS.** Подтверждение не переносить автоматически на новый SHA. `master` не изменять; GitHub Actions отключены.

## Архитектура и сделанный код

- **PySide6:** `frontend_2/app/api/transfer.py` — потокобезопасный `TransferControl`, отмена активного `HTTPConnection` посредством `socket.shutdown/close`, локальный срок передачи 300 с, коды `TRANSFER_CANCELLED` и `TRANSFER_TIMEOUT`. `assets.py` проверяет отмену при chunk upload/download, сохранение оригинала выполняется во временный sibling `.idm-asset-*.part` с SHA-256/размером и атомарной заменой целевого файла только при полном успехе.
- **PySide6 UI:** `GalleryPage` — отмена активной передачи, защита от поздних callback по identity контроллера, отмена при disconnect/close; `ImageDialog` — отмена скачивания **внутри модального окна**, статус и повторная доступность кнопки.
- **React:** `uploadAssets(..., signal)` и `assetBinary(..., signal)` используют `AbortController`, отдельные отмена POST и GET original в интерфейсе, срок 300 с; Viewer отменяет GET при размонтировании.
- **Критически важно:** отмена клиента прерывает *его* HTTP, но **не гарантирует откат уже подтверждённого POST на сервере**. UI не должен обещать rollback и не повторяет POST автоматически: при отмене/тайм-ауте сверить каталог и дедупликацию.
- **Тесты в коде:** `frontend_2/tests/test_assets_api.py` содержит delayed loopback GET/POST, explicit cancel и socket timeout, отсутствие partial download и сохранность существующего файла. `test_gallery_ui.py` проверяет late callback и модальную кнопку; `frontend/tests/e2e/assets.spec.ts` проверяет UI AbortController с управляемыми перехваченными запросами. **Перехват Playwright не доказывает реальный TCP fault/откат сервера.**

## Статусы

| Направление | Подтверждённое свидетельство | Сейчас |
|---|---|---|
| Предыдущая функциональная Qt gallery E2E на SQLite, PostgreSQL17, SILO | Windows 30.11.2026; финальный трёхпровайдерный PASS на старом коде | HISTORICAL ACCEPTED |
| Предыдущая React gallery E2E на 3 хранилищах | Windows 30.11.2026; реальный Chromium / REST | HISTORICAL ACCEPTED |
| Новый PySide6 socket cancellation/timeout | Windows 14/14 focused, 34/34 desktop, Qt three-provider 3/3 | **ACCEPTED для локального client abort и функциональной GUI-регрессии** |
| Новый React POST/GET abort + UI | Chromium 1/1 на каждом из SQLite/PG17/SILO (route-stall + gallery) | **ACCEPTED для контролируемого client abort и функциональной GUI-регрессии** |
| Backend regression | 310 passed / 22 skipped на `f859ac9` | **PASS** |
| SQLite TCP fault runner: incomplete POST, lost commit reply, interrupted GET | Windows SHA `1d44ae3` — 4/4 safety, real backend gate PASS, 314/22 backend | **ACCEPTED для SQLite, около 3 МиБ** |
| PostgreSQL17 / SILO TCP fault runner | новый `scripts/test_stage3_tcp_abort_three_providers.cmd` с 5 guard-тестами | **CODE / WINDOWS NOT RUN** |
| Full Stage 3-I и 128 MiB midstream/network faults | Нет полного журнала на полном наборе провайдеров | OPEN |

## Windows gate клиентской отмены — выполнен; сохраняется команда для регрессии

**Факт по Windows SHA `f859ac9`:** зафиксированы HEAD и чистый статус; **9/9 local HTTP, 5/5 Qt gallery, 34/34 desktop PySide6**; React `assets.spec.ts` с cancellation прошёл на всех трёх провайдерах. Команды ниже служат для **повторной регрессии после будущих изменений**, не для закрытия уже принятого gate. Для нового реального SQLite TCP gate запускать `scripts/test_stage3_tcp_abort_sqlite.cmd` по инструкции в начале документа.

```powershell
git switch stage3
git pull --ff-only origin stage3
git status --short
git rev-parse HEAD

.\.venv\Scripts\python.exe -m pytest frontend_2\tests\test_assets_api.py frontend_2\tests\test_gallery_ui.py -v
if ($LASTEXITCODE -ne 0) { throw "Cancellation unit/Qt tests FAIL" }

.\scripts\test_stage3_qt.cmd
if ($LASTEXITCODE -ne 0) { throw "PySide6 regression FAIL" }

docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0) { throw "Docker Engine unavailable" }

.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw "Qt three-provider E2E FAIL" }

.\scripts\test_stage3_react_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw "React three-provider E2E FAIL" }

.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw "Backend regression FAIL" }
```

Отчёт: **ACTUAL PASS/FAIL/SKIP**, SHA, duration и конкретный отказ; при FAIL добавить регрессионный тест и исправление до повторной приёмки. Тесты работают только с одноразовыми SQLite/PG17/SILO/loopback, не стирать реальные Docker volume, DB или S3 bucket.

## Дальнейшая работа / открытые acceptance gates

| Приоритет | Работа | DoD | Статус |
|---|---|---|---|
| P0 | Реальный midstream TCP fault/cancel GET и POST | Одноразовый SQLite + proxy для ~3 МиБ реализован, **NOT RUN**; далее полноценные 128 МиБ и PostgreSQL/SILO + stop workers, cleanup `.part` | PARTIAL CODE / WINDOWS NOT RUN |
| P0 | Серверная семантика cancel перед/после commit | SQLite runner реализует partial body abort и loss of reply after real 201; проверяет ровно 1 Asset/link, SHA и dedup. Windows подтверждение и PG17/SILO parity ещё OPEN | PARTIAL CODE / WINDOWS NOT RUN |
| P0 | HTTP deadline/timeout и восстановление соединения | stalled/partial body, различение cancel/timeout/error; React и Qt не зависают, повторная передача после recovery возможна | PARTIAL CODE / LIVE OPEN |
| P1 | SILO/S3 сеть/intent/recovery | PUT/GET disruption, restart/replay, S3 key audit, rollback/fail-closed, single writer | OPEN |
| P1 | PostgreSQL17 SQL concurrency/security | parallel dedup/link, rollback/conflict, auth, statement budget | OPEN |
| P1 | Параллельные 128 МиБ + ресурсные метрики | SQLite/PG17/SILO: concurrent GET/POST, SHA, +1B 413 no phantom, RSS/CPU/temp disk/fd/latency, 4 vCPU/8 GiB/SSD | OPEN |
| P0 final | Consolidated Stage 3-I Windows | FR/NFR parity, 1000 Asset, p95, React/Qt ×3, cleanup, full logs and SHA | OPEN |

## Правила синхронизации документации

После каждого прогона обновлять `README.md`, `docs/acceptance.md`, `docs/stage3_implementation_plan.md`, `docs/roadmap.md`, `docs/testing_guide.md`, `docs/frontend_2.md`, `frontend_2/README.md`, `docs/api.md`, `docs/architecture.md`, `docs/course_requirements.md` и этот план. Исторические записи обозначать соответствующим SHA. Закрытые Stage 2.8-A/B, отдельные CI/CD/public/LMS требования не путать со Stage 3; GitHub Actions не запускать.
