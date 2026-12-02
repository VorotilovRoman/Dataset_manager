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

## Stage 3-I — диагностика Docker и режим --local (01.12.2026)

**Последний Windows-прогон (01.12.2026, SHA `4835689d26558e2cee72abe2f7e349fe315a9601`):** `git pull --ff-only` без изменений, `git status --short` пустой. `scripts/test_stage3_i_extended_matrix.cmd --full` остановился **на Docker preflight до первого теста**: `[STAGE3-I MATRIX FAIL] Docker Desktop Linux Engine unavailable.` Реальная доступность Engine **не установлена**: прежний CMD использовал `docker info --format "{{.OSType}}" 2>nul | findstr ...`, скрывая ошибку и смешивая выход Docker с состоянием фильтра. **Никаких новых PASS/FAIL функциональных тестов на SHA `4835689` нет.** Это не доказывает поломку кода или PG17/SILO.

**Исправление в новой ветке `stage3`:** `scripts/stage3_docker_preflight.py` вызывает `docker info --format {{.OSType}}` через `subprocess` без shell/pipes, различает отсутствие CLI, daemon failure, Windows containers, timeout, unexpected output; `scripts/test_stage3_i_extended_matrix.cmd` теперь поддерживает `--local` (SQLite real TCP + PySide6 local + React SQLite Chromium + backend без Docker) и прежние default/`--full` (3-provider; `--full` дополнительно 128 МиБ boundary/HTTP stress). Добавлены **6 unit-тестов Docker preflight и 2 unit-теста матрицы**; новые изменения **CODE COMMITTED / WINDOWS NOT RUN**. Прогноз полной backend-регрессии после всех предыдущих добавлений: **331 passed / 22 skipped**, не измерено. Исторический реальный PG17 cancelled GET FAIL на SHA `014c8b7` остаётся **OPEN** до повторного реального прогона; изменения TCP socket/watchdog, 38 ожидаемых PySide6 тестов пока не приняты.

**Правило безопасности:** `--local` никогда не подтверждает PG17/SILO, 128 МиБ на трёх хранилищах или полную Stage 3-I. При ошибке Docker команда `--full` должна завершаться с ненулевым кодом и понятной диагностикой; не переключаться на `--local` неявно. Рабочие БД/Compose/volumes/buckets не изменять. `master` и GitHub Actions не затрагивать.

**После обновления `stage3`** используйте `.\.venv\Scripts\python.exe -m scripts.stage3_docker_preflight`. При PASS запускайте **один** `scripts/test_stage3_i_extended_matrix.cmd --full`; при отсутствии Linux Engine можно **явно** запустить `scripts/test_stage3_i_extended_matrix.cmd --local`. Сохраняйте точный SHA и весь лог; `--local` проверяет только SQLite и локальные GUI/backend, не является Stage 3-I ACCEPTED. Проверить контекст вручную: `docker context show`, `docker version`, `docker info --format '{{.OSType}}'`. [Полные команды и фактология](stage3_i_batch_plan.md).

---

## Stage 3-I — крупный Windows-прогон после PostgreSQL GET failure (01.12.2026)

В журнале `014c8b7`: 9/9 safety PASS, SQLite TCP PASS, PG17 два POST-сценария PASS и cancelled GET **FAIL**, SILO **NOT RUN**, backend **319 passed / 22 skipped**. На новом коде **ещё нет PASS**. После исправления HTTP/1.0 socket cancellation добавлены 4 delayed HTTP теста, включая slow-drip и дополнительные real TCP сценарии concurrent dedup/truncated GET/deadline. **Один запуск**: `scripts/test_stage3_i_extended_matrix.cmd` (все три провайдера TCP+Qt+Chromium и backend); `scripts/test_stage3_i_extended_matrix.cmd --full` дополнительно по явному выбору запускает существующие 128MiB SQLite/PG17/SILO boundary, PostgreSQL rollback/SILO faults и 16MiB/8-client HTTP stress. При FAIL останавливается. Ожидаемые (НЕ измеренные) счётчики 13 HTTP, 5 Qt, 38 full PySide6, 323 backend passed/22 skipped. Логировать SHA, clean worktree, PASS/FAIL и cleanup каждой одноразовой БД/контейнера. Целевой 4vCPU/8GiB и **параллельные** 128MiB этим режимом ещё не сертифицируются. Полный план PowerShell и DoD — [stage3_i_batch_plan.md](stage3_i_batch_plan.md).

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

## Stage 3-I — тесты отмены HTTP (новый код, NOT RUN на Windows; 01.12.2026)

Подготовлены 4 дополнительных `frontend_2/tests/test_assets_api.py`: deadline vs cancel, delayed реальный HTTP GET abort, socket timeout и реальный задержанный POST abort. `test_gallery_ui.py` проверяет late-callback после Cancel, а существующий ImageDialog тест расширен модальной кнопкой отмены. Ожидается **9 HTTP + 5 Qt + 34 PySide6 всего**; это исключительно прогноз. В `frontend/tests/e2e/assets.spec.ts` встроены browser controlled-route POST/GET cancellation шаги — **не полный TCP fault backend test**. Приёмка сначала local, далее PySide6/React 3-provider E2E и отдельный backend; фиксировать точный SHA, ACTUAL PASS/FAIL, временную очистку и Docker Linux Engine. [Полные PowerShell команды и матрица открытых gates](stage3_transfer_cancellation.md). Старые 3-provider PASS и 310/22 backend относятся к прошлому SHA.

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

## Stage 3-I Qt — Windows rerun после исправления пустого MIME-фильтра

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

## Stage 3-I PySide6 Windows: подробная диагностика сбоя загрузки PNG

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

### Последнее уточнение PySide6 Windows E2E runner (до повторного прогона)

**Дополнительная профилактическая коррекция, НЕ проверенная Windows:** в новом Qt E2E вызов POST `/projects/{project_id}/assets/{asset_id}` для межпроектной связи теперь передаёт пустой JSON `{}`. REST endpoint объявляет обязательное тело `AssetLinkRequest` (его поле `display_name` необязательно); POST без тела потенциально получает HTTP 422 и прерывает ещё не пройденную часть теста. Уточнение внесено после фикса импортов. Ожидаемый backend count остаётся **306 passed / 22 skipped**, но до следующего Windows-прогона это только прогноз. Это не новое свидетельство PASS.

## Stage 3-I PySide6 Windows rerun after ModuleNotFoundError fix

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

## Stage 3-I — запуск нового нативного PySide6 E2E (НЕ ВЫПОЛНЕН НА WINDOWS)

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

## Stage 3-I — React SQLite/PostgreSQL17/SILO E2E: Windows PASS (30.11.2026)

**Фактический Windows-прогон** `cf95c08e81a69385064b7de609e4d42b95a0da8c`: `scripts/test_stage3_react_three_providers.cmd` проверил 4 новые unit, 10 unit SQLite runner и реальный Chromium Playwright `assets.spec.ts` по одному сценарию для SQLite, PostgreSQL17 и SILO/S3 — **PASS во всех трёх**. Финальные маркеры: `STAGE 3-F REACT BROWSER GATE PASSED`, `STAGE 3-I REACT POSTGRESQL17 ISOLATED BROWSER GALLERY E2E PASSED`, `STAGE 3-I REACT REAL SILO/S3 ISOLATED BROWSER GALLERY E2E PASSED`, `STAGE 3-I REACT THREE-PROVIDER ISOLATED BROWSER E2E PASSED`. Backend **300 passed / 22 skipped за 17.68s**. SQLite cleanup потребовал две попытки из-за временного Windows file lock; завершился PASS. Runner работает только с временными БД/контейнерами и случайными loopback-портами; проверить точный SHA перед сравнением с этим протоколом.

Повторять после изменения UI/API или перед окончательной приёмкой Stage 3-I:

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
.\scripts\test_stage3_react_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw 'React tri-provider E2E FAILED' }
.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw 'Backend regression FAILED' }
```

**Не путать с полным Stage 3-I:** PySide6 всё ещё требует реальной трёхпрофильной UI-интеграции; требуется отдельно проверить отмены и разрывы операций. GitHub Actions не запускать. Ранее написанное `NOT RUN Windows` относится к предыдущей версии без фактического журнала.

---

## Stage 3-I — React browser E2E with SQLite, PostgreSQL17 and real SILO (code NOT RUN Windows)

This new command invokes existing isolated SQLite React Playwright, then starts its **own fresh** disposable PostgreSQL17 and SILO, each with real Uvicorn, Vite, Chromium and `assets.spec.ts`. Each provider's API and Vite-proxied `/api/v1/storage/status` are checked to be ready and empty; an S3 wrong/foreign bucket/prefix or nonempty store aborts before mutating data. No working Docker Compose, persistent volumes, work DB, fixed port or GitHub Actions.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# Docker Desktop + Node.js + frontend npm ci and Chromium install required
.\scripts\test_stage3_react_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw 'React three-provider E2E FAIL' }
# Standard Python regression should include four new safety units:
.\scripts\test_backend.cmd
```

Expected dedicated new **4 unit tests**, full backend **300 passed/22 skipped** conditional on success; **not measured yet**. Successful markers for the two new cases: `STAGE 3-I REACT POSTGRESQL17 ISOLATED BROWSER GALLERY E2E PASSED` and `STAGE 3-I REACT REAL SILO/S3 ISOLATED BROWSER GALLERY E2E PASSED`, then overall `STAGE 3-I REACT THREE-PROVIDER ISOLATED BROWSER E2E PASSED`. Do not confuse a green React E2E with PySide6 three-provider live UI or complete 3-I. Verify process/container cleanup and Playwright screenshots/reports on failure. Qt native real backend integration is the next implementation stage.

---

## Stage 3-H — optimized PostgreSQL 128MiB GET Windows PASS (30.11.2026)

Exact tested SHA: `bc281fede0b094d8714840b52fd09f1994dfb997`. PG 4MiB and 128MiB +1 HTTP413, SHA and SQL row-count tests PASS; 5/5 real PG integration PASS twice, SILO live 6/6 PASS, full backend 296 passed/22 skipped. Full PG download 128MiB **1.897s / 67.48MiB/s**, peak Uvicorn Working Set before and after GET **365.26MiB**, 0 additional *lifetime high-water*, versus pre-optimization **1115.27MiB**. HTTP 503 corrupted original and HTTP 507 injected temp ENOSPC were observed in the real PG integration test. Same hardware 24 logical CPU, not target 4vCPU/8GiB/SSD. Resource peak for provider Docker not sampled, no concurrent 128MiB requests.

The new bounded verified PostgreSQL original reader is now **Windows accepted for one-client 128MiB**, not merely implemented. No need to rerun the 128MiB PG test unless the original route or backend memory behavior changes. Next live tests should run React and PySide6 UI on fresh SQLite, PG17 and SILO, then repeat full Stage3-I matrix and constrained resource checks. Test scripts remain isolated and must never use active developer data or fixed production ports.

---

**New download throughput fields (NOT RUN Windows):** both PG and SILO NFR-05 reports include download_wall_seconds and download_mib_per_second, alongside upload_wall_seconds, CPU and peak RSS. The 128MiB HTTP GET includes server-side SHA prevalidation and client-side SHA verification. Compare speed as well as memory after PostgreSQL chunked-bytea change; repeated server-side TOAST reads may cost time.

## Stage 3-H: Windows PG/SILO 128MiB evidence, PostgreSQL GET recheck commands

Windows 2026-11-30, tested SHA 106c9c8965ec64ba999d211f307b15a9b3b34020: both PostgreSQL17 and real SILO/S3 passed 4MiB smoke and full exact 128MiB (134217728 bytes) RGB TIFF upload HTTP 201, +1 byte rejected HTTP 413, SHA256 verified upon full GET, one Asset and no additional SQL rows/S3 records or blobs after rejection. Original SHA c21d9549d5f8949cd7dca0f40f7a63f87fe3b8cef18b71da9f9ecd08a2a2281d. PG atomic rollback suite 4/4 PASS and real SILO integration 6/6 PASS including client-injected GET/PUT EndpointConnectionError and restart/recovery; NOT physical interruption of a 128MiB transfer. Full backend regression 296 passed / 21 skipped in 17.45s. Host Windows 11, 24 logical CPUs; standard 4vCPU/8GiB/SSD not evidenced.

Actual 128MiB measurements: PG upload 9.535s, uvicorn process peak WS after POST 346.86MiB, before GET 364.23MiB, after GET 1115.27MiB (new lifetime high-water +751.05MiB), end WS 603.26MiB, CPU total 8.766s, DB 141.11MiB, provider Docker one-time snapshot 173.3MiB. SILO upload 3.471s, uvicorn peak after POST 254.66MiB, before GET 254.66MiB, after GET 341.24MiB (+86.58MiB), end WS 84.74MiB, CPU total 1.703s, data 128.22MiB, provider Docker one-time snapshot 223MiB. Docker memory metrics are current snapshots, NOT container peaks. Lifetime peak delta is not a direct allocation count.

Interpretation: NFR-05 functional 128MiB cap, 413, immutable SHA and no mutation PASS on observed Windows host for PG/SILO, but PostgreSQL original GET at ~1.09GiB for a single 128MiB object is a resource/scalability warning; this did NOT breach a separately specified numerical RSS limit, as none exists. Multi-client and constrained-resource acceptance remains OPEN.

POST-LOG UPDATE COMMITTED IN stage3, NOT RUN Windows: verified PG BYTEA original GET now uses up-to-1MiB SQL substring(data FROM offset FOR length) reads on one connection into an owned SpooledTemporaryFile (1MiB RAM, then disk). Entire size and SHA checked before HTTP 200, 503 for corrupt BLOB, 507 for temp ENOSPC, source closed on completion or ASGI cancellation. SQLite verified streaming preserved, S3 legacy GET unchanged. One new guarded real PostgreSQL integration case tests full-BYTEA old-read avoidance, valid bytes, corrupt original 503, temp disk 507 and cleanup; expected PG dedicated test selection 5 versus previously 4. Full backend regression would become 296 passed / 22 skipped only if new test is skipped without PG opt-in and all other tests pass. These are predictions, NOT observed results. SQL substring can repeatedly detoast on PG server, so lower uvicorn RSS might cost extra PG CPU/I/O and slower GET. No new performance claim until 128MiB Windows rerun.

Remain OPEN: real large-transfer TCP outages, parallel 128MiB GET/POST, temp-disk/handle metrics, constrained 4vCPU/8GiB, multi-provider UI E2E and full Stage3-I. GitHub Actions disabled by user; master unchanged.

Windows PowerShell commands (Docker Desktop must be available; runs only own disposable PG/SILO):

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
.\scripts\test_stage3_h_postgres_large.cmd
if ($LASTEXITCODE -ne 0) { throw 'Postgres smoke FAIL' }
.\scripts\test_stage3_h_postgres_large.cmd --full
if ($LASTEXITCODE -ne 0) { throw 'Postgres 128MiB FAIL' }
.\scripts\test_stage3_minio.cmd
if ($LASTEXITCODE -ne 0) { throw 'SILO regression FAIL' }
.\scripts\test_backend.cmd
```

Compare PostgreSQL backend_resources peak_before_download_mib, peak_after_download_mib, download_added_to_lifetime_peak_mib and cpu_seconds_total. A zero high-water increase is NOT zero allocations. New PostgreSQL SQL chunk approach may increase backend PostgreSQL server load. Do not run GitHub Actions.

---

## Stage 3-H — NEW PG17 + real SILO NFR-05 128MiB test commands, NOT RUN Windows (30.11.2026)

**Code ready in `stage3`**, new dedicated tests still require actual Windows evidence. Each default command starts a **fresh** PostgreSQL17 or pgsty/SILO Docker container and loopback Uvicorn, creates a 4MiB real TIFF, proves +1-byte rejection/immutable SHA and cleans only its own resources. `--full` explicitly uses exactly 128MiB, a temporary host file plus Docker storage and CPU/RSS measurements. `test_stage3_h_postgres_large.cmd` additionally runs the independent PG rollback acceptance; `test_stage3_h_s3_large.cmd` runs the live SILO Asset acceptance, including two new injected S3 client network-class failure/recovery tests. The latter use a real server but simulated `EndpointConnectionError`, NOT physical TCP outage mid-transfer. The tests must not operate on developer DBs, Compose, named volumes or fixed ports.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# Smoke: 4MiB TIFF and +1 byte; includes independent fault/rollback suites
.\scripts\test_stage3_h_postgres_large.cmd
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL NFR-05 smoke FAIL" }
.\scripts\test_stage3_h_s3_large.cmd
if ($LASTEXITCODE -ne 0) { throw "SILO/S3 NFR-05 smoke FAIL" }
# After both smokes PASS, check temporary host and Docker disk free space.
# Full: exact 128MiB TIFF and +1 byte; SHA-256, CPU/RSS, cleanup
.\scripts\test_stage3_h_postgres_large.cmd --full
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL NFR-05 128MiB FAIL" }
.\scripts\test_stage3_h_s3_large.cmd --full
if ($LASTEXITCODE -ne 0) { throw "SILO/S3 NFR-05 128MiB FAIL" }
.\scripts\test_backend.cmd
```

**Expected conditional counts:** PG dedicated new runner unit **5**; S3 new runner unit **3**; real SILO live integration previously **4**, now **6**; backend **296 passed/21 skipped**, only if Windows green. Save terminal log or pass optional `--report-json` directly to the Python runners when a persistent numeric report is wanted; CSV output is not created. Full success markers: `STAGE 3-H POSTGRESQL17 NFR-05 128MIB BOUNDARY AND SHA PASSED` and `STAGE 3-H REAL SILO/S3 NFR-05 128MIB BOUNDARY AND SHA PASSED`. Each provider's Docker memory is a one-time snapshot, NOT peak. Actual process peak RSS means lifetime high-water, NOT zero-allocations. Separate 4vCPU/8GiB/SSD stress and faults remain.

---

## Stage 3-H — PG17/SILO 1000 Asset NFR-04 Windows acceptance recorded (30.11.2026)

**Observed source SHA `5a823747e70ca07fc958e5deaaa5144b2dda0cfd`:** both provider 5-Asset smoke scripts PASS, PG p95 **16.818ms** / SILO p95 **12.670ms** (5 samples each); both explicit 1000 genuine 1MiB PNG full scripts PASS with page 50 / five warmups / 30 samples, PG p50 **18.299ms** p95 **20.329ms** and SILO p50 **12.746ms** p95 **13.956ms**; SHA integrity and complete pagination PASS. Backend peak WS PG **105.58MiB**, SILO **97.50MiB**; full regression **287 passed / 19 skipped**. 1000-Asset DB/storage footprint PG **1065.09MiB**, SILO **1074.95MiB**. Each source had temporary Docker + Uvicorn, no named volumes. **NFR-04 ≤ 2s p95 accepted on that Windows host**; container stats are only one-time snapshots, 4vCPU/8GiB/SSD and NFR-05 128MiB not claimed. Corrected wrapper entrypoint `run_stage3_h_provider_load.py` verified by 8/8 unit tests.

The next 3-H provider gates are dedicated PostgreSQL17/SILO 128MiB uploads and +1 413, SHA-verifying GET and resource profiling, provider faults/restart and concurrency; do not infer them from this 1MiB NFR-04 run. The instructor has approved the course's own Image Dataset Manager topic, confirmed by project owner; no repeat topic confirmation is necessary. Public Git and LMS link remain separate. GitHub Actions disabled and not part of these tests.

---

## Stage3-H PG/S3 load corrected Windows commands — rerun required (30.11.2026)

The Windows log from tested SHA `4b11c6b8182aa967135c68e4cbbd5f6a9ceac0dd` shows **6/6 provider runner unit tests PASS** and full backend **285 passed/19 skipped**, but *all four* PostgreSQL/SILO smoke/full commands stopped immediately before Docker start due to a typo in .cmd: `scripts/run_stage3_provider_load.py` does not exist. Actual entrypoint is `scripts/run_stage3_h_provider_load.py`. This has been corrected in both wrappers; each now checks the Python path. Two new parameterized regression test instances verify the wrapper target and arguments (new code **NOT RUN Windows**). NFR p50/p95 and resource metrics were not measured by the failed attempts.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# Optional one-time check of the corrected Python runner path:
Test-Path .\scripts\run_stage3_h_provider_load.py
# PG17 then SILO: both default to 5 genuine PNG Assets:
.\scripts\test_stage3_h_postgres_load.cmd
.\scripts\test_stage3_h_s3_load.cmd
# Only after both small tests succeed, and Docker space is sufficient:
.\scripts\test_stage3_h_postgres_load.cmd --full
.\scripts\test_stage3_h_s3_load.cmd --full
.\scripts\test_backend.cmd
```

Expect the new unit suite **8 passed** and full backend **287 passed / 19 skipped**, only if measured. Individual full runs add 1000 unique genuine >=1MiB PNGs, 5 warmups, 30 first-page latency samples, p50/p95, original SHA checks, and server/container resource reporting; no working databases, containers or GitHub Actions touched. Send the actual final markers and JSON reports for each provider to establish acceptance.

---

## Stage 3-H — new real PostgreSQL17 and SILO 1000-Asset NFR-04 benchmark (Windows gate NOT RUN)

Use the same verified deterministic PNG/Asset first-page HTTP workload for each real provider. Default scripts are **5 real PNG Assets**; explicit `--full` means **1000 Assets of ~1MiB**, 5 warmups, 30 GET samples, pagination of all Asset IDs and SHA+WebP checks. Each test spawns its own disposable PostgreSQL17 or SILO container with **random 127.0.0.1** port, its own Uvicorn, temporary DB/bucket, and never uses active project data or Compose. The SILO image may need downloading; for full 1000-Asset runs ensure several GiB free in Docker VM and host temp space. The benchmark records measured backend CPU/peak working set, p50/p95, provider one-time `docker stats`, and PostgreSQL/SILO footprint. The `docker stats` numbers are **not provider peak RSS** and full performance requires a separate 4vCPU/8GiB/SSD baseline. NFR-04 p95 gate=2000ms. No CSV, no GitHub Actions.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# First: dedicated unit tests and two separate 5-Asset smoke runs:
.\scripts\test_stage3_h_postgres_load.cmd
.\scripts\test_stage3_h_s3_load.cmd
# Only if both smokes PASS and Docker disk space is sufficient:
.\scripts\test_stage3_h_postgres_load.cmd --full
.\scripts\test_stage3_h_s3_load.cmd --full
# Full local backend regression:
.\scripts\test_backend.cmd
```

The scripts call `backend/tests/unit/test_stage3_h_provider_load_runner.py` before starting Docker. Expected dedicated suite **6 tests**, backend **285 passed/19 skipped** if everything passes; **these are predictions, not Windows results**. If a test fails, inspect the error phase and log without exposing generated credentials. Each full run consumes roughly >=1GiB in temporary Docker storage and may consume additional data space; early host free-space checks do not fully represent Docker VM free space. No user DB/volume should be overwritten; container cleanup is a mandatory gate. Next is provider-specific NFR-05 128MiB and fault tests. Functional SQLite/PG/SILO REST parity was previously confirmed; it is not a substitute for measured 1000-Asset load.

---

## Stage3 — confirmed GitHub repository and functional parity; isolate local Git auth failure (30.11.2026)

The private GitHub repository `VorotilovRoman/Dataset_manager` **exists**, confirmed via connected GitHub with permissions to read and push. Local Git `Repository not found` does NOT mean a nonexistent remote. It often means Git HTTPS credentials do not have access (or a URL/rewrite configuration issue). The connector's credentials do not automatically grant a Windows Git process access.

On tested Windows SHA `dbb3641307a93513ef18de0549bec50012547c71`, the attached parity log shows **2/2** SQLite + in-memory S3 common REST, **4/4** disposable PostgreSQL17 asset cases, **4/4** SILO runner tests and **4/4** real SILO Asset tests, all PASS with test containers stopped. The top-level `STAGE 3 ASSET REST FOUR-PROVIDER PARITY PASSED` final line is not in the pasted log; record provider results separately rather than claiming an unseen umbrella marker. These are correctness/parity checks, NOT 1000-Asset PostgreSQL/SILO NFR-04/NFR-05 performance evidence.

Windows diagnostics and optional local login repair (interactive; do not print tokens):

```powershell
git remote -v
gh auth status -h github.com
git config --show-origin --get-all credential.helper
# Only if the GitHub CLI is available and login is missing/for another account:
gh auth login -h github.com -p https -w
gh auth setup-git
git ls-remote origin refs/heads/stage3
git pull --ff-only origin stage3
```

`git ls-remote` must return the branch SHA with a successful exit status; only then does an authenticated fetch work. If the remote URL shown is not `https://github.com/VorotilovRoman/Dataset_manager.git`, inspect any Git URL `insteadOf` rewrites before changing settings. Never paste credentials into a report. Next tests: isolated PostgreSQL/SILO **1000 real images / first-page p95**, resource and 128MiB boundary, faults and UI E2E, not GitHub Actions (disabled).

---

## Stage 3-H — TCP Windows PASS; next isolated PostgreSQL/S3 REST parity (30.11.2026)

Windows evidence at exact `ec7d3edef74d2577373f09200c40aeed6c52ffa5`: 4/4 TCP runner units, 4MiB smoke (3 actual client TCP closes + 4 parallel GET and SHA + recovery), 16MiB `--full` (6 closes + 8 parallel SHA-verifying GET + recovery) both PASS. Full backend **279 passed, 19 skipped**. Peaks 111.12MiB / 156.25MiB; no residual named temp files or crash. Final duplicate smoke attempt in the pasted log has only its startup line, so its outcome is **unknown**; this does not invalidate the earlier PASS. Local `git pull` returns `Repository not found`; check GitHub auth separately and compare the full local SHA with published head. Do not infer that failed pull updated anything.

**Next commands (requires Docker Desktop running for disposable PostgreSQL17 + SILO; no existing Compose database or bucket is touched):**

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# Quick local provider parity + disposable real PostgreSQL and S3:
.\scripts\test_stage3_parity.cmd
# If parity fails, isolate providers:
.\scripts\test_stage3_postgres.cmd
.\scripts\test_stage3_minio.cmd
```

`test_stage3_parity.cmd` is a real provider-specific functional check, not the complete Stage3-H load/performance acceptance: need separate 1000 genuine Asset PG/S3 loads, p95 first-page results, backend RSS/CPU, concurrency, S3 faults/recovery and 4vCPU/8GiB hardware. Do not run GitHub Actions (disabled by project decision).

---

## Stage 3-H — real TCP disconnect + concurrent HTTP GET, Windows verification pending (30.11.2026)

**Accepted earlier Windows local SHA `49957165e1008924391e6337fc33dafe89c12851`**: Asset API **16/16 PASS** (including SQLite temporary spool exhaustion HTTP 507, four simultaneous verified SQLite readers), 4MiB isolated smoke PASS, large-upload unit 5/5 PASS; full backend **275 passed / 19 skipped**. That log contains **no 128MiB rerun**; the earlier successful 128MiB gate remains historical evidence. `git pull` `Repository not found` needs separate GitHub authentication correction.

New dedicated commands after `git switch stage3` and successfully syncing the exact HEAD:

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# Unit tests + real local TCP close/4 concurrent HTTP GET smoke (4MiB):
.\scripts\test_stage3_h_http_faults.cmd
# Explicit heavier 16MiB / eight sockets / six early closes:
.\scripts\test_stage3_h_http_faults.cmd --full
# Existing regression suite, including four new runner units:
.\scripts\test_backend.cmd
```

The new runner uses only a fresh local SQLite/Uvicorn bound to **127.0.0.1**, no Docker/Vite/working databases, and validates SHA after concurrent requests. Its TMP/TEMP/TMPDIR only affect the temporary child backend. **New code NOT RUN Windows**: expected four new unit cases; if all green full backend should reach **279 passed / 19 skipped**. A successful client-side TCP shutdown does not prove the server cancelled before completing send; an empty named-temp folder does not prove anonymous OS handles are absent. Avoid recording this as full fault-recovery acceptance until actual logs, additional constrained-disk and multi-store checks. GitHub Actions are disabled, do not run.

---

## Stage 3-H — next Windows gate: SQLite temp disk failures and parallel verified original readers

At **`b5ea67fb5b10f9e78ee9863a0f5b3f0b2cd8ddf9`** the user's Windows logs confirm **13/13 asset API tests**, 5/5 large runner tests, 4MiB smoke/128MiB full exact-limit SHA/413 PASS, full backend **272 passed, 19 skipped**. The ASGI normal/send-cancellation temporary-spool cleanup wrapper is verified by three test instances. Latest 128MiB process peak Working Set **470.21MiB** after both POST and GET; GET added **0.0MiB to previously recorded peak**, not zero memory allocation.

**New code, NOT RUN Windows:** temporary spool ENOSPC/Windows disk-full returns JSON HTTP `507 TEMP_STORAGE_FULL` *before* original bytes are sent; other temporary I/O errors return `503 TEMP_STORAGE_UNAVAILABLE`, while database BLOB SHA corruption is still `503 ASSET_INTEGRITY_ERROR`. Three added integration cases test allocation/write fault and four simultaneous verified readers with distinct closed spools (no working DB affected). Expected 16 integration tests and backend 275 passed/19 skipped if successful, not a measured result.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# Actual temporary SQLite, no Docker, no working DB:
.\.venv\Scripts\python.exe -m pytest backend\tests\integration\test_asset_api.py -v
.\scripts\test_stage3_h_large_upload.cmd
# Optional full original 128MiB/GET SHA and resource recheck:
.\scripts\test_stage3_h_large_upload.cmd --full
.\scripts\test_backend.cmd
```

If GitHub is inaccessible (e.g. `remote: Repository not found`), a failed pull does **not** update the branch; compare `git rev-parse HEAD` against the published current `stage3` commit before interpreting tests. Test-injected disk full is deliberately not a real disk saturation experiment. Actual TCP socket disconnect and multi-client concurrent HTTP stress remain separate acceptance gates. Actions are disabled and must not be used as a substitute for local Windows testing.

---

## Stage 3-H — Windows verified SQLite GET accepted; ASGI cancellation cleanup gate to run

Actual evidence on Windows SHA `40ff648c465917e3ce5ebf83bf2bed39bf271466`: 10/10 API tests, 5/5 large runner unit tests, 4MiB smoke, 128MiB boundary/SHA and full backend **269 passed/19 skipped**. Process lifetime peak for 128MiB after GET **470.72MiB** vs old legacy GET peak **599.82MiB**; no increase above pre-GET high-water, but not a zero-allocation assertion. New cancellation cleanup wrapper and 3 ASGI test instances committed, **NOT RUN Windows**. For the next local validation:

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# Simulated ASGI cancellation and existing integration tests:
.\.venv\Scripts\python.exe -m pytest backend\tests\integration\test_asset_api.py -v
# Small isolated temporary SQLite and actual HTTP stream:
.\scripts\test_stage3_h_large_upload.cmd
# Full 128MiB integrity, SHA, RSS and cleanup:
.\scripts\test_stage3_h_large_upload.cmd --full
.\scripts\test_backend.cmd
```

Three ASGI response tests are added to the existing 10 API tests; expect **13 tests** if collected, not a claim of execution. The cancellation tests use simulated ASGI exceptions and verify source close; a real client-side TCP disconnect and temp-disk capacity/parallel requests are still OPEN. A failed GitHub pull (`Repository not found`) never updates the local branch, even when it prints an apparently up-to-date tracking state. GitHub Actions remain disabled.

---

## Stage 3-H — SQLite incremental GET verified spool: Windows gate (new implementation, NOT RUN)

The previous Windows verification of `30da85b` finished **27/27 image inspection PASS, 266 backend passed/19 skipped**, accepting the corrected EXIF test. The next change adds a SQLite-only BLOB reader using Python `sqlite3.blobopen` in ≤1MiB increments, verifies full SHA256 and length into a `SpooledTemporaryFile` that rolls to **temporary disk**, and streams the verified snapshot via HTTP with `Content-Length`. That preserves 503 for corrupt/missing originals *before* sending success headers. Legacy PostgreSQL/S3 are unchanged; no live DB, migration or external service is modified by the tests. Three new integration checks bring expected backend **269 passed/19 skipped** if successful; this number is **not** a measured result on the new commit.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
.\.venv\Scripts\python.exe -m pytest backend\tests\integration\test_asset_api.py -v
.\scripts\test_stage3_h_large_upload.cmd
# Real 128MiB GET memory and SHA acceptance; verify free temporary disk:
.\scripts\test_stage3_h_large_upload.cmd --full
.\scripts\test_backend.cmd
```

Examine `backend_resources.peak_rss_mib_before_download`, `peak_rss_added_during_download_mib`, `peak_rss_mib_after_download`, SHA, and the final cleanup marker. **Do not assume GET RSS reduced** until results are measured. The spool requires temp disk: upload handling and downloaded verified original each use bounded memory but incur disk I/O. For incomplete/disconnected GET and real PostgreSQL/S3, additional fault and performance tests remain necessary. If `git pull` fails with `Repository not found`, the local SHA must be compared with the published GitHub branch head; a failed pull does not update the local repository. GitHub Actions are disabled and should not be run.

---

## Stage 3-H: preview optimization verified in HTTP load; failing EXIF spy test corrected but NOT RUN Windows

Measured on `16f136692fadc6fa05606522dd7674dbb661c233`: independent 4/16/64/128MiB TIFF uploads PASS (status smoke/smoke/profile/full respectively), +1 byte HTTP413, original SHA/download PASS. Peak *after POST* 106.56/134.66/278.51/**470.49MiB**, 128MiB peak pre-optimization 596.98MiB, saving **126.49MiB/21.2%**. After 128MiB GET lifetime process peak **599.82MiB**, showing SQL LargeBinary GET still allocates substantially; not an end-to-end bounded-memory result. On that same exact SHA the sole regression failure came from a test that globally monkeypatched `PIL.ImageOps.exif_transpose`, recording both full-resolution Pillow calls and preview's 128×43 call. New correction patches only `thumbnail_module.ImageOps` binding so the expectation applies to the function under test; code correction **NOT RUN Windows**.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
.\\.venv\\Scripts\\python.exe -m pytest backend\\tests\\unit\\test_image_inspection.py -v
.\\scripts\\test_backend.cmd
```

Expected on corrected version: 27/27 image inspection and 266 passed/19 skipped backend, contingent on actual Windows run. Do not interpret a failed Git pull as a successful sync; verify printed SHA matches published head. GitHub Actions intentionally disabled. Subsequent NFR-05 work is provider-aware bounded GET streaming and hash verification; do not change live SQL tables or assume a numerical 128MiB process RSS threshold.

---

## Stage 3-H — accepted 4/128MiB SQLite file limits; verify optimized large RGB thumbnail (30.11.2026)

**Latest Windows log:** `31cf89c1e573074ef54208ef0b62978b6660d824` 5/5 large-upload unit, 4MiB smoke PASS, 128MiB TIFF boundary/size+1 SHA integrity PASS, backend 263 passed/19 skipped. Baseline and peak for 128MiB: **81.58→596.98MiB** (+515.40MiB) after POST; peak 599.53MiB after GET. No claim that memory use is limited to 128MiB: SQL upload/download still materialize BLOBs. **New RGB-preview optimization is NOT RUN Windows**.

Commands for the new code (fresh temporary SQLite/uvicorn per invocation; no Docker or fixed port):

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
# First run all thumbnail unit and the corrected 4MiB smoke:
.\.venv\Scripts\python.exe -m pytest backend\tests\unit\test_image_inspection.py -v
.\scripts\test_stage3_h_large_upload.cmd
# Intermediate samples are explicit and independent:
.\.venv\Scripts\python.exe scripts\run_stage3_large_upload.py --size-mib 16
.\.venv\Scripts\python.exe scripts\run_stage3_large_upload.py --profile --size-mib 64
# Recheck full memory, sha and 128MiB +1 byte refusal:
.\scripts\test_stage3_h_large_upload.cmd --full
.\scripts\test_backend.cmd
```

Output per run includes `backend_resources.baseline_working_set_mib`, `peak_rss_added_during_upload_mib` and `peak_rss_mib_after_upload`; collect those values at 4/16/64/128MiB for same Windows machine and seed. Comparison baseline pre-optimization: 4MiB +28.10MiB peak, 128MiB +515.40MiB peak. **These resource improvements are unverified until actual Windows measurements.** 128MiB is the *original upload limit*, not a numerical RSS ceiling. The 64MiB profiling flag must be explicitly opted into; `--full` still uses fixed 128MiB. Optional `--report-json` needs an existing output directory; never create CSV by default. If `git pull` fails (`Repository not found` or `github.com:443` timeout), compare `git rev-parse HEAD` against the published branch head and do not assume synchronization succeeded. GitHub Actions intentionally disabled.

---

## Stage 3-H — Windows 128MiB limit PASS; corrected small smoke pending new run (30.11.2026)

Local `125a54ef`: 4/4 large runner tests PASS; 4MiB smoke failed at size+1 check because active API limit remained 128MiB. Explicit `--full`: 128MiB exact file upload 201, +1 byte 413, single Asset and SHA verified on download, peak uvicorn WS **597.11MiB after POST and 600.13MiB after GET**; backend 262 passed, 19 skipped. This is a successful boundary and integrity check, *not* proof of bounded memory. The runner now explicitly sets the *isolated backend* `MAX_UPLOAD_BYTES` to 4MiB for smoke (128MiB unchanged for full), checks safe HTTP code and records baseline RSS, incremental peak during POST, and end-of-upload/download working sets. Added real temporary-SQLite HTTP test at exact 1MiB and +1 byte. **New code NOT RUN Windows; expect five dedicated tests.**

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
.\scripts\test_stage3_h_large_upload.cmd
# Full run only if 4MiB smoke passed:
.\scripts\test_stage3_h_large_upload.cmd --full
.\scripts\test_backend.cmd
```

If `git pull` reports a connection timeout on github.com:443, it is a network transport failure. Do not assume a successful fetch. The current local SHA must be checked against the GitHub branch head after connectivity is restored. No GitHub Actions (disabled). For further performance work, compare 4/16/64/128MiB peak-vs-baseline and review SQL `source.read()` / `read_original` BLOB materialization. **Do not interpret the NFR-05 128MiB file cap as a numeric 128MiB RSS limit.** All new tests only touch newly generated temporary SQLite data; cleanup remains mandatory.

---

## Stage 3-H — accepted SQLite 1000-Asset CPU/RSS measurement; 128MiB NFR-05 probe pending Windows

On `eab74ae38168e1e64c17bed31960b6ec18a17e53`: 10/10 unit PASS, 1000/1000 real SQLite assets and first-page p95 **16.845ms** (30 samples after 5 warmups), process PID 24772 peak working set **102.82MiB** / CPU **24.344s** / 49.442s wall / SQLite **1018.16MiB**; backend regression **258 passed, 19 skipped**. Previous 4.18MiB/0 CPU sample was from virtualenv redirector and is invalid. CPU/RSS measuring code is now verified on Windows. This does not measure a single 128MiB upload.

The new safe NFR-05 probe is independent of the 1000-Asset p95 test. `scripts/test_stage3_h_large_upload.cmd` first executes four dedicated TIFF/stream/argument/loopback unit tests, then creates one new temporary SQLite/uvicorn instance and tests an exactly 4MiB TIFF. Use `--full` explicitly to generate and POST a real **128MiB RGB TIFF** (about 44.7M pixels, below 80M decode limit) in ≤1MiB chunks; verifies 201 with SHA, rejects the same original with 1 extra byte as 413, preserves one catalogue record, streams/downloads original and validates SHA. Reports peak uvicorn process working set after POST and again after download. **The 128MiB limit applies to file size**; RSS is measured without silently assuming a 128MiB RAM ceiling. Reserve sufficient disk/CPU/RAM for SQL BLOB and large image decoding; do not use this on a working storage. New code is **NOT RUN Windows**, so do not mark NFR-05 accepted until observed logs; do not run GitHub Actions.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
.\scripts\test_stage3_h_large_upload.cmd
# If the smoke passed and sufficient resources remain:
.\scripts\test_stage3_h_large_upload.cmd --full
.\scripts\test_backend.cmd
```

No CSV is emitted. `--report-json` is available when invoking `scripts/run_stage3_large_upload.py` directly, and requires an existing directory. Only the test-created loopback backend and temporary SQLite are affected; cleanup is required for success. `git pull` on prodis still yields `Repository not found`; verify the exact SHA before trusting any new run.

---

## Stage 3-H — Windows venv PID fix: rerun CPU/peak RSS gate (30.11.2026)

Evidence `6122aace`: full SQLite 1000-Asset NFR-04 PASS, p95 13.442ms/30 samples, 8 unit PASS, backend regression 256 passed/19 skipped. **Ignore** old `peak_working_set_mib=4.18` and `cpu_seconds_during_load=0.0`: they were measured from Windows virtualenv redirector. New isolated runner bypasses it with Python's base executable and `__PYVENV_LAUNCHER__` so the observed PID is the real uvicorn process; two new unit tests verify the setup and executable PID. This new fix is **NOT RUN Windows**. Keep low 1MiB/image load separate from the future 128MiB upload RSS stress.

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
.\scripts\test_stage3_h_load.cmd
.\scripts\test_stage3_h_load.cmd --full
.\scripts\test_backend.cmd
```

Expected **10 unit tests**; `backend_resources.available=true` with nonzero `cpu_seconds_during_load` and credible `peak_working_set_mib`. If metrics are unavailable, do not claim RSS PASS, even if p95 passes. If `git pull` returns `Repository not found`, fix GitHub authentication or obtain the exact new SHA using the authorized path before testing; a failed pull must not be treated as successful synchronization. The runner uses only a fresh temporary SQLite, never a working DB.

---

## Stage 3-H: SQLite 1000-Asset load PASSED Windows; resource measurement to verify

Latest evidence at `0286afc5`: 6 unit tests, 5- and 20-Asset smokes PASS, 1000/1000 genuine 1 MiB PNG upload PASS, full pages + SHA/WebP integrity PASS, after five warmups 30 HTTP first-page requests of 50 entries: p50=12.601 ms, p95=13.980 ms, max=14.020 ms (limit 2000 ms). Existing isolated DB was safely managed; backend 252 passed / 19 skipped from the previous regression log. This certifies only the observed Windows **SQLite sub-gate**, not the whole 3-H.

New commit adds Windows PSAPI/Linux procfs resource snapshots to the same runner. On Windows, after syncing `stage3`, run `.\scripts\test_stage3_h_load.cmd` (expected now **8** unit tests + small smoke), optionally `.\scripts\test_stage3_h_load.cmd --full` (1000 real assets, disk requirement as documented below). For opt-in persistent JSON: `New-Item -ItemType Directory -Force reports`, then `.\.venv\Scripts\python.exe scripts\run_stage3_load.py --full --report-json reports\stage3_h_sqlite_resources.json`. CPU time means only uvicorn-process CPU during load (not entire host). Peak working set means OS-recorded process peak since start, not 128MiB input stress; SQLite footprint covers db/WAL/SHM/journal. Missing OS metrics are `null`/`available=false`, never zero. New code still **NOT RUN Windows**. No CSV generated. Profile-specific PostgreSQL/S3 benchmark and 128MiB upload RSS are separate future gates.

---

## Stage 3-H Windows load failure — diagnostic retry (30.11.2026)

Observed `4fa9520`: four runner unit PASSED, five real PNGs uploaded to fresh SQLite, p95 13.188 ms on five requests; the 1000-Asset run failed before printing the first 100-object marker with `Isolated HTTP request failed`. The updated runner now prints current phase, image number and completed uploads, backend exit code, exception type/errno/WinError, and a sanitized limited backend-log tail before temporary cleanup. This diagnostic change itself is not Windows-verified. After syncing `stage3`, run `scripts\test_stage3_h_load.cmd`; for 20 objects `.venv\Scripts\python.exe scripts\run_stage3_load.py --count 20 --iterations 5` (still only smoke); then explicit `scripts\test_stage3_h_load.cmd --full` when adequate disk is free. Neither 5 nor 20 records qualifies for NFR-04; no retries are applied to POST uploads, avoiding ambiguous-write double-counting. Cleanup does not modify an existing DB or user process.

---

## Stage 3-H — isolated SQLite Asset load (code prepared, Windows NOT RUN)

From repo root: `scripts\test_stage3_h_load.cmd` performs 4 deterministic unit tests and a 5-Asset smoke; it does **not** certify NFR-04. Explicit `scripts\test_stage3_h_load.cmd --full` prepares 1000 real unique >=1 MiB PNG originals on a new temporary SQLite backend, checks full pagination and SHA/WebP, warms five times and measures >=30 HTTP GET pages of 50, then exits FAIL if nearest-rank p95 exceeds 2000ms. Reserve >=3.5 GiB free disk and allow significant processing/disk writes. The script starts only its own loopback backend, never the developer's 8000/5173 processes, .env, Docker or existing storage; cleanup must succeed. For machine-readable JSON use `.venv\Scripts\python.exe scripts\run_stage3_load.py --full --report-json reports\stage3_h_sqlite.json` only after creating `reports` manually. No CSV created. This is one SQLite NFR slice; not equivalent to full 3-H or 3-I.

---

## Stage 3-F accepted; Stage 3-G PySide6 — новый код, Windows NOT RUN

Принятый Windows журнал 20261130-092544: React 10 runner unit PASS, Chromium 1 PASS, temporary SQLite cleanup attempt2 success, 248 backend passed/19 skipped twice, 32 Stage3 image unit passed, pip check clean. 3-F ACCEPTED в проверенном объёме.

Первичная проверка PySide6 (без Docker/рабочей базы):
```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_qt.cmd
.\scripts\test_backend.cmd
```
Тесты новой галереи: 4 local HTTP-client tests, 4 offscreen Qt widget tests, затем полная регрессия frontend_2 и Qt smoke. Это **ожидания**, новый код ещё не тестировался на Windows.

Внимание: на машине C:\Users\prodis pull возвращает Repository not found, поэтому проверить Git remote URL/учётную запись/права (git remote -v, git log -1 --format=%H, gh auth status, git ls-remote origin refs/heads/stage3). Не раскрывать токены. GitHub Actions отключён.

---

## Stage 3-F — Chromium 1 PASS, Windows Temp SQLite cleanup WinError32 (patch NOT RUN)

На cb5a4a1 подтверждены 7 unit PASS/0.38s, Chromium Playwright 1 PASS/9.2s, backend 245 passed/19 skipped/40.04s. Временные backend/Vite были остановлены, но удаление SQLite внутри TemporaryDirectory вызвало WinError 32: общий CMD FAILED. Установка Chromium **не требуется**. Новый runner повторяет удаление только собственной test-only папки до 12 раз и не сообщает полный PASS при неудаче.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_react_browser.cmd
.\scripts\test_backend.cmd
```
Новый код **NOT RUN**, ожидается 10 unit + 1 Chromium, backend около 248/19. При постоянном lock будет указан только путь своей папки для последующей ручной очистки; рабочие БД/контейнеры не используются. GitHub Actions отключён.

---
## Stage 3-F — новый Windows-результат: backend PASS 242/19, browser runner TimeoutError (исправление ожидает прогона)

На `fb627a6`: `test_stage3_react_browser.cmd` **4 unit passed / 0.20s**, SQLite 0001→0003 и Vite 6.4.6 готовы, но **`TimeoutError` до Chromium/Playwright**; тест UI не выполнен. `test_backend.cmd` — **242 passed / 19 skipped / 46.71s**. Общая подсказка «установить Chromium» из старого CMD не относится к наблюдённому сбою.

Кодовый fix: повторяемое с контролируемым дедлайном подтверждение **прямого backend storage status**, затем **Vite proxy storage status**, только при временных ошибках соединения. Получение HTTP 401, чужого провайдера или непустой DB — без повторов, немедленный FAIL. Каждая стадия пишет имя; при тайм-ауте печатаются число попыток и последняя временная ошибка.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_react_browser.cmd
.\scripts\test_backend.cmd
```

Ожидаемые, но ещё **NOT RUN**: семь safety-unit тестов и один реальный Chromium test; полная backend матрица ~245/19. Никакие сервисы, хранилища или порты существующего окружения не изменяются. GitHub Actions не проверять.

---

## Stage 3-F — самостоятельный изолированный Playwright acceptance (Windows; новый код NOT RUN)

**Последний подтверждённый UI результат:** `scripts/test_stage3_react.cmd` **PASS** на `668539b` (TypeScript `tsc -b`, Vite 6.4.6, 1585 transformed, production build 7.40s). Browser E2E ещё не был запущен.

Запуск **не требует остановки вашего API/Frontend и не использует существующее хранилище**. Скрипт создаёт новую временную SQLite и процессы backend/Vite на случайных портах, проверяет пустой backend *через Vite proxy*, затем выполняет один Playwright тест. В конце завершает только свои процессы и удаляет временную базу.

```powershell
git switch stage3
git pull --ff-only origin stage3
# Если Chromium ранее не установлен (однократно):
cd frontend
npx playwright install chromium
cd ..
# Приёмка через временную SQLite, без существующих сервисов:
.\scripts\test_stage3_react_browser.cmd
.\scripts\test_backend.cmd
```

**Ожидается, не фактический PASS:** `test_stage3_react_browser.cmd`: 4 safety-unit PASS + 1 Chromium Playwright PASS + маркер `STAGE 3-F REACT BROWSER GATE PASSED`; последующая полная backend матрица ~242 passed/19 skipped. Если нет браузера, runner вернёт ошибку; не следует вместо него вручную задавать `IDM_E2E_STAGE3_ISOLATED=1` при работе с существующим API, поскольку глобальные Asset BLOB не удаляются с завершением проекта. GitHub Actions выключен.

---

## Stage 3-F — React-галерея, новый код; build/E2E Windows НЕ ПРОВЕРЕНЫ

**Подтверждённая основа:** четыре provider-исполнения одного Asset REST helper (SQLite и MemoryS3 2 PASS, PostgreSQL17 4 PASS, live SILO 4 PASS), Asset HTTP 29 PASS, общий backend **238 passed / 19 skipped / 44.20 s** на `0550c89`. Сборка UI к этим результатам **не относится**.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_react.cmd
```

Скрипт проверяет Node/npm, устанавливает зависимости по lockfile при необходимости, запускает `frontend/npm run build` с TypeScript `strict` и Vite. **Браузерный тест нельзя запускать на рабочей базе:** для него нужны запущенные изолированные временные backend+Vite, `IDM_E2E_TOKEN` от временного backend и `IDM_E2E_STAGE3_ISOLATED=1`. В таком окружении:

```powershell
cd frontend
npx playwright test tests/e2e/assets.spec.ts
```

Playwright использует настоящий API и проверяет загрузку, защищённые изображения, zoom/reset, скачивание, поиск, MIME, пачку с ожидаемой ошибкой; не удалённые физически global SHA Asset остаются только во временном тестовом хранилище. Для приёмки Stage 3-F нужно приложить реальные результаты build и Playwright + сохранить PASS Stage 2 браузерных тестов. **Любое ожидаемое число тестов до запуска не является PASS.** GitHub Actions отключён, не запускать.

---
## Stage 3 — общий четырёхпрофильный Asset REST parity (новые тесты NOT RUN)

Реальный SILO/MinIO **ACCEPTED Windows на предыдущем коде**: 4 mocked unit + 3 живых boto3/HTTP теста, тестовый контейнер остановлен; общий backend 236 passed / 17 skipped. Новый parity набор вызывает **один** Python helper без различий логики для временной SQLite, MemoryS3Client, реальной PostgreSQL17 и реального SILO (обе последние через ранее созданные изолированные Docker-runners).

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_parity.cmd
.\scripts\test_stage3_api.cmd
.\scripts\test_backend.cmd
```

Ожидается 2 local SQLite/S3 parity PASS, выделенный PostgreSQL runner **4 Stage3 passed**, S3 runner **4 safety-unit + 4 real S3 tests**, затем **29 Asset API passed**, и полный backend ориентировочно **238 passed / 19 skipped** (2 новых настоящих PG/SILO теста штатно skipped вне временных Docker). Следует приложить полный pytest trace при ошибке; ожидаемые числа не означают фактическую приёмку. **Docker Desktop нужен лишь для двух disposable runners**, стабильные порты и рабочие БД/Compose не задействуются. GitHub Actions отключён, не запускать.

---

## Stage 3-D — настоящий временный S3/SILO (MinIO-compatible), новый gate NOT RUN

**Подтверждено на Windows до нового runner:** `scripts/test_stage3_s3.cmd` — 17 passed / 5.33 s; `scripts/test_stage3_api.cmd` — 27 passed / 16.75 s; `scripts/test_backend.cmd` — 232 passed / 14 skipped / 37.63 s. Эти тесты использовали `MemoryS3Client`, реальный SILO/MinIO ещё не проверялся.

Для проверки **на настоящем pgsty/SILO** нужен запущенный Docker Desktop. Скрипт создаёт и удаляет **только новый** случайный контейнер без тома и использует динамический localhost-порт. Ни одна рабочая БД, Compose, bucket или контейнер не затрагиваются.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_minio.cmd
.\scripts\test_backend.cmd
```

**Ожидаемые (ещё не полученные!) результаты:** safety unit runner **4 passed**, настоящие S3 boto3+FastAPI acceptance **3 passed**, полный backend ориентировочно **236 passed / 17 skipped** (3 live tests помечены skip для обычного прогона). Если Docker Desktop недоступен, команда вернёт ошибку, а не ложный PASS. Тесты принудительно запрещают endpoint вне loopback и требуют случайный `idm-stage3-minio-...` bucket. Паритет с PostgreSQL HTTP и full 3-profile acceptance, 1000 изображений/128MiB/RSS и реальные фазы сетевых отказов остаются отдельными задачами.

---
## Stage 3-D — автономные S3 Asset-контракты и HTTP (НОВЫЙ код; Windows NOT RUN)

Сначала синхронизировать `stage3`; Docker и рабочая база не требуются: тесты ниже используют `MemoryS3Client` и явно запрещают открывать SQL. **Это не полноценная приёмка реального S3/SILO**; её выполняем отдельным gate после исправления возможных ошибок этого набора.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_s3.cmd
.\scripts\test_stage3_api.cmd
.\scripts\test_backend.cmd
```

**Ожидания, ещё не фактический PASS:** `test_stage3_s3.cmd`: **17 tests** (14 fake S3 contracts с 8 fault-injection cases + 3 S3 HTTP); `test_stage3_api.cmd`: **27 tests** (24 SQL+3 S3 HTTP), `test_backend.cmd`: ориентировочно **232 passed / 14 skipped**. Важно получить фактический traceback любого FAIL/ERROR, **не запускать тестовые S3 сценарии на рабочем bucket**. Реальная MinIO acceptance, S3 fault recovery в контейнере и сравнение трёх профилей запланированы отдельно. Прежний Windows baseline: 215 passed / 14 skipped, PG17 3/3 (до нового S3-кода).

---

## Stage 3-E — SQL Asset catalogue & additive Alembic 0003 (ACCEPTED Windows: 13/24/215, PostgreSQL 3)

**Не меняйте рабочую БД вручную.** Команды ниже используют мигрированную временную SQLite и новый одноразовый PostgreSQL17 с автоматической очисткой. Последний подтверждённый Windows baseline до 3-E — **15 API passed, 202 backend passed / 13 skipped**; для новых функций это не доказательство PASS.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_catalog.cmd
.\scripts\test_stage3_api.cmd
.\scripts\test_backend.cmd
.\scripts\test_stage3_postgres.cmd
```

**Ожидаем:** `test_stage3_catalog.cmd` — **13 passed** (9 Asset API каталог + 1 legacy 0002→0003 migration + 3 SQL statement budget 1/20/100); `test_stage3_api.cmd` — **24 passed** (7 single upload + 8 batch + 9 catalogue), общий backend должен учитывать дополнительный PostgreSQL skip. `test_stage3_postgres.cmd` теперь запускает **3** специализированных PG теста 3-C/3-E, включая Unicode search/attach. Логи обязательно должны показать реальную новую миграцию `0003_asset_search`, отсутствие повторного хранения BLOB, сохранение старых записей, стабильные страницы, 2/3 SELECT и полный backend без регрессии. **Ни один из ожидаемых результатов не является фактическим PASS до нового журнала.**

---

## Stage 3-B: batch upload и HTTP-body gate — ACCEPTED Windows (15/15, backend 202/13)

Предыдущий single-file SQL Asset REST **принят по журналу**: 7/7 интеграционных тестов, полный backend 193 passed / 13 skipped (23.06s). Следующий код `stage3` добавляет ASGI pre-multipart размерный фильтр и `POST /api/v1/projects/{id}/assets/batch`. **Его тесты после этого изменения не выполнялись на Windows**.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\.venv\Scripts\python.exe -m pytest backend/tests/integration/test_asset_batch_api.py -v -s
.\scripts\test_stage3_api.cmd
.\scripts\test_backend.cmd
```

Для нового файла ожидается **8 passed**; обновлённый `test_stage3_api.cmd` запускает **оба HTTP-файла** (ожидается **15 passed**). Статус до фактического вывода — NOT RUN. Проверяются mixed success/failure, дедупликация, 16-bit TIFF, ограничения file count/batch byte sum до записи в SQL и ограничение ASGI тела до вызова парсера даже без Content-Length. После прогона сообщить итог `test_backend.cmd`, включая число skipped. PostgreSQL SQL 3-C 2/2 и SQLite 3-C 8/8 ранее подтверждены, но **PostgreSQL batch HTTP и S3 Asset всё ещё не проверены**.

---
## Stage 3: SQL-backed Asset REST — 7/7 Windows PASS, полный backend после него не подтверждён

После принятого SQL-среза Stage 3-C (SQLite 8/8, PostgreSQL 17 2/2) пользователь выполнил `scripts/test_stage3_api.cmd`: **7 passed / 15.31s** на мигрированной SQLite с `DEPENDENCIES PASS`. Затем запущен `scripts/test_backend.cmd`, но его итоговый вывод не приложен — **общий backend на текущем API SHA не подтверждён**. Новый SQL API предназначен только для одного файла; отрицательный S3 тест подтверждает лишь 503 при отсутствии реализации бинарного S3 порта.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_api.cmd
.\scripts\test_backend.cmd
```

Ожидается **7 passed** для `test_asset_api.py` и увеличенный общий backend pytest. Проверяются one-file multipart, JSON-метаданные, оригинальные байты и SHA, WebP превью, дедупликация в двух проектах, unlink, 16-bit TIFF, ошибочные файлы, токен, ответы 404/413/415/422 и OpenAPI. Режим S3 Asset API должен отвечать **503**, не переводить данные в SQLite. Если ошибки — предоставить весь pytest trace, не объявлять PASS. Для повторной PG SQL приёмки: `scripts/test_stage3_postgres.cmd` (уже PASS 2/2 в текущем журнале).

Не путать с полной Stage 3 матрицей: batch upload, запросы каталога, S3 blob/recovery, оба GUI, граничный лимит HTTP body и NFR-04 ещё открыты.

---
## Stage 3-C — SQLite ACCEPTED, dedicated PostgreSQL pending (`stage3`, 29.11.2026)

По предоставленному журналу `Вставленный текст(20261129-200525).txt`: `scripts/test_stage3_sql.cmd` **8/8 PASS (4.15 s)** с настоящими миграциями SQLite `0001 → 0002`; `scripts/test_backend.cmd` **182 passed / 13 skipped (22.34 s)**. Прямые 2 PG-теста не стартовали: контейнер не был запущен, соединение к `127.0.0.1:55432` истекло по таймауту (263.10 s); `docker stop` подтвердил отсутствие контейнера.

**Рекомендованный запуск PostgreSQL после `git pull`** (Docker Desktop должен быть запущен):

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\test_stage3_postgres.cmd
```

Скрипт сам проверяет Docker, создаёт **новый** тестовый контейнер `postgres:17-alpine` с random name, password и host port **только на 127.0.0.1**, ожидает `pg_isready`, тестирует real PG 17 и останавливает лишь созданный им контейнер в `finally`. Без `.env`-изменений, ручного задания test URL/password, `docker compose down` и вмешательства в рабочую `idm-postgres`. Ошибки Docker/readiness не подменяются статусом PASS. В случае повреждённого Docker Engine пользователь должен запустить Docker Desktop; скрипт не меняет чужие контейнеры/volumes.

Ожидается **2 passed / 9 deselected** и конечный маркер `STAGE 3-C POSTGRESQL ASSET ACCEPTANCE PASSED`. Для всех dedicated PG тестов того же файла — `scripts/test_stage3_postgres.cmd --all-postgres`. Новый PG runner имеет unit-тесты с mocked Docker; их фактический Windows PASS ещё не получен. При прямом pytest PG-фикстура теперь проверяет порт за 2 сек и ограничивает соединение 5 сек, вместо прежнего многоминутного таймаута.

**Критерий:** SQLite 3-C локально принят; для полного SQL 3-C необходимо подтвердить реальный PostgreSQL PASS. Трёхпрофильная Stage 3 FULL MATRIX, S3/REST/UI ещё впереди.

---
## Stage 3 (ветка `stage3`): изолированная проверка Pillow и python-multipart

До подключения Asset REST необходимо удостовериться, что новые зависимости находятся **в `.venv`**. На Windows был воспроизведён ложный `31 passed` при прямом pytest с Pillow из `AppData/LocalCache/local-packages`, тогда как `test_backend.cmd` завершился `ModuleNotFoundError: PIL`. Теперь `check_test_dependencies.py` проверяет локальность `PIL` и `python_multipart` так же, как AnyIO/httpx2.

```powershell
git switch stage3
git pull --ff-only origin stage3
.\scripts\fix_test_dependencies.cmd
.\scripts\test_stage3_unit.cmd
.\scripts\test_backend.cmd
```

`fix_test_dependencies.cmd` принудительно отключает пользовательские site-packages и доустанавливает весь заявленный набор из backend/desktop requirements; он не трогает глобальный Python. `test_stage3_unit.cmd` также отключает user-site до запуска pytest. **Планируемые** результаты: `DEPENDENCIES PASS`, `31 passed` и общий backend PASS; проверку нельзя считать завершённой до фактического Windows-лога.

---
> **Статус 29.11.2026:** Stage 2.7 **ACCEPTED по Windows**, GitHub Actions перенесён по решению владельца в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3). Полный Windows-прогон `140 passed / 8 skipped`, Qt `20/20`, Playwright `9/9`, Compose `3/3`, seed/restart/S3 persistence PASS. CI не пройден и не заявляется PASS. Исторические инструкции ниже сохраняются.

# Проверка работоспособности Image Dataset Manager — подробное руководство

> **Актуальность 29.11.2026:** Stage 1 + Stage 2 повторно приняты по Windows на `c088404` в `master` (включая отдельные PostgreSQL acceptance). **После исправления `.venv` (`59a8548`) предоставлен новый журнал с `pip check` PASS, `DEPENDENCIES PASS`, backend 140/8 и двумя полными матрицами SQLite/PostgreSQL/S3; 2.8-A CLOSED.** Специализированный PostgreSQL acceptance на новом SHA отдельно не повторялся. Исторические сведения ниже сохранены; CI остаётся отложенным в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3).


**Редакция:** 22.11.2026 · **Область:** текущий этап 2 и сохранённые тесты этапа 1, Windows/PyCharm + Docker Compose + GitHub Actions.

Это документ для выполнения и интерпретации тестов. Для установки с нуля сначала прочитайте [first_run_windows.md](first_run_windows.md). Все команды ниже запускаются **из корня проекта**, в котором присутствует `.venv\Scripts\python.exe`.

## 1. Какие проверки существуют и что именно они доказывают

| Команда | Проверяет | Использует живой backend | Проверяет браузер/окно | Меняет рабочие данные |
|---|---|---|---|---|
| `fix_portability.cmd` | Относительные пути и общие Run-конфигурации | Нет | Нет | Может исправить `.run` с резервной копией |
| `test_backend.cmd` | Python unit, API, контракты адаптеров | Нет (тестовый API) | Нет | Нет пользовательских данных |
| `test_frontend_2.cmd` | HTTP-клиент и Qt GUI на тестовом сервере | Нет | Да, Qt offscreen | Нет |
| `test_storage.cmd` | Выбранный реальный backend, API, реальный React/Vite/Playwright | **Да** | Да, Chromium | Создаёт и очищает временные объекты в активном хранилище |
| `test_stage1_matrix.cmd` | Историческая инфраструктурная матрица этапа 1 | **Да, в изолированных контейнерах** | React/Chromium + Qt offscreen | **Только временные тестовые Compose-ресурсы** |
| **`test_stage2_catalog.cmd`** | **Этапы 2.4–2.6: seed, REST, React CRUD и PySide6 CRUD на трёх хранилищах** | Да, одноразовые Compose контейнеры | React/Chromium + Qt offscreen | Только временные тестовые ресурсы |
| `manage_services.cmd -Action status` | Определить PID занятых портов и Docker-сервисы | Нет | Нет | Нет |
| `reset_local_storage.cmd --mode sqlite|postgres|s3` | Dry-run очистки постоянной локальной БД | Нет | Нет | **Нет без явного `--apply --confirm`** |
| GitHub Actions `stage1.yml` | Unit/build + по одному независимому профилю на CI-runner | Да, для матрицы | Да | Только временная CI-среда |

**Ключевая разница:** `test_frontend_2.cmd` использует тестовый HTTP-сервер и не доказывает работу PySide6 с PostgreSQL/S3. Исторический `test_stage1_matrix.cmd` вызывает `verify_desktop_gui.py` для диагностики, а `test_stage2_catalog.cmd` дополнительно выполняет **живой Qt CRUD** через `verify_desktop_catalog.py` на каждом временном хранилище.

## Stage 2.8-B — автоматический контроль N+1 и стабильной пагинации

Измеряется **число фактически выполненных SQL statements**, перехваченных событием SQLAlchemy `before_cursor_execute`. Проверка на размерах **1, 20, 100** и странице до 100 записей обнаруживает поэлементные обращения (N+1). Нормативные бюджеты: **Domain 2**, **Project 2**, **Class 3** (`SELECT project` + `COUNT` + page). Проверяются архив, soft-delete, нормализованный поиск, `total`, offset и deterministic ordering даже при совпадающих датах.

### SQLite — безопасный локальный запуск (создаёт только временные файлы pytest)

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/contract/test_sql_catalog_query_budget.py -v -s
```

Ожидается **3 passed** и диагностические строки `[SQL QUERY BUDGET PASS] sqlite: rows=1/20/100`. Ошибка счётчика должна содержать реальный SQL — не требуется тайминг/скриншот.

### PostgreSQL 17 — только выделенная одноразовая тестовая БД

**Нельзя** указывать активный пользовательский `idm-postgres`: тест намеренно откажется от любого имени БД, кроме `idm_stage1_ci`, и пользователя, кроме `idm_ci`, а каждый параметризованный случай создаёт и удаляет отдельную схему `idm_stage2_<uuid>`. Сначала запустите одноразовый PostgreSQL 17 по [сценарию отдельной PG acceptance](testing_guide.md); убедитесь, что контейнер новый и БД пустая. **Не выполняйте `docker compose down -v` над рабочим проектом.**

```powershell
$env:IDM_TEST_POSTGRES_URL = 'postgresql+psycopg://idm_ci:<пароль_тестового_контейнера>@127.0.0.1:55432/idm_stage1_ci'
$env:IDM_STAGE2_PG_ACCEPTANCE = '1'
.\.venv\Scripts\python.exe -m pytest backend/tests/integration/test_postgres_stage2_catalog.py -k pagination_uses_bounded_queries -v -s
Remove-Item Env:IDM_TEST_POSTGRES_URL
Remove-Item Env:IDM_STAGE2_PG_ACCEPTANCE
```

Подставьте временный пароль, созданный при запуске **только тестового контейнера**, не сохраняйте его в Git/логе. Ожидается **3 passed** и диагностические строки `[SQL QUERY BUDGET PASS] postgresql: rows=1/20/100`. **3 skipped** в обычном backend pytest без активного PG acceptance — нормальное ожидаемое поведение, но не доказательство PostgreSQL. Текущий GitHub Actions workflow уже запускает этот PG-файл под `IDM_STAGE2_PG_ACCEPTANCE=1`, когда он будет восстановлен.

**Фактический результат 29.11.2026 — 2.8-B CLOSED / ACCEPTED (Windows):** предоставлены оба журнала. SQLite 3/3 passed (2.30 s), PostgreSQL 17 3/3 passed (4.68 s; 6 остальных тестов PG-файла исключены фильтром `-k`), общий backend 143 passed / 11 skipped. При объёмах 1/20/100 записей фактическое число SQL statements на страницу не изменялось: Domain=2, Project=2, Class=3. Проверка performed on repository layer, не HTTP latency test. Временный контейнер остановлен после очистки переменных окружения; в Git не сохраняются пароли. Повторный запуск остаётся полезным при изменении репозитория, SQLAlchemy, списка полей или схемы БД. Ниже приведены исторические и общие проверки.

---
## 2. Простейшие проверки без Docker и живого backend

### Обязательное исправление двух предупреждений среды (новый `master`)

Ранее Python из `.venv` импортировал **AnyIO 4.13.0 из пользовательского site-packages** (pytest `CallSpec2`) и не использовал **httpx2** в `starlette.testclient`. В requirements-dev уже заданы AnyIO ≥4.15 и httpx2 ≥2, но старое/смешанное окружение может их обходить.

```powershell
.\scripts\fix_test_dependencies.cmd
.\scripts\test_backend.cmd
```

Первая команда с коммита `59a8548` устанавливает **все** зависимости из `backend/requirements-dev.txt` и `frontend_2/requirements.txt` в `.venv`, затем выполняет `pip check`, проверку локальных импортов (включая `pygments`, `pydantic`, `pytest` и `fastapi`) и preflight; вторая проверяет расположение импортируемых модулей и запускает pytest. Ожидается `[DEPENDENCIES PASS]`, `0 warnings` для двух указанных типов и `pytest` PASS. Если preflight падает из-за путей вне `.venv`, исправить настройки PyCharm и конфигурацию виртуального окружения, не глушить предупреждения фильтром. Полные матрицы Stage 1/2 выполняют этот preflight до unit-тестов. Подтверждение результата вне текущих журналов обязательно.

В журнале 29.11.2026 *до коммита `59a8548`* обе полные матрицы завершились PASS и прежние предупреждения исчезли, но `fix_test_dependencies.cmd` завершил `pip check` ошибкой: отсутствовали зависимости FastAPI/pytest, а `test_backend.cmd` не нашёл `pygments`. Это **не полный PASS восстановленной `.venv`**: матрицы ещё могли использовать внешние пользовательские пакеты. **Результат после исправления:** новый журнал 29.11.2026 подтверждает `No broken requirements found.` (дважды), `DEPENDENCIES PASS`, backend 140/8 и обе полные Compose-матрицы PASS при изоляции `.venv`; прежних предупреждений нет. Эта проблема закрыта, см. [acceptance.md](acceptance.md).

### 2.1 Переносимость

```powershell
.\scripts\fix_portability.cmd
```

Ожидаемые сообщения:

```text
[Run configs] Already portable; no changes needed.
[PORTABILITY PASS] Shared PyCharm configs and launch scripts have no developer-specific paths.
```

Если найдены дубликаты, вместо `Already portable` появятся сообщения о сохранении резервных копий и восстановлении XML; итоговый `PORTABILITY PASS` должен сохраниться. Эта проверка **не ищет абсолютные пути во всех ваших локальных пользовательских файлах** — только в общих конфигурациях/запускателях проекта.

### 2.2 Backend

```powershell
.\scripts\test_backend.cmd
```

Проверяется выбор адаптера, SQL/S3-контракты, API, параметры окружения и инварианты сценариев. Количество тестов зависит от версии. Числа в исторических примерах ниже относятся к прежним этапам: критерием PASS служит **0 failures/errors и успешный код завершения**, а не фиксированное количество.

Также можно запустить напрямую через **локальный** Python:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

Пример результата:

```text
...................................... [100%]
38 passed, 2 warnings in ...s
```

В старых окружениях встречались `PytestRemovedIn10Warning` (AnyIO 4.13.x) и `StarletteDeprecationWarning` (TestClient с httpx). В исправлении v1.3.4 тестовые зависимости обновлены до `anyio>=4.15` и `httpx2>=2`. Для применения на уже установленном ПК выполните обновление зависимостей из §6. Если предупреждение остаётся, проверьте, **откуда** импортируется пакет; не скрывайте сообщения через `filterwarnings`. `failed`/`error`/ненулевой код — FAIL.

### 2.3 PySide6 на тестовом HTTP-сервере

```powershell
.\scripts\test_frontend_2.cmd
```

Пример ранее полученного результата:

```text
Ran 8 tests in ...s
OK
PySide6 frontend tests PASSED.
```

Сценарий запускает GUI **в offscreen-режиме**: окно не обязано появиться на экране. Отдельно он выполняет `--smoke-ui`. Проверяются запросы, ошибки подключения, Bearer-авторизация и кнопка диагностики с тестовым сервером.

Для **видимого окна** используйте `start_frontend_2.cmd` при запущенном backend. Для проверки PySide6 на каждом реальном хранилище используйте полную матрицу (§4).

## 3. Проверка текущего активного хранилища и React

Требования: завершена установка, есть Node/Vite и Chromium Playwright. Если проверяете PostgreSQL или S3, должен работать Docker Desktop.

### 3.1 Выбрать backend

```powershell
# Начните с SQLite; Docker не нужен
.\scripts\switch_sqlite.cmd
```

Пример ожидаемого результата:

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

Для остальных режимов позднее выполните аналогично `switch_postgres.cmd` и `switch_s3.cmd`.

### 3.2 Проверить backend + frontend автоматически

```powershell
.\scripts\test_storage.cmd
```

**Вручную запускать React не нужно**: если на 5173 нет Vite, тест временно запустит его и после проверки остановит; уже запущенный React этого проекта не закрывается. Backend **должен быть запущен** переключателем заранее.

Ожидаемая последовательность:

```text
[1/3] Python unit, contract and API tests...
... passed, ... warnings in ...s
[Frontend] Starting temporary Vite (PID ...)...
[Frontend] Ready at http://127.0.0.1:5173/
[2/3] Live backend + frontend HTTP + selected storage checks...
{
  "ok": true,
  "mode": "sql",
  "provider": "sqlite",
  "schema_version": 1,
  "api": "passed",
  "frontend_http": "passed",
  "sha256_valid": true
}
[3/3] Playwright: real React button click and API response...
1 passed (...s)
[Frontend] Temporary Vite stopped; pre-existing frontend sessions were not touched.
Storage test suite PASSED (Python + live HTTP + browser).
```

Тест сверяет **фактически активный провайдер** с `.env`, проверяет `401` без токена и `POST /api/v1/storage/self-test`. Playwright открывает страницу, вводит токен, нажимает кнопку и проверяет ответ API и SHA-256. Значение SHA-256 может отличаться от предыдущих запусков — важны совпадение данных и формат 64 hex-символов.

### 3.3 Проверить каждый режим по отдельности

```powershell
.\scripts\switch_sqlite.cmd
.\scripts\test_storage.cmd

.\scripts\switch_postgres.cmd
.\scripts\test_storage.cmd

.\scripts\switch_s3.cmd
.\scripts\test_storage.cmd
```

Ожидаемые пары `mode/provider`:

| Команда | `mode` | `provider` |
|---|---|---|
| `switch_sqlite.cmd` | `sql` | `sqlite` |
| `switch_postgres.cmd` | `sql` | `postgresql` |
| `switch_s3.cmd` | `s3` | `s3-compatible` |

В варианте **без браузера** можно вызвать:

```powershell
.\scripts\test_storage.cmd -SkipBrowser
```

Он всё равно проверит HTTP-страницу React, но пропустит Playwright. Итоговое сообщение **не является полной E2E-приёмкой**. Не используйте флаг при окончательной приёмке.

## 4. Полная автономная матрица: SQLite, PostgreSQL, S3 + React + PySide6

**Главная проверка перед завершением этапа 1**:

```powershell
.\scripts\test_stage1_matrix.cmd
```

Требуются Docker Desktop, работающий Docker Engine, установленные React/npm/Chromium и PySide6. **Не нужно** предварительно запускать backend или вызывать `switch_*.cmd` — матрица создаёт собственные серверы. Локальные `idm-postgres`/`idm-minio`, их данные, `.env` и профили она **не изменяет**.

Что делает сценарий:

1. Выполняет unit/backend и fake-GUI тесты (если не указан `--skip-unit`).
2. Создаёт случайное имя Compose-проекта, временные пароли, API-токен и свободные host-порты для профиля `sqlite`.
3. Запускает только `backend-sqlite` и `frontend-sqlite`, проверяет реальный состав контейнеров.
4. Проверяет готовность FastAPI, авторизацию, `mode/provider`, self-test и HTML React.
5. Запускает Playwright против этого React и живого API.
6. Проверяет PySide6 GUI (Qt offscreen) с этим же живым API, включая нажатие кнопки диагностики.
7. Удаляет тестовый Compose-проект и **его** volumes.
8. Повторяет для `postgres`: 3 контейнера (`postgres`, `backend-postgres`, `frontend-postgres`), **без SILO**.
9. Повторяет для `s3`: 3 контейнера (`minio` = SILO, `backend-s3`, `frontend-s3`), **без PostgreSQL**. Дополнительно сохраняет объект S3, пересоздаёт backend и сверяет сохранённые байты.

Примеры команд для отдельных профилей:

```powershell
.\scripts\test_stage1_matrix.cmd --profile sqlite
.\scripts\test_stage1_matrix.cmd --profile postgres
.\scripts\test_stage1_matrix.cmd --profile s3
```

Возможные опции (только для диагностики):

```powershell
.\scripts\test_stage1_matrix.cmd --profile s3 --timeout 240
.\scripts\test_stage1_matrix.cmd --profile postgres --skip-browser
.\scripts\test_stage1_matrix.cmd --profile sqlite --skip-desktop
.\scripts\test_stage1_matrix.cmd --skip-unit
```

**Для полной приёмки не используйте `--skip-browser` или `--skip-desktop`.** При пропуске GUI сценарий должен сообщить `STAGE 1 PARTIAL MATRIX PASSED`, а не `FULL`.

Ожидаемые признаки успеха:

```text
[sqlite] independent services: backend-sqlite, frontend-sqlite
[sqlite] PASS — isolated Compose, API, React, Playwright, PySide6
[postgres] independent services: backend-postgres, frontend-postgres, postgres
[postgres] PASS — isolated Compose, API, React, Playwright, PySide6
[s3] independent services: backend-s3, frontend-s3, minio
[s3] object survived replacement of backend container: PASS
[s3] PASS — isolated Compose, API, React, Playwright, PySide6
STAGE 1 FULL MATRIX PASSED
```

Это **пример требуемого результата, а не уже полученный журнал**. До успешного реального прогона на Windows/CI не отмечайте матрицу как PASS.

### Что значит «автономность» в этих тестах

Для каждого профиля создаётся **отдельный Compose-проект** со своими контейнерами/volumes. SQL-профили не запускают S3-сервис; S3-профиль не запускает SQL-сервис. Это проверяет, что внутри тестового стека **нет обязательного альтернативного хранилища**. Но матрица **не останавливает все другие PostgreSQL/S3-инстансы компьютера** и сама по себе не доказывает полное отсутствие внешней зависимости от произвольного сервера. Для дополнительной строгости нужны сетевые ограничения или проверка фактических соединений в контейнере; это отдельное усовершенствование.

### Безопасность очистки

В конце каждого профиля сценарий выполняет `docker compose ... down --volumes` **только со случайным именем тестового проекта**. Ваши рабочие `idm-postgres`, `idm-minio` и volumes не должны затрагиваться. Если очистка завершилась предупреждением, сохраните выведенное имя тестового проекта и удалите **только его** после проверки.

**Не выполняйте `docker volume prune` и не удаляйте рабочие volumes**, пытаясь устранить ошибку теста. Если Docker занят другим сервисом, не останавливайте его без проверки.

## 5. Ручной запуск Docker Compose (дополнительный способ)

Обычно достаточно **автоматической матрицы из §4**. Для ручной диагностики конкретного Compose-профиля можно запустить полный стек в Docker. **Остановите** локальный backend/Vite на портах 8000/5173, а для S3 — сервисы на 9000/9001, если они уже используют эти порты. Compose-профили по умолчанию публикуют одни и те же host-порты, поэтому **не запускайте все три одновременно** такими командами.

Сначала создайте **локальные** env-файлы (названия `.env.*` исключены из Git), скопировав примеры и заменив тестовые секреты:

```powershell
Copy-Item infra/env.examples/sqlite.env .env.compose-sqlite
Copy-Item infra/env.examples/postgres.env .env.compose-postgres
Copy-Item infra/env.examples/minio.env .env.compose-s3
```

В каждом `.env.compose-*` укажите собственный `API_TOKEN`. Для PostgreSQL согласуйте `POSTGRES_PASSWORD` и пароль в `DATABASE_URL`; для S3 — `S3_ACCESS_KEY` и `S3_SECRET_KEY`. Примеры в репозитории предназначены только для локальной разработки, не для публичного сервера.

**SQLite (все компоненты в Docker):**

```powershell
docker compose --project-name idm-manual-sqlite --env-file .env.compose-sqlite -f infra/compose.yml --profile sql-sqlite up -d --build
# Проверить React: http://127.0.0.1:5173/
docker compose --project-name idm-manual-sqlite --env-file .env.compose-sqlite -f infra/compose.yml --profile sql-sqlite ps
# Остановить (без удаления volume с данными):
docker compose --project-name idm-manual-sqlite --env-file .env.compose-sqlite -f infra/compose.yml --profile sql-sqlite down
```

**PostgreSQL:**

```powershell
docker compose --project-name idm-manual-postgres --env-file .env.compose-postgres -f infra/compose.yml --profile sql-postgres up -d --build
docker compose --project-name idm-manual-postgres --env-file .env.compose-postgres -f infra/compose.yml --profile sql-postgres ps
docker compose --project-name idm-manual-postgres --env-file .env.compose-postgres -f infra/compose.yml --profile sql-postgres down
```

**S3/SILO:**

```powershell
docker compose --project-name idm-manual-s3 --env-file .env.compose-s3 -f infra/compose.yml --profile s3-minio up -d --build
docker compose --project-name idm-manual-s3 --env-file .env.compose-s3 -f infra/compose.yml --profile s3-minio ps
docker compose --project-name idm-manual-s3 --env-file .env.compose-s3 -f infra/compose.yml --profile s3-minio down
```

Вручную запущенные Compose-стэки **не являются** изолированным автоматическим тестом: для полной проверки правильного провайдера, клика React и PySide6 всё равно используйте `test_stage1_matrix.cmd`. Не добавляйте `--volumes` при остановке своего рабочего Compose-проекта, если хотите сохранить его данные. **Не используйте** `docker volume prune`.

## 6. GitHub Actions (CI)

В проекте есть `.github/workflows/stage1.yml`. Если репозиторий размещён на GitHub и Actions разрешены, workflow запускается при **push** и **pull request**.

В интерфейсе GitHub: откройте репозиторий → **Actions** → **Stage 1 - SQL, S3, React and PySide6**. Ожидаются:

| Задание | Назначение |
|---|---|
| `unit` | Backend pytest, тесты PySide6 на mock API, React TypeScript/build и проверка относительных путей |
| `isolated-compose (sqlite)` | Живая Compose-проверка SQLite + React + PySide6 |
| `isolated-compose (postgres)` | Живая Compose-проверка PostgreSQL + React + PySide6 |
| `isolated-compose (s3)` | Живая Compose-проверка S3/SILO + React + PySide6 + сохранность объекта после пересоздания backend |

Порядок:

```powershell
git status
git add README.md docs/first_run_windows.md docs/testing_guide.md docs/portability.md
git commit -m "docs: explain fresh setup and stage 1 verification"
git push
```

Команды приведены как пример. **Не добавляйте в Git** `.env`, локальные профили, `.venv`, Docker volumes или пароли. После push проверьте, что все четыре задания имеют статус успешного завершения. Если workflow отсутствует, убедитесь, что `.github/workflows/stage1.yml` отслеживается Git и Actions включены для репозитория.

В случае падения откройте лог задания. При сбое Playwright посмотрите прикреплённые артефакты `playwright-<profile>` (если были созданы).

**Наличие workflow не означает успешный CI:** реальные результаты нужно отдельно подтвердить в GitHub Actions.

## 7. Частые сбои и действия

| Симптом | Диагностика и исправление |
|---|---|
| `PORTABILITY FAIL ... .run/... absolute filesystem path` | `.\scripts\fix_portability.cmd`; затем выбрать локальный `.venv` в PyCharm |
| `python.exe: Системе не удаётся найти указанный путь` | Использовать `.\.venv\Scripts\python.exe --version`; если путь не существует, выполнить `setup_windows.ps1` |
| Ошибка `pip` при установке | Проверить Python/интернет, активные прокси; повторить установку, не переносить `.venv` между ПК |
| Docker `Cannot connect to the Docker daemon` | Запустить Docker Desktop и проверить `docker info` |
| `port 5432 ... bind ... forbidden` | Для переключателя используется host `5433`. Проверить, не занят ли также `5433` |
| `Port 8000 is in use` | Остановить запущенный вручную backend или управляемый backend соответствующей командой |
| `Port 5173 does not serve this project's React/Vite page` | Порт занят чужим сайтом/проверяется другая страница; остановить нужный процесс вручную и повторить тест |
| Browser `Executable doesn't exist` | `cd frontend; npx playwright install chromium; cd ..` |
| Playwright `strict mode violation` на `sqlite` | Нужна версия теста с селектором `article.metric-card`; проверьте актуальность файлов |
| `HeadBucket 403 Forbidden` | Проверить пароль/логин SILO, endpoint, bucket; `docker logs idm-minio` |
| `minio/minio:latest: pull access denied` | Профиль должен использовать проверенный образ `pgsty/silo:RELEASE.2026-11-12T00-00-00Z` |
| Qt `QFontDatabase: Cannot find font directory` | При `Ran ... OK` не блокирует тест; отдельно проверить системные шрифты/рендеринг |
| `ResourceWarning: unclosed socket` | Тестовый сервер/сокет не закрыт вовремя; если тесты PASS — предупреждение требует исправления, но не признак провала хранения |
| `npm warn allow-scripts ... esbuild` | Если Vite не запускается, проверить разрешение postinstall через `npm approve-scripts`, затем повторить `npm install` |
| Compose matrix: `STAGE 1 MATRIX FAILED` | Найти профиль/команду непосредственно перед ошибкой, проверить `docker info`, `docker compose version`, образ, свободность портов и реальные контейнеры |

### Полезные диагностические команды

```powershell
# Контейнеры (без изменения данных)
docker ps -a

# Состояние PostgreSQL/SILO, если эти контейнеры существуют
docker logs --tail 50 idm-postgres
docker logs --tail 50 idm-minio

# Журналы управляемого backend
Get-Content .\data\runtime\backend.stderr.log -Tail 60

# Проверка порта 8000
Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue

# Проверка доступности backend
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/live
```

Логи `data/runtime/` локальные и исключены из Git. Скрипты старательно не печатают секреты, но **перед пересылкой любого журнала вручную удаляйте токены, пароли и URL с учётными данными**.

## 8. Протокол приёмки на каждом ПК

Сохраните текстовый протокол (без секретов) с: датой, версией проекта/Git commit, версией Python/Node/Docker, выбранным профилем, результатом `PORTABILITY PASS`, числом `pytest passed`, результатами `test_frontend_2.cmd`, `test_storage.cmd` и `STAGE 1 FULL MATRIX PASSED`, плюс ссылкой на соответствующий GitHub Actions run.

**Критерий закрытия этапа 1:** все заявленные обязательные сценарии реально выполнены с нулём ошибок; ранее известные результаты для локальных SQLite/PostgreSQL/S3 не заменяют обязательный запуск новой матрицы и CI на целевом окружении.

## Проверка предварительного запуска backend (preflight)

В Python-набор добавлены unit-тесты: SQLite без Docker, запуск собственного остановленного S3/SQL-контейнера, запрет доступа к чужим/несовпадающим контейнерам, отсутствие управления Docker для удалённых адресов, диагностика неработающего Docker Engine и отсутствие пароля в Docker CLI-аргументах. Они входят в `scripts\test_backend.cmd` и полную матрицу тестов.

Отдельная ручная проверка на Windows (Docker Desktop должен быть установлен):

```powershell
.\scripts\switch_s3.cmd              # выбрать S3, подготовить контейнер
.\scripts\stop_managed_backend.cmd   # освободить 8000
docker stop idm-minio               # остановить только свой локальный контейнер
.\scripts\start_backend.cmd          # preflight должен запустить idm-minio
```

Ожидаемо: `[Preflight] S3 endpoint is ready.`, `Application startup complete`, API-диагностика `ok=true`. Если Docker Desktop остановлен, preflight должен завершиться с понятной ошибкой, без большого traceback. Для удалённого endpoint Docker-команды не выполняются. Подробности: [startup_preflight.md](startup_preflight.md).


## 6. Устранение предупреждений и повторная проверка (v1.3.4)

Из корня проекта в PowerShell выполните:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe -c "import anyio, httpx2; print('AnyIO:', anyio.__file__); print('HTTPX2:', httpx2.__file__)"
.\scripts\test_backend.cmd
.\scripts\test_frontend_2.cmd
.\scripts\test_stage1_matrix.cmd
```

- `PytestRemovedIn10Warning`: устранён обновлением **AnyIO 4.15+**, где больше не используется устаревший `CallSpec2`.
- `StarletteDeprecationWarning`: установлен `httpx2`, который Starlette 1.10+ выбирает вместо устаревающего тестового клиента на `httpx`.
- `QFontDatabase`: PySide6 в Windows получает `QT_QPA_FONTDIR` из системной папки Windows Fonts, если папка существует; никаких шрифтов в репозитории нет.
- `ResourceWarning`: HTTP-ответ `HTTPError` закрывается при ошибке аутентификации или другого HTTP-статуса.

Если `anyio.__file__` указывает на `AppData/.../site-packages`, а не `.venv`, проверьте настройки интерпретатора PyCharm и создайте чистое окружение командой `scripts/setup_windows.ps1`. Важно: **отсутствие предупреждений на одном ПК не гарантирует их отсутствия на другом**, поэтому повторите тесты после новой установки.

Для проверки выполнения CI: [docs/github_actions.md](github_actions.md).


## Текущая полная матрица этапа 2

```powershell
.\scripts\test_stage2_catalog.cmd
```

Проверяются реальный REST CRUD, seed dry-run/apply/audit, React/Playwright, PySide6 Qt CRUD и ошибки 409/412 на отдельных SQLite/PostgreSQL/S3 Compose-хранилищах. Исторические результаты приёмки 2.6: backend 105 passed / 8 skipped, Qt 20/20, Playwright 9/9, Compose 3/3 — это не неизменяемые требования к будущим коммитам. [Протоколы](acceptance.md).

Диагностику постоянных сервисов и dry-run возможной очистки баз см. в [local_services.md](local_services.md). Не выполняйте `reset_local_storage --apply` ради тестовой матрицы: она сама очищает собственные временные ресурсы.


## Управляемый запуск Docker Desktop в Windows-матрице

Обычный `test_stage2_catalog.cmd` **не запускает и не останавливает Docker Engine**: он только проверяет его готовность. Если до теста Docker Desktop остановлен, можно явно разрешить запуск:

```powershell
.\scripts\test_stage2_catalog.cmd --start-docker
```

Для запуска и **условной остановки** после матрицы:

```powershell
.\scripts\test_stage2_catalog.cmd --start-docker --stop-started-docker
```

Эти флаги передаются в `test_stage1_matrix.py`, поэтому одинаково применимы к `test_stage2_seed.cmd` и `test_stage1_matrix.cmd`.

- Требуется локальный **Windows Docker Desktop** в режиме Linux containers. `docker compose version` сам по себе не подтверждает работу Engine. Если Desktop CLI (`docker desktop status/start/stop`) отсутствует, на Windows предусмотрен безопасный резервный запуск установленного `Docker Desktop.exe`. Перед запуском проверяется, что соответствующие GUI/backend-процессы ещё не работают; неизвестные или уже работающие экземпляры не трогаются.
- Если Engine уже работал, он используется **без перезапуска** и не выключается после проверки, даже с `--stop-started-docker`. При резервном GUI-запуске без Desktop CLI опция остановки также **не применяется**: Docker Desktop остаётся запущенным, потому что безопасную принадлежность сессии подтвердить нельзя.
- Скрипт запускает только точно установленный как **stopped** Docker Desktop; при состоянии `starting`, `running` без Linux Engine, неподдерживаемом CLI, удалённом контексте или Windows containers прекращает работу и не пытается переключать режим.
- `--stop-started-docker` разрешён **только вместе с** `--start-docker`. Остановка выполняется без `--force` и только при отсутствии работающих контейнеров после очистки тестовых Compose-проектов.
- Если тестовая матрица завершилась ошибкой, остались чужие контейнеры, тестовая очистка не удалась либо состояние движка не удаётся проверить, Docker Desktop остаётся работать для диагностики. Ни постоянные volumes, ни контейнеры других проектов не удаляются.
- Ошибка автоматической остановки выводится предупреждением и не маскирует результат тестов. При ошибке автоматического **запуска** Docker может остаться открытым: проверяйте его состояние вручную.

Команды предварительной диагностики:

```powershell
docker desktop status
docker context show
docker info --format '{{.OSType}}'
docker ps
```

Подробнее: [local_services.md](local_services.md) и официальная [Docker Desktop CLI](https://docs.docker.com/desktop/features/desktop-cli/). Режимы управления Desktop добавлены после приёмки 2.6 и проверяются в 2.7.


### Медленный холодный запуск Docker Desktop (Windows)

После автоматического открытия `Docker Desktop.exe` WSL2/Linux Engine иногда начинает отвечать значительно позже появления окна. В матрице `scripts/test_stage1_matrix.py` теперь задан **общий предел ожидания Engine 360 секунд** (раньше 180) и повторные `docker info` каждые несколько секунд. Таймаут одного 15-секундного `docker info` не обрывает весь запуск: выводится прогресс, запрос повторяется до общего дедлайна.

```powershell
.\scripts\test_stage2_catalog.cmd --start-docker --docker-startup-timeout 600
```

Допустимый диапазон `--docker-startup-timeout`: **15–900 секунд**. При недостижении готовности скрипт завершится ошибкой, а Docker Desktop **останется работающим для диагностики**. Если после этого Engine уже доступен, можно просто повторить матрицу без остановки/повторного старта Docker.

Полный прогон с флагами `--start-docker`/ `--stop-started-docker`/ `--docker-startup-timeout` теперь корректно отмечается `STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED`, если проверены все три профиля и не пропущены unit/GUI-тесты. Однопрофильные и сокращённые проверки помечаются `PARTIAL`. Это **не меняет** состав проверок.

**Подтверждённый Windows-прогон 29.11.2026 (до исправления):** первый холодный старт Docker Desktop прервался при одном `docker info` (15-секундный таймаут), повторный запуск при готовом Engine прошёл: backend **137 passed/8 skipped**, Qt **20/20**, React/Playwright **9/9**, SQLite/PostgreSQL/S3 **3/3**, seed и S3 persistence PASS, временные volumes очищены. В исходном `.cmd` итоговая строка ошибочно показывала `PROFILE CHECK PASSED` из-за флагов Docker; исправлено. CI последнего кода и холодный старт с повторными попытками требуют отдельной проверки.

### Зафиксированный полный Windows PASS — 29.11.2026

После обновления рабочей ветки пользователь выполнил `scripts/test_stage2_catalog.cmd --start-docker --docker-startup-timeout 600`. При уже готовом Linux Engine: backend `140 passed, 8 skipped`, PySide6 `20/20`, Docker lifecycle/preflight unit `23 passed`, Playwright `9/9`, все три изолированных Compose-профиля `PASS`. На SQLite/PostgreSQL/S3 подтверждены живой Qt CRUD, REST, seed, restart, S3 persistence и удаление временных томов. Обе финальные строки `STAGE 2.4 FULL SEED MATRIX PASSED` и `STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED` присутствуют. Повторять полный прогон из-за старой ошибки `PROFILE CHECK` не требуется: исправление маркера подтверждено.

Запуск с `--start-docker` **не равен проверке холодного старта**, если Docker Linux Engine уже доступен. Проверку холодного старта и GitHub Actions следует учитывать отдельно. [Промежуточная приёмка 2.7](acceptance.md).
