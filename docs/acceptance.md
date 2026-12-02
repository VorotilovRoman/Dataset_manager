> **Актуально 02.12.2026 — Stage 3-I: DEVELOPMENT-HOST FINAL PASS 9/9** на `10d7f5f6fd97d699fa7ceb4b44ad3efd155c97bc`, exit 0. Backend 411/22, Qt 50/50 + stability 4/4, React 12/12 выполненных E2E, seed 3/3, 1000 PNG и 2×128 МиБ на каждом из трёх хранилищ, S3 TCP journal/PG race, Git audit PASS. CURRENT 6/6 ранее на bda0112. **Открыто:** целевая ресурсная аттестация 4 CPU/8 GiB/SSD, заключительный аудит требований и формальная приёмка/PR. Не считать Stage 3 полностью ACCEPTED; CDP ingress-byte не измерен (дополнительная проверка). Старые записи ниже — история испытанных SHA, не текущий список задач. [Актуальный протокол](stage3_i_acceptance_current.md).

---

## Stage 3-I — I-2i actual Windows result and next GUI E2E strengthening (01.12.2026)

**FACTUALLY OBSERVED Windows host, SHA `f7c823fe9ba82fe50dfd33bfd9415c990bed3aa2`:** new hardware-profile unit guards **4 passed**; backend regression **389 passed, 22 skipped** (23.93 s); hardware snapshot: 24 logical CPUs, 136763199488 physical RAM bytes (about 127.37 GiB), OS temp-drive SSD reported; `cpu_exactly_4=false`, `ram_7_to_9_gib=false`, `host_profile_pass=false`, `full_nfr_attested=false`. Executing `scripts/test_stage3_i_target_profile.cmd --full` correctly exited before starting the workload with `NO TARGET ATTESTATION; full workload not started`. **This is expected FAIL-CLOSED for target hardware, NOT a failed unit/backend regression nor an accepted 4 CPU/8 GiB workload**.

**Next implementation I-2j — WINDOWS NOT RUN:** existing isolated React Chromium `frontend/tests/e2e/assets.spec.ts` enhanced with real 401 denial, repeated upload dedup (one SHA Asset, one membership), cross-project Project–Asset link and idempotent repeat link, membership removal reflected in React project selector/gallery, and restoration of original project's listing. Native PySide6 already tests upload, preview, SHA download, search/filter, partial batch-error, 401/network refusal, links/unlinks and stale callback on the three providers. New `scripts/test_stage3_i_gui_matrix.cmd` reuses already-existing `test_stage3_qt_three_providers.cmd` and `test_stage3_react_three_providers.cmd` on isolated SQLite/PG17/SILO with backend regression; it explicitly does NOT rerun redundant 128 MiB stress. **New GUI gate has not been run**. Real transport cancellation, target 4 CPU/8 GiB/SSD whole-system measurement, and broader image management remain separate gates. `master` and GitHub Actions stay untouched.

---

## Stage 3-I — I-2h Windows PASS; resource target-host preflight (01.12.2026)

**Фактическая Windows-приёмка на SHA `ba564574600aefabf1a7b2c1c9695c2d66b2d85c`:** 41/41 isolated unit, real SILO/S3 TCP PUT/GET 128 МиБ, link/audit/intent-delete/new-Asset record journal faults PASS, после replay нового Asset два audit (create/link), два Asset с корректными SHA и один link на новый проект. PostgreSQL17 8-client SHA/link/unlink PASS. Backend **385 passed / 22 skipped**, exit 0; пик памяти uvicorn S3 **337,97 МиБ**, PG17 **219,99 МиБ**. Windows 11 и **24 логических CPU**, `target_4vcpu_8gib_ssd_attested=false`.

**Новый код I-2i, WINDOWS NOT RUN:** read-only `scripts/stage3_i_target_profile.py` проверяет реальные 4 логических CPU хоста (без подмены процессной affinity), физическую память 7–9 GiB через Windows API и SSD-носитель временной папки через OS Storage PowerShell. Неизвестные/виртуальные диски и отсутствие метрик — FAIL CLOSED. Новый `scripts/test_stage3_i_target_profile.cmd --full` отдельно запускает 4 новых unit guards, строгий хостовый preflight и только затем существующий `test_stage3_i_integrity_parallel.cmd --full` на 3 провайдерах. Этот gate **преднамеренно провалится на имеющемся Windows/24 CPU**, это корректно. Прохождение hardware preflight + старых нагрузочных тестов **не подтверждает автоматом whole-system peak или Docker hard limits**; требуется отдельное измерение. Ожидается 4/4 новых unit и backend **389 passed / 22 skipped** (прогноз, НЕ принят). Задачи GUI E2E SQLite/PG17/SILO, полная лимитная аттестация остаются OPEN. `master` и GitHub Actions не трогать.

---

## Stage 3-I — I-2g Windows PASS; I-2h new-Asset metadata durable journal fault (01.12.2026)

**Реальный Windows PASS на SHA `2fc610b60f0601c2f97fa1390e469ac14f975285`:** 39/39 новых unit guards, SILO/S3 real 128 MiB original PUT/GET fault и три реальные durable journal точки сбоя (link JSON PUT 1 байт, audit JSON PUT 1 байт, intent DELETE до отправки); для каждой replay intent 1→0, audit +1, повторный link 200 без дублей, проверка SHA; PostgreSQL17 8 клиентов SHA/link/unlink PASS; полный backend **383 passed, 22 skipped**, exit 0. S3 backend peak WS 337,5 МиБ, PG17 217,27 МиБ (не весь хост). Windows 11, 24 logical CPUs. **Целевой 4 vCPU / 8 ГиБ / SSD НЕ аттестован**.

**Новый код I-2h, WINDOWS NOT RUN:** real disposable SILO fault на PUT `records/assets/` при **первом создании глобального Asset** после записи оригинала, thumbnail и durable intent. Используется другой 128 MiB TIFF и другой SHA; прерывание после 1 байта тела JSON, проверка 503 write-uncertain/503 recovery-required и сохранённой journal metadata с `asset_after` и **двумя** запланированными audit событиями. После перезапуска проверяются 0 intents, ровно 2 новые audit (create/link), два глобальных Assets, GET/SHA/byte_size нового оригинала и идемпотентный link 200 без дополнительных audit. Добавлены 2 isolated guards; ожидаемые **41/41 isolated**, **385 passed / 22 skipped** (прогноз, НЕ PASS). Нагрузочные ограничения 4vCPU/8GiB/SSD и финальная React/PySide6 E2E матрица OPEN. GitHub Actions отключены, master не менять.

---

## Stage 3-I — I-2f Windows PASS; I-2g S3 journal audit/intent-delete physical faults (01.12.2026)

**ПОДТВЕРЖДЕНО НА WINDOWS, SHA `0e9c7a2af49c00337eab4da7cbd59ed28714061b`:** Git clean; 36/36 isolated unit tests; физические S3 PUT/GET 128 МиБ и link metadata PUT после durable intent PASS, journal intent 1→0 после restart, +1 audit, идемпотентная link-проверка и SHA-256 PASS; PostgreSQL17 8 concurrent clients, SHA/link/unlink race PASS; backend **380 passed / 22 skipped**, exit 0. S3 backend peak working set 337,81 МиБ, PG17 217,98 МиБ, Windows 11 / 24 logical CPU. Целевой стенд **4 vCPU / 8 ГиБ / SSD НЕ АТТЕСТОВАН**.

**НОВЫЙ КОД I-2g — WINDOWS NOT RUN:** live SILO runner продолжен двумя независимыми фазами после link journal recovery: (1) физический PUT обрыв после 1 байта тела `records/audit/`, (2) физический разрыв targeted DELETE `system/assets/transactions/` **до пересылки запроса в S3**, когда link и audit уже записаны. Каждая фаза использует отдельный проект и проверяет HTTP 503 ASSET_WRITE_UNCERTAIN + ASSET_RECOVERY_REQUIRED, 1 durable intent до restart, 0 после replay, единственную новую audit-запись, повторный link HTTP 200 без дублей и SHA-256 исходника. DELETE-сценарий отдельно требует, что audit уже физически записан **до** reboot. Три новых isolated unit guards для gate и физического loopback-прокси. Ожидаются **39 isolated**, **383 passed / 22 skipped** (прогноз, НЕ подтверждение). 4 vCPU/8 ГиБ/SSD, дополнительные краевые сбои и матрица full E2E остаются OPEN. Не обновлять master и не запускать GitHub Actions.

---

## Stage 3-I — I-2e Windows PASS; I-2f physical SILO journal cut (01.12.2026)

**Подтверждено на Windows, SHA `6f9efd3cef47e5dcc6445782380079a33421caec`:** 34/34 новых unit tests PASS; реальный SILO/S3 PUT/GET TCP fault 128 МиБ PASS, recovery/sha/orphan=0 PASS; PostgreSQL17 8-client SHA/link/unlink PASS, SQL (2,2,2,9,24); backend **378 passed / 22 skipped**, exit code 0. Пиковая память uvicorn: S3 340,57 МиБ, PG 218,5 МиБ; целевой 4 vCPU/8 ГиБ/SSD **не аттестован**.

**Новый код I-2f — WINDOWS NOT RUN:** loopback TCP proxy умеет target-only fault на ключ S3 `records/asset_links/`; остальные PUT (включая durable intent) проходят без обрыва. Live runner создаёт второй проект и повторно связывает уже существующий Asset, обрывает JSON link PUT после 1 байта тела, проверяет HTTP 503 `ASSET_WRITE_UNCERTAIN` и дальнейший 503 `ASSET_RECOVERY_REQUIRED`, 1 durable intent до перезапуска, 0 после recovery, плюс ровно 1 audit, идемпотентный повторный link HTTP 200, единственный Asset и оригинальный SHA. Два новых unit guards; ориентир 36 unit, backend 380 passed / 22 skipped, но это **не измеренные результаты**. Для будущих итераций остаются физические обрывы audit/intent-delete и целевые ресурсы. GitHub Actions выключены, `master` не менять.

---

## Stage 3-I — 17ac5c7 Windows PASS; S3 durable intent replay unit gates (01.12.2026)

**Фактический Windows PASS, SHA `17ac5c782eebf2fab7dc7b73c4be716dde9d83ac`:** 29/29 isolated unit tests; реальный SILO S3 PUT/GET TCP 128 МиБ, exact GET body offset 2097152 байт, восстановление и orphan=0; PG17 восемь одновременных клиентов same/cross-project SHA, link/unlink/relink, итог SQL (2,2,2,9,24), оба SHA PASS; полная backend-регрессия **373 passed / 22 skipped**, exit code 0. S3 uvicorn peak working set 341,12 МиБ, PG17 222,34 МиБ. Windows 11, 24 logical CPU; **целевой 4 vCPU / 8 ГиБ / SSD НЕ аттестован**.

**Следующий код I-2e, WINDOWS NOT RUN:** добавлены **5 параметризованных/изолированных unit-сценариев S3 durable intent journal**: сбой записи link, сбой записи audit, сбой удаления intent после metadata commit, внешний конфликтующий link (fail-closed), повторное прерывание replay + идемпотентное восстановление аудита. Эти тесты проверяют состояние `_commit`/`_recover` и отсутствие преждевременной публикации RAM index; подменяют S3 API in-memory и **не являются** доказательством физического S3 failover/restart. Ожидаем **34 isolated** и **378 passed / 22 skipped** (не измерено). Следующая задача — physical S3 durable journal failure gates с реальным disposable SILO, затем target hardware. GitHub Actions отключены; `master` не менять.

---

## Windows I-2c PASS и следующий I-2d: точный S3 GET body fault (01.12.2026)

**Наблюдаемый Windows PASS, SHA `f60cfe07718037256ec0ec4ee304552f27ec4a15`:** 26/26 isolated unit tests; Docker Linux; 128 МиБ реальный S3 PUT/GET TCP fault и restart recovery, SHA, 0 orphan; PG17 8 клиентов SHA dedup, cross-project, concurrent `link`/ `unlink`/ `relink` PASS (по одному победителю, итог SQL `(2,2,2,9,24)`); backend **370 passed / 22 skipped**, exit 0. S3 backend peak working set **340,76 МиБ**, PG17 **213,66 МиБ**; Docker RAM — snapshot, не peak. Конфигурация Windows 11/24 logical CPUs; **4 vCPU / 8 ГиБ / SSD NOT ATTESTED**. Все временные ресурсы очищены.

**Новый код I-2d, WINDOWS NOT RUN:** исправлен S3 TCP GET fault gate: `after_bytes` отсчитывает **исключительно тело HTTP-ответа**, без заголовков, независимо от фрагментации TCP. Полные заголовки передаются без модификации, предел буфера заголовков 64 KiB, fail-closed на некорректных заголовках; PUT прежний. Добавлены три isolated unit guards, ожидаем **29/29** и **373 passed / 22 skipped** (прогноз, не измерен). Реальный full gate ещё НЕ запускался на этом commit. Целевые ресурсные лимиты, детальная S3 durable journal матрица и GUI E2E full matrix остаются OPEN; `master` и GitHub Actions не трогать.

---

## Stage 3-I — Windows PASS 4af6e21 и следующий I-2c SQL link/unlink race (01.12.2026)

**Фактический Windows PASS, SHA `4af6e21d1cdfed003b90cfdb2efe6aff2d76b9a1`:** Git clean, 22/22 новых unit-теста, Docker Linux PASS, real SILO 128MiB PUT/GET TCP fault/restart/recovery PASS, PG17 8 simultaneous same-SHA/cross-project/replay PASS, HTTP 401/SQL search/EXPLAIN PASS. Backend **366 passed / 22 skipped**, exit code 0; финал `STAGE 3-I S3 REAL 128MIB STORE TCP AND PG17 8-CLIENT SHA RACE PASSED`. PostgreSQL счётчики `assets/blob/preview/link/audit=(2,2,2,9,20)`, SHA обоих оригиналов проверены. PG17 peak uvicorn **216,39 МиБ**, S3 peak uvicorn **340,32 МиБ**; это не system peaks. Hardware Windows 11, 24 logical CPU; **4 vCPU / 8 ГиБ / SSD NOT ATTESTED**. Все disposable backend/container/temp cleaned. Предыдущий PG17 FAIL на `f2eaf11` исправлен и закрыт именно на новом SHA.

**Следующий код I-2c, WINDOWS NOT RUN:** в disposable PG17 runner добавлены конкурентные операции POST link-existing и DELETE unlink для одного Project–Asset после корректной загрузки двух SHA. Для восьми клиентов ровно один POST=201 и семь POST=200; ровно один DELETE=204 и семь DELETE=404; один повторный POST=201, поэтапные точные SQL counts/audit, оба SHA после восстановления. Четыре новых unit guards, ожидаемая backend-регрессия **370 passed / 22 skipped** (прогноз, НЕ PASS). Реальную межтранзакционную S3 intent/replay матрицу и целевой стенд оставить OPEN. Не переносить старую приёмку на новый код. `master` и GitHub Actions не затрагивать.

---

## Stage 3-I — новый пакет S3 TCP + PostgreSQL SHA race (01.12.2026)

**Последний фактический Windows PASS: SHA `bac3fe1736976480801b06a3eba51502286c0d08`** — `test_stage3_i_integrity_parallel.cmd --full` завершился полностью: 12/12 SQLite contracts, 17/17 S3 fake faults, 5/5 PostgreSQL17 real, 6/6 SILO real, три provider × **2 одновременных разных 128MiB TIFF**, SHA/link/dedup/cleanup; backend **344 passed / 22 skipped**. Измерены uvicorn peak RSS SQLite **729,46 МиБ**, PG17 **651,16 МиБ**, SILO **426,47 МиБ** и времена **2,836 / 21,956 / 9,336 с**. Тестовый хост имеет 24 CPU, **не** целевую конфигурацию 4 vCPU / 8 ГиБ / SSD.

**СЛЕДУЮЩИЙ CODE COMMITTED / WINDOWS NOT RUN:** `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — настоящий socket cut **backend↔S3** посреди 128MiB `PUT` и `GET`, 503 fail-closed, restart/recovery, 0 phantom/orphan и повторный SHA; PostgreSQL17 **8 конкурентных клиентов с одинаковым SHA**, ровно один глобальный Asset и корректные links/audits, негативная авторизация/SQL query, `EXPLAIN (ANALYZE, BUFFERS)` без искусственного требования `Index Scan`. Добавлены **19 unit tests**; backend ориентир **363 passed / 22 skipped**, не проверен на Windows. Остаются target hardware 4vCPU/8GiB/SSD и расширенные cross-transaction S3/SQL fault matrices. Старые `NOT RUN` ниже относятся к предыдущим коммитам, не к `bac3fe1`. `master` и GitHub Actions не трогать. [Актуальный план](stage3_i_s3_tcp_pg_race.md).

---

## Stage 3-I — фактическая приёмка параллельных 128 МиБ (Windows, 01.12.2026)

**ACCEPTED на SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` — 12/12 SQLite SQL contracts, 17/17 S3 fault contracts, real PG17 5/5, real SILO 6/6, parallel runners 7/7 unit и 2 × 128 МиБ **на каждом из трёх хранилищ** (SHA, два независимых Asset/link, dedup, cleanup), backend **344 passed / 22 skipped**. Циклы SQLite/PG17/SILO **2,836 / 21,956 / 9,336 с**, пик RSS отдельного uvicorn **729,46 / 651,16 / 426,47 МиБ**. **Проверено на Windows-хосте с 24 логическими CPU; не аттестовано на 4 vCPU / 8 ГиБ / SSD.**

**Остаётся OPEN:** реальный TCP-обрыв между backend и SILO непосредственно при 128MiB S3 PUT/GET + restart/replay/orphan; расширенная PostgreSQL race/security/EXPLAIN матрица; ограниченная целевая аппаратная конфигурация. Новые проверки не считать PASS до запуска. Предыдущие `CODE/NOT RUN` ниже — история других SHA. `master` и GitHub Actions не менять. [Подробный план](stage3_i_parallel_128.md).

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

## Stage 3-I — новый Windows журнал: инфраструктурная остановка ДО тестов (01.12.2026)

**Последний Windows-прогон (01.12.2026, SHA `4835689d26558e2cee72abe2f7e349fe315a9601`):** `git pull --ff-only` без изменений, `git status --short` пустой. `scripts/test_stage3_i_extended_matrix.cmd --full` остановился **на Docker preflight до первого теста**: `[STAGE3-I MATRIX FAIL] Docker Desktop Linux Engine unavailable.` Реальная доступность Engine **не установлена**: прежний CMD использовал `docker info --format "{{.OSType}}" 2>nul | findstr ...`, скрывая ошибку и смешивая выход Docker с состоянием фильтра. **Никаких новых PASS/FAIL функциональных тестов на SHA `4835689` нет.** Это не доказывает поломку кода или PG17/SILO.

**Исправление в новой ветке `stage3`:** `scripts/stage3_docker_preflight.py` вызывает `docker info --format {{.OSType}}` через `subprocess` без shell/pipes, различает отсутствие CLI, daemon failure, Windows containers, timeout, unexpected output; `scripts/test_stage3_i_extended_matrix.cmd` теперь поддерживает `--local` (SQLite real TCP + PySide6 local + React SQLite Chromium + backend без Docker) и прежние default/`--full` (3-provider; `--full` дополнительно 128 МиБ boundary/HTTP stress). Добавлены **6 unit-тестов Docker preflight и 2 unit-теста матрицы**; новые изменения **CODE COMMITTED / WINDOWS NOT RUN**. Прогноз полной backend-регрессии после всех предыдущих добавлений: **331 passed / 22 skipped**, не измерено. Исторический реальный PG17 cancelled GET FAIL на SHA `014c8b7` остаётся **OPEN** до повторного реального прогона; изменения TCP socket/watchdog, 38 ожидаемых PySide6 тестов пока не приняты.

**Правило безопасности:** `--local` никогда не подтверждает PG17/SILO, 128 МиБ на трёх хранилищах или полную Stage 3-I. При ошибке Docker команда `--full` должна завершаться с ненулевым кодом и понятной диагностикой; не переключаться на `--local` неявно. Рабочие БД/Compose/volumes/buckets не изменять. `master` и GitHub Actions не затрагивать.

**Решение:** `4835689` — **BLOCKED AT DOCKER PREFLIGHT, TESTS NOT RUN**. Нельзя переносить на этот SHA прежние успешные 319/22 или считать недоступность Docker подтверждённой без отдельной команды. Новый preflight + Docker-free режим требуют фактического Windows запуска. [Единый план](stage3_i_batch_plan.md).

---

## Stage 3-I — новый Windows FAIL PostgreSQL GET и пакет исправлений (01.12.2026)

**ACTUAL SHA `014c8b79a37e8ad0be01fcbf19f6e8599569c609`:** чистое дерево; Docker Linux Engine; TCP runner guard **9/9 PASS / 0.84 с**; SQLite real TCP incomplete POST/lost response/GET cancel **PASS**; PostgreSQL incomplete POST **PASS** и committed 201 with lost reply + SHA/dedup **PASS**, затем **FAIL `Cancelled real backend GET did not stop correctly`**; SILO/S3 **NOT RUN** вследствие fail-fast. Backend regression **319 passed / 22 skipped / 54.72 с** — PASS независимо от сбоя TCP E2E. Итоговый трипровайдерный TCP маркер **НЕ получен**.

**CODE COMMITTED / WINDOWS NOT RUN после логов:** `TransferControl.track_socket` сохраняет FD для HTTP/1.0 Connection: close; 4 новые локальные проверки немедленной отмены и общего deadline, включая slow-drip watchdog; реальные TCP сценарии расширены на два конкурентных одинаковых POST, GET с усечённым телом и stall/deadline. Добавлены 2 guards TCP и 2 guards матрицы. `scripts/test_stage3_i_extended_matrix.cmd` запускает TCP ×3, Qt ×3, React ×3 и backend; `--full` дополнительно включает 128MiB boundary SQLite/PG/SILO и 16MiB/8 clients. **EXPECTED**, не измерено: desktop **38**, backend **323 passed / 22 skipped**. **OPEN:** реальный PostgreSQL cancelled GET, SILO TCP, параллельные 128MiB и ресурсы 4vCPU/8GiB/SSD, S3 restart/intent recovery и SQL security/race. [Все сценарии/команды/DoD](stage3_i_batch_plan.md). GitHub Actions не запускать; `master` не изменён.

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

## Stage 3-I — отмена HTTP upload/download: новый код, Windows NOT RUN (01.12.2026)

**ACTUAL CODE:** клиентские socket shutdown/deadline и cleanup `.part` в PySide6, Qt modal Cancel и late-callback guard; React `AbortController` для POST upload и GET original. **ACTUAL TESTS:** новые локальные delayed loopback GET/POST и timeout tests, Qt modal и browser controlled-route тесты **добавлены, но не запускались на Windows**. Прогноз: HTTP PySide6 9, gallery 5, desktop 34; это не результат измерения. Ранее принятые React/PySide6 tri-provider E2E — исторический PASS старого SHA; backend 310/22 — также прежний SHA. Отмена клиента **не гарантирует server rollback**: при отменённом POST сверить каталог. **OPEN:** локальная/3-provider Windows регрессия, настоящий midstream TCP fault, S3 recovery, SQL concurrency/security, параллельные 128 МиБ, 4 vCPU/8 GiB/SSD и полный Stage3-I. [План, команды и DoD](stage3_transfer_cancellation.md). GitHub Actions off; `master` не изменён.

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

## Stage 3-I PySide6 SQLite: точная причина HTTP 422 установлена, исправление в коде, Windows rerun ожидается

**Фактически выполненный Windows-прогон — `2026-11-30 21:22`, SHA `bfc13b687fb48b1060cf01d250748aa7d0880dd0` (журнал `Вставленный текст(20261130-212216).txt`):** диагностические unit-тесты runner **8/8 PASS** (дважды), HTTP PySide6 **4/4 PASS**, Qt локальные **4/4 PASS**, весь `frontend_2` **28/28 PASS**, отдельная backend регрессия **308 passed / 22 skipped (54.07s)**. Live PySide6 E2E на SQLite **FAIL**; PostgreSQL 17/SILO не запускались. Диагностика: `connected=True busy=False list=0 rows=0 project_matches=True workers=0 backend_asset_total=HTTP_422`, статус UI: `Ошибка проверки данных (422): Unsupported MIME type`. Фраза `backend_asset_total=HTTP_422` возникла при **GET списка** через клиент, а не доказывает отказ самого POST-запроса.

**Корневая причина подтверждена анализом исходного кода.** `frontend_2/app/api/assets.py::list_assets()` формировал параметры `q=` и `mime_type=` даже без выбранных фильтров; PostgreSQL/SQLite SQL AssetRepository и независимый SILO/S3 AssetRepository строго отвергают переданный пустой MIME фильтр с `422 INVALID_MIME_FILTER`. Поэтому первоначальная загрузка списка после подключения и refresh после загрузки могли завершаться HTTP422, независимо от действительного успеха PNG POST. Сервер правильно проверяет входные фильтры: **его контракт не ослаблялся**.

**Коммиты после журнала (изменения в `stage3`, ещё НЕ прогнаны на Windows):** PySide6 `list_assets()` больше не сериализует пустые необязательные `q` и `mime_type`; выбранный `image/png` и непустой UTF-8 поиск сериализуются как прежде. В `frontend_2/tests/test_assets_api.py` новый тест HTTP-запросов к локальному fake-server проверяет обе версии URL; в `backend/tests/unit/test_stage3_qt_provider_e2e_runner.py` новый тест проверяет отсутствие пустых параметров в генерируемом URL; в `backend/tests/integration/test_asset_api.py` новый реальный SQLite ASGI contract-тест доказывает, что **отсутствующий** MIME параметр работает для обоих эндпоинтов Asset-каталога, а **явно пустой `mime_type=`** по-прежнему отклоняется 422. Таким образом добавлено **2 новых теста в стандартную backend регрессию +1 тест в frontend_2**. Новые **прогнозные**, а не подтверждённые итоги: Qt runner **9/9**, весь PySide6 **29/29**, backend **310 passed / 22 skipped** при отсутствии других изменений. Испытание live Qt SQLite/PG17/SILO по-прежнему **OPEN** до получения полного Windows PASS-маркера для каждого провайдера.

**Открытые направления:** PySide6 3-provider E2E, настоящая отмена HTTP в GUI, глубокая S3 fault-injection, SQL concurrency и security, одновременные 128 МиБ, 4vCPU/8GiB/SSD, Stage3-I consolidated FULL matrix. Ранее принятые React Chromium E2E и функциональные PostgreSQL/SILO NFR-05 сохраняют статусы PASS. GitHub Actions отключены по решению владельца; `master` не менялся.

---

## Stage 3-I PySide6: второй Windows-прогон, PNG-upload E2E FAIL; диагностика добавлена (30.11.2026)

**Windows-испытания 30.11.2026 на точном SHA \`0c832b2345bf48820ba60f6ec20f38d30e9ebc7a\` (присланный журнал \`Вставленный текст(20261130-204951).txt\`):** \`git pull --ff-only\` прошёл; PySide6 runner safety **6/6 PASS за 0.38 с**, HTTP Asset transport **4/4 PASS**, локальный Qt Gallery/MainWindow **4/4 PASS**, полный набор \`frontend_2\` **28/28 PASS за 9.963 с**; независимая полная backend регрессия **306 passed / 22 skipped за 53.99 с**. Дочерний Qt теперь действительно импортировал \`frontend_2\`, а SQLite backend запущен на временной БД. Однако **сквозной PySide6 SQLite E2E FAIL** на этапе ожидания PNG после клика «Загрузить изображения»: \`AssertionError: PySide6 E2E: Qt gallery did not upload genuine PNG\`. Поэтому до PostgreSQL17 и SILO/S3 тест **не дошёл**. В логе нет результата HTTP upload или снимка состояния галереи: он **не позволяет установить**, произошёл ли сбой POST, потеря ответа QThread или ошибка обновления UI. Нет основания считать GUI-матрицу принятыми по успешно прошедшим unit или backend tests.

**Новая диагностическая реализация после этого журнала — коммит в \`stage3\`, НЕ ПРОВЕРЕНА на Windows:** изменён \`scripts/run_stage3_qt_gui_case.py\` и добавлен чистый \`scripts/stage3_qt_e2e_diagnostics.py\`. При неуспешной загрузке тест теперь показывает, совпадает ли выбранный проект, состояние \`_busy\`/\`_connected\`, число элементов GUI и \`_rows\`, число ещё активных QThread, ограниченный и очищенный от токенов текст статуса, а также **фактический total Asset** из API выбранного проекта на одноразовой тестовой БД. При явной ошибке UI возвращает FAIL сразу, без полного ожидания 35 секунд; при тайм-ауте печатает тот же диагностический снимок. Не изменяет рабочий HTTP-клиент, UI, базу данных или критерии PASS, не делает автоматических повторных POST. Два новых безопасных unit-теста проверяют редактирование секретов и однострочное ограничение длины диагностики. **Ожидается 8/8 runner units и 308 passed/22 skipped backend только если новый запуск пройдёт; не путать с последними реально измеренными 6/6 и 306/22.**

**Что означает новая диагностика:** \`backend_asset_total=1, list=0\` — HTTP запись, вероятно, состоялась, а проблема в UI-refresh/событиях; \`backend_asset_total=0\` и \`ui_status='Ошибка: …'\` — искать отказ HTTP/клиента; \`busy=True\` и ненулевые workers после тайм-аута — смотреть незавершённый QThread и сетевой тайм-аут. Это диагностические ориентиры, **не установленные причины**. Следующий шаг — повторить сначала **только SQLite**, приложить напечатанный диагностический снимок; лишь затем запускать полную матрицу PostgreSQL17/SILO и принимать Stage3-I. Функциональные React 3-provider и PostgreSQL/SILO NFR-05 остаются принятыми независимо. GitHub Actions отключены; \`master\` не менялся.

---

### Дополнение к Stage 3-I Qt: защита межпроектной REST-связи от 422

**Дополнительная профилактическая коррекция, НЕ проверенная Windows:** в новом Qt E2E вызов POST `/projects/{project_id}/assets/{asset_id}` для межпроектной связи теперь передаёт пустой JSON `{}`. REST endpoint объявляет обязательное тело `AssetLinkRequest` (его поле `display_name` необязательно); POST без тела потенциально получает HTTP 422 и прерывает ещё не пройденную часть теста. Уточнение внесено после фикса импортов. Ожидаемый backend count остаётся **306 passed / 22 skipped**, но до следующего Windows-прогона это только прогноз. Это не новое свидетельство PASS.

## Stage 3-I — PySide6 Windows first run failed at child import; runner corrected, rerun OPEN

**Реальный Windows-журнал с проверенной версией `a9f24e1f0bbb18c827d6a444199eaf88d4218e44` (30.11.2026):** `scripts/test_stage3_qt_three_providers.cmd` запущен. Guarded runner unit **5/5 PASS**, изолированные HTTP Asset tests **4/4 PASS**, Qt gallery/widget tests **4/4 PASS**, весь desktop PySide6 suite **28/28 PASS**, а отдельный `scripts/test_backend.cmd` **305 passed / 22 skipped за 66.97s**. Но реальный Qt E2E **FAILED TO START на первом провайдере SQLite**: после успешного запуска одноразового SQLite/Uvicorn, дочерний `python scripts/run_stage3_qt_gui_case.py` завершился `ModuleNotFoundError: No module named 'frontend_2'`. На PostgreSQL17 и SILO/S3 тестовая программа ещё **не переходила**. Это проблема sys.path дочернего runner, а не доказанная ошибка backend или Qt. Финальные Stage3-I Qt PASS-маркеры отсутствуют. Позитивная общая регрессия backend не означает E2E PASS.

**Исправлено и закоммичено в `stage3` после этого журнала, но Windows повторно ещё НЕ ПРОВЕРЕНО:** `run_stage3_qt_provider_e2e.py` запускает дочерний Qt через `python -m scripts.run_stage3_qt_gui_case` при `cwd=ROOT`, что сохраняет корень репозитория в Python import path; файл напрямую по абсолютному пути больше не исполняется. Добавлен отдельный новый unit-тест, который проверяет точную команду запуска и импортную доступность Qt-модуля из корня проекта, не обращаясь к Docker/Qt. Убраны хрупкие ожидания временной строки статуса после загрузок (её заменяет асинхронный refresh): сценарий проверяет актуальные элементы галереи, отсутствие дублирования Asset, а также реальный предупреждающий Qt MessageBox о повреждённом batch-файле. Новых тестовых результатов на исправленном SHA ещё нет. Теперь **ожидается 6/6 dedicated unit** и **306 passed / 22 skipped стандартного backend** только при успешном следующем Windows-прогоне — это ПРОГНОЗ, а не факт.

**Открыто:** повторный запуск PySide6 SQLite, PostgreSQL17 и SILO/S3 в Windows, затем отдельные HTTP cancel/timeout, глубокие S3 fault injection, SQL concurrency/security, одновременные 128 МиБ, целевой профиль 4 vCPU/8 ГБ и итоговый Stage3-I. React Chromium tri-provider ранее реально PASS. GitHub Actions отключены, не запускались; `master` не изменялся.

---

## Stage 3-I — PySide6 три хранилища: код готов, приёмка Windows ожидается

**Статус: РЕАЛИЗОВАНО В КОДЕ, Windows E2E ЕЩЁ НЕ ЗАПУСКАЛСЯ (30.11.2026).** В ветке `stage3` созданы `scripts/run_stage3_qt_provider_e2e.py`, `scripts/run_stage3_qt_gui_case.py`, `scripts/test_stage3_qt_three_providers.cmd`, `backend/tests/unit/test_stage3_qt_provider_e2e_runner.py` (5 новых защитных unit-тестов). Старые результаты React E2E SQLite/PG/SILO **PASS** и backend **300 passed / 22 skipped** на SHA `cf95c08e81a69385064b7de609e4d42b95a0da8c` остаются принятыми. После 5 новых unit тестов ожидается **305 passed / 22 skipped**, но это ПРОГНОЗ, не измеренный результат.

Новый .cmd сначала запускает `scripts/test_stage3_qt.cmd`, затем настоящие offscreen PySide6 MainWindow и QThread через HTTP на трёх **независимых временных хранилищах**: SQLite, PostgreSQL 17 Docker и SILO/S3 Docker. Для каждого запуска создаются случайный loopback порт, новый Uvicorn, временный токен, новая БД или уникальный S3 bucket/prefix, контейнеры только `--rm` без томов; до любой записи проверяются пустота и ожидаемый provider, после теста обязательно закрываются принадлежащие runner процессы/контейнеры и очищается временная директория. Действующие Compose/БД/S3 не используются. Не запускать GitHub Actions.

В UI проверяются настоящий клик загрузки PNG, WebP-preview с иконкой, ImageDialog/zoom/reset, потоковое скачивание оригинала и SHA-256, поиск, фильтры MIME, повторная привязка без дублирования, batch с испорченным файлом, HTTP 401 и отказ соединения с последующим восстановлением. Создание проектов и link/unlink выполняются реальным REST ApiClient, после чего галерея проверяет отображение межпроектной связи и сохранность оригинала: в ней самой кнопок link/unlink нет. Отключение UI при задержанном реальном HTTP-запросе проверяет подавление устаревшего callback и освобождение QThread, **не физическую отмену запроса**. Выбор файла/путь сохранения и модальное предупреждение подменяются только в Qt-диалогах для автоматизированного offscreen-прогона; backend и HTTP настоящие.

**Пока OPEN:** фактический Windows-прогон этого PySide6 сценария на всех трёх хранилищах, истинное прерывание HTTP upload/download, полная Stage3-I матрица, расширенные S3 faults, SQL concurrency/security, параллельные 128 МиБ и целевой хост 4 vCPU/8 ГБ. Не считать новый код автоматически PASS.

---

## Stage 3-I — React GUI E2E на трёх реальных провайдерах: Windows PASS (30.11.2026)

**Подтверждённый Windows-коммит:** `cf95c08e81a69385064b7de609e4d42b95a0da8c` (локальный HEAD совпал с `origin/stage3`, `git pull --ff-only` прошёл). Источник: пользовательский журнал `Вставленный текст(20261130-155724).txt`. Испытание `scripts/test_stage3_react_three_providers.cmd` завершилось точным маркером `STAGE 3-I REACT THREE-PROVIDER ISOLATED BROWSER E2E PASSED`.

| Подтверждённая проверка | Windows-результат |
|---|---|
| Новые unit-тесты изоляции и аттестации провайдеров | **4/4 PASS** |
| Unit-тесты существующего SQLite React E2E runner | **10/10 PASS** |
| SQLite — реальный Chromium, `assets.spec.ts` | **1/1 PASS**, 1.6 с |
| PostgreSQL 17 — реальный Chromium, `assets.spec.ts` | **1/1 PASS**, 1.5 с |
| Реальный SILO/S3 — Chromium, `assets.spec.ts` | **1/1 PASS**, 1.5 с |
| Полная стандартная регрессия backend после GUI-проверок | **300 passed / 22 skipped за 17.68 с** |

Три запуска повторяют **один и тот же** пользовательский сценарий React Asset Gallery: создание проекта, загрузка PNG, защищённый WebP-preview, поиск и фильтрация, просмотр и масштабирование, скачивание оригинала и сравнение байтов, batch с одним испорченным файлом и проверка ошибок, отвязка от проекта/очистка. Перед каждым провайдером runner проверяет отдельно прямой backend и Vite API proxy, что подключены к требуемому пустому тестовому хранилищу, а в S3 — к уникальным временным bucket/prefix. Временные серверы и тестовые Docker-контейнеры очищались до финального PASS. Для SQLite отмечена штатная повторная очистка временного каталога: сначала Windows file lock, затем **успех со второй попытки**. Это не ошибка регрессии и не подтверждение возможных утечек дескрипторов во всех будущих сценариях.

**Решение:** **React Stage 3-I tri-provider browser gallery E2E — ACCEPTED для проверенного сценария.** Это не подтверждает все сценарии GUI, реальную отмену запросов и ошибки сети, PySide6 на трёх провайдерах, полный Stage 3-I, ресурсные стресс-тесты или запуск на ограниченных 4 vCPU/8 ГБ. **Следующие открытые gate:** PySide6 live E2E SQLite/PG/SILO, отмена/тайм-аут в обоих GUI, углублённые S3 faults/security/SQL concurrency, параллельные 128 МиБ, объединённая Stage 3-I матрица. GitHub Actions отключены по решению владельца и не запускались. Этот раздел заменяет ранее записанное `React three-provider NOT RUN Windows`, которое описывает состояние до нового журнала.

---

## Stage 3-I — React three-provider GUI E2E implementation committed, NOT RUN Windows (30.11.2026)

**New code only in `stage3`, NOT ACCEPTED:** `scripts/run_stage3_react_provider_e2e.py`, `scripts/test_stage3_react_three_providers.cmd`, `backend/tests/unit/test_stage3_react_provider_e2e_runner.py`. Four new unit safety tests for parser, PG17/SILO empty-store attestation, exact S3 bucket/prefix and Windows runner references. The CMD first invokes the previously accepted disposable SQLite Playwright `assets.spec.ts` E2E, then runs the same real Chromium Asset gallery scenario against a newly created **disposable PostgreSQL17** and **disposable pgsty/SILO**. It launches only own random loopback Uvicorn/Vite and Docker `--rm` containers with unique temporary SQL DB/S3 bucket and ephemeral auth; checks both direct backend and Vite API proxy are connected to the expected **empty** provider before any browser writes. Final PASS requires successful browser run and cleanup of temporary processes/container/directory. Does **not** use working Compose/DB/buckets, fixed ports or GitHub Actions.

**Scope limitations:** This is an initial React browser gallery E2E for create/project/upload/preview/search/zoom/download/content/failed batch and cleanup, not a three-provider PySide6 GUI test, not cancellation, and not Stage3-I full matrix. **No Windows Playwright/PG/SILO results yet** for this new runner. Because four unit tests were added, standard backend regression is *expected* to be **300 passed / 22 skipped** if green, not observed (previous measured: 296 passed/22 skipped at `bc281fe`). The accepted NFR-05 PostgreSQL optimized 128MiB and SILO functional results remain valid independently.

---

## Stage 3-H — PostgreSQL verified 128MiB GET optimization Windows ACCEPTED (30.11.2026)

**Tested exact Windows SHA `bc281fede0b094d8714840b52fd09f1994dfb997`.** Local Git branch `stage3` and `origin/stage3` synced. New PostgreSQL bounded-size `BYTEA substring` → verified temporary spool → ASGI streaming GET passed real Windows acceptance; the previous 128MiB high-RSS finding is mitigated in this measured **single-client** run. **4MiB smoke:** 5/5 runner units PASS, 4MiB HTTP 201, +1-byte HTTP 413 with unchanged SQL rows/audit, SHA-verified original GET, upload 0.179s, GET 0.073s (54.65MiB/s), peak Uvicorn Working Set **111.09MiB**, no additional lifetime peak during GET. Independent disposable real PG17 integration selection **5/5 PASS** (9 deselected), including new test that forbids legacy whole-BLOB read, verifies byte stream/content length, corrupted BLOB 503, injected temporary ENOSPC 507 and stream closure.

**Full true 128MiB TIFF:** exactly 134217728 bytes, SHA256 `c21d9549d5f8949cd7dca0f40f7a63f87fe3b8cef18b71da9f9ecd08a2a2281d`, 201 on exact limit, 413 on cap+1, direct SQL Asset/blob/preview/link/audit counts unchanged on rejection `[1,1,1,1,3]`, verified HTTP GET SHA, upload **9.440s**, GET **1.897s** (**67.48MiB/s**); true Uvicorn process peak after upload **346.96MiB**, before GET **365.26MiB**, after GET **365.26MiB**, lifetime peak increase from GET **0.00MiB**, end Working Set **351.38MiB**, total process CPU **8.797s**. Disposable PostgreSQL database **141.11MiB**; provider Docker memory `171.8MiB / 62.48GiB` is an instantaneous snapshot, NOT a peak. Previous pre-change 128MiB PG GET peak **1115.27MiB** on same observed Windows host: new total peak **365.26MiB**, difference **−750.01MiB (−67.25%)**; baseline and other execution conditions are comparable but not identical, so do not attribute every byte to a single function. Repeated 5/5 real PostgreSQL integration PASS. No evidence of HTTP corruption or asset mutation after 413.

**SILO regression:** isolated live SILO runner units **4/4 PASS**, real SILO Asset integration **6/6 PASS**, including injected client S3 GET/PUT transport failures, fail-closed and restart recovery. **Complete backend regression 296 passed / 22 skipped in 17.38s.** This is verified on the optimized revision, not a predicted count.

**Acceptance:** PostgreSQL NFR-05 128MiB original, limit+1, SHA, rollback/no-mutation, error mapping and bounded **single-client** Uvicorn high-water **PASS** on tested Windows 11 host (24 logical CPUs). Earlier real SILO 128MiB NFR-05 functional PASS remains accepted; it was not rerun at 128MiB in this new log, only its 6 integration regressions were. Open: target 4vCPU/8GiB/SSD benchmark, real concurrent 128MiB uploads/downloads, true TCP failures, peak provider container memory, UI React/PySide6 3-provider matrix, deeper fault/security/SQL concurrency and Stage3-I. SQL substring may increase PG server work; only observed end-to-end GET 1.897s is known. GitHub Actions disabled; no CI run.

---

**Next benchmark instrumentation added after this evidence (NOT RUN Windows):** both PG and SILO 128MiB runners now log download_wall_seconds and download_mib_per_second, measured from the SHA-verifying original GET. Those numbers characterize total endpoint response time, not direct PostgreSQL-only latency. For PG, compare 128MiB GET wall time and new process peak RSS with the historic pre-optimization result; do not claim a throughput gain until measured.

## Stage 3-H Windows 128MiB PostgreSQL/SILO accepted; PG verified-GET optimization awaiting Windows test

Windows 2026-11-30, tested SHA 106c9c8965ec64ba999d211f307b15a9b3b34020: both PostgreSQL17 and real SILO/S3 passed 4MiB smoke and full exact 128MiB (134217728 bytes) RGB TIFF upload HTTP 201, +1 byte rejected HTTP 413, SHA256 verified upon full GET, one Asset and no additional SQL rows/S3 records or blobs after rejection. Original SHA c21d9549d5f8949cd7dca0f40f7a63f87fe3b8cef18b71da9f9ecd08a2a2281d. PG atomic rollback suite 4/4 PASS and real SILO integration 6/6 PASS including client-injected GET/PUT EndpointConnectionError and restart/recovery; NOT physical interruption of a 128MiB transfer. Full backend regression 296 passed / 21 skipped in 17.45s. Host Windows 11, 24 logical CPUs; standard 4vCPU/8GiB/SSD not evidenced.

Actual 128MiB measurements: PG upload 9.535s, uvicorn process peak WS after POST 346.86MiB, before GET 364.23MiB, after GET 1115.27MiB (new lifetime high-water +751.05MiB), end WS 603.26MiB, CPU total 8.766s, DB 141.11MiB, provider Docker one-time snapshot 173.3MiB. SILO upload 3.471s, uvicorn peak after POST 254.66MiB, before GET 254.66MiB, after GET 341.24MiB (+86.58MiB), end WS 84.74MiB, CPU total 1.703s, data 128.22MiB, provider Docker one-time snapshot 223MiB. Docker memory metrics are current snapshots, NOT container peaks. Lifetime peak delta is not a direct allocation count.

Interpretation: NFR-05 functional 128MiB cap, 413, immutable SHA and no mutation PASS on observed Windows host for PG/SILO, but PostgreSQL original GET at ~1.09GiB for a single 128MiB object is a resource/scalability warning; this did NOT breach a separately specified numerical RSS limit, as none exists. Multi-client and constrained-resource acceptance remains OPEN.

POST-LOG UPDATE COMMITTED IN stage3, NOT RUN Windows: verified PG BYTEA original GET now uses up-to-1MiB SQL substring(data FROM offset FOR length) reads on one connection into an owned SpooledTemporaryFile (1MiB RAM, then disk). Entire size and SHA checked before HTTP 200, 503 for corrupt BLOB, 507 for temp ENOSPC, source closed on completion or ASGI cancellation. SQLite verified streaming preserved, S3 legacy GET unchanged. One new guarded real PostgreSQL integration case tests full-BYTEA old-read avoidance, valid bytes, corrupt original 503, temp disk 507 and cleanup; expected PG dedicated test selection 5 versus previously 4. Full backend regression would become 296 passed / 22 skipped only if new test is skipped without PG opt-in and all other tests pass. These are predictions, NOT observed results. SQL substring can repeatedly detoast on PG server, so lower uvicorn RSS might cost extra PG CPU/I/O and slower GET. No new performance claim until 128MiB Windows rerun.

Remain OPEN: real large-transfer TCP outages, parallel 128MiB GET/POST, temp-disk/handle metrics, constrained 4vCPU/8GiB, multi-provider UI E2E and full Stage3-I. GitHub Actions disabled by user; master unchanged.

---

## Stage 3-H — real PG17 and SILO 128MiB NFR-05 HTTP runners NEW CODE, NOT RUN Windows (30.11.2026)

**No new acceptance claim:** Latest **actual** Windows NFR-04 result at `5a823747e70ca07fc958e5deaaa5144b2dda0cfd` remains: PostgreSQL17 and SILO 1000 real 1MiB PNGs each, p95 **20.329ms** / **13.956ms** for first 50, complete pages/source+WebP SHA checks, backend full **287 passed / 19 skipped**; host had 24 logical CPU, not attested 4vCPU/8GiB/SSD. The new PG/S3 NFR-05 code was committed **after** this log and has **not been tested on Windows**.

**New PostgreSQL17 NFR-05:** safe 4MiB smoke or explicitly 128MiB TIFF `--full`, HTTP 201, +1-byte HTTP413, SHA-verified streaming original GET, one Asset; direct disposable PostgreSQL count comparisons `assets/asset_blobs/asset_previews/project_assets/audit_events` prove that a rejected request changes no Asset state. Resource report measures actual Uvicorn process peak Working Set/CPU and separate PostgreSQL Docker snapshot/database footprint. An independent known PG17 audit-failure rollback test (existing `test_postgres_stage3_atomic_asset_rollback`) is run via `test_stage3_postgres.cmd`; different failure mode from 413. **New SILO/S3 NFR-05:** same 128MiB boundary, SHA, independent WebP, unchanged S3 record/blob counts after 413 and resource/cleanup metrics. Separate `test_stage3_minio.cmd` now includes two additional integration cases against real SILO with injected S3-client `EndpointConnectionError`: GET 503 then retry SHA, PUT 503+dirty/503 until restart and successful fresh retry. These are *injected client transport exceptions*, not real TCP outage of a 128MiB transfer.

**Test status:** three new source runners/.cmd and unit cases are code only. Dedicated Python unit additions: **5 PG +3 S3 +1 credential-redaction test**; additional guarded real SILO integration **2** (skipped during ordinary backend regression). Expected backend **296 passed/21 skipped** ONLY IF all new cases pass; no run yet, no real CPU/RSS measurements for NFR-05 PG/S3. Full PostgreSQL17/SILO NFR-05, 4vCPU/8GiB constrained host, concurrent 128MiB, resource ceilings, and Stage3-I UI 3-provider matrix stay **OPEN**. GitHub Actions disabled; not run. Current work branch only `stage3`.

---

## Stage 3-H — PostgreSQL17 and real SILO/S3 NFR-04 1000-Asset Windows ACCEPTED (30.11.2026)

**Observed Windows tests on exact source SHA `5a823747e70ca07fc958e5deaaa5144b2dda0cfd`:** local `git pull --ff-only` succeeded and `Test-Path scripts/run_stage3_h_provider_load.py` returned true. The corrected provider runner unit tests completed **8/8 PASS** for both provider smoke and full launch commands. PostgreSQL17 isolated 5-Asset `SMOKE_PASS` (p50 **15.508ms**, p95 **16.818ms**, 5 samples); real SILO/S3 5-Asset `SMOKE_PASS` (p50 **11.799ms**, p95 **12.670ms**, 5 samples). Both were fresh disposable stores with source SHA and catalogue checks.

**Full PostgreSQL17:** **1000** actual distinct ~1MiB PNG Assets uploaded; all paginated identities verified; 2 original SHA256 + previews verified; page limit 50; 5 warmups + 30 measured GETs; p50 **18.299ms**, p95 **20.329ms**, maximum **20.456ms**, vs NFR-04 cap **2000ms** — `NFR04_PASS_ON_OBSERVED_HOST`, final `STAGE 3-H POSTGRESQL17 1000-ASSET NFR-04 PASSED`. Actual uvicorn peak Working Set **105.58MiB**, end **98.55MiB**, CPU **22.391s** during load, wall **65.689s**. Disposable PostgreSQL DB measured **1065.09MiB**; Docker provider current-memory snapshot **227MiB**, instant CPU **0.12%** (neither is container peak).

**Full SILO/S3:** **1000** actual distinct ~1MiB PNG Assets, same exact checks and 5 warmups + 30 GETs; p50 **12.746ms**, p95 **13.956ms**, maximum **14.014ms** — `NFR04_PASS_ON_OBSERVED_HOST`, final `STAGE 3-H REAL SILO/S3 1000-ASSET NFR-04 PASSED`. Actual uvicorn peak Working Set **97.50MiB**, end **91.14MiB**, CPU **31.875s**, wall **115.506s**. SILO data directory **1074.95MiB**; Docker current-memory snapshot **371.7MiB**, instant CPU **0.03%** (not a peak). Fresh storage attestation and cleanup reported PASS for both runs. **Full backend regression: 287 passed / 19 skipped in 18.57s.**

**Acceptance:** PostgreSQL17 and SILO/S3 **NFR-04 1000-Asset first-page latency and data-integrity sub-gates ACCEPTED on observed Windows 11 24-logical-CPU host** (cap p95 2s). These measured times do **not** certify target **4vCPU/8GiB/SSD** resource constraints. Provider-container memory was sampled once, not tracked peak; 1000 Asset full runs did not test 128MiB limit or large-object concurrent transfers. PostgreSQL/S3 **NFR-05 128MiB** and failure/recovery + constrained hardware remain OPEN, as does Stage 3-I full three-profile GUI acceptance. Instructor-approved own course topic Image Dataset Manager was explicitly confirmed by project owner 30.11.2026; course requirement 9 and topic portion of 2.8-E CLOSED, while public Git/LMS and CI/CD remain separate course requirements. GitHub Actions remain disabled by decision.

---

## Stage 3-H PG17/SILO NFR-04 Windows entrypoint regression: wrappers fixed, load NOT RUN (30.11.2026)

**Actual user Windows evidence at SHA `4b11c6b8182aa967135c68e4cbbd5f6a9ceac0dd`:** `backend/tests/unit/test_stage3_h_provider_load_runner.py` **6/6 passed** on both wrappers (each invocation reran same six), whole backend **285 passed, 19 skipped in 17.37s**, and `git pull --ff-only origin stage3` succeeded (local SHA matched remote). **Both PostgreSQL17 and S3/SILO smoke and full runs FAILED TO START** because `scripts/test_stage3_h_postgres_load.cmd` and `scripts/test_stage3_h_s3_load.cmd` invoked nonexistent `scripts/run_stage3_provider_load.py` rather than existing `scripts/run_stage3_h_provider_load.py`. The message `can't open file ... [Errno 2] No such file or directory` occurred before any provider Docker startup or HTTP upload, so **no p50/p95, memory or 1000-Asset outcome exists**. This is a runner path typo, not evidence of PostgreSQL/SILO malfunction. The earlier functional PG/SILO parity evidence remains accepted.

**Correction committed in `stage3`, NOT RUN Windows yet:** both .cmd wrappers now call the real `scripts/run_stage3_h_provider_load.py` in smoke and `--full` branches; an explicit `if not exist` guard returns nonzero if missing. Two new parameterized test cases statically verify correct script target, file existence, provider selection and `--full` argument for both command wrappers, preventing this exact regression. Dedicated suite **expected 8 passed** and full backend **expected 287 passed / 19 skipped**, conditional on a new Windows run; NOT reported as measured. **Next:** rerun both 5-Asset smokes and verify disposable container cleanup; run full 1000-Asset scenarios only if both smokes pass and free Docker storage is sufficient. GitHub Actions disabled.

---

## Stage 3-H — real PostgreSQL17 and SILO 1000-Asset load runners prepared (30.11.2026; NOT RUN Windows)

**Previous accepted functional parity remains separate:** Windows at `dbb3641307a93513ef18de0549bec50012547c71` had SQLite/fake S3 2/2 PASS, isolated PostgreSQL17 4/4 PASS, SILO runner units 4/4 PASS and real SILO Asset REST 4/4 PASS. Local Git HTTPS auth was subsequently repaired using Git Credential Manager; `git ls-remote` and `git pull --ff-only` succeeded, local HEAD then `3f33d73673edde68d6df9f4d128d7e9e9986744f`. That confirms repository existence and connectivity, not a new benchmark.

**New Stage3-H source commit (NOT RUN Windows):** `scripts/run_stage3_h_provider_load.py`, `scripts/test_stage3_h_postgres_load.cmd`, `scripts/test_stage3_h_s3_load.cmd`, `backend/tests/unit/test_stage3_h_provider_load_runner.py`. Reuses the existing SQLite `run_stage3_load.run_load` to create the same unique, genuine 1..10MiB PNG images, validate each upload SHA/size/Asset identity, all pagination IDs, original+WebP previews for two assets, then warm 5 first-page HTTP requests and measure 30 requests with nearest-rank p50/p95 (50 items, limit **p95 ≤ 2000ms**) for **each** provider. Default is an isolated **5-Asset smoke** with 5 timed queries; explicit `--full` opts into >=1000 Assets + >=30 measured queries. Every run creates only its own disposable `--rm` Docker container (PostgreSQL17 or pgsty/SILO), local random port, own Uvicorn and bearer, fresh DB or unique bucket/prefix, verifies zero records/blobs before loading, and cleans only its own resources. Unknown/unprefixed Docker identities are refused. Tests require Docker Desktop + available Docker VM space; the disposable container and data are not retained after normal cleanup.

**Measurement scope / acceptance caveats:** report includes uvicorn actual-process peak Working Set, end Working Set, CPU delta, wall time, first-page p50/p95, full catalogue and 2 sample SHA checks, PostgreSQL DB size or SILO data directory size, plus one **instantaneous** `docker stats` provider-memory/CPU snapshot (NOT a container memory peak). Hardware OS and logical CPU count included; intended 4vCPU/8GiB/SSD host is not attested. Even an `NFR04_PASS_ON_OBSERVED_HOST` proves only NFR-04 timing on that host, not Stage3-H completeness nor 128MiB NFR-05, 1000-Asset data concurrency, PG/S3 fault/recovery, live GUI E2E, S3 orphan handling, or provider peak memory. New unit suite has **6 tests** expected; full backend count **285 passed / 19 skipped** is *only a predicted count* if green, NOT a measured claim. No CI/GitHub Actions; intentionally disabled.

**Next Windows gate:** run `.\\scripts\\test_stage3_h_postgres_load.cmd` and `.\\scripts\\test_stage3_h_s3_load.cmd` (smokes), review storage/cleanup and measured p95, then explicit `--full` for each after verifying free disk; finally `.\\scripts\\test_backend.cmd`. Record actual outcome rather than assuming PASS.

---

## Stage 3 — real PostgreSQL17/SILO functional parity Windows PASS, 30.11.2026

**Repository existence and access independently confirmed:** GitHub connector fetched private `VorotilovRoman/Dataset_manager` under authenticated account `VorotilovRoman`, with pull/push permissions; `stage3` existed at `dbb3641307a93513ef18de0549bec50012547c71` before this documentation update. Therefore local `remote: Repository not found` on `prodis` is **NOT evidence that the repository does not exist**. It indicates a local Git HTTPS authentication/authorization or remote-rewrite/configuration problem; the GitHub connector's credentials and local Git credentials are independent. The local SHA in the test log matched the prior remote head despite the failed `git pull`.

**New Windows parity evidence at tested SHA `dbb3641307a93513ef18de0549bec50012547c71`:** `scripts/test_stage3_parity.cmd` executed SQLite+in-memory S3 common REST suite **2/2 PASS**, isolated disposable **PostgreSQL17 Stage3 Asset tests 4/4 PASS** (nine unrelated cases deselected, SQL migrations 0001→0003), SILO runner units **4/4 PASS**, and **real pgsty/SILO object-store Asset HTTP integration 4/4 PASS**. Real S3 cases cover original/preview and restart, uncertain write returning 503 plus startup replay/recovery, missing-original integrity detection, and Asset REST parity; the disposable PostgreSQL and SILO containers were stopped. The pasted log ends after `STAGE 3-D REAL MINIO ASSET ACCEPTANCE PASSED`, and does not show the parent script's `STAGE 3 ASSET REST FOUR-PROVIDER PARITY PASSED` marker. Thus **all provider-specific subtests evidenced PASS**, while the umbrella completion marker is **not evidenced**; do not invent it. This settles **functional provider parity sub-gates**, **not** Stage3-H PostgreSQL/S3 1000-Asset load, NFR-04 2s p95, 128MiB large-file resource use, concurrent full-size transfers or full Stage3-I acceptance.

**Remaining:** controlled PostgreSQL/SILO load and faults, NFR resource evidence on constrained 4vCPU/8GiB/SSD host, live UI matrix, and local Git credential diagnosis. GitHub Actions disabled by user decision; do not run.

---

## Stage 3-H — SQLite REAL TCP abort / parallel GET Windows gate PASSED (30.11.2026)

**Tested exact local SHA `ec7d3edef74d2577373f09200c40aeed6c52ffa5` on Windows 11 (Python 3.12.10, 24 logical CPUs).** The standalone runner unit suite **4/4 PASS** for both modes. **Smoke (4MiB TIFF):** 3 actual client-side TCP closes after partial response, 4 simultaneous complete HTTP GETs with verified source SHA256+size, recovery GET PASS, catalogue contains 1 Asset, backend alive, 0 residual *named* temp files, 0.030s concurrent GET phase, process peak working set 111.12MiB, `STAGE 3-H SQLITE REAL TCP ABORT AND PARALLEL GET PASSED`. **Full opt-in mode (16MiB TIFF):** 6 actual client-side TCP closes after partial response, 8 simultaneous complete HTTP GETs with verified SHA256+size, recovery GET PASS, catalogue 1, backend alive, 0 residual *named* temp files, 0.119s concurrent GET phase, process peak working set 156.25MiB, same PASS marker. **Full backend regression 279 passed / 19 skipped in 17.10s.** Both tests run against own disposable SQLite + Uvicorn on random loopback ports, with no working database or Docker changes. This closes the **observed SQLite live-client TCP-close and concurrent HTTP read sub-gate**; it does **not** prove every request was cancelled by ASGI before send completion, that no anonymous OS temp handles were left open, or performance on constrained 4vCPU/8GiB hardware.

**Important log boundary:** after the complete PASS/full-regression evidence, the attached user text includes another `git switch` / failing `git pull` / `git rev-parse HEAD` and a repeated `test_stage3_h_http_faults.cmd`. The file ends at `[STAGE3-H TCP] Disposable 4 MiB, four HTTP client smoke...` without a result. **Do not mark the final repeat as PASS, FAIL or hang** from that truncated fragment. The previous full set of accepted results remains valid. `git pull` on `prodis` again says `Repository not found`; because local SHA matched this published test revision, the code tested is known, but failed fetch still means remote Git credential/access is unresolved.

**Next test path, not yet run for current Stage3-H:** use the existing disposable Docker-backed Stage3 tests `scripts/test_stage3_postgres.cmd` and `scripts/test_stage3_minio.cmd` (or `scripts/test_stage3_parity.cmd`) for real PostgreSQL17 and pgsty/SILO. These verify feature parity and correctness, not a Stage 3-H 1000-Asset p95 / 128MiB resource benchmark on each provider. Remaining 3-H: PostgreSQL/S3 provider-specific load, S3 failure/restart/orphans, RAM/disk resources with concurrent 128MiB transfers, 4vCPU/8GiB/SSD machine and security; 3-I full matrix OPEN. GitHub Actions deliberately disabled.

---

## Stage 3-H — Windows ENOSPC/parallel SQLite reader gate PASS; real TCP test runner prepared (30.11.2026)

**Observed Windows result, exact local SHA `49957165e1008924391e6337fc33dafe89c12851`**: `backend/tests/integration/test_asset_api.py` **16/16 PASS**, including two simulated temporary-spool ENOSPC cases (HTTP **507 TEMP_STORAGE_FULL** before HTTP 200; close source; successful subsequent download) and four concurrent SQLite original readers, each verifying identical bytes with independent, closed spool. Dedicated large-upload tests **5/5 PASS**; 4MiB real TIFF `SMOKE_PASS` with 4MiB+1 rejected HTTP 413, SHA-verified download and exactly one Asset. Full backend **275 passed, 19 skipped in 17.47s**. The previously observed 128MiB full TIFF and SQLite 1000-Asset catalogue results remain accepted on their own earlier Windows SHAs; **the new user log did NOT repeat a 128MiB test**. Local `git rev-parse HEAD` matched the revision under test even though `git pull` returned `Repository not found`; authentication to GitHub remains a separate problem. No GitHub Actions used.

**Next Stage 3-H live-socket slice implemented in `stage3`, NOT RUN Windows:** `scripts/run_stage3_http_faults.py`, `scripts/test_stage3_h_http_faults.cmd`, and four runner unit tests. Own disposable SQLite, own Uvicorn process bound to randomly selected **127.0.0.1** port, ephemeral token, no Docker/working DB/.env. Generate genuine 4MiB TIFF (default) or explicitly opt into **16MiB and 8 parallel clients** with `--full`. Upload and verify SHA, close three/six real TCP client sockets after valid HTTP headers and a small body prefix, then synchronise four/eight simultaneous complete HTTP GETs and verify content length and SHA of every response. Follow with a fresh GET, catalogue check and backend-alive check. Uvicorn's child TMP/TEMP/TMPDIR point to a disposable test subfolder; check for named residual temp files, then stop only its child and remove test assets and DB. Each download uses bounded client buffers. This is a real local TCP test, **not** definitive proof that each server request reached cancellation before completion, and absence of named residual files does not prove absence of anonymous open OS handles. Network disconnect, multi-client and temp-space handling remain *pending Windows evidence*. The four new units would make full backend **279 passed / 19 skipped** only if regression completes successfully; do not mark accepted now. Separate PG17, real S3/SILO, security and 4vCPU/8GiB/SSD profile remain OPEN.

---

## Stage 3-H — Windows SQLite cancellation tests PASS; concurrent-read and ENOSPC fault tests prepared (30.11.2026)

**Actual Windows local run at exact SHA `b5ea67fb5b10f9e78ee9863a0f5b3f0b2cd8ddf9`:** `backend/tests/integration/test_asset_api.py` **13/13 PASSED**, including SQLite verified spool SHA/length, corrupt or missing BLOB 503 and **three ASGI response file-close test instances** (normal send, cancellation at headers, cancellation at body). 5/5 Stage3-H large-upload runner unit tests PASS. Temporary SQLite 4MiB smoke `SMOKE_PASS`; exact 128MiB TIFF `BOUNDARY_AND_SHA_PASS` with POST 201, +1 byte 413 `IMAGE_TOO_LARGE`, full streamed download SHA256 verification, one Asset only. Actual uvicorn process peak Working Set **470.21 MiB** after both POST and GET, baseline **81.45 MiB**, upload peak added **388.76 MiB**, current post-GET Working Set **344.59 MiB**; GET added **0.0 MiB to prior lifetime peak** (not zero allocations). Original upload wall time **0.972s**, SQLite+sidecars **128.38 MiB**. Full backend **272 PASSED, 19 skipped in 16.68s**. This accepts the simulated ASGI cancellation/cleanup slice and existing SQLite 128MiB limit/integrity on this Windows host, **not** real TCP disconnect, a specified 4vCPU/8GiB environment, or full multi-provider Stage3-H.

**Next fault-resilience slice implemented in `stage3`, Windows NOT RUN:** SQLite verified-original temporary spool creation/write/seek OSError now maps to structured API `507 TEMP_STORAGE_FULL` on ENOSPC/EDQUOT/Windows disk full rather than misleading `503 ASSET_INTEGRITY_ERROR` or unexpected 500; other temp I/O failures map to `503 TEMP_STORAGE_UNAVAILABLE`. On all failures, owned temporary spool is closed, and original SQL Asset remains unchanged. The route documents 507. Three new real SQLite integration checks: injected disk-full during write followed by successful retry (507, no partial HTTP 200, closed owned source), disk-full during temp-spool allocation, and four simultaneous verified blob readers plus normal HTTP GET confirming distinct closed per-request spools and original bytes. These tests are not real OS disk exhaustion or true concurrent HTTP socket-load benchmarks. Expected `test_asset_api.py`: **16 tests** and full backend **275 passed / 19 skipped** only if the new code passes on Windows; **do not mark as already accepted**. The previous `git pull` continues to return `Repository not found` despite matching local tested SHA, so local GitHub credentials require separate attention.

Remaining: real TCP disconnect and concurrent HTTP load, temporary disk quota/cleanup under pressure, PostgreSQL 17, live S3/SILO, security/fault injection and Stage 3-I matrix. Actions disabled per project decision.

---

## Stage 3-H — verified SQLite GET Windows PASS; cancelled-transfer cleanup patch pending Windows (30.11.2026)

**Actual Windows evidence at exact local SHA `40ff648c465917e3ce5ebf83bf2bed39bf271466`:** real SQLite Asset HTTP integration **10/10 PASS** (including verified original via `blobopen`, SHA/length, missing and same-length corrupted BLOB HTTP 503), isolated large-upload runner **5/5 PASS**, 4MiB smoke **PASS**, full exact **128MiB** TIFF upload, +1-byte HTTP 413, one Asset, streamed GET SHA256 **PASS**, backend full regression **269 passed / 19 skipped in 16.57s**. Runtime Windows 11 build 26300, 24 logical CPUs, not attested 4vCPU/8GiB acceptance host. The 128MiB run measured actual uvicorn baseline Working Set **81.49MiB**, after POST peak **470.72MiB**, after GET peak **470.72MiB**, `peak_rss_mib_before_download=470.72`, `peak_rss_added_during_download_mib=0.0`, after GET current Working Set **344.67MiB**, source size and SHA intact. Previous legacy GET test at `16f1366` had lifetime peak **599.82MiB**. Observed lifetime peak is **129.10MiB (~21.5%) lower**; 0 added *historical peak* after GET means only that the GET did not exceed the prior POST/negative-upload high-water mark, **not** zero memory allocations or a precise independent GET peak. Verified original is fully checked before HTTP 200; its disk-spooled snapshot has additional temp disk I/O. **SQLite NFR-05 original-size boundary, integrity, and tested GET memory reduction observed PASS**. This does not establish total Stage 3-H acceptance or bounded resource use under concurrent downloads.

**New cancellation safety slice (code committed, NOT RUN Windows):** `backend/app/api/v1/assets.py` wraps the verified SQLite `StreamingResponse` in `VerifiedSQLiteDownloadResponse`; the stream's close is enforced in the ASGI response `__call__` finally even if cancellation occurs before the generator first executes, while the chunk generator also closes the source after normal completion. New tests in `test_asset_api.py` exercise regular ASGI response and simulated header/body send cancellation; three additional test instances (one completion, two cancellation parameter cases), **expected backend 272 passed/19 skipped if verified**, **no claim yet**. PostgreSQL/S3 original GET and storage schema unchanged. Real network abort, multiple simultaneous GETs/temp disk budgeting, PG17/S3 and fault/security still need separate validation. GitHub Actions disabled by user decision.

**Operational note:** user's `git pull --ff-only origin stage3` returned `Repository not found`, but printed local SHA matched the published revision under test. Credential problem is separate; failed pull does not mean future branch updates were fetched. 

---

## Stage 3-H — Windows EXIF regression GREEN; SQLite verified chunked GET implemented, NOT RUN (30.11.2026)

**User-provided Windows evidence for exact local SHA `30da85b3120c1b7017a72022e8ada7f8b31e3420`:** image-inspection/EXIF **27/27 passed**; backend **266 passed, 19 skipped in 15.96s**. The single test-spy failure observed at `16f1366` is **resolved and verified on Windows**. `git pull` still says `Repository not found` on `prodis` while the supplied local SHA matched the published branch revision at that time; local HEAD alone does not establish successful remote authentication.

**Next source change in `stage3`, NOT RUN on Windows:** SQLite original GET uses `SQLAssetRepository.open_verified_sqlite_original`: query only metadata/size/digest, open SQLite BLOB by `rowid` using stdlib `sqlite3.Connection.blobopen`, copy ≤1MiB chunks to a rolled temporary `SpooledTemporaryFile` (≤1MiB in Python spool RAM), verify exact length and SHA256 *before* returning HTTP headers. FastAPI then uses `StreamingResponse` for SQLite while preserving original filename, SHA header, content type and Content-Length; the stream is closed when iteration ends. This approach buffers a verified snapshot on temporary **disk**, not a whole 128MiB `bytes` object in the uvicorn process; it adds I/O and temp-space pressure, which must be measured. PostgreSQL and S3 HTTP paths **intentionally remain unchanged** and are not claimed to have bounded GET memory. Legacy `read_original` still exists for callers; database schema and existing transactions are unchanged. Three new SQLite HTTP tests cover exact original bytes + SHA/length/legacy-method bypass, same-size corrupted BLOB HTTP 503 *before* HTTP 200, and missing BLOB HTTP 503. **Code/tests not executed on Windows yet; do not claim improved GET RSS or a green updated backend test suite.**

**Load runner measurement correction:** `scripts/run_stage3_large_upload.py` now snapshots `peak_rss_mib_before_download` after the rejected +1-byte POST and computes `peak_rss_added_during_download_mib` from the true pre-GET point. Previously, the reported total process peak after GET also included the intervening over-limit POST; this prevents attributing that entire delta to GET without a measurement. The prior 128MiB download peak was ~599.82MiB on the unoptimized GET path, to compare only against an actual new Windows run.

**Verification after sync:** ` .\\.venv\\Scripts\\python.exe -m pytest backend\\tests\\integration\\test_asset_api.py -v`, then ` .\\scripts\\test_stage3_h_large_upload.cmd`, then explicit ` .\\scripts\\test_stage3_h_large_upload.cmd --full`, and ` .\\scripts\\test_backend.cmd`. Expected full backend **269 passed, 19 skipped** *only if the three new tests and existing regression pass*. SQLite 128MiB write-cap and POST results remain historical PASS; Stage 3-H PostgreSQL/S3, fault injection, cancellation and 3-I stay OPEN. GitHub Actions remain disabled by project decision.

---

## Stage 3-H Windows RGB-preview load scaling, 30.11.2026 — performance improvement, test assertion pending recheck

Evidence from user Windows PowerShell on exact tested SHA `16f136692fadc6fa05606522dd7674dbb661c233` (local `git pull` returned `Repository not found` but tested SHA matches remote at this historical point). **Large-file runner 5/5 PASS**, 4MiB `SMOKE_PASS`, 16MiB `SMOKE_PASS`, 64MiB `PROFILE_PASS`, full 128MiB `BOUNDARY_AND_SHA_PASS` including exact cap, +1 byte HTTP 413, unchanged SHA, one Asset and streamed client download. Peak actual uvicorn process Working Set **during POST** and increment from baseline: 4MiB **106.56MiB (+24.85)**; 16MiB **134.66MiB (+53.18)**; 64MiB **278.51MiB (+197.00)**; 128MiB **470.49MiB (+389.20)**. After GET, total lifetime peak: 4MiB 107.22MiB; 16MiB 151.49MiB; 64MiB 344.24MiB; 128MiB **599.82MiB**. All measurements on Windows 11, 24 logical CPUs, separate disposable SQLite and backend process for each size; specified 4vCPU/8GB SSD configuration not verified. Pre-optimization 128MiB POST peak was **596.98MiB (+515.40)**; new POST peak is **126.49MiB / 21.19% lower**. Download still triggers full BLOB materialisation and ~600MiB peak: **memory-performance follow-up OPEN**; a lower POST peak does not make download stream-safe.

**Regression result is RED until test correction is verified:** standalone `backend/tests/unit/test_image_inspection.py` **26 passed / 1 failed**, full backend **265 passed / 1 failed / 19 skipped**. Only failing test: `test_large_rgb_tiff_resizes_before_exif_copy_and_preserves_source`, expected first intercepted PIL.ImageOps EXIF call to be thumbnail-sized, but observed `[(2048,682), (2048,682), (128,43)]`. The test globally monkeypatched `PIL.ImageOps.exif_transpose` and captured internal calls, not solely thumbnail-module invocation. **New commit (NOT RUN Windows)** scopes spy to `thumbnail_module.ImageOps` binding via SimpleNamespace while retaining asserted thumbnail dimension and _display_image bypass; existing EXIF-6 comparison test and 16-bit TIFF tests PASSED. Do not label regression green until Windows 27/27 + complete backend suite pass. No application production-code change in this corrective test commit.

**Next:** Windows rerun image inspection + backend, then investigate SQL `read_original` selecting entire LargeBinary + HTTP Response before promising bounded GET memory. Continue PostgreSQL/S3, security/fault, 3-I separately. GitHub Actions disabled by user decision.

---

## Stage3-H Windows NFR-05 gate accepted; large RGB thumbnail memory optimization pending measurements (30.11.2026)

**Observed on exact Windows local HEAD `31cf89c1e573074ef54208ef0b62978b6660d824`:** 5/5 specialized large-upload tests PASS; **4MiB smoke PASS** with configured 4MiB file limit, exactly limit+1 byte returned HTTP 413 `IMAGE_TOO_LARGE`, catalogue total=1 and streamed original SHA verification. Backend suite **263 passed / 19 skipped / 15.97s**. Full 128MiB RGB TIFF test **PASS** with 201 and exactly 128MiB+1 byte→413, SHA/original integrity and total=1; SHA256 `c21d9549d5f8949cd7dca0f40f7a63f87fe3b8cef18b71da9f9ecd08a2a2281d`. Memory 4MiB: baseline 81.55MiB, peak after POST 109.64MiB (+28.10MiB), end 98.80MiB; 128MiB: baseline 81.58MiB, peak after POST **596.98MiB (+515.40MiB)**, working set after POST 342.26MiB, after GET 343.52MiB, peak after GET 599.53MiB; upload time 1.061s, SQLite footprint 128.38MiB. **NFR-05 SQLite 128MiB original-size boundary and SHA integrity accepted on this Windows host**; not an assertion of bounded backend RSS or of the 4-vCPU/8-GiB constrained environment. Original-size limit **128MiB is NOT a 128MiB process-RSS budget**.

**Engineering follow-up in new `stage3` commits, NOT RUN Windows:** `backend/app/imaging/thumbnail.py` now downsizes *large RGB originals* before EXIF transpose/conversion (isotropic scale commutes with flip/90deg rotation), avoiding extra full-resolution RGB copies from `ImageOps.exif_transpose` and `convert('RGB')`. Small RGB and all palette/alpha/16-bit/other modes keep prior path. Three unit tests assert early resize, immutable source bytes, EXIF orientation and preview parity, and unchanged small-image conversion path. The isolated large-upload runner also offers `--profile --size-mib 64` (explicit 17–127MiB medium profile), while `--full` remains the only 128MiB gate; the argument unit test now includes invalid combinations. New code has **not been tested on user's Windows**, so memory saving is a hypothesis pending new baseline/peak measurements; no claim of reduced RSS yet. SQL `source.read()` and `read_original()` still materialize BLOBs, and staged streaming/SQL driver constraints require separate research. PostgreSQL 17, live S3/SILO, fault/security, Stage3-G live GUI and Stage3-I remain OPEN.

**Latest Git remote error:** `Repository not found` for `git pull` despite matching local HEAD; authentication/network is still separate from completed tests. GitHub Actions intentionally disabled, do not run.

---

## Stage 3-H NFR-05 — 128 MiB boundary PASS; 4 MiB smoke test defect fixed in code (Windows 30.11.2026)

**Windows evidence on exact local SHA `125a54efcc1c771edd0fa4db6d10d7d0712e114c`:** four TIFF/upload runner unit tests **4/4 PASS**; 4MiB smoke **FAIL** during +1 byte assertion (see diagnosis below). Full opt-in **exact 134,217,728 bytes = 128MiB RGB TIFF** (2048×21845) POST **201**, authentic SHA256 `c21d9549d5f8949cd7dca0f40f7a63f87fe3b8cef18b71da9f9ecd08a2a2281d` and size confirmed, 128MiB+1 byte POST **413 / IMAGE_TOO_LARGE**, catalogue `total=1`, streamed client-side original download SHA verification **PASS**; full gate marker `STAGE 3-H SQLITE 128MIB UPLOAD BOUNDARY AND INTEGRITY PASSED`. Upload wall 1.103 seconds, actual uvicorn peak working set **597.11MiB after upload / 600.13MiB after download**, one-process CPU upload **1.0s**, temp SQLite footprint 128.38MiB. Backend suite **262 passed / 19 skipped / 15.84s**. Reported hardware Windows 11 build 26300, 24 logical CPUs; prescribed constrained 4-vCPU/8-GiB hardware not attested.

**Identified smoke failure is a test configuration bug, NOT a demonstrated 4MiB application cap failure:** The default server upload limit was still 128MiB during the 4MiB smoke. Adding one byte to 4MiB therefore did not exceed the actual limit and a 413 was invalid to expect. The corrected test runner now sets `MAX_UPLOAD_BYTES=4*MiB` only in its isolated smoke child process; full explicitly uses 128MiB unchanged. Added a real FastAPI/SQLite 1MiB exact-cap/+1 negative regression test (expected **5 unit/integration tests** in runner; **new code NOT RUN Windows**). Failure diagnostics now include actual HTTP status and safe error code. Neither existing user databases nor their .env are modified. The newly reported baseline RSS and incremental peak RSS clarify memory amplification; **metrics additions NOT RUN Windows**.

**NFR-05 architectural limitation (OPEN):** while request and client download are streamed in ≤1MiB chunks, `SQLAssetRepository.create_linked_asset` calls `source.read()` into one bytes object, `SQLAssetRepository.read_original` returns materialized bytes, and FastAPI constructs an in-memory `Response` for originals. Pillow preview conversion and SQL LargeBinary may also contribute. Therefore do **not** describe SQLite upload/download as bounded-RAM, end-to-end streaming; 597–600MiB is an observed peak, not evidence of a memory leak and not a violation of an unspecified 128MiB RSS limit (128MiB is the **file** limit). Next: profile 4/16/64/128MiB memory scaling, redesign provider-level streaming for SQL BLOB where feasible without changing immutable SHA and SQL/S3 parity, verify rollback/integrity and 128MiB resource use on Windows. PostgreSQL17, live S3, faults/security and Stage3-I full matrix remain OPEN.

**Git diagnostic update:** `git pull` emitted `Could not connect to github.com:443 after 21056ms` (transport unavailable), rather than `Repository not found`. The local SHA equalled the published head for this test; do not treat a failed pull as a successful sync. No GitHub Actions run, by project decision.

---

## Stage 3-H — Windows real-process CPU/RSS accepted; NFR-05 128 MiB gate prepared (30.11.2026)

**Evidence (Windows, local SHA `eab74ae38168e1e64c17bed31960b6ec18a17e53`):** all 10 Stage3-H runner unit tests PASSED; isolated 5-Asset smoke PASS with `peak_working_set_mib=97.14`, CPU=0.188s, p95=12.280ms. **Full SQLite run: 1000/1000 real 1MiB PNG originals**, complete page/no duplicates, first+last source SHA/WebP checked, 5 warmup and 30 HTTP first-page (limit 50) samples: **p50=13.449ms, p95=16.845ms, max=16.999ms**, NFR-04 p95≤2000ms **PASS for this Windows host**. **Correct uvicorn PID 24772:** peak process working set **102.82MiB**, end **96.92MiB**, CPU consumed **24.344s** over **49.442s** of load, SQLite db+sidecars **1018.16MiB**. Backend full regression **258 passed / 19 skipped / 15.92s**. CPU/RSS instrumentation **confirmed functional**; earlier 4.18MiB/0 CPU from venv redirector explicitly superseded. Hardware reports 24 logical CPU, Windows 11; specified standard 4vCPU/8GiB/SSD gate **not attested**. GitHub pull still says `Repository not found`, although local HEAD matched published stage3 commit; access credentials remain a separate operational issue.

**Next implemented NFR-05 slice (new code, Windows NOT RUN):** `scripts/run_stage3_large_upload.py`, `scripts/test_stage3_h_large_upload.cmd` and four `backend/tests/unit/test_stage3_h_large_upload_runner.py` tests. Default: 4MiB genuine 8-bit RGB uncompressed TIFF smoke. Explicit `--full`: **exact 128MiB** original TIFF (44 million real pixels under max decoded-pixels), streamed generation/HTTP POST/GET with 1MiB buffers and deterministic SHA256, expected 201, test **128MiB+1 byte → 413 IMAGE_TOO_LARGE** with no extra catalogue row, streamed immutable-original download SHA verification. Reports actual uvicorn PID CPU and peak Working Set **before the download**, plus separate peak after download; separate isolated SQLite only, no developer DB/services/ports. Optional JSON report; CSV not produced. This test **records RSS**; NFR-05 specifies *128MiB maximum original file size*, **not 128MiB maximum backend RSS**. Do not falsely claim large-file memory acceptance before actual Windows measurements, and do not interpret a >128MiB RSS as automatically violating a numerical RSS budget that does not exist in NFR-05. SQL LargeBinary may allocate substantially over 128MiB; judge controlled memory with observations and scaling after measurement.

**Pending:** Windows smoke + full 128MiB upload test, PostgreSQL17/real S3 parity & load, fault injection/security, 3-G live Qt all three stores, standardised hardware and 3-I full matrix. GitHub Actions disabled by decision; do not run.

---

## Stage 3-H — 1000 SQLite Asset load PASS; Windows resource counter identified as wrong PID (30.11.2026)

**Observed Windows run (user log), SHA `6122aace4be254ec594adb745d6948980314764f`:** Eight dedicated runner tests **8/8 PASS**, 5-Asset smoke **PASS** (p50 12.020ms/p95 12.341ms), 1000/1000 unique real 1MiB PNG uploads and full 50/page catalogue traversal **PASS**, two SHA/preview checks, five warmups, thirty first-page GET samples **p50 12.258ms, p95 13.442ms, max 13.854ms**. Requirement p95 ≤2000ms met. Reported SQLite size + sidecars **1018.16MiB**, 49.909s wall-time for upload/verification/measurement, 24 logical CPUs, Windows 11; standard 4-vCPU/8GiB/SSD condition **not attested**. Complete backend regression **256 passed / 19 skipped / 16.02s**.

**Resource data invalid:** `backend_resources.peak_working_set_mib=4.18`, `cpu_seconds_during_load=0.0` describe a likely Windows virtualenv *redirector* PID rather than Python running uvicorn. CPython's `venvlauncher.exe` starts the real executable; the runner previously passed `backend.pid` for its redirected `.venv/Scripts/python.exe` process. These CPU/RSS numbers **must not** be used as actual FastAPI memory or CPU consumption and do **not** demonstrate the 128MiB memory gate. The SQLite file-size and HTTP timings remain valid as independently collected measurements. This does not imply a FastAPI memory leak or that it consumes 4MiB.

**Correction in `stage3` code, Windows NOT RUN:** `python_process_invocation` now uses CPython's Windows multiprocessing-style redirect bypass (`sys._base_executable` + `__PYVENV_LAUNCHER__=sys.executable`) and retains the virtualenv, so `Popen.pid` is the actual Python interpreter. The resource report includes measured PID, counters are marked unavailable/null rather than misleading zero when CPU remains unchanged, and two extra tests validate invocation and real PID. Recheck with `scripts/test_stage3_h_load.cmd` (**expect 10 tests**), then full 1000-Asset load, and report plausible CPU and peak RSS. SQLite p95 acceptance on the previous SHA remains historical PASS; new CPU/RSS corrected-code run is pending. PostgreSQL/S3, 128MiB uploads, fault-injection and full Stage3-G/I matrix remain OPEN. GitHub Actions intentionally disabled.

---

## Stage 3-H — SQLite NFR-04 load PASSED on Windows (30.11.2026)

**Evidence:** user-supplied Windows PowerShell log on exact local commit `0286afc5fc9a1173c3221ffeebea79314dbace67`; machine reported Windows 11 build 26300, Python 3.12.10, 24 logical CPUs (4 vCPU/8 GiB/SSD standardised environment **not attested**). Six Stage3-H runner tests **6/6 passed**. Five-image smoke **PASS**, p50=12.378 ms and p95=13.795 ms (five measured GETs). Intermediate 20-image smoke **PASS**, p50=11.913 ms and p95=13.368 ms. **Full isolated SQLite run: 1000/1000 distinct real PNG originals (1 MiB), all catalog pages traversed without missing/duplicate IDs, source SHA256 and WebP checked on first/last items, five warmups, 30 measured HTTP GET requests for the first 50 entries; p50=12.601 ms, p95=13.980 ms, max=14.020 ms. `STAGE 3-H SQLITE CATALOG NFR-04 PASSED`.** Result meets the <2 s p95 limit for this test configuration; **not** evidence of standardised 4-vCPU/8GiB performance or of S3/PostgreSQL. Runner removes its isolated SQLite on success. Previous initial full-load network failure on `4fa9520` is superseded by this successful rerun; cause remains undiagnosed and should not be labeled as fixed by a backend patch.

**Follow-up commit:** resource instrumentation added to `scripts/stage3_h_resources.py` and `scripts/run_stage3_load.py`: current/peak uvicorn working-set via Windows PSAPI or Linux procfs, CPU-time delta of uvicorn during workload, SQLite DB and sidecar size, runtime. Two new unit tests. **New resource metrics code NOT RUN Windows**: no RAM/CPU measurement in the successful `0286afc5` evidence. CPU/RSS at 128MiB upload, PostgreSQL 17 and live S3/SILO, fault/restart/security, Stage3-G live Qt across three providers and Stage3-I full gate remain OPEN. GitHub Actions intentionally disabled; do not run.

---

## Stage 3-H Windows: smoke PASS, full 1000-load FAIL (30.11.2026)

**Exact local SHA from user's Windows log**: `4fa95204c799435d6695c541655b9b9eeef761ec`; `git status --short` empty. `git pull --ff-only origin stage3` returned `Repository not found` but local SHA matched the GitHub branch head at that moment; GitHub credentials/access remain unresolved on `prodis`. Stage3-H unit **4 passed**; SQLite smoke **5/5 uploaded, 5 warmups, 5 samples, p50 11.989 ms, p95/max 13.188 ms, SHA checks 2 and clean PASS**. **Full `--full` failed** after isolated empty SQLite attestation and before first `Uploaded 100/1000` progress marker, with `RuntimeError: Isolated HTTP request failed`; exact image index, root exception and backend state were not available. Backend regression **252 passed, 19 skipped / 17.51s**. This is **NOT** an NFR-04 PASS. No root cause can be deduced from the previous generic transport error.

**New diagnostic patch**: `scripts/run_stage3_load.py` reports upload progress every 10 records, phase/image index/completed count/backend return code and sanitized network exception type/errno/WinError; on failure prints only a bounded, redacted backend-log tail before deleting its test-only directory. Two new unit tests cover transport redaction and exact failure index; **new code NOT RUN on Windows**. Rerun the five-Asset smoke, then an isolated 20-Asset diagnostic, and only afterwards repeat `--full`. Workload/retry behavior has not been silently changed. Any repeated failure requires the new diagnostics before deciding whether the defect is resource pressure, backend failure or network timeout.

---

## Stage 3-H — SQLite load runner implemented, Windows NOT RUN (30.11.2026)

Branch `stage3`: added `scripts/run_stage3_load.py`, `scripts/test_stage3_h_load.cmd` and `backend/tests/unit/test_stage3_h_load_runner.py`. Safe default: five genuine deterministic PNG Assets, isolated localhost uvicorn and fresh SQLite, SHA-checked first/last original, WebP inspection, complete 50-item page traversal, HTTP latency samples, bounded cleanup. Explicit `--full`: at least 1000 different 1–10 MiB originals and at least 30 first-page GET latency samples after five warmups; nearest-rank p50/p95/max; fail if p95 > 2000 ms. Report JSON is opt-in; no CSV. No user DB/ports/Docker touched. **No Windows smoke or full NFR benchmark result has been supplied; do not mark 3-H accepted.** SQLite only in this slice; PostgreSQL/S3, CPU/RSS instrumentation, 128 MiB upload, extensive security/fault injection and real GUI matrix remain OPEN. Local Stage 3-G Qt gate: 4 HTTP + 4 UI + complete 28 desktop regression passed; backend 248 passed/19 skipped (user's PowerShell log). This verifies local Qt only, not live 3-store GUI E2E.

---

## Stage 3-F — React browser ACCEPTED Windows; Stage 3-G PySide6 gallery code NOT RUN

**Фактический журнал Вставленный текст(20261130-092544).txt**: PySide6/backend dependencies repaired using scripts/fix_test_dependencies.cmd; pip check clean; 32 Stage3 image unit PASSED. Backend regression **248 passed, 19 skipped** (18.68 s), повторно **248 passed, 19 skipped** (15.43 s). Stage3 React isolated browser runner: **10 unit passed / 0.04s**, backend and Vite proxy verified, Chromium **1 passed / 1.9s**, временная SQLite очищена на второй попытке (после WinError 32); напечатаны оба маркера STAGE 3-F REACT ISOLATED BROWSER ACCEPTANCE PASSED и STAGE 3-F REACT BROWSER GATE PASSED. Ранее TypeScript/Vite production build также PASS. **3-F ACCEPTED по тестированному функциональному сценарию**.

На втором компьютере пользователя (C:\\Users\\prodis) команда git pull --ff-only origin stage3 дважды завершилась **Repository not found**. Локальные тесты пройдены, но обновление ветки из GitHub на этой машине не подтверждено; лог не содержит точного локального commit SHA. GitHub доступен через отдельное подключение к репозиторию. Требуется проверить git remote -v, git log -1 --format=%H, gh auth status и git ls-remote origin refs/heads/stage3, не публикуя токены.

**Новый код Stage 3-G, НЕ ПРОВЕРЕН Windows**: frontend_2/app/api/assets.py (metadata REST, webp, streaming multipart, streaming download with SHA-256 check and atomic file replace); frontend_2/app/ui/gallery_page.py (Qt gallery, global/project scope, server filters, 20/page, preview tiles, zoom/pan/reset, uploads/downloads); independent MainWindow navigation. Добавлены четыре HTTP-client unit и четыре offscreen Qt UI unit, scripts/test_stage3_qt.cmd. Нет SQL/S3 access из Qt-клиента. Новый код ожидает локального Windows теста и реального backend UI acceptance; PySide6 3-G пока OPEN. Stage 3-H perf/NFR, 3-I full matrix, 2.8-C/D/E/F остаются открыты. GitHub Actions отключён.

---

## Stage 3-F — Windows Chromium Playwright PASS, cleanup SQLite WinError32: исправление NOT RUN (30.11.2026)

**Реальный Windows-журнал для SHA cb5a4a1:** зависимости PASS, **7 unit-тестов runner PASS / 0.38 с**, миграции временной SQLite 0001→0002→0003, проверка защищённого backend и Vite proxy PASS с первой попытки, **Chromium Playwright 1 passed / 9.2 с**. Browser проверил upload PNG, защищённое WebP-превью, поиск, масштабирование, batch partial errors и byte-exact скачивание оригинала. Временные backend и Vite остановлены. Затем штатное удаление SQLite в собственной папке Temp завершилось **PermissionError [WinError 32]**. Поэтому весь browser CMD вернул ошибку и финального маркера PASS нет; причина блокировки файла из лога однозначно не установлена.

Отдельная полная регрессия backend: **245 passed / 19 skipped / 40.04 с**. Статическая TypeScript/Vite сборка прошла ранее. Функциональный Playwright PASS подтверждён, **общий браузерный gate пока НЕ принят из-за очистки**.

**Новый патч (ещё NOT RUN Windows):** после остановки только собственных backend/Vite runner повторяет удаление только собственной папки с префиксом idm-stage3-react-e2e- в системном Temp (до **12 попыток** при WinError32/5/PermissionError); постоянная блокировка ведёт к явному FAIL и диагностике test-only пути, не к ложному PASS. Дополнены 3 unit-теста: transient lock затем удаление; постоянный lock и FAIL; отказ удалять чужую папку. Итоговый код 0 выдаётся только если Playwright PASS, созданные процессы остановлены и временная папка удалена.

**Ожидаемый следующий Windows результат, ещё не полученный:** 10 runner unit + 1 Chromium и полный backend около 248 passed / 19 skipped. Qt 3-G, нагрузка 3-H, финальная 3-I и 2.8-C/D/E/F открыты. GitHub Actions отключён.

---

## Stage 3-F — Windows isolated browser gate BLOCKED by proxy-read timeout; backend 242/19 ACCEPTED (30.11.2026)

**Фактический лог от пользователя на `fb627a66812fc7226cef94440a89c479f89644f4`:** `scripts/test_stage3_react_browser.cmd`: `[DEPENDENCIES PASS]`; тесты безопасности runner **4 passed / 0.20 s**. Новый изолированный SQLite backend успешно выполнил Alembic **0001 → 0002 → 0003**, Vite 6.4.6 сообщил `ready in 910 ms` и локальный адрес **127.0.0.1:1117**. Затем Python runner завершился с **`[STAGE3 REACT E2E FAIL] TimeoutError: timed out`** — до запуска Chromium и самого Playwright-теста. Вывод «если Chromium отсутствует» в предыдущем CMD был общей подсказкой, **не диагнозом** этого сбоя. Временные backend и Vite скрипт остановил корректно. **Браузерный E2E НЕ ПРОШЁЛ И НЕ БЫЛ ЗАПУЩЕН.**

**Фактическая общая регрессия из этого же лога:** `scripts/test_backend.cmd`: **242 passed, 19 skipped / 46.71 s**, `[DEPENDENCIES PASS]`. Это подтверждает только Python backend + прежние четыре unit safety проверки. React production `tsc -b && vite build` ранее **PASS** на `668539b`.

**Исправление в следующем коммите — результат пока NOT RUN:** в `scripts/run_stage3_react_e2e.py` короткое `urlopen(timeout=2)` заменено на 5 с; одноразовая проверка Vite proxy заменена ограниченным ожиданием до 45 с для **только** временных `TimeoutError/URLError/OSError` и HTTP **502/503/504**. Перед запуском Vite дополнительно проверяется защищённый `/storage/status` непосредственно на собственном backend (тоже с ограниченными retry), потом через Vite. Чужое/непустое хранилище, неверные поля статуса, HTTP 401 и неожиданный ответ по-прежнему прекращают проверку **немедленно**. Вывод теперь помечает стадию: backend readiness → direct API status → Vite readiness → Vite proxy attestation → Chromium; нет ложных сообщений, что Chromium — причина тайм-аута. В unit-тесты добавлены три проверки retry, fail-closed и завершившегося процесса. CMD показывает подсказку установки Chromium только при соответствующем сообщении от Playwright. **Ни исправление, ни новый Playwright E2E не объявлять PASS до нового Windows-лога.**

**Следующий Windows-гейт:** `scripts/test_stage3_react_browser.cmd` (ожидается **7 unit passed + 1 Playwright passed**) и `scripts/test_backend.cmd` (ожидается **~245 passed / 19 skipped**). Новые числа — прогноз, не факт. `master` не затрагивается; рабочие базы/Compose/S3 не используются. React 3-F UI IN PROGRESS; 3-G/3-H/3-I и 2.8-C/D/E/F открыты. GitHub Actions отключён, не проверять.

---

## Stage 3-F — React production build ACCEPTED Windows; изолированный Playwright runner подготовлен, NOT RUN

**Проверка из присланного пользователем PowerShell-журнала (30.11.2026) на SHA `668539b2271b3e5fe8c10cc659c9f5441660d116`:** `scripts/test_stage3_react.cmd` выполнил `tsc -b && vite build` успешно. **Vite 6.4.6**, 1585 modules transformed, **built in 7.40s**, `dist/index.html` 0.59 kB, CSS 17.55 kB, JS 279.26 kB (gzip 84.59 kB). Финальный маркер `STAGE 3-F REACT STATIC BUILD PASSED`; ошибок или предупреждений в логе нет. **TypeScript/build Stage 3-F ACCEPTED**, браузерный E2E по этому журналу НЕ запускался.

**Новый код для безопасного Windows браузерного прогона (ещё NOT RUN):** `scripts/test_stage3_react_browser.cmd` запускает 4 unit safety checks `backend/tests/unit/test_stage3_react_e2e_runner.py`, затем `scripts/run_stage3_react_e2e.py`. Python runner самостоятельно создаёт временную SQLite в `TemporaryDirectory`, задаёт случайный `API_TOKEN`, поднимает один backend uvicorn и один Vite Node на **разных случайных 127.0.0.1 портах** (не использует 8000/5173), принудительно отключает Docker autostart и `STORAGE_MODE=s3`, проверяет пустой SQLite по `/api/v1/storage/status` **через Vite proxy**, запускает только `frontend/tests/e2e/assets.spec.ts` в Chromium и через `finally` завершает **только свои** uvicorn/Vite процессы. Ни рабочие SQLite/PostgreSQL/S3, ни существующие сервисы не изменяются. Токен остаётся только внутри дочерней среды, пользовательские .env не перезаписываются.

**Реальный браузерный сценарий:** создаёт временный Project, загружает PNG, проверяет защищённость и фактическую отрисовку WebP-превью, открывает Viewer, увеличивает и сбрасывает масштаб, скачивает PNG с побайтовым сравнением исходника, выполняет поиск/MIME-фильтр, пакет с одним корректным файлом и одним ошибочным и проверяет сообщения. В обычном окружении он SKIP; runner разрешает его только после проверки временного API. Для просмотра по-прежнему нужен установленный Playwright Chromium (`cd frontend; npx playwright install chromium` при отсутствии).

**Ожидаемые, но НЕ подтверждённые:** runner unit **4 passed**, Playwright **1 passed**, общий backend после добавления 4 safety unit ожидается **около 242 passed / 19 skipped** (последний фактический backend baseline — 238/19 на `0550c89`). **Stage 3-F UI в целом остаётся IN PROGRESS** до E2E и проверки регрессии существующих React функций. GitHub Actions отключён. 3-G PySide6, 3-H NFR, 3-I и 2.8-C/D/E/F остаются открыты.

---
## Stage 3 — четырёхпрофильный Asset REST-паритет: ACCEPTED Windows · React 3-F: КОД ДОБАВЛЕН, TESTS NOT RUN

**Фактический пользовательский журнал `Вставленный текст(20261129-225711).txt` на коммите `0550c89bfb4eb79478798bcc6097facf6bb82504` (30.11.2026):**
- `scripts/test_stage3_parity.cmd`: SQLite + MemoryS3 **2 passed / 4.19 s**; автономный PostgreSQL17 **4 passed, 9 deselected / 8.34 s**; Docker-runner SILO safety **4 passed / 0.14 s**, настоящий S3/SILO **4 passed / 4.64 s**; завершающий маркер **`STAGE 3 ASSET REST FOUR-PROVIDER PARITY PASSED`**.
- `scripts/test_stage3_api.cmd`: **29 passed / 23.83 s** (включая новый общий Asset REST contract).
- `scripts/test_backend.cmd`: **238 passed / 19 skipped / 44.20 s**, `[DEPENDENCIES PASS]`. Все `[100%]`, pytest FAIL/ERROR нет. PostgreSQL container с 127.0.0.1:14476 и настоящий SILO container с 127.0.0.1:62397 **остановлены** отдельными runners.
- Единая процедура `exercise_asset_rest_parity` проверена без ветвления тестового тела по провайдерам: исходный SHA/bytes, PNG и 16-bit TIFF, превью WebP, глобальный dedup, batch partial errors, attach/unlink без удаления общего оригинала, Unicode search, MIME-фильтры, limit/offset stable sort, HTTP ошибки 401/404/415/422. Записи `ERROR/WARNING` при намеренной инъекции сбоя S3 и последующий 503 → restart → recovery являются **ожидаемыми тестовыми сценариями, завершившимися PASSED**.

**Вердикт:** функциональный REST-контракт Asset между SQLite, PostgreSQL17 и автономным S3/SILO **ACCEPTED на Windows в проверенном объёме**. Это НЕ означает прохождение нагрузочных требований, работу 2+ S3 writers, автоматическую очистку orphan blobs или приёмку всех клиентских интерфейсов.

**Следующий срез Stage 3-F, новая реализация (NOT RUN):** основной React frontend теперь показывает действующую «Галерею». Модули `frontend/src/features/assets/AssetsPanel.tsx`, `shared/api/assets.ts`, `shared/types/assets.ts` реализуют Global/Project list + имя внутри проекта, MIME/поиск/сортировка/пагинация 20, защищённые Auth Bearer blob-URL превью и оригинала (токен не попадает в URL), одиночную и пакетную загрузку с частичными ошибками, zoom/pan/reset, скачивание исходного файла. TIFF отображается WebP-превью, а скачивается исходный TIFF побайтово. `App.tsx` открывает навигацию; CSS согласован со стилем Stage 2. Добавлен Playwright `frontend/tests/e2e/assets.spec.ts`, который **запрещает запуск с записью в рабочую базу** без `IDM_E2E_STAGE3_ISOLATED=1`; оригиналы глобальные и не имеют REST physical delete. Отдельный `scripts/test_stage3_react.cmd` запускает TypeScript/Vite build. **Сборка React и Playwright после этих изменений НЕ проверены в Windows; не маркировать 3-F ACCEPTED.**

**Незакрыто:** UI PySide6 (3-G), React browser E2E/acceptance (3-F), 1000 реальных изображений, 128MiB RSS/latency, p95/DoS checks, S3 GC и отказоустойчивость вне подтверждённого сценария, полная 3-I, учебные 2.8-C/D/E/F. GitHub Actions отключён и не проверяется; `master` не тронут.

---

## Stage 3-D — реальный S3/SILO Windows ACCEPTED; межпровайдерный REST-паритет — новый код, NOT RUN

**Фактический пользовательский PowerShell-журнал `Вставленный текст(20261129-223913).txt` на `f065944` (30.11.2026):** `scripts/test_stage3_minio.cmd` успешно прошёл **4 unit / 0.18 s** (проверки безопасного Docker runner), запустил **одноразовый pgsty/SILO на 127.0.0.1:15331**, выполнил **3 live S3 boto3/FastAPI tests / 7.55 s**, остановил только свой контейнер и напечатал `STAGE 3-D REAL MINIO ASSET ACCEPTANCE PASSED`. `scripts/test_backend.cmd` — **236 passed / 17 skipped / 42.89 s**, `[DEPENDENCIES PASS]`. Тесты дошли до `[100%]` без FAIL/ERROR. Строки logger уровня `ERROR` и `WARNING` при тесте `test_real_minio_link_failure_fails_closed_and_replays` — **преднамеренный fault injection** с ожидаемым 503, последующим restart/replay и PASS, а не неисправность теста.

**Подтверждённые реальные S3-свойства:** original/preview, побайтовое скачивание 16-bit TIFF, SHA dedup, отдельные связи двух проектов, batch partial errors, Unicode filter, сохранность данных при пересоздании HTTP-приложения и клиента boto3, journal replay после принудительного разрыва client PUT, fail-closed 503, отказ при отсутствии исходного blob. **3-D ACCEPTED в заявленном объёме для реального S3/SILO и ранее принятого fake S3.** Это не подтверждает произвольные реальные сетевые аварии, multi-writer S3, 128 MiB нагрузку, GC orphaned blobs или Stage 3 FULL.

**Следующий срез в коде, ещё NOT RUN на Windows:** единый `exercise_asset_rest_parity()` выполняется без provider-ветвлений для временной SQLite, MemoryS3Client, реальной PostgreSQL17 в отдельном случайном schema и реального SILO в отдельном bucket. Включает 3 неповторяющихся изображения (PNG, 16-bit TIFF, PNG), upload, dedup, mixed batch, metadata, byte-exact original, WebP, Project attach/unlink, Unicode q, MIME filter, stable pages и одинаковые HTTP/JSON ошибки 401/404/415/422. Никаких новых функций приложения в этом срезе не добавлено, изменены только тесты, Windows runner и документация.

**Приёмка parity:** `scripts/test_stage3_parity.cmd` (2 параметризации SQLite/MemoryS3 → прежний disposable PG runner теперь **4** `postgres_stage3` tests, включая новый общий контракт → прежний disposable SILO runner теперь **4** реальных теста, включая тот же контракт). После этого `scripts/test_stage3_api.cmd` ожидает **29 passed**, `scripts/test_backend.cmd` ориентировочно **238 passed / 19 skipped** (live PG+SILO вне специальных runners пропускаются). **Все числа parity пока только ожидаются; последний доказанный baseline — 236/17.** Не удалять/проверять GitHub Actions (отключён по решению пользователя); задачи 2.8-C/D/E/F открыты.

---

## Stage 3-D — S3 AssetRepository: Windows mock/HTTP ACCEPTED; реальный SILO/MinIO пока НЕ ПРОВЕРЕН (30.11.2026)

**Принятый пользовательский результат на коммите `db4ee30c2ce10c26479a8d19452ace6159e171e9`** из `Вставленный текст(20261129-222745).txt`: `scripts/test_stage3_s3.cmd` — **17 passed / 5.33 s**, `scripts/test_stage3_api.cmd` — **27 passed / 16.75 s**, `scripts/test_backend.cmd` — **232 passed / 14 skipped / 37.63 s**. Префлайт `DEPENDENCIES PASS`, все тесты завершились без FAIL/ERROR. **Восьмиточечный injected fault/recovery**, immutable SHA original+preview, 16-bit TIFF, отсутствие SQL fallback, idempotent links, batch, fail-closed 503/restart, CORS/auth/body-size — подтверждены в MemoryS3Client и ASGI TestClient. **Это подтверждает кодовый S3-контракт, но НЕ физическую работу pgsty/SILO или MinIO.**

**Новый проверочный блок (код подготовлен, НЕ запускался на Windows):** `scripts/test_stage3_minio.cmd` запускает 4 mocked unit tests безопасности runner, создаёт отдельный временный Docker-контейнер с образом `pgsty/silo:RELEASE.2026-11-12T00-00-00Z` из Compose, `--rm`, случайным именем/loopback-портом, без volume, с одноразовыми логином/паролем, выполняет `backend/tests/integration/test_real_minio_asset.py` (**3 live S3 boto3+HTTP tests**) и останавливает только свой контейнер. **Не запускает Compose и не использует рабочие bucket/SQLite/PostgreSQL.** Реальные сценарии: original PNG / 16-bit TIFF checksum, preview, dedup, search/attach, новый процесс API, точечный client-side injected failure после записи S3-журнала с восстановлением, обнаружение отсутствующего S3 blob. Тесты не доказывают произвольную сетевую недоступность, multi-writer безопасность или RAM-эффективность 128 МиБ.

**Следующие Windows-гейты:** `scripts/test_stage3_minio.cmd` — **4 unit + 3 real MinIO expected**, и `scripts/test_backend.cmd` — ориентировочно **236 passed / 17 skipped** (3 новые MinIO проверки штатно skipped вне выделенного контейнера). До фактического запуска результат **NOT RUN**, нельзя объявлять полный Stage 3-D READY. После этих тестов требуется сравнить контракты SQLite/PostgreSQL/реальной S3, проверить нагрузку/несколько файлов и оба клиента. Задачи 2.8-C/D/E/F остаются в плане, GitHub Actions не проверяется.

---

## Stage 3-D — автономный S3 AssetRepository (код подготовлен, тесты Windows ещё NOT RUN)

**Последний подтверждённый baseline:** Stage 3-E на `ce3862e` — Windows каталог **13 passed**, Asset HTTP **24 passed**, backend **215 passed / 14 skipped**; отдельный PostgreSQL17 **3 passed**, девять тестов deselected, автоматическая очистка. Веточный коммит `066bfe2` только записал эти результаты в документацию. **Новый S3 Asset код не участвовал в указанных тестах**, его приёмка пока не заявлена.

**Новая реализация:** `backend/app/storage/s3/asset_repository.py` реализует тот же `AssetRepository`-порт, что SQL: загрузка JPEG/PNG/TIFF/WebP, оригинальный SHA-256 и bytes, отдельный WebP, global dedup, Project M:N links и display_name, metadata-only списки/Unicode search/фильтры, detach без удаления общего оригинала. `main.py` подключает `AssetService(S3AssetRepository)` для режима `storage_mode=s3`; **SQLite/PostgreSQL при этом вообще не открываются**. Схема S3 bucket v1 остаётся совместимой. Новая реализация **ещё не принята** и требует тестирования.

**Протокол целостности:** до публикации метаданных проверяются source SHA и сохранённые в S3 original/preview. Затем **durable intent → Asset JSON (при создании) → project link JSON → immutable audit events → удаление intent → публикация в RAM index**. При ошибке записи Asset и общий S3 Catalog блокируются (503 с `ASSET_WRITE_UNCERTAIN`/`ASSET_RECOVERY_REQUIRED`) до перезапуска/проверки journal; восстановление не переписывает конфликтующие документы. При отказе **до записи intent** возможны недоступные из API orphaned binary objects; их безопасная garbage collection **ещё не реализована**. S3 не обеспечивает ACID нескольких объектов, поддерживается строго **один process writer на bucket/prefix**, никакой distributed lock здесь не заявлен.

**Проверки, ожидающие Windows:** `scripts/test_stage3_s3.cmd` — 14 параметризованных in-memory S3 contract тестов и 3 S3 HTTP теста (**17 expected**); `scripts/test_stage3_api.cmd` — прежние 24 плюс 3 новых S3 HTTP (**27 expected**); `scripts/test_backend.cmd` — полная регрессия, ожидаем около **232 passed / 14 skipped**. Предусмотрены 8 fault-injection точек (blob, preview, journal до/после записи, metadata, link, audit, journal delete), restart recovery, 16-bit TIFF без изменений, Unicode/dedup, link/unlink, SQL isolation и API auth/413. **Это только in-memory fake, НЕ реальный MinIO acceptance**; отдельно требуются изолированный S3/SILO Docker, сбои реальной сети, REST parity трёх профилей, нагрузка/128MiB и оба GUI.

**Статус Stage 3-D:** **IN PROGRESS / NOT RUN Windows**. 2.8-C/D/E/F остаются открытыми. `master` не изменять.

---

## Stage 3-E — SQL Asset-каталог и миграция 0003: ACCEPTED Windows (29.11.2026)

**Проверяемая ветка/код:** `stage3`, функциональный коммит `ce3862eed9cd4b9a1194ea5235108e02340011fa`. Пользовательский журнал `Вставленный текст(20261129-213122).txt` подтверждает: `scripts/test_stage3_catalog.cmd` **13 passed / 14.70 s**, `scripts/test_stage3_api.cmd` **24 passed / 17.97 s**, общий `scripts/test_backend.cmd` **215 passed / 14 skipped / 45.09 s**. В каждом запуске `[DEPENDENCIES PASS]`. Миграции `0001_initial → 0002_stage2_catalog → 0003_asset_search` прошли на временной SQLite.

**N+1 и индексы:** реальные SQLAlchemy `SELECT` подсчитаны на 1/20/100 Asset, **global=2, project=3** независимо от размера страницы; источники и превью не читаются в запросах списка. Сохранение старой БД при `0002 → 0003`, исходные bytes, имена и связи подтверждены отдельным контрактным тестом. Поиск Unicode/проектного имени, MIME/date, stable pagination, attach, soft-delete, откат при audit failure подтверждены целевыми HTTP-тестами.

**PostgreSQL 17:** `scripts/test_stage3_postgres.cmd` создал новый одноразовый PG17 на случайном localhost-порту, применил `0003` и выполнил **3 passed, 9 deselected / 7.40 s** (дедуп/две проектные связи, rollback, Unicode search + attach). Выведен `STAGE 3-C POSTGRESQL ASSET ACCEPTANCE PASSED`; контейнер остановлен автоматически. **SQL Asset-каталог Stage 3-E ACCEPTED по указанным контрактам на Windows и PostgreSQL.**

**Открыто:** S3 AssetRepository и полный REST-паритет, 1000+ Asset/128 MiB RSS и p95, React/PySide6, реальные негативные S3 fault injection/recovery, полная Stage 3 матрица, 2.8-C/D/E/F. **Последние 215/14 относятся к коду до будущего S3-коммита** и не подтверждают новые изменения.

---

## Stage 3-E — Asset SQL-каталог, добавочная миграция 0003 и API привязки (код добавлен, тесты PENDING)

**Статус:** **NOT RUN на Windows для нового кода**. Последний подтверждённый результат относится к прежнему SHA `1039b6d`: **15 passed / 10.93 s** Asset API, общий backend **202 passed / 13 skipped / 31.48 s**, SQL Asset PostgreSQL17 ранее 2/2. Изменение схемы, глобальный поиск, страницы и attach требуют новых запусков, нельзя переносить на них старые PASS.

**Реализация Stage 3-E:** добавлены `AssetListQuery`/`AssetListEntry` и новые методы `AssetRepository`. SQL-провайдер делает отдельные запросы COUNT и страницы **без BLOB**, плюс одну проверку существующего/неудалённого Project при проектном фильтре. Whitelist сортировки: `created_at`, `original_filename`, `byte_size`, `mime_type`, а `added_at` — только для Project. При равных значениях сортировка стабилизирована `assets.id ASC`. Доступны фильтры `q`, `project_id`, `mime_type`, `created_from`, `created_to`, `limit` 1–100 и `offset` >=0. Unicode casefold и экранирование SQL wildcard реализованы через нормализованные поля, не через Python-фильтрацию всей БД.

**Миграция:** `0003_asset_search` добавляет `assets.filename_search` и `project_assets.display_name_search`, выполняет backfill **существующих** имен на SQLite/PostgreSQL и создаёт два индекса. Исторические `0001_initial` и `0002_stage2_catalog` НЕ меняются. Тест старой непустой SQLite `0002 → 0003` проверяет bytes, links, preview, original names и Unicode поиск. Ранее подтверждённые PG 2/2 выполнялись **до** этой миграции; новая PG-приёмка ожидается (3 targeted Stage3 теста).

**HTTP:** `GET /api/v1/assets`, `GET /api/v1/projects/{project_id}/assets`, `POST /api/v1/projects/{project_id}/assets/{asset_id}` (привязка готового оригинала без копирования); вложенная выдача `{items:[{asset,project_id,display_name,added_at}],total,limit,offset}`. Указан `display_name` из связи, не переписывается исходное имя. API ограничен SQL-профилем; S3 Asset по-прежнему 503 без скрытого SQL fallback. Никаких fake-response.

**Тесты/гейты:** `scripts/test_stage3_catalog.cmd` (9 API + 1 legacy-migration + 3 query budget = **13** тестов); `scripts/test_stage3_api.cmd` (старые 15 + 9 новых = **24** HTTP теста); `scripts/test_backend.cmd` (регрессия с новой схемой); `scripts/test_stage3_postgres.cmd` (теперь **3** Stage 3 PostgreSQL теста, включая Unicode search и attach). **Ожидаемые числа — не измеренные PASS.** Отдельная нагрузка 1000 реальных изображений, p95, 128MiB RSS и автономный S3 остаются до full Stage 3 acceptance. Открытые 2.8-C/D/E/F сохраняются.

---

## Stage 3-B batch HTTP + ASGI body-size gate — ACCEPTED Windows (29.11.2026)

**Проверенный код:** ветка `stage3` на коммите `1039b6d49a893bbb6580dea06100d93a3313e5b7`. **Подтверждённый Windows PowerShell-журнал** `Вставленный текст(20261129-210815).txt`: `scripts/test_stage3_api.cmd` — **15 passed / 10.93 s** (7 прежних Asset REST + 8 новых batch/body tests), `scripts/test_backend.cmd` — **202 passed / 13 skipped / 31.48 s**. Префлайт `[DEPENDENCIES PASS]` для AnyIO 4.16.0, httpx2 2.16.2, Pillow и python-multipart внутри `.venv`. У миграций реальной SQLite показаны `0001_initial → 0002_stage2_catalog`. **Нет ошибок/предупреждений pytest в предоставленном журнале.**

**Подтверждено в текущем наборе:** смешанный batch (созданные, ошибочные и повторные файлы), 16-bit TIFF byte-exact, дедуп и проектные связи, отказ при `max_batch_files` и суммарном `max_batch_bytes` без частичной записи, ранний HTTP `413 REQUEST_TOO_LARGE`, прямые ASGI-тесты с чанками **без Content-Length**, отклонение превышенного заявленного размера и корректный replay body. **3-B batch/HTTP-limit первый срез ACCEPTED по Windows; весь Stage 3 НЕ ACCEPTED.**

**Ограничения:** фактическая память/CPU при 128 MiB, конкурентные загрузки, некорректная multipart metadata, реальная PostgreSQL HTTP batch parity и S3 Asset upload ещё не проверены; открыты S3 Asset repository, глобальный и проектный Asset-каталог, 1000 объектов, React/PySide6 и 2.8-C/D/E/F. Следующая функциональность в новых коммитах требует собственных тестов и логов; число **202 passed/13 skipped** не распространять автоматически на последующие изменения.

---

## Stage 3 — SQL Asset REST Windows ACCEPTED; следующий batch/ASGI security slice НЕ протестирован

**Фактический результат предоставленного PowerShell-журнала (проверялся код до нового batch/guard коммита):** `scripts/test_stage3_api.cmd` — **7 passed / 15.31 s**, `[DEPENDENCIES PASS]`; `scripts/test_backend.cmd` — **193 passed / 13 skipped / 23.06 s**, `[DEPENDENCIES PASS]`. Никаких новых pytest FAIL/ERROR/текстовых предупреждений в данном выводе нет. SQLite прошла Alembic `0001_initial → 0002_stage2_catalog`. **Принят первый SQL Asset REST-срез (одиночный POST, metadata, оригинал, preview, unlink).** Ранее отдельно приняты SQL Asset SQLite 8/8 и PostgreSQL 17 2/2.

**Новый код после этих измерений (IN PROGRESS, результатов на Windows пока нет):** `backend/app/api/upload_body_limit.py` перехватывает и ограничивает всё закодированное тело POST upload до FastAPI multipart parser, включая случаи без `Content-Length`. Использует ограниченный по RAM SpooledTemporaryFile и корректный replay, превышение → JSON `413 REQUEST_TOO_LARGE` с request_id без вызова endpoint. Единый предел: single `max_upload_bytes + max_http_multipart_overhead_bytes`; batch `max_batch_bytes + max_http_multipart_overhead_bytes`. Дополнительно общий `max_batch_bytes` проверяет фактическую сумму размеров файлов, а `max_batch_files` — число файлов **перед любой записью в БД**.

**Новый endpoint:** `POST /api/v1/projects/{project_id}/assets/batch`, поле `files` (multi-value multipart), HTTP 200 с `{project_id,total,success,failed,items[]}`. Каждый элемент содержит index, filename, status, Asset при успехе либо `{code,message,status}` при ожидаемой ошибке. Успешные файлы не откатываются из-за некорректного соседнего; операции SQL по одному файлу атомарны. Неожиданные внутренние исключения по-прежнему приводят к server error, а не маскируются под успешную обработку.

**Новые тесты ожидают запуска:** `backend/tests/integration/test_asset_batch_api.py` — 8 тестов смешанной пачки, 16-bit/dedup, лимита количества/размера, early 413 и ASGI-чанков без Content-Length, плюс конфигурационный тест. Не указывать общий backend 193/13 как результат после нового изменения. Для следующего gate требуется новый Windows журнал `python -m pytest backend/tests/integration/test_asset_batch_api.py -v -s`, `scripts/test_stage3_api.cmd` (**оба интеграционных файла: 7 ранее принятых + 8 новых = 15 тестов**) и `scripts/test_backend.cmd`. Stage 3 FULL PASS и S3 Asset parity ещё не достигнуты.

---
## Stage 3 — SQL Asset REST acceptance: 7/7 PASS (Windows, 29.11.2026), backend regression PENDING

**Подтверждённый пользовательский PowerShell-журнал для ветки `stage3` (после кода коммита `0aedeea`):** `scripts/test_stage3_api.cmd` — `[DEPENDENCIES PASS]`, `pytest backend/tests/integration/test_asset_api.py -v -s` — **7 passed / 15.31 s**, с реальными миграциями SQLite `0001_initial → 0002_stage2_catalog`. Семь кейсов: реальная загрузка+download+preview+metadata+global SHA dedup в двух проектах+unlink; invalid extension/MIME/corrupt/empty/traversal; limit и отсутствующий проект; 16-bit TIFF byte-for-byte; 401/404; OpenAPI multipart; **S3 fail-closed 503** на in-memory S3 (не S3 ingestion). **Первый SQL Asset REST-срез принят по этим 7 тестам.**

**Граница доказательства:** пользователь выполнил `scripts/test_backend.cmd`, но журнал обрывается непосредственно после команды; **никакого результата общего backend после HTTP-коммита не предоставлено**. Предыдущие `182 passed / 13 skipped` относятся к **более раннему коду без этих семи API-тестов**. Поэтому общий backend PASS и full Stage 3 acceptance **не подтверждены**. Нельзя считать SQLite POST request-body ограниченным до multipart parser: текущая проверка `max_upload_bytes` происходит **внутри сервиса после разбора multipart**, защита от сверхбольшого HTTP body до разбора и пакетная загрузка остаются задачами 3-B. Реальный S3 Asset API, PostgreSQL HTTP parity, React, Qt, нагрузка/конкуренция также не выполнены.

**Следующий приёмочный результат:** полный вывод `scripts/test_backend.cmd` на этом же SHA. После него реализовать и отдельно проверить ранний HTTP request-size gate (включая chunked/no Content-Length), многокомпонентный batch с частичными ошибками и сохранением успешных элементов. Не отмечать FULL при частичных запусках.

---
## Stage 3-C SQL ACCEPTED (Windows, SQLite + PostgreSQL 17); Asset REST first slice awaiting tests — 29.11.2026

**Подтверждено новым пользователем PowerShell-логом из ветки `stage3` (`6093dda` до следующих изменений API):** `scripts/test_stage3_postgres.cmd` выполнил dependency preflight PASS; создал **собственный** временный PostgreSQL 17 без named volume, привязанный только к localhost на динамическом порту, дождался готовности и применил Alembic `0001_initial → 0002_stage2_catalog`. Оба целевых теста прошли: **2 passed, 9 deselected / 3.15 s**. Контейнер остановлен собственным runner, напечатан `STAGE 3-C POSTGRESQL ASSET ACCEPTANCE PASSED`. Предыдущий `ConnectionTimeout` был только ошибкой запуска вручную без контейнера и не воспроизводится в этом прогоне.

**Совокупные доказательства первого SQL-среза 3-C:** предыдущий Windows SQLite **8 passed / 4.15 s** на настоящих миграциях, общий backend **182 passed / 13 skipped / 22.34 s**, плюс реальный PostgreSQL 17 **2 passed / 9 deselected / 3.15 s** с безопасной очисткой. **SQL Asset/Blob/Preview/ProjectAsset — ACCEPTED на уровне существующих контрактов.** Нагрузочные 128 МиБ, конкурентные нагрузки и полная API/S3-матрица не проводились; весь Stage 3 не принимается.

**Новый разрабатываемый HTTP-срез после этого журнала:** `AssetService` + `/api/v1/projects/{id}/assets` (один файл), `/api/v1/assets/{id}`, `/api/v1/assets/{id}/file`, `/api/v1/assets/{id}/thumbnail` и `DELETE /api/v1/projects/{id}/assets/{asset_id}`; только для SQL SQLite/PostgreSQL. S3 без AssetRepository **явно 503**, не переключается на SQL. Добавлены **7** SQLite/API/security/OpenAPI тестов, `scripts/test_stage3_api.cmd`. **Новые тесты и полная backend-регрессия после API-коммита ещё НЕ запускались на Windows.** Проектная пакетная загрузка, attach known asset, list/search, user metadata PATCH, S3 Asset API и GUI остаются открытыми.

**Новый gate:** `scripts/test_stage3_api.cmd` → ожидается 7 passed; `scripts/test_backend.cmd` → без новых ошибок; опционально `scripts/test_stage3_postgres.cmd --all-postgres` для всей PG матрицы. Только фактические новые логи позволяют отметить HTTP-срез PASS. Не утверждать производственную безопасность upload из наличия `max_upload_bytes`: фреймворк обрабатывает multipart до сервисной проверки; отдельный лимит на request body, пакетные ограничения и нагрузочные тесты обязательны.

---
## Stage 3-C: SQLite PASS; PostgreSQL SETUP ERROR (29.11.2026) — новый PG runner ожидает проверки

**Фактический пользовательский журнал** `Вставленный текст(20261129-200525).txt`: Windows PowerShell 5.1, ветка `stage3`; `scripts/test_stage3_sql.cmd` — **8 passed / 4.15 s**, миграции SQLite Alembic `0001_initial` и `0002_stage2_catalog`; `scripts/test_backend.cmd` — **182 passed / 13 skipped / 22.34 s** и `[DEPENDENCIES PASS]`. **SQLite часть 3-C ACCEPTED по Windows**.

**PostgreSQL не был протестирован:** `pytest ... -k postgres_stage3` собрал 11 тестов, 9 deselected, **2 errors at setup / 263.10 s** (не FAIL бизнес-проверок), соединение к `127.0.0.1:55432` истекло по таймауту. `docker stop idm-pg-acceptance-local` возвратил `No such container`. Поскольку контейнер ранее был остановлен с `--rm` и не создан повторно, фактическая PostgreSQL не была доступна. **Нельзя объявлять PG 3-C PASS и нельзя утверждать дефект PostgreSQL репозитория на основании этой ошибки**.

**Новая реализация ветки `stage3`:** `scripts/test_stage3_postgres.cmd` + `run_stage3_postgres_acceptance.py` автоматически запускают *новый* одноразовый PostgreSQL 17 с random name, password и localhost-портом, ждут `pg_isready`, запускают 2 PG acceptance, останавливают только свой контейнер в `finally`. Тестовая PG-фикстура проверяет доступность хоста (2 сек) и `connect_timeout=5`, предотвращая многоминутный `ConnectionTimeout` при прямом pytest. Unit tests runner используют mocked Docker, никакие реальные базы ими не затрагиваются. **Новый PG runner ещё не запускался на Windows**, статусы 3-C: SQLite PASS / PostgreSQL PENDING / Stage 3 FULL не готов.

**Новая команда для проверки:** после `git pull --ff-only origin stage3`, запустить Docker Desktop и выполнить `scripts/test_stage3_postgres.cmd`; требуется реальный вывод **2 passed / 9 deselected** и `STAGE 3-C POSTGRESQL ASSET ACCEPTANCE PASSED`. Никакой пароль, тестовый DSN или полный traceback в репозиторий не добавлялись. CI 2.8-D по-прежнему отложен.

---
## Stage 3 (`stage3`) — ImageInspector Windows PASS; SQL Asset repository pending acceptance (29.11.2026)

**Подтверждено пользовательским Windows PowerShell-журналом `Вставленный текст(20261129-192813).txt`:** ветка `stage3`, установка Pillow **12.3.0** в локальную `.venv`, `No broken requirements found.` два раза, dependency preflight с локальными AnyIO 4.16.0/httpx2 2.16.2/Pillow/python-multipart, **31 passed (2.40 s)** на `scripts/test_stage3_unit.cmd` и **174 passed / 11 skipped (17.48 s)** на общем backend `scripts/test_backend.cmd`. Прежняя ошибка `No module named PIL` устранена. Результат — **PASS для валидации изображений и изоляции пакетов**, а не Stage 3 FULL PASS; новые интерфейсы загрузки и 3-provider API отсутствуют.

**Новый код Stage 3-C:** SQLAssetRepository хранит Asset, оригинальный BLOB, preview, M:N и audit в существующей SQL-БД, обрабатывает повторную загрузку SHA, unlink и integrity ошибки без удаления общего оригинала. Добавлены `test_sql_asset_repository.py` (мigrated SQLite) и два PostgreSQL acceptance-теста (изолированная PG17), а также `scripts/test_stage3_sql.cmd`. В локальной разработческой SQLAlchemy/SQLite smoke-схеме **7/7 passed**, но это **не** PostgreSQL PASS и не полная Windows миграция. Новые тесты **NOT RUN на Windows после данного коммита**, поэтому 3-C остаётся IN PROGRESS. Старые миграции не редактировались.

**Для приёмки Stage 3-C:** `scripts/test_stage3_sql.cmd` → ожидаем 8 SQLite contract tests; `scripts/test_backend.cmd` → новые тесты без ошибок; отдельная временная PostgreSQL 17 (`IDM_TEST_POSTGRES_URL`, `IDM_STAGE2_PG_ACCEPTANCE=1`) → `pytest backend/tests/integration/test_postgres_stage2_catalog.py -k postgres_stage3 -v -s` → ожидаем **2 passed**. Итоговый Stage 3 PASS требует дополнительно S3, REST и два GUI; GitHub Actions и 2.8-C/D/E/F всё ещё открыты.

---
## Этап 2.8-B — CLOSED / ACCEPTED (Windows, SQLite + PostgreSQL 17; 29.11.2026)

**Статус: PASS — подтверждено предоставленным PowerShell-журналом.** После обновления `master` тестовая реализация Stage 2.8-B выполнена на мигрированных SQLite и отдельной одноразовой PostgreSQL 17. Весь backend: **143 passed / 11 skipped** за **18.38 s** (в обычном режиме три новых PG-теста ожидаемо пропускаются). Прямой SQLite: **3/3 passed** за **2.30 s**; прямой PostgreSQL: **3/3 passed**, **6 deselected** по `-k` за **4.68 s**. `6 deselected` — остальные тесты того же файла, а не ошибки. `pip`/dependency preflight также сообщил PASS; Stage 1/2 Compose-матрицы в этом конкретном журнале повторно не запускались.

**Реализация:** `backend/tests/support/catalog_query_budget.py` использует `sqlalchemy.event.listen(..., 'before_cursor_execute', ...)` только вокруг вызова списков и всегда снимает обработчик в `finally`; fixture создаёт 1, 20, 100 записей Domain/Project/Class в собственной SQL БД. `test_sql_catalog_query_budget.py` — SQLite с настоящими Alembic-миграциями; `test_postgres_stage2_catalog.py` — PG на существующей одноразовой схеме с защитой по user/database/localhost. Проверяются `limit` 1/20/100, `offset` 0/20, полнота `total`, порядок по `id` при одинаковом `created_at`, archived/soft-delete, фильтрация. Бюджет: Domain **2**, Project **2**, Class **3** SQL-оператора независимо от размера выборки. Изменений исходных репозиториев, моделей или миграций нет.

**Фактические измерения и решение:** при **1 / 20 / 100** записях на обоих SQL-провайдерах число обращений на страницу осталось постоянным: **Domain 2, Project 2, Class 3**. Все шесть параметризованных тестов прошли; сортировка при одинаковом времени, фильтрация, `total/limit/offset`, смещение, архивирование и soft-delete проверяются тем же тестовым помощником. При PostgreSQL выполнялись реальные Alembic `0001_initial → 0002_stage2_catalog` в изолированных схемах. После тестов переменные `IDM_TEST_POSTGRES_URL` и `IDM_STAGE2_PG_ACCEPTANCE` удалены, одноразовый контейнер `idm-pg-acceptance-local` остановлен (`--rm`). **2.8-B закрыт по Windows.** Предмет измерения — SQL statements внутри репозитория, а не задержка HTTP или полная независимая нагрузочная проверка API. Старые Stage 1/2/2.8-A остаются принятыми по прежним логам; **GitHub Actions не подтверждён** и остаётся открытым в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3). Новый самостоятельный PostgreSQL тест выполнялся, но остальные шесть тестов PG-файла в данном адресном запуске были `deselected`.

---
## Текущая локальная приёмка зависимостей и Stage 1/2 — PASS (29.11.2026)

**Подтверждено новым пользовательским Windows/PowerShell-журналом после коммита [`59a8548`](https://github.com/VorotilovRoman/Dataset_manager/commit/59a8548d7bfb34f413476ae4c5b3fa6661526851).** Перед испытаниями выполнено `git switch master`, `git pull --ff-only origin master` (`Already up to date`); сам `git rev-parse HEAD` в журнале отсутствует. На тот момент кодовая часть `master` включала исправления вплоть до `59a8548`, а документационная версия — `a69e7d5` (по состоянию удалённой ветки). **Это локальная автоматическая приёмка, не CI PASS.**

| Проверка | Фактический результат нового журнала |
|---|---|
| `scripts/fix_test_dependencies.cmd` | Полный набор backend/PySide6-зависимостей восстановлен в `.venv`, включая `pydantic`, `pygments`, `packaging`, `click`, `urllib3` и др. |
| `python -m pip check` | **`No broken requirements found.`**, подтверждено дважды |
| Изоляция test dependencies | **`[DEPENDENCIES PASS]`**; AnyIO `4.16.0`, httpx2 `2.16.2`, пути внутри `.venv` |
| Отдельный `scripts/test_backend.cmd` | **140 passed / 8 skipped** без прежних предупреждений |
| `scripts/test_stage1_matrix.cmd --start-docker --docker-startup-timeout 600` | **`STAGE 1 FULL MATRIX PASSED`**, SQLite/PostgreSQL/S3 по 1 PASS, React/Playwright **9/9**, PySide6 **20/20**, backend **140/8** |
| `scripts/test_stage2_catalog.cmd --start-docker --docker-startup-timeout 600` | **`STAGE 2.4 FULL SEED MATRIX PASSED`** и **`STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED`**, три профиля, Playwright **9/9**, PySide6 **20/20**, backend **140/8**, живой Qt CRUD **3/3**, seed и S3 persistence PASS |
| Предупреждения `PytestRemovedIn10Warning` / `StarletteDeprecationWarning` | **0 в представленном выводе** |
| Qt offscreen | `This plugin does not support propagateSizeHints()` — **21 неблокирующее сообщение**, UI-тесты завершились PASS |
| Изоляция Compose | В каждом профиле подтверждено удаление **своих** временных контейнеров/volumes; рабочие окружения не затронуты |

**Решение:** задача **2.8-A — CLOSED / ACCEPTED (Windows)**. Причина предыдущей ошибки `No module named 'pygments'` устранена полным восстановлением зависимостей с `pip check` и проверкой локального импорта; не требуется повторять обе полные матрицы для этого исправления. Обязательные отдельные работы остаются: инструментальный тест N+1, точная воспроизводимость dependency lock/constraints, финальный GitHub Actions (отложен в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3)), CD, публичная публикация и согласование темы. **Текущий лог не содержит отдельного повтора PostgreSQL acceptance (8 PG-тестов), cold boot Docker Desktop, ручного GUI smoke, Ruff или проверки Git-истории**; их предыдущие протоколы сохраняются и не приписываются новому запуску.

**Свидетельство:** загруженный в чат лог `Вставленный текст(20261129-175103).txt`, 531 строка; не включать локальные пути и журналы окружения в Git без предварительной очистки конфиденциальной информации.

---

## История предыдущего частичного восстановления `.venv` (не текущий статус)
> **Повторный локальный прогон после исправления AnyIO/httpx2, 29.11.2026 — частичное подтверждение.** Из пользовательского PowerShell-журнала: Stage 1 и Stage 2 на SQLite, PostgreSQL, S3 завершились полными PASS, backend 140 passed / 8 skipped, Qt 20/20, Playwright 9/9 в каждой матрице; прежние `PytestRemovedIn10Warning` и `StarletteDeprecationWarning` не появились, изолированные Compose-ресурсы очищены. **Однако:** команда `fix_test_dependencies.cmd` установила лишь AnyIO 4.16.0 и httpx2 2.16.2 и завершила `pip check` ошибкой из-за отсутствующих зависимостей FastAPI/pytest; `test_backend.cmd` затем завершился `[DEPENDENCIES FAIL] No module named 'pygments'`. Положительная матрица могла использовать зависимости из пользовательского site-packages, поэтому изоляция `.venv` **не подтверждена**.

> **Исправление в `master`:** коммит [`59a8548`](https://github.com/VorotilovRoman/Dataset_manager/commit/59a8548d7bfb34f413476ae4c5b3fa6661526851) заменил частичную принудительную переустановку на установку **полного** `backend/requirements-dev.txt` и `frontend_2/requirements.txt`, ввёл `pip check`, проверку локальных импортов и `PYTHONNOUSERSITE=1` в Windows-запускателях. **Новый полный изолированный локальный прогон после коммита пока не предоставлен.** Повторить `fix_test_dependencies.cmd`, `test_backend.cmd`, обе матрицы, затем обновить данную запись. GitHub Actions всё ещё отложен в Issue № 3.

---

> **Обновление после локальной приёмки — исправления зависимостей в `master` (29.11.2026).** Добавлены `scripts/check_test_dependencies.py` и `scripts/fix_test_dependencies.cmd`, обновлены штатные preflight для pytest и установка. Причина: AnyIO 4.13.0 подхватывался из пользовательского каталога Python, а `starlette.testclient` переходил на устаревающий `httpx` без локального `httpx2`. **Исправления внесены в Git, но новый Windows-прогон после них ещё НЕ представлен**. Успешные результаты ниже относятся к проверенному SHA `c0884047fac3abf556093a92f3d93ec3619c74fb`. После `scripts/fix_test_dependencies.cmd` требуется новый `[DEPENDENCIES PASS]`, backend/Stage 1/Stage 2, проверка отсутствия прежних предупреждений; Issue № 3 (GitHub Actions) остаётся открытой.

---

## Повторная локальная приёмка Stage 1 + Stage 2 в `master` — 29.11.2026

**Проверенная ревизия:** `c0884047fac3abf556093a92f3d93ec3619c74fb` (`master`, после merge PR № 2 и документационного исправления). Git `master` совпадает с `origin/master`; перед и после испытаний рабочая директория чистая. **Результат: локальная автоматизированная регрессия Stage 1 и Stage 2 — PASS; GitHub Actions не проверен этим прогоном.**

**Доказательства:** предоставлены два пользовательских Windows-журнала: протокол консоли с командами и выводом проверок; PowerShell transcript `data/runtime/verification/master-stage1-stage2-20261129-174812.log` (29.11.2026, 17:48–18:05 по времени тестового ПК). Второй файл фиксирует команды и коды завершения; подробный stdout тестов сохранён в первом. Журналы хранятся локально, не включаются в Git из-за сведений об окружении и тестовых реквизитов.

| Проверка на `master` | Результат Windows 29.11.2026 |
|---|---|
| Версия / Git | `c0884047`; `git status --short` пуст |
| Переносимость PyCharm / launcher | `PORTABILITY PASS` |
| Ruff `--select E4,E7,E9,F` | `All checks passed!` |
| Аудит Git-истории | `AUDIT PASS`: 492 проверенных текстовых blob, известных шаблонов секретов/приватных файлов не найдено |
| Backend pytest (обычный и внутри двух матриц) | **140 passed / 8 skipped / 2 warnings** |
| PySide6 mock/GUI | **20/20 PASS** (автономно и внутри матриц) |
| React `npm run build` | TypeScript и Vite production build — PASS |
| Stage 1: `test_stage1_matrix.cmd --start-docker --docker-startup-timeout 600` | **`STAGE 1 FULL MATRIX PASSED`**, SQLite/PostgreSQL/S3 3/3 |
| Stage 1: React E2E | **9/9 Playwright** (по 3 на профиль), живой PySide6 storage GUI 3/3 |
| Stage 2: `test_stage2_catalog.cmd --start-docker --docker-startup-timeout 600` | **`STAGE 2.4 FULL SEED MATRIX PASSED`** и **`STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED`**, SQLite/PostgreSQL/S3 3/3 |
| Stage 2: React E2E / PySide6 CRUD | **9/9 Playwright** и живой PySide6 каталог CRUD **3/3**; Domain/Project/Class, HTTP 409/412, ETag/If-Match, пагинация, архив/soft-delete |
| Stage 2: seed / перезапуск | Все 3 профиля: `dry-run`, `3/10/30 apply`, идемпотентность, аудит, конфликты, REST, перезапуск — PASS |
| S3 persistence | В обеих матрицах объект и Domain/Project/Class пережили пересоздание backend — PASS |
| Отдельная чистая PostgreSQL 17 | `test_postgres_initial_migration.py`: **1/1 PASS** |
| Отдельная PostgreSQL Stage 2.1 | `test_postgres_stage2_catalog.py`: **6/6 PASS** (CRUD, rollback, upgrade `0001→0002`, конкуренция, EXPLAIN/индексы, seed) |
| REST parity с включённой PostgreSQL | `test_catalog_rest_parity.py`: **5/5 PASS** (SQLite 2, S3 2, PostgreSQL 1). Итого **8** дополнительных PostgreSQL-тестов из 12 |
| Очистка | После каждой матрицы удалены временные Compose-контейнеры и volumes; одноразовая PostgreSQL остановлена/удалена; в списках Docker остались только существовавшие служебные/рабочие ресурсы |
| Завершение и SHA | Код завершения Stage 1 и Stage 2 — `0`; итоговый Git SHA не изменён |

**Зафиксированные неблокирующие предупреждения:** `PytestRemovedIn10Warning` из AnyIO 4.13.0, загружаемого из пользовательского каталога Python **вне** `.venv`; `StarletteDeprecationWarning` по `fastapi.testclient`/`httpx`; сообщения Qt offscreen `This plugin does not support propagateSizeHints()`. Не было `FAILED`/ошибок тестов; рекомендуется отдельно проверить изоляцию и версии зависимостей, не скрывать предупреждения фильтрами.

**Границы проверки:** при запуске Docker Linux Engine уже был готов — холодный старт Desktop не проверялся; ручной визуальный smoke React/PySide6 данным журналом не подтверждается. **GitHub Actions на этом SHA не подтверждён как PASS и остаётся открытым в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3)**. Это локальная Windows-приёмка, не выпуск релиза и не закрытие обязательного CI.

---

## После слияния PR № 2 — Stage 2 MERGED / ACCEPTED (Windows)

**Состояние на 29.11.2026:** [PR № 2](https://github.com/VorotilovRoman/Dataset_manager/pull/2) объединён с `master` коммитом [`a6642fd`](https://github.com/VorotilovRoman/Dataset_manager/commit/a6642fdfc61941bfc91b3100df36cb6094a0528a) (Squash and merge; 80 изменённых файлов). Git tree последнего коммита `feature/stage2-catalog-crud` и коммита слияния совпадают: `67214dcf1ae0bedebea1f6ae890a51b1a15208fa`. Таким образом, содержимое исходной ветки перенесено в `master` без расхождения по Git tree на момент слияния.

**Решение по приёмке:** этапы 2.0–2.7 **ACCEPTED по Windows** (backend 140 passed / 8 skipped, PySide6 20/20, Playwright 9/9, SQLite/PostgreSQL/S3 Compose 3/3). **CI финального Stage 2 не подтверждён как PASS**, повторная проверка и восстановление GitHub Actions остаются открытыми в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3). Слияние не означает CI PASS, выпуск релиза или выполнение всех учебных критериев.

**Исторические протоколы ниже** содержат состояния, действовавшие до решения об отсрочке CI и до слияния PR. При разночтении текущим является это дополнение.

---

## Этап 2.7 — ACCEPTED (29.11.2026; Windows, с переносом CI)

**Решение владельца проекта:** принять 2.7 по полной Windows-матрице; проверку GitHub Actions **явно отложить на следующие этапы**. Это ограниченная проектная приёмка, **не CI PASS и не готовность к учебной сдаче/релизу**. Отложенная обязательная задача: [Issue № 3 — восстановить CI](https://github.com/VorotilovRoman/Dataset_manager/issues/3). PR № 2 впоследствии объединён с `master` (см. итоговое дополнение выше).

**Доказательства приёмки (журнал Windows, 29.11.2026):** `scripts/test_stage2_catalog.cmd --start-docker --docker-startup-timeout 600`; backend **140 passed / 8 expected skipped**, PySide6 **20/20**, Playwright **9/9**, живые CRUD React/PySide6 и REST на **SQLite/PostgreSQL/S3 3/3**, seed dry-run/apply/repeat, `409/412`, S3 persistence после пересоздания API, удаление временных Compose контейнеров и volumes — PASS. Контрольные маркеры: `STAGE 2.4 FULL SEED MATRIX PASSED` и `STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED`. Отдельно Docker lifecycle/preflight unit — **23 passed**. Постоянные базы/volumes не удалялись.

**Историческая проверка изменений перед PR (до слияния):** сравнение `master...feature/stage2-catalog-crud` показывает только ожидаемые каталоги backend, frontend, frontend_2, migrations, scripts, docs и workflow; новая Alembic `0002`, старый `0001` в перечне изменений отсутствует; файлы `.env`, локальные профили, базы, volumes и секреты не добавлены в список изменённых файлов. GitHub сообщает `mergeable=true`, `behind_by=0` на момент подготовки. Это **ревизия состава diff**, не замена инструментального аудита истории или ручного UI smoke.

**Принятые исключения / открытые обязательства:**
- **CI не запускался успешно на заключительном коммите:** последний известный [неуспешный workflow](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/46264283146) завершился до тестовых шагов. Восстановление и полная CI-матрица перенесены в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3) следующего этапа/до релизной публикации. Обязательное требование курса о CI этим решением не выполнено.
- В успешном Windows-прогоне Linux Engine уже был готов; отдельный холодный запуск Docker Desktop с новым ожиданием и ручной визуальный UI smoke не подтверждены данным журналом. Зафиксированы как дополнительные проверки следующего этапа, без утверждения об их прохождении.
- Слияние PR № 2 позднее выполнено отдельно и подтверждено выше. GitHub Actions на итоговом `master` остаётся отдельным незакрытым обязательством в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3).

**Итог:** `STAGE 2.7 ACCEPTED — WINDOWS`; все подэтапы **2.0–2.7 приняты по Windows**, [PR № 2](https://github.com/VorotilovRoman/Dataset_manager/pull/2) **MERGED** в `master`. **Не утверждать `CI SUCCESS`** для итогового Stage 2; проверка остаётся отложенной в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3).

---

## Исторический протокол: решение до согласованного переноса CI (29.11.2026; более не действует)

**Результат Windows:** предоставлен полный журнал запуска `scripts/test_stage2_catalog.cmd --start-docker --docker-startup-timeout 600` на Windows PowerShell 5.1 / Python 3.12.10. Установлено: тесты жизненного цикла Docker Desktop **23 passed / 1 warning**; общий backend **140 passed / 8 expected skipped**; PySide6 unit/Qt **20/20**; Playwright React **9/9** (3 для SQLite, 3 для PostgreSQL, 3 для S3/SILO); реальный PySide6 GUI + предметный Domain/Project/Class CRUD **3/3**, включая stale `412`, защищённое удаление Domain `409`, архивирование Class, soft-delete Project, `QThread` и единый REST API. **SQLite, PostgreSQL 17, S3/SILO — 3/3 PASS**; `dry-run`, seed `3/10/30`, повтор без дублей, аудит, защита чужих данных, REST и restart — **3/3 PASS**; S3-объект и Domain/Project/Class пережили пересоздание API-контейнера. Все три временных Compose-проекта и volumes удалены; постоянные окружения не затронуты. Контрольные строки: `STAGE 2.4 FULL SEED MATRIX PASSED`, `STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED`. Предупреждения AnyIO/Starlette и `propagateSizeHints` не привели к провалу.

**Границы доказательства:** при данном запуске Linux Engine **уже работал**, следовательно, новый холодный запуск Docker Desktop с повторными попытками `docker info` не подтверждён этим журналом; механизм проверен unit-тестами. Вывод `git pull --ff-only` — `Already up to date`, но точный SHA непосредственно в журнале не напечатан. Автоматизированная матрица не заменяет ручной UX-просмотр окон и отдельный аудит изменений/секретов.

**GitHub Actions:** [CI на `b4e7058`](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/46264283146) имеет `failure` ещё до выполнения шагов основного job; три Compose job — `skipped`. Причина отказа запуска runner/задачи пока не установлена; никаких прошедших тестов этого CI не заявлять.

**Решение:** **WINDOWS AUTOMATED ACCEPTANCE = PASS**, **ЭТАП 2.7 = NOT ACCEPTED** до успешного CI по итоговому коммиту, ручной проверки React/PySide6, заключительного аудита PR и, при необходимости, проверки холодного запуска Docker Desktop. PR № 2 остаётся Draft, `master` не менялся. Историческая приёмка 2.0–2.6 сохраняет силу.

---

> **Подэтап 2.6 — PySide6 CRUD: ACCEPTED (22.11.2026) в `feature/stage2-catalog-crud`.** Windows `scripts/test_stage2_catalog.cmd`: backend **105 passed / 8 skipped**, PySide6 unit+Qt **20/20**, временные SQLite/PostgreSQL 17/S3-SILO Compose **3/3 PASS**, React/Playwright **9/9** (по 3 теста для каждого провайдера), живые Qt диагностика **3/3** и предметный PySide6 CRUD **3/3**. Из GUI через QThread и общий REST API проверены создание и изменение Domain/Project/Class, `If-Match` и отказ `412` при устаревшей ревизии без перезаписи, отказ `409` при удалении Domain с зависимым Project, успешное удаление свободного Domain, архивирование Class, логическое удаление Project. Повторная безопасная seed-матрица (dry-run, 3/10/30 apply, повтор без дублей, аудит, конфликт и restart) **3/3 PASS**; S3 объект и каталог пережили пересоздание backend; временные Docker-контейнеры и volumes удалены, рабочие данные не затронуты. Коммит `2bfbff1`: [GitHub Actions — 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45031980072). **Решение:** принят только подэтап 2.6; весь этап 2 не закрыт до **2.7 (финальная приёмка и проверка PR)**. PR № 2 Draft, `master` не менялся.

> **Подэтап 2.5 — React CRUD: ACCEPTED (22.11.2026) в `feature/stage2-catalog-crud`.** По предоставленному Windows-журналу `scripts/test_stage2_seed.cmd`: **105 passed / 8 skipped** (backend), **12/12** тестов PySide6 (инфраструктура, не предметный CRUD), **3/3** Compose (SQLite, PostgreSQL 17, S3/SILO), **9/9** Playwright (3 на каждый профиль), **3/3** проверок живого PySide6 GUI к диагностике и повторная seed-матрица **3/3**. Playwright подтвердил создание Domain/Project/Class из React, редактирование и `If-Match` с отказом **412** при устаревшей ревизии, архивирование класса, мягкое удаление проекта, фильтрацию и серверную пагинацию на 21 проекте. Удаление Domain, связанного с Project, отклоняется с **409**. Тестовые Docker-контейнеры и volumes очищены. Кодовый коммит `c52d87a`: [GitHub Actions 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45026607179). React CRUD E2E разрешён только в одноразовой Docker-матрице, не на обычной пользовательской базе. **Весь этап 2 не завершён:** впереди **2.6 PySide6 CRUD** и **2.7 итоговая приёмка**; PR № 2 Draft, `master` не затронут.

> **Этап 2.4 — ACCEPTED (22.11.2026), только в `feature/stage2-catalog-crud`.** Windows: `scripts/test_stage2_seed.cmd` — backend **105 passed / 8 skipped**, PySide6 unit **12/12**, SQLite/PostgreSQL 17/S3-SILO Compose **3/3 PASS**, React/Playwright **3/3**, живой PySide6 REST **3/3**. На каждом профиле: `dry-run` без записи, первый `apply` **3 Domain + 10 Project + 30 Class**, повторный `apply` **0 новых записей**, конфликт с чужой записью блокируется, неверный provider отклоняется, audit и сохранность после пересоздания backend подтверждены. Временные контейнеры/тома очищены, локальные базы не затронуты. GitHub Actions на коде `0e3b7b3` — [CI 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44961255471). Пропущенные локальные PostgreSQL-тесты запускаются в изолированном CI. **Следующие задачи:** 2.5 React CRUD, 2.6 PySide6 CRUD, 2.7 итоговая приёмка; весь этап 2 ещё не принят, PR № 2 остаётся Draft, `master` не изменён.

> **Приёмка этапа 2.3 — единый REST: ACCEPTED (21.11.2026) в `feature/stage2-catalog-crud`.** SQLite и S3: `test_catalog_rest_parity.py` — **4 passed / 1 skipped** (PostgreSQL-контракт включается в специальном CI), вся Windows backend-сессия — **94 passed / 7 skipped**, PySide6 — **12 passed**. SQLite/PostgreSQL/S3 Compose — **3/3 PASS**; Playwright — **3/3 PASS**; реальный Domain/Project/Class REST/ETag/пагинация во всех профилях — PASS; S3 каталог и объект сохранились после пересоздания FastAPI. Временные Docker-ресурсы очищены. Последний коммит `751940e`: [GitHub Actions **4/4 SUCCESS**](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44637940328), отдельный PostgreSQL REST-шаг — **5 passed**. Подтверждены ошибки 401/404/409/412/422/428, CORS/OpenAPI, фильтрация/сортировка. **Не является приёмкой всего этапа 2:** seed (2.4), предметные React (2.5), PySide6 (2.6) и финальная матрица (2.7) ещё впереди. PR № 2 — Draft, `master` не изменён. [Подробный протокол](stage2_implementation_plan.md).

> **Приёмка этапа 2.2 — S3/SILO: ACCEPTED (20.11.2026) в `feature/stage2-catalog-crud`.** Специальные S3-тесты — **13 passed**, вся Windows backend-сессия — **89 passed / 6 skipped**, PySide6 — **12 passed**, SQLite/PostgreSQL/S3 Compose — **3/3 PASS**, Playwright — **3/3 PASS**. Реальный SILO подтвердил Domain/Project/Class REST, `PATCH`/ETag, пагинацию и сохранность каталога и объекта после пересоздания backend. Временные контейнеры и тома очищены. Последний кодовый коммит `8e3c042`: [4/4 GitHub Actions SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44558333836). S3 ограничен одним пишущим процессом и не предоставляет ACID между объектами. **Это не приёмка всего этапа 2:** 2.3/2.4/2.5/2.6/2.7 ещё впереди, PR № 2 остаётся Draft, `master` не изменён. [Подробный протокол](stage2_implementation_plan.md).

> **Приёмка этапа 2.1, 19.11.2026 — PASS в `feature/stage2-catalog-crud`.** Проверены миграция `0001→0002` на заполненной PostgreSQL/SQLite, Domain/Project/Class CRUD, ограничения PostgreSQL, конкурентные PATCH, rollback, индексы и EXPLAIN. CI коммита `c37edd8` — 4/4 Success ([журнал](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44537201288)); Windows — 76 passed / 6 skipped (PostgreSQL-тесты отдельно выполняются в CI), 12 PySide6, SQLite/PostgreSQL/S3 Compose, 3 Playwright, S3 persistence PASS. Это **не** приёмка всего этапа 2 и не слияние с `master`. Дальше 2.2 S3-каталог. [Протокол и критерии](stage2_implementation_plan.md).

> **Итоговое дополнение 19.11.2026: этап 1.1 — ПРИНЯТ.** PR № 1 объединён с `master` (`cbafa69`); GitHub Actions на merge-коммите — **4/4 Success**. Windows после слияния: backend **48 passed, 1 skipped**, PySide6 **12 passed**, SQLite/PostgreSQL/S3 — PASS, включая React/Playwright, живой Qt GUI и сохранность S3 после пересоздания backend. Начальная Alembic-миграция зафиксирована, чистая PostgreSQL и Ruff проверяются в CI. Ниже сохранены первоначальные критерии/исторические результаты, включая старые чекбоксы и PENDING; они **не являются актуальным статусом**. Следующая контрольная точка — [этап 2](stage2_implementation_plan.md), предметный CRUD/seed и два GUI (пока не реализовано).

# Этап 1 — критерии приёмки и фактические результаты (17.11.2026)

> **Обновление 18.11.2026.** Этот файл сохраняет историческую инфраструктурную приёмку этапа 1. После патчей переносимости и PySide6 EGL локальная полная матрица прошла на двух Windows-ПК, а GitHub Actions `015a166`/`master` завершился **Success**. Все старые «PENDING» ниже нужно читать в контексте даты прогона; актуальный статус этапа 1 — «инфраструктура проверена». Но **итоговая работа курса не принята**: отсутствуют реальный CRUD, seed, пагинация, линтер CI, CD. Следующие официальные ворота: [этап 1.1 и дорожная карта](roadmap.md) → [учебная приёмка](course_requirements.md) → расширенный MVP по ТЗ.

## Контрольный лист окончательной приёмки этапа 1.1

- [ ] `0001_initial` больше не зависит от будущей SQLAlchemy metadata, снимок схемы воспроизводим на пустой PostgreSQL; существующая база не разрушена.
- [ ] В CI выполняется **Ruff** как обязательный шаг и проверяются чистые миграции PostgreSQL.
- [ ] README содержит CI-бейдж, раздел о модели данных и 2+ индексах, команды запуска постоянной БД и ссылку на дорожную карту.
- [ ] `.gitignore` и история репозитория проверены на локальные данные/секреты; для учебной сдачи репозиторий позже станет публичным.
- [ ] Windows полная матрица и GitHub Actions заново прошли на SHA с этими исправлениями.

**Эти пункты запланированы, а не выполнены в настоящем документационном обновлении.** Прикладной CRUD/seed — этап 2, а не условие закрытия инфраструктурного 1.1.


> **Практическое руководство:** для установки на новом Windows-ПК используйте [first_run_windows.md](first_run_windows.md), для пошагового запуска всех тестов (с примерами PASS/FAIL) — [testing_guide.md](testing_guide.md). Добавление тестовых скриптов в репозиторий не заменяет их реального выполнения.

## Подтверждение реальными логами Windows

- `switch_sqlite.cmd` + `test_storage.cmd`: **23 passed**, живой API `mode=sql`, `provider=sqlite`, `frontend_http=passed`, `sha256_valid=true`, Playwright **1 passed**.
- `switch_postgres.cmd` + `test_storage.cmd`: **23 passed**, `provider=postgresql`, `frontend_http=passed`, `sha256_valid=true`, Playwright **1 passed**.
- `switch_s3.cmd` + `test_storage.cmd`: **23 passed**, `provider=s3-compatible`, `frontend_http=passed`, `sha256_valid=true`, Playwright **1 passed**.
- Для PySide6: `test_frontend_2.cmd` — **8 tests OK**, запуск desktop через `.cmd` и PyCharm успешен. Браузерные тесты относятся **только к React**, GUI-test PySide6 использует тестовый HTTP-сервер.

**Текущий вывод:** основной рабочий контур всех трёх провайдеров принят. Проверки физической автономности при выключенном альтернативном сервисе и полные Compose-профили ещё не подтверждены. Подробнее [stage1_status.md](stage1_status.md).

## Этап 1. Работа трёх хранилищ

| № | Сценарий | Ожидаемый результат | Источник доказательства |
|---|---|---|---|
| 1 | SQLite | `mode=sql`, `provider=sqlite`, схема v1 | `/storage/status`, self-test |
| 2 | PostgreSQL | `mode=sql`, `provider=postgresql`, схема v1 | `/storage/status`, self-test |
| 3 | S3/SILO | `mode=s3`, `provider=s3-compatible`, схема v1 | `/storage/status`, self-test |
| 4 | SQL без S3 | `/health/ready=200`, `S3`-клиент не создаётся | SQL-контракт и live-профиль |
| 5 | S3 без SQL | `/health/ready=200`, SQL-движок не создаётся | S3-контракт и live-профиль |
| 6 | Данные | JSON, бинарные данные, SHA-256 и удаление тестовых записей | `/storage/self-test` |
| 7 | Миграции | SQL-схема создаётся и не повреждается повторным запуском | Alembic, SQL tests |
| 8 | Авторизация | `/storage/status` без токена отвечает 401 | HTTP smoke и pytest |

Работа SQLite, PostgreSQL и SILO после переключения скриптами 1.1 подтверждена реальными Windows-логами. Тесты с подменой S3-клиента сами по себе не являются подтверждением работы реального S3-сервера; такой сервер отдельно проверен через SILO.

## Дополнение 1.1. Управляемое переключение и сквозные тесты

| № | Проверка | Действие | Условие PASS |
|---|---|---|---|
| A1 | Выбор SQLite | `scripts\switch_sqlite.cmd` | `.env` выбирает SQLite, backend действительно возвращает `sqlite`, self-test успешно завершается |
| A2 | Выбор PostgreSQL | `scripts\switch_postgres.cmd` | Контейнер `idm-postgres` готов на порту Windows 5433, backend возвращает `postgresql`, self-test успешен |
| A3 | Выбор S3 | `scripts\switch_s3.cmd` | Контейнер `idm-minio` готов, backend возвращает `s3-compatible`, self-test успешен |
| A4 | Без ручной настройки при повторном переключении | Последовательно A1 → A2 → A3 → A1 | Профили остаются сохранёнными, старые данные не удалены |
| A5 | Безопасность настроек | Сравнить токен, CORS и логирование до/после | `API_TOKEN` и не относящиеся к storage настройки `.env` не меняются |
| A6 | Неуправляемый backend | Порт 8000 занят процессом, запущенным из PyCharm | Переключатель останавливается **до** изменения `.env` |
| A7 | Python suite и HTTP | `scripts\test_storage.cmd -SkipBrowser` при остановленном Vite | PASS pytest, автоматический запуск Vite, real backend health/status/self-test и frontend HTTP; браузер SKIPPED |
| A8 | React UI + real backend | `scripts\test_storage.cmd` с установленным Chromium | Playwright заполнил токен, нажал кнопку, `POST /self-test` реально прошёл с HTTP 200 и SHA-256; провайдер совпал |
| A9 | Расхождение режима | Изменить `.env` без перезапуска backend, запустить smoke | Тест выдаёт ошибку `provider mismatch` вместо ложного PASS |
| A10 | Ошибка PostgreSQL/S3 | Выключить активный контейнер, не давая скрипту его запустить (`-NoDocker`) | Старт и live-test завершаются ошибкой; успешный статус не заявляется |
| A11 | Сохранность данных | Проверить старый SQLite файл, Docker volumes | От переключения не удаляются `.sqlite3`, volumes, bucket и пользовательские записи |

### Дополнение 1.2 — автоматическое управление frontend

| № | Проверка | Действие | Условие PASS |
|---|---|---|---|
| A12 | Автозапуск Vite | Остановить frontend, убедиться, что порт 5173 свободен; `scripts\test_storage.cmd` | Vite запускается тестом, HTTP и Playwright PASS, временный процесс завершён после теста |
| A13 | Существующий Vite | Заранее запустить `scripts\start_frontend.cmd`; повторить тест | E2E PASS, существующий frontend продолжает работать |
| A14 | Занят чужим сервисом | Запустить другое приложение на 5173 и вызвать тест | Чёткое сообщение об ошибке, ни один чужой процесс не завершён |
| A15 | Нет npm-зависимостей | В отдельной тестовой копии убрать `frontend/node_modules/vite` | Ошибка с инструкцией `npm install`, без ложного PASS |
| A16 | Очистка после ошибки | Прервать Playwright или вызвать контролируемую ошибку после автозапуска Vite | Сценарий завершается неуспешно, только его временный Vite остановлен |
| A17 | Ускоренная проверка | Остановить Vite, запустить `scripts\test_storage.cmd -SkipBrowser` | Pytest + реальный HTTP API и Vite PASS, Playwright явно SKIPPED |

Для полного E2E на компьютере должен быть установлен Playwright Chromium, но **предварительно запускать frontend больше не нужно**. Неисполненный браузерный тест **не считается PASS**. Переключатели запускают backend; Vite автоматически запускает именно тест. Описание: [storage_switching.md](storage_switching.md).

## Процедура для приёмки на Windows

1. Остановить backend, запущенный вручную из PyCharm; frontend можно не запускать, тест сам обеспечит Vite.
2. Проверить `config/storage-profiles.local.json` (первый раз) и запустить `scripts\switch_sqlite.cmd`.
3. Убедиться, что получен `Selected sqlite` и `Backend ready`, открыть UI, выполнить `scripts\test_storage.cmd`.
4. Повторить с `scripts\switch_postgres.cmd`, затем `scripts\switch_s3.cmd`.
5. Повторно включить SQLite для проверки возврата к исходной базе.
6. Приложить вывод `pytest`, `verify_stack.py` и Playwright без секретов, а также `docker ps` и список таблиц PostgreSQL. Отдельно повторить тест с уже работающим frontend, подтвердив, что он сохранился после теста.

**Примечание:** средство переноса существующих датасетов между хранилищами не входит в этап 1.1 и не должно имитироваться переключателем. Проверяются только автономная конфигурация и целостность хранилищ.

### Дополнение 1.2.1 — корректный HTTP Accept для HTML

| № | Проверка | Действие | Условие PASS |
|---|---|---|---|
| A18 | Vite отдаёт HTML только по браузерному Accept | Запустить `scripts\test_storage.cmd` без уже работающего frontend | `[Frontend] Ready`, `frontend_http=passed`, без ложного `Port 5173 does not serve...` |
| A19 | Тип содержимого HTTP-запросов | Регрессионный unit-тест `test_frontend_verify_requests_html_instead_of_json` | Для `/` frontend запрашивается `Accept: text/html`, для API — `Accept: application/json` |

После исправления общий локальный набор составляет **23 Python-теста**. Этот результат не заменяет реального прогона Playwright на Windows.

## Дополнение 1.2.2 и Frontend 2 — закрытие регрессий

| Проверка | Подтверждение | Статус |
|---|---|---|
| Исправление двусмысленного Playwright-селектора `sqlite` | 1 успешный браузерный тест в SQLite, PostgreSQL и S3 | PASS |
| Тест из React вызывает настоящий `POST /storage/self-test` | `frontend_http=passed`, `sha256_valid=true`, Playwright PASS | PASS |
| Временный Vite останавливается после теста | Сообщение `[Frontend] Temporary Vite stopped` во всех трёх прогонах | PASS |
| HTTP-клиент и Qt Widgets `frontend_2` | `Ran 8 tests ... OK` | PASS |
| Запуск отдельного PySide6 из PyCharm | Подтверждение пользователя | PASS |
| Диагностика из PySide6 при трёх реальных провайдерах | Отдельных отчётов нет | PENDING |

### Незакрытые инфраструктурные проверки

- Выключить PostgreSQL и проверить S3; выключить S3 и проверить SQL (не удалять volumes).
- Испытать S3 persistence без локальной постоянной копии, после перезапуска процесса.
- Проверить Docker Compose end-to-end для каждого профиля, помимо запуска Docker-зависимостей через переключатель.
- На момент первоначальной записи CI ещё предстояло добавить; на коммите `015a166` workflow прошёл успешно (см. актуальное дополнение в начале).

Команды и критерии сведены в [stage1_status.md](stage1_status.md).


## Дополнение 1.3 — изолированная матрица и CI

**Реализация готова, новая live-приёмка ещё не подтверждена.** Для проверки используйте:

```powershell
.\scripts\test_stage1_matrix.cmd
```

| Критерий | Метод проверки | Условие PASS |
|---|---|---|
| R1 / S3 без SQL | Compose-профиль `s3`, проверка списка запущенных сервисов | нет PostgreSQL/SQLite сервиса; backend ready, self-test, React и PySide6 |
| R2 / SQL без S3 | Compose-профили `sqlite`, `postgres` | нет сервиса SILO; API, React, desktop проходят |
| R3 / реальный Compose | `docker compose config`, `up`, status, self-test | все три профиля успешно запущены из чистого изолированного проекта |
| R4 / PySide6 на трёх провайдерах | Qt в offscreen-режиме против живого FastAPI | провайдер точный; кнопка создаёт диагностический POST, SHA-256 валиден |
| R5 / S3 persistence | сохранить временный объект, пересоздать контейнер backend и прочитать | содержимое объекта совпадает, нет зависимости от контейнера backend |
| R6 / CI GitHub | `.github/workflows/stage1.yml` в push / PR | зелёные jobs `unit` и `isolated-compose` для SQLite/PostgreSQL/S3 |

Изолированный тест не удаляет рабочие контейнеры, базы или пользовательские volumes. Документированные процедуры: [stage1_matrix.md](testing_guide.md). Проверка миграции данных SQL ↔ S3 остаётся на этапе 6.

## Дополнение 1.4 — проверка переносимости (разные ПК)

| Проверка | Критерий PASS |
|---|---|
| Общие конфигурации PyCharm | Нет `SDK_HOME` с путём к компьютеру разработчика; `IS_MODULE_SDK=true`, `SCRIPT_NAME` и `WORKING_DIRECTORY` используют `$PROJECT_DIR$` |
| Установщик Windows | Из нового каталога создаёт локальную `.venv`, устанавливает backend, PySide6, React и Chromium, не меняет чужие файлы |
| Автоматический аудит | `python scripts/check_portability.py` завершается с кодом 0 |
| Запуск на другом ПК | После выбора локального интерпретатора работают Backend, React, PySide6, `switch_*.cmd` и `test_stage1_matrix.cmd` |
| Секреты и данные | `.env`, `config/storage-profiles.local.json`, `.venv` и пользовательские volumes создаются/настраиваются отдельно на каждом ПК, не входят в Git |

**Статус:** статические конфигурации и регрессионные тесты реализованы; фактический повторный запуск на втором Windows-ПК остаётся предметом приёмки.

## Дополнение 1.3.3 — безопасный preflight перед запуском backend

| Проверка | Условие PASS |
|---|---|
| SQLite | `backend/run.py --preflight-only` возвращает PASS без обращения к Docker |
| Остановленный локальный SILO/PostgreSQL | При совпадении с приватным профилем контейнер запускается и backend дожидается готовности |
| Docker Desktop выключен | Короткий `[Preflight ERROR] Docker Engine is not running`, без стека boto3/psycopg |
| Удалённое хранилище | Docker CLI вообще не вызывается, выполняется только проверка подключения |
| Чужой контейнер/порт | Не запускается/не перезаписывается, выводится диагностическое сообщение |
| Переключатель | Целевой профиль проверяется до обновления `.env` |
| Пароли | Значения S3/SQL/API токенов не выводятся в диагностике и не передаются через аргументы Docker при создании |
| Регрессия | `test_backend.cmd`, `test_storage.cmd`, `test_stage1_matrix.cmd` после обновления работают во всех режимах |

Модульные тесты проверяют правила без Docker, реальная проверка старта остановленного контейнера остаётся отдельной приёмкой на Windows. См. [startup_preflight.md](startup_preflight.md).
