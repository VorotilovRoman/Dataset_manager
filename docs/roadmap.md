> **Stage 3 Closeout (02.12.2026): CODE / WINDOWS NOT RUN.** Реализован пакет исправлений по замечаниям заключительного аудита: единый verified stream, SQLite incremental write, S3 bounded spool/readiness, full-resolution first-frame display, принадлежности/даты/описание/целостность в обоих GUI и расширенная регрессия. Предыдущие 9/9 на 10d7f5f относятся к прежнему коду. Проверка: `scripts/test_stage3_closeout.cmd --full`. TARGET и CI/CD остаются на Stage 6.5. [Реализация и ограничения](stage3_closeout.md).

> **02.12.2026 — актуальное решение:** Stage 3 development-host regression **ACCEPTED 9/9** (tested SHA 10d7f5f), функциональная аттестация с открытыми замечаниями. По решению владельца TARGET перенесён в обязательный [предрелизный этап MVP](mvp_pre_release_plan.md) вместе с CI/CD; нормативные требования сохранены, TARGET NOT RUN. [Заключительный аудит и остаток работ](stage3_final_audit.md). Исторические статусы ниже относятся к своим SHA, а не к текущим задачам.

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

## Stage 3-I — next: физический SILO TCP fault и PostgreSQL SHA/link race (01.12.2026)

**Windows ACCEPTED SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` PASS: 2 разных × 128 МиБ одновременно на каждом SQLite/PG17/SILO, SHA/dedup/cleanup; 12 SQLite, 17 S3 contracts, 5 PG17, 6 SILO tests PASS, backend **344 passed / 22 skipped**; uvicorn peak RSS **729,46/651,16/426,47 МиБ**, wall **2,836/21,956/9,336 с**. Host 24 CPU, target 4 vCPU / 8 ГиБ / SSD **NOT CERTIFIED**.

**Next CODE COMMITTED / WINDOWS NOT RUN:** новый единый `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — фактический S3 TCP break в теле 128MiB PUT и GET, 503/restart/orphan/sha; PG17 одновременно 8 загрузок одного SHA (same/cross project), проверки количества BLOB/link/audit, 401, SQL injection-safe search, `EXPLAIN (ANALYZE, BUFFERS)` и SHA-index, без недоказанных claims об индексе на двух строках. **19 unit-tests**, ожидаемый backend **363 pass / 22 skip** (не измерено). На следующем SHA каждый PASS требует нового Windows-лога. Дальнейшее OPEN: target environment, S3 многотранзакционный intent/replay, расширенная security/concurrency матрица. Старые статусы ниже — historical SHA. `master`/GitHub Actions не менять. [Приёмочные критерии](stage3_i_s3_tcp_pg_race.md).

---

## Проверенная матрица Stage 3-I / 01.12.2026 — следующий шаг

**Windows SHA `bac3fe1736976480801b06a3eba51502286c0d08` — ACCEPTED:** SQLite contracts 12/12, S3 fake fault 17/17, PostgreSQL17 real 5/5 (+9 deselected), SILO real 6/6, parallel unit 7/7, simultaneous **2 × 128 МиБ** independent POST/GET по SQLite/PG17/SILO с SHA, двумя Asset/link, dedup и подтверждённой очисткой. Backend **344 passed / 22 skipped**; финал `STAGE 3-I EXTENDED INTEGRITY AND PARALLEL 128MIB MATRIX PASSED`. Пик uvicorn RSS: **729,46 / 651,16 / 426,47 МиБ**, время каждого цикла **2,836 / 21,956 / 9,336 с**. Предыдущие оценки `CODE / WINDOWS NOT RUN` ниже **исторические** для SHA до `bac3fe1`.

**Открыто / план:** физический TCP outage между backend и хранилищем SILO во время S3 PUT/GET 128MiB + recovery/orphan; PG17 transaction/concurrency/dedup/negative security/EXPLAIN, затем повтор с ограничением **4 vCPU / 8 ГиБ / SSD**. Host 24 CPU; контейнерные `docker stats` snapshot, не пик. Базовый 2×128МиБ gate повторять без причины не требуется. `master` и GitHub Actions не менять. [Детали и критерии](stage3_i_parallel_128.md).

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

> **Stage 3-I / последний Windows SHA `4835689` (01.12.2026):** команда `--full` остановилась на Docker preflight **до запуска тестов**; истинная доступность Engine этим логом не установлена. Исправлен CMD-конвейер (Python `stage3_docker_preflight.py`) и добавлен явный Docker-free `--local`; 6 новых preflight tests + 2 matrix tests, **новая версия NOT RUN**. Открытый PostgreSQL GET cancel FAIL `014c8b7` не принят. Next: Python preflight и один крупный --full либо локальный --local; после этого I-2 S3/SQL, I-3 parallel 128 МиБ, I-4 resources. [Текущий план](stage3_i_batch_plan.md). `master` и GitHub Actions не менять.

> **АКТУАЛЬНЫЙ Stage 3-I / 01.12.2026:** Windows `014c8b7`: SQLite TCP PASS, PostgreSQL **GET cancellation FAIL** после PASS неполного POST и lost reply; SILO NOT RUN; backend 319/22 PASS. В новом коде исправлен HTTP/1.0 detached socket и добавлен watchdog абсолютного deadline и расширены тесты concurrent dedup/truncated GET/deadline; `scripts/test_stage3_i_extended_matrix.cmd` одним запуском покрывает TCP+Qt+React ×3+backend, opt-in `--full` дополнительно boundary 128MiB. **Код ещё не проверен на Windows.** Пакеты I-2 SQL/S3 recovery, I-3 parallel 128MiB, I-4 целевые ресурсы остаются OPEN. [Единая текущая дорожная карта и DoD](stage3_i_batch_plan.md). Все прежние ниже названные «текущими» статусы — **исторические по собственным SHA**. `master` и Actions не трогать.

> **Stage 3-I, обновление 01.12.2026 — SQLite real TCP ACCEPTED; PG17/SILO TCP CODE, WINDOWS NOT RUN.** Windows SHA `1d44ae3`: 4/4 TCP safeguards, три реальных SQLite TCP/commit/recovery scenarios PASS, backend 314 passed/22 skipped. Подготовлены новый `scripts/run_stage3_tcp_abort_provider.py`, 5 новых защитных тестов и `scripts/test_stage3_tcp_abort_three_providers.cmd`; их результаты пока **NOT RUN**. Следующий P0: проверить реальный PG17+SILO TCP, чистые временные БД/контейнеры, SHA и дедупликацию, backend regression. После этого open: S3 intent/replay, SQL race/security, параллельные 128 MiB, профиль 4vCPU/8GiB/SSD, сводная Stage3-I. [План](stage3_transfer_cancellation.md) / [приёмка](acceptance.md). `master` не менять, Actions выключены.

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

> **НОВЫЙ Stage 3-I срез — HTTP transfer cancellation (01.12.2026): CODE COMMITTED, WINDOWS NOT RUN.** PySide6 socket cancel/timeout, modal download cancel, partial file cleanup; React AbortController POST/GET и UI cancel; добавлены loopback/Qt и Playwright controlled-stall tests. **P0 next:** Windows локальные 9 HTTP + 5 Qt (ожидаемый общий PySide6 34), оба real GUI × 3 провайдера и backend; затем настоящий TCP fault/commit boundary, S3 recovery, SQL race/security, concurrent 128 MiB, 4vCPU/8GiB/SSD, итоговая Stage 3-I приёмка. Исторический tri-provider GUI PASS относится к предыдущему SHA. [Подробный план](stage3_transfer_cancellation.md). Actions off, `master` без изменений.

> **Stage 3-I / PySide6 tri-provider Windows ACCEPTED (30.11.2026).** Qt runner **9/9**, local HTTP **5/5**, desktop **29/29**; реальный MainWindow/QThread E2E **SQLite, PG17, SILO/S3 — 3/3 PASS**, общий маркер `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED`. React three-provider E2E ранее принят. Все прежние Docker-blocked/NOT RUN ниже — **исторические статусы**, не текущие. Full Stage 3-I **OPEN** для настоящих HTTP отмен/TCP faults, расширенных S3 faults, SQL concurrency/security, concurrent 128MiB, целевых 4 vCPU/8GiB/SSD и сводной приёмки; GitHub Actions отключены, `master` не изменялся. Детали: [acceptance.md](acceptance.md).

> **Текущий статус Stage 3-I — Windows 30.11.2026 / проверенный SHA `fd469dd`:** исправление MIME подтверждено; Qt runner 9/9, desktop PySide6 29/29, контракт 31/31, backend 310 passed / 22 skipped. **SQLite native PySide6 E2E PASS (2 прогона)**; PostgreSQL17 **BLOCKED — Docker Engine недоступен до создания тестового контейнера**, SILO/S3 **NOT RUN**. Qt tri-provider и полный Stage 3-I **OPEN**. Следующий шаг: запустить Docker Desktop Linux Engine, выполнить отдельные реальные PySide6 E2E PG17/SILO и трёхпровайдерный скрипт. Подробности: [acceptance.md](acceptance.md), [testing_guide.md](testing_guide.md). Все более ранние статусы ниже — исторические для соответствующих SHA. GitHub Actions off.

> **Stage3-I Qt Windows 30.11.2026 SHA `bfc13b6`:** Qt runner 8/8, desktop 28/28, backend **308 passed/22 skipped**, но SQLite live Qt FAIL: Asset list GET c `mime_type=` → HTTP **422 INVALID_MIME_FILTER**, PG/SILO не запущены. После этого в `stage3` изменён только PySide6 Asset query builder (не посылает пустые фильтры), добавлен fake-server/guard/реальный SQLite-контракт (2 backend tests + 1 PySide6). **Новый Windows прогон не выполнен**, прогноз 9/9 runner, 29/29 PySide6, 310/22 backend. React tri-provider и NFR-05 ранее PASS. PySide6/полный Stage3-I OPEN; Actions off.

> **Stage 3-I Qt Windows 30.11.2026 / SHA `0c832b2`:** защитные Qt runner 6/6, HTTP 4/4, Qt offscreen 4/4, frontend_2 28/28, backend **306 passed/22 skipped**; **SQLite real Qt E2E FAIL** по тайм-ауту ожидания PNG в галерее, PostgreSQL/SILO не запускались. Новый код после журнала добавляет снимок защищённых от секретов UI/QThread и backend Asset-count, 2 unit tests; **новая версия НЕ ПРОГОНЯЛАСЬ на Windows**; 8 runner units и 308/22 backend — только прогноз. Повторить SQLite, исправить реальную причину, затем full GUI matrix; Actions выключены.

> **PySide6 три хранилища (код после Windows failure):** Qt child запускается через `-m`, условные UI assertion заменены на стабильные, запрос межпроектной связки теперь передаёт `{}` для обязательного JSON body. Все три GUI E2E по-прежнему **не приняты**; последний реальный backend 305 passed/22 skipped, ожидаемый после 1 нового unit теста 306/22, без нового Windows прогона. GitHub Actions off.

> **Stage3-I PySide6 Windows first attempt at SHA `a9f24e1` (30.11.2026):** 5/5 guarded unit, 4/4 HTTP, 4/4 Qt, 28/28 desktop, 305 pass/22 skip backend — **PASS**; three-provider E2E **NOT PASS**, SQLite child failed before GUI on `ModuleNotFoundError: frontend_2`; PG/SILO not reached. Fixed Qt child invocation to `python -m scripts.run_stage3_qt_gui_case` and E2E assertions for async refresh; +1 module-path unit, **new runner NOT RUN Windows**. Conditional prediction 6 guarded unit and 306 pass/22 skip backend. React tri-provider already accepted; PySide6 and full Stage3-I still OPEN. Actions disabled.

> **Stage3-I PySide6 native три хранилища — код опубликован, Windows NOT RUN (30.11.2026).** MainWindow/QThread и настоящий HTTP на свежих SQLite/PG17/SILO; GUI upload/WebP/zoom/потоковый SHA/filter/dedup/batch errors/401/offline/reconnect, REST-assisted cross-project membership and UI stale-callback guard. 5 новых safety unit; прогноз backend **305/22** (последний реальный **300/22**, React 3-profile Chromium PASS). Нативная PySide6 приёмка и физический HTTP cancel, расширенные faults/stress и Stage3-I FULL OPEN; GitHub Actions отключены.

> **Stage 3-I React tri-provider browser E2E Windows ACCEPTED — 30.11.2026 / SHA `cf95c08e81a69385064b7de609e4d42b95a0da8c`:** provider safety units **4/4**, SQLite E2E safety units **10/10**, Chromium gallery `assets.spec.ts` **1/1 SQLite + 1/1 PostgreSQL17 + 1/1 real SILO/S3**, single common 3-provider final PASS marker, backend **300 passed / 22 skipped (17.68s)**. SQLite cleanup succeeded with second Windows file-lock retry; test-only backend/Vite/Docker resources cleaned. React gallery across three providers CLOSED for the tested scenario. **Still OPEN:** PySide6 real 3-provider GUI, React/Qt cancellation and outages, deeper S3 fault/SQL security/concurrency, parallel 128MiB, restricted hardware 4 vCPU/8 ГБ and final Stage 3-I matrix. Prior `NOT RUN` entries below are historical, superseded by this acceptance. Actions disabled.

> **Stage3-I React tri-provider browser E2E code published, NOT RUN Windows (30.11.2026):** isolated SQLite baseline plus disposable real PostgreSQL17 and SILO each run existing Playwright `assets.spec.ts` via new loopback Uvicorn/Vite, fail-closed protected API and proxy status (correct provider, empty catalog, exact S3 bucket/prefix). New 4 unit safety tests, standard backend predicted 300 pass/22 skip if green, NOT measured. PySide6 real three-provider GUI, cancellations, S3 faults, 4vCPU/8GiB and Stage3-I full matrix still OPEN; no Actions.

> **Stage3-H PostgreSQL 128MiB GET optimized Windows PASS (30.11.2026, tested SHA `bc281fe`):** exact 128MiB SHA/+1 HTTP413 and SQL no-mutation PASS. Real PG integration 5/5 PASS incl malformed BLOB HTTP503, ENOSPC HTTP507, no full-BYTEA download. HTTP GET 1.897s (67.48MiB/s), Uvicorn peak WS reduced from **1115.27MiB to 365.26MiB** (−750.01MiB, −67.25%). SILO live 6/6 PASS; backend **296 passed / 22 skipped**. Single-client resource gate accepted on Windows 24 logical CPUs; parallel 128MiB, 4vCPU/8GiB/SSD, full 3-provider Qt/React E2E and Stage3-I still OPEN. GitHub Actions off.

> Stage3-H Windows PG/SILO 128MiB functional NFR-05 PASS on SHA 106c9c8 (296 passed/21 skipped); PG GET peak WS 1115.27MiB vs SILO 341.24MiB. New bounded PostgreSQL BYTEA chunk/spool reader and one real PG integration test committed AFTER this observation, not Windows-tested. PG original GET resource gate OPEN pending repeated 128MiB RSS/CPU/latency. Multi-client, real 128MiB TCP faults, standardized hardware, GUI 3-provider E2E and Stage3-I remain OPEN. Actions disabled.

> **Stage3-H NFR-05 PG17/SILO code ready, NOT RUN Windows (30.11.2026):** new disposable PostgreSQL17 4MiB/explicit 128MiB runner with exact +1 HTTP413, SHA/GET, direct table/audit counts stable on rejection and separate injected transaction rollback; new SILO 4MiB/128MiB runner verifies independent WebP and unchanged S3 object counts on 413, plus separate live S3 transport-client failure/recovery tests (2 new, injected EndpointConnectionError, NOT actual TCP outage). New dedicated units 5 PG+3 S3, full backend expected 296 pass/21 skip **only if tested**. Previous NFR-04 PostgreSQL/S3 1000 Asset Windows PASS remains valid. Still OPEN: actual Windows 128MiB measurements/acceptance, real network outage at large-object PUT/GET, large concurrent loads, standardised 4vCPU/8GiB, 3-provider React/Qt E2E and 3-I matrix. No GitHub Actions, `master` unchanged.

> **Stage3-H PG17+SILO NFR-04 1000-Asset Windows PASS (30.11.2026):** SHA `5a82374`; PostgreSQL17 1000 unique genuine ~1MiB PNGs, 50/page, 30 samples, p50 **18.299ms**, p95 **20.329ms**, peak uvicorn WS **105.58MiB**, DB **1065.09MiB**; real SILO/S3 same 1000 Assets, p50 **12.746ms**, p95 **13.956ms**, peak uvicorn WS **97.50MiB**, data footprint **1074.95MiB**. Both 5-Asset smokes PASS; provider runner 8/8 PASS, backend **287 passed / 19 skipped**. NFR-04 2s p95 on observed Windows host ACCEPTED for all three providers with prior SQLite evidence; constrained 4vCPU/8GiB/SSD, PG/S3 NFR-05 128MiB, provider fault/recovery and Stage3-I **OPEN**. Separately course own theme approval by instructor confirmed by project owner, theme portion of 2.8-E CLOSED; public Git/LMS remain open. No Actions.

> **Stage3-H PostgreSQL/SILO NFR-04 Windows gate (30.11.2026):** at SHA `4b11c6b` 6 provider unit PASS and backend 285 passed/19 skipped, but *four* PG17/S3 smokes and full loads **NEVER STARTED** due to wrong script name in two .cmd files. Fixed commands to call `run_stage3_h_provider_load.py`, added existence guard and 2 parametrized regression tests; **NOT YET RUN Windows**. Expected 8 provider runner PASS, backend 287 pass/19 skipped if successful. 1000-Asset/p95 PG17/SILO remains OPEN; previous functional parity stays accepted. No Actions.

> **Stage3-H provider NFR-04 load test code committed, NOT RUN Windows (30.11.2026):** shared genuine PNG workload reused for disposable PostgreSQL17 and real SILO; five warmups, >=30 measured first-page 50-Asset requests, 1000 unique Assets and full pagination, 2 original/preview checks, first-page p95≤2s, actual uvicorn CPU/RSS and one-shot Docker container metrics/footprint. Default 5-Asset smoke; full opt-in `--full`. Six unit safety tests, expected full backend 285 PASS/19 skip only if Windows green. Previous 4-provider REST functional parity passed, Git HTTPS auth on `prodis` repaired; performance tests and 128MiB NFR-05 PG/S3 not accepted yet. Actions off. See `docs/testing_guide.md`.

> **Stage3 provider parity accepted, Windows 30.11.2026:** tested SHA `dbb3641`, SQLite/fake S3 **2/2**, temporary real PostgreSQL 17 Asset **4/4**, isolated SILO runner **4/4**, real SILO Asset **4/4** all PASS. Real S3 restart/replay/integrity negative and REST parity included. Parent parity script overall final marker not shown in copied log; don't invent it. These are functional sub-gates, not PG/SILO 1000-Asset NFRs. GitHub plugin confirms **private repo exists**, with authenticated account `VorotilovRoman` having pull/push; `prodis` HTTPS `Repository not found` relates to *local* Git access/configuration and is not repository nonexistence. Stage3-H PG/S3 load and Stage3-I remain OPEN. Actions disabled.

> **Stage3-H latest accepted Windows TCP tests (30.11.2026, SHA `ec7d3ed`):** 4/4 unit, 4MiB real client TCP-close + 4 parallel GET SHA/recovery PASS (3 closes, peak 111.12MiB), 16MiB opt-in 8 concurrent clients + 6 closes/recovery PASS (peak 156.25MiB). Full backend 279 passed/19 skipped. A *later repeated smoke invocation* was cut off at startup in supplied text; its outcome is unknown, so do not label a hang or a third PASS. Stage 3-H SQLite fault/live-client/concurrency sub-gate accepted on observed Windows host; true server ASGI cancellation, anonymous handles, 128MiB concurrent transfers and 4vCPU/8GiB requirement not proven. Next: disposable real PostgreSQL17 + SILO functional parity via existing `scripts/test_stage3_parity.cmd`; this is NOT 1000-Asset load certification. PG/S3 NFR load, faults and Stage3-I remain OPEN.

> **Stage 3-H SQLite latest Windows acceptance (30.11.2026):** user-provided Windows log at SHA `49957165` confirms **16/16 Asset API**, **5/5** large-upload runner units, 4MiB HTTP smoke, **275 backend passed / 19 skipped**. SQLite ENOSPC-spool 507 fault mapping and four parallel verified original readers now accepted on this host; **the 128MiB test was not repeated in this log**. New isolated real-TCP abort/parallel-HTTP GET runner (4MiB/4 clients smoke, opt-in 16MiB/8 clients, four unit tests) committed **NOT RUN Windows**. This is a client network test, not definitive ASGI cancellation/anonymous handle leak evidence. PG17/S3, 128MiB concurrent load and Stage3-I remain OPEN. See acceptance.md.

> **Stage 3-H Windows verification 30.11.2026:** exact `b5ea67f`, 13/13 verified SQLite Asset API tests including three simulated cancellation/cleanup cases, full backend **272 passed/19 skipped**, 4MiB/128MiB TIFF SHA/limit checks PASS, actual uvicorn peak Working Set **470.21MiB** after POST and GET (GET no additional process historical peak). Next safety code: SQLite temp disk-full **507 TEMP_STORAGE_FULL** and failed spool I/O cleanup plus 4-thread parallel same-Asset verified BLOB reader tests, **NOT RUN Windows**, expected 16 asset API tests/275 backend passed if green. Real TCP aborted download, multi-client HTTP concurrency and PG17/S3 remain open; Stage 3-H and 3-I not fully accepted. See `docs/acceptance.md`.

> **Stage 3-H Windows GET improvement verified (30.11.2026):** SHA `40ff648` SQLite API 10 PASS, large smoke/full boundary PASS, backend 269 PASS/19 skipped. Verified `blobopen`+temp-spool GET kept 128MiB process peak **470.72MiB** after POST and GET, vs legacy GET **599.82MiB**, saving **129.10MiB (~21.5%)** in lifetime high-water; GET added 0 to previous high-water (not zero allocations). Additional verified-stream ASGI cancellation/temporary-spool cleanup tests added (**NOT RUN Windows**, expected 3 new test cases). Stage 3-H real disconnect/parallelism, PG17/S3, security/fault, constrained hardware, Stage 3-I still OPEN. See `docs/acceptance.md`.

> **Stage 3-H latest status, 30.11.2026:** on Windows SHA `30da85b` EXIF/preview 27 PASS and backend 266 passed/19 skipped (previous red suite resolved). SQLite 128MiB POST and boundary accepted previously. New **SQLite-only, SHA-verified incremental BLOB spool + HTTP streaming GET** coded with three corruption/equality tests, but **NOT RUN Windows**; no memory improvement claimed yet. A separate peak-RSS snapshot directly before GET now distinguishes it from the preceding rejected +1-byte POST. PG17/S3 original retrieval remains legacy and whole Stage3-H faults/security/3-I OPEN. See acceptance.md.

> **Stage 3-H Windows large TIFF profiling (30.11.2026, tested `16f1366`):** all 4/16/64/128MiB per-size upload+SHA/+1 byte boundary checks PASS; optimized 128MiB POST peak **470.49MiB vs 596.98MiB** before (−126.49MiB/−21.2%); after full GET lifetime peak **599.82MiB** — SQL read_original remains memory-heavy. **Current Windows regression RED**: `test_image_inspection` 26 passed/1 failed, backend 265 passed/1 failed/19 skipped. Failure is bad test isolation: shared PIL EXIF function monkeypatched and first full-image call asserted instead of app's 128×43 call. Test spy scope fixed in new `stage3` commit **NOT RUN Windows**. NFR-05 upload boundary accepted for observed SQLite host; regression recheck, bounded GET, PG/S3, 3-H faults/security and Stage3-I remain open.

> **Stage3-H NFR-05 Windows accepted at `31cf89c` (30.11.2026):** new 4MiB smoke 5 unit PASS + size+1 413 PASS; full 128MiB TIFF 201/+1 413, SHA, one catalog Asset PASS; backend 263 PASS/19 skipped. RSS peak 4MiB **109.64MiB** (+28.10), 128MiB **596.98MiB** (+515.40), after GET peak 599.53MiB. NFR-05 **file-size and integrity boundary** accepted on observed host, backend bounded-memory claim **not accepted**. New large RGB thumbnail downsample-before-EXIF optimization and 64MiB opt-in profiler committed, **NOT RUN Windows**. PG/S3 performance, memory tuning, fault/security, 3-G live Qt and 3-I still OPEN. See acceptance.md.

> **Stage 3-H latest Windows result (30.11.2026):** on `125a54ef` full SQLite NFR-05 **128MiB TIFF integrity/cap PASS** (201, +1 byte=413, SHA unchanged, 1 catalog Asset), RSS peak **597.11/600.13MiB** after upload/download; backend 262 passed/19 skipped. 4MiB smoke **FAILED due to runner erroneously expecting 413 despite unchanged default backend 128MiB cap**. Fixed on `stage3` by configuring isolated limit per test, adding exact-cap HTTP regression and baseline-to-peak memory reporting (**new code NOT RUN Windows**). This confirms file-size boundary, not bounded-RAM streaming; SQL repository still reads full BLOB into memory. 3-H memory optimization, PostgreSQL17/S3, security/fault and Stage3-I OPEN.

> **Stage 3-H Windows result, 30.11.2026:** 10 dedicated unit tests and SQLite 1000/1000 actual Asset NFR-04 gate PASS (p95=16.845ms/30 first-page samples, ≤2s). Fixed Windows PID measurement validated: **real uvicorn process 102.82MiB peak WS, 96.92MiB final WS, 24.344s CPU during 49.442s**, 1018.16MiB SQLite. Backend regression 258 passed/19 skipped. This settles the former "4.18MiB / zero CPU" monitoring bug. Next NFR-05 boundary + resource probe prepared (new isolated 4MiB smoke and opt-in exact 128MiB TIFF, streaming POST/GET, size+1 rejection, SHA) **NOT RUN Windows**. NFR-05 file cap 128MiB is not a numerical 128MiB RSS cap. Stage3-H full, PG/S3 and Stage3-I remain OPEN. Details in `docs/acceptance.md`.

> **Latest Stage3-H note (30.11.2026):** Windows `6122aace` full 1000-Asset SQLite NFR-04 first-page load PASS: 30 queries p95=13.442ms (<2000ms), complete pages, 8 runner tests PASS, backend 256 passed/19 skipped, SQLite file size 1018.16MiB. Windows `peak_working_set_mib=4.18` and `cpu_seconds_during_load=0` are **INVALID** resource evidence: old runner measured virtualenv launcher rather than real backend PID. New `stage3` commit bypasses Windows launcher using CPython-compatible `__PYVENV_LAUNCHER__` and adds two verification tests (**NOT RUN Windows**). NFR-04 SQLite timing accepted, CPU/RSS/128MiB gate, PG17/S3, security and 3-I OPEN. See acceptance.md.

> **Current Stage 3-H result, 30.11.2026:** on local `0286afc5` Windows runner six unit tests passed; 5/20 Asset smoke passed; **SQLite 1000/1000 real PNG Asset NFR-04 first-page load PASS**, 5 warmups, 30 samples, p50=12.601ms, p95=13.980ms (requirement ≤2000ms), max=14.020ms. Earlier full-load network FAIL superseded by a successful rerun, but its root cause remains unknown. **Sub-gate closed only for measured SQLite host**; no 4vCPU/8GiB attestation. New resource instrumenting CPU/peak RSS/SQLite footprint committed, NOT RUN Windows. 3-H PostgreSQL/S3 load, 128MiB RSS, faults/security and 3-I are still OPEN. See `docs/acceptance.md`.

> **Stage 3-H Windows diagnostic update (30.11.2026):** 5-Asset SQLite smoke accepted (p95=13.188ms on 5 samples), 1000-Asset full load **FAILED before 100 uploaded**, backend regression 252 passed/19 skipped. The opaque network exception was not enough to identify the cause; `stage3` diagnostic patch now reports failing upload number, phase, OS error type and backend log tail (NOT RUN Windows). NFR-04 / 3-H **OPEN** pending successful full benchmark. `docs/acceptance.md` contains the exact evidence.

> **Stage 3 status addendum (30.11.2026):** 3-G PySide6 local Windows gate accepted from supplied log (4 HTTP, 4 Qt, 28 full desktop tests, backend 248 passed/19 skipped); live 3-provider Qt integration remains open. 3-H first SQLite load/latency runner committed, **NOT RUN Windows**; `scripts/test_stage3_h_load.cmd` (5-Asset smoke) or explicit `scripts/test_stage3_h_load.cmd --full` (1000+ genuine PNG uploads and 30+ p95 samples). NFR-04 whole stage remains OPEN. See `docs/stage3_implementation_plan.md` and `docs/acceptance.md`.

# Дорожная карта Image Dataset Manager — учебная сдача и расширенный MVP

**Редакция:** 3.3 (30.11.2026). Stage 3-F React ACCEPTED Windows: 10 runner tests, 1 Chromium E2E PASS, SQLite cleanup retry2 success, backend 248 passed/19 skipped twice; 32 image unit PASS. Stage 3-G PySide6 standalone gallery added with streaming API, viewer and 8 tests, NOT RUN Windows. prodis git pull repository not found (credentials/access issue open). 3-H/3-I and 2.8-C/D/E/F open; master unchanged.

**Документ-источник:** [ТЗ v1.1](TZ_Image_Dataset_Manager_v1.0.md) · **Проверка требований:** [course_requirements.md](course_requirements.md)

**Правило:** считать задачу выполненной только при наличии кода, автоматического теста, результата прогона и документации; пустая таблица или UI-заглушка не являются реализацией.

## 0. Решение по соответствию итоговому заданию (актуально)

- Итоговый проект **не требует** обязательной загрузки изображений, PySide6, разметки, YOLO или S3: учебная минимальная демонстрация основана на **уже реализованном React + FastAPI + PostgreSQL каталоге Domain/Project/Class**. Эти расширения остаются частью собственного ТЗ и не удаляются.
- Обязательное до сдачи: подтвердить воспроизводимость окружения, отсутствие N+1, зелёный CI для `push` и `pull_request`, открыть Git публично после аудита истории. **Собственная тема Image Dataset Manager уже согласована с преподавателем и подтверждена владельцем проекта (30.11.2026).** Для цели **10/10** — автоматический CD после CI.
- **Иерархия:** нормативное итоговое задание выше приоритетом, чем первоначальный план; лекции — обоснование методов, не шаблон файла/класса. Никаких откатов от SQLAlchemy Core/Repository, FastAPI, React, PySide6 или SQL/S3-паритета ради буквального повторения учебных примеров.
- Полная актуальная оценка требований: [course_requirements.md](course_requirements.md); сравнение с лекциями: [lecture_alignment.md](lecture_alignment.md).
- **Приёмка/изменения:** Stage 1/2 Windows PASS на `c088404`; **после исправления зависимостей `59a8548` обе полные матрицы и отдельный backend повторно прошли в изолированной `.venv` без прежних предупреждений; 2.8-A CLOSED**. CI остаётся открытым в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3).

## 1. Приоритеты и две контрольные точки

- **Учебный результат:** полноценное веб-приложение React + FastAPI + постоянная PostgreSQL, ресурсный REST CRUD, 2+ обоснованных индекса, ограничения, версия миграций, пагинация без N+1, seed, CI с линтером, README; для 10/10 — CD с публикацией релиза/деплоем. Этот пакет должен быть выпущен **до** необязательных для курса функций разметки/экспорта. Собственная тема согласована с преподавателем; подтверждение владельца получено 30.11.2026.
- **Расширенный MVP:** все исходные функции менеджера датасетов: полноценное единообразие SQL/S3, многометочная разметка, bbox-ревизии, версии датасетов, Train/Val/Test, YOLO Detect ZIP, межхранилищный перенос.

**PostgreSQL** — эталонный постоянный backend для учебной демонстрации и CI. **SQLite** — локальные эксперименты/тесты, **S3/SILO** — независимый специализированный режим как дополнительное преимущество; реализованные публичные прикладные маршруты должны иметь единый контракт в двух архитектурных режимах, а незавершённые возможности не объявляются готовыми. Для S3 нет многозаписных ACID-транзакций: поэтапная запись и компенсации документируются/тестируются.

## 2. Историческая точка старта (18.11.2026; не текущий статус `master`)

| Область | По коду в `master` на 18.11.2026 | Доказательство |
|---|---|---|
| FastAPI, React, PySide6 | Инфраструктура и диагностика готовы | Скрипты, приложение и E2E |
| SQL(SQLite/PG), S3/SILO | Инициализация, self-test, автономность | Полные Windows-матрицы и Actions |
| CI | Этап 1.1 принят: все 4 jobs GitHub Actions на `cbafa69` зелёные; Ruff и проверка чистой PostgreSQL включены; CD ещё нет | `.github/workflows/stage1.yml` |
| API | Только health, storage status, storage self-test | `backend/app/api/v1/system.py` |
| Модель SQL | 16 предметных таблиц + 2 проверочные, индексы и часть ограничений | `backend/app/storage/sql/models.py` |
| Миграции | `0001_initial` заморожена как явные Alembic DDL; `0002` для каталога — только при изменении схемы | `backend/migrations/versions/0001_initial_schema.py` |
| Прикладные функции | Domain/Project/Class REST CRUD, seed и оба предметных GUI приняты в feature-ветке; каталог изображений, аннотации, публикация и экспорт впереди | `backend/app/api/v1/catalog.py`, `seed_service.py`, [протокол 2.4](stage2_implementation_plan.md) |
| Git/README | README уже содержит CI-бейдж и краткую модель данных; репозиторий пока private | GitHub и README |

Прошедшие инфраструктурные тесты не доказывают выполнение бизнес-требований. Точное учебное соответствие: [course_requirements.md](course_requirements.md).

## 3. План поставки и критерии перехода

| Этап | Приоритет | Результат | Блокирует |
|---|---|---|---|
| **1.1. Закрепление инфраструктуры** | ✅ ПРИНЯТО | Явная миграция `0001`, Ruff, PostgreSQL CI и полная Windows-матрица; merge `cbafa69` | Выполнено, базис этапа 2 |
| **2. REST + проекты** | ✅ ACCEPTED (Windows, 29.11.2026), MERGED | Domain/Project/Class CRUD, SQL/S3, `0002`, seed, React/PySide6, ETag/412, E2E 3/3 | Историческая приёмка на `c0884047`; обязательные коррекции вынесены в 2.8 |
| **2.8. Коррекции учебного соответствия** | **P0 сейчас** | ✅ **2.8-A** Windows dependency repair; ✅ **2.8-B** SQLite/PG statement-count (1/20/100, 2/2/3 SQL) | Далее 2.8-C locks/constraints, 2.8-D CI, 2.8-E публичный Git/LMS (тема уже согласована ✅) и 2.8-F CD |
| **3. Изображения и каталог** | **IN PROGRESS (`stage3`), не принято** | [Этапы 3-A…3-I](stage3_implementation_plan.md): JPEG/PNG/TIFF/WebP, SHA dedup, SQL/S3 BLOB, 16-bit preview, M:N, галерея React/PySide6, 1000+ объектов, p95 | Приёмка только по реальной FULL-матрице SQLite/PostgreSQL/S3 и журналу; не блокирует сохранение открытого 2.8 |
| **3.5. Учебный release gate** | **P0 для курса** | CI тестов+линтера на чистой PG, README+badge, публичный Git, CD | Сдачу на 9–10 |
| **4. Разметка** | P1 | Multi-label, bbox, неизменяемые ревизии | Полный MVP |
| **5. Датасеты** | P1 | Split, версии, публикация, статистика | Полный MVP |
| **6. Экспорт и перенос** | P1 | YOLO ZIP, SQL↔S3, SQL↔PG, целостность | Полный MVP |
| **7–8. Расширения/ML** | P2 | OBB/Segment/COCO и ML-модули | Не требуется для учебной сдачи |

### Этап 1.1 — принято 19.11.2026

**1.1-A — Миграционная история.** Заменить зависимость начальной ревизии от `metadata.create_all()` исторически неизменяемыми Alembic DDL-операциями, не меняя уже созданные таблицы. Проверить на новых SQLite и PostgreSQL совпадение с текущей схемой; отдельно проверить обновление существующих БД. Оставить `revision='0001_initial'`; в дальнейшем при новых столбцах писать 0002, 0003, …, а не редактировать 0001. Изменение старого файла допустимо здесь как одноразовое фиксирование эквивалентной базовой схемы **до** следующих миграций; после приёмки исторические файлы не менять.

**1.1-B — CI.** Добавить в `unit` workflow обязательный `python -m ruff check backend scripts frontend_2` с проектной конфигурацией исключений только по обоснованным правилам; прогнать и исправить замечания. В отдельном CI тесте развернуть чистую PostgreSQL из последовательности миграций, сравнить ограничения/индексы и выполнить откат составной операции. Сохранить существующие интеграционные Compose-профили SQLite/PG/S3.

**1.1-C — Поставка.** Сохранить уже добавленные CI-бейдж README и раздел «Хранилище и модель данных» (5–10 строк), SQL-запросы для 2+ индексов, ссылку на эту дорожную карту; уточнить `venv/` в `.gitignore`; зафиксировать/записать воспроизводимые версии зависимостей; проверить отсутствие секретов в истории. Режим `private` допустим при разработке, но несовместим с финальной сдачей.

**Факт PASS 1.1:** PR № 1 слит в `master` (`cbafa69`), все четыре CI jobs зелёные; Windows: backend 48 passed / 1 skipped, PySide6 12 passed, SQLite/PostgreSQL/S3 Compose + React/Playwright + Qt GUI PASS. Ruff (`E4,E7,E9,F`), чистая PostgreSQL и аудит истории Git запускались в CI. Наличие зафиксированной схемы не означает готовность CRUD/seed.

**Приёмка 2.6 (22.11.2026): ✅ PASS.** Полная Windows-матрица PySide6 CRUD: backend 105 passed / 8 skipped, PySide6 20/20, SQLite/PostgreSQL 17/S3/SILO Compose 3/3, React Playwright 9/9 и реальный Qt CRUD 3/3; проверены If-Match 412, 409 для связанного Domain, soft-delete, archive, seed и restart. [GitHub Actions — 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45031980072). **Дальше:** только 2.7 — итоговая приёмка всего этапа 2, ревизия diff и PR № 2. `master` не изменён.

**Приёмка 2.5 (22.11.2026): ✅ PASS.** React CRUD Domain/Project/Class принят в feature-ветке: Windows backend 105 passed / 8 skipped, Qt 12/12, SQLite/PostgreSQL/S3 Compose 3/3, Playwright 9/9 (3 теста в каждом профиле), server-side pagination/search, ETag 412, 409, soft-delete/archive и очистка данных; [GitHub Actions 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45026607179). **Дальше:** 2.6 PySide6 CRUD → 2.7 итоговая приёмка. PR Draft, `master` без изменений.

**Приёмка 2.4 (22.11.2026): ✅ PASS.** Seed и CLI прошли полную одноразовую матрицу SQLite/PostgreSQL/S3: 105 backend passed / 8 skipped, 12 PySide6, три Compose и три Playwright PASS; первый apply 3/10/30, повторный 0, foreign-conflict, audit, REST и перезапуск PASS. [CI 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44961255471). Следующий подэтап — 2.5 React CRUD (код и Playwright E2E реализованы, ожидаются CI/Windows PASS); затем 2.6 PySide6 и 2.7 итоговая приёмка. `master` не изменён.

**Приёмка 2.3 (21.11.2026): ✅ PASS.** REST-каталог из 15 маршрутов проверен одним контрактом на SQLite, PostgreSQL и S3/SILO. Windows: REST 4 passed / 1 skipped, backend 94 passed / 7 skipped, PySide6 12/12, три Compose-профиля и три Playwright PASS, сохранность S3 после пересоздания backend PASS. [GitHub Actions 4/4 Success](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44637940328), выделенный PostgreSQL REST-шаг — 5 passed. Принят только подэтап 2.3; далее 2.4 seed, 2.5 React, 2.6 PySide6 и 2.7 итоговая приёмка.

**Приёмка 2.2 (20.11.2026): ✅ PASS.** 13/13 S3-тестов; Windows backend 89 passed / 6 skipped, PySide6 12/12, SQLite/PostgreSQL/S3 Docker Compose 3/3 и Playwright 3/3; реальный SILO REST для Domain/Project/Class, ETag, пагинация и сохранность после пересоздания FastAPI — PASS. Последний кодовый коммит `8e3c042`: [GitHub Actions 4/4 Success](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44558333836). Принят только подэтап 2.2 в feature-ветке; `master` не изменён. One-writer и не-ACID S3 ограничения остаются обязательными.

### Этап 2 — исторический протокол разработки (завершён и объединён в `master`)

**Нормативный детальный план и текущие статусы:** [stage2_implementation_plan.md](stage2_implementation_plan.md), подэтапы 2.0–2.7. Базовая ветка `master` @ `cbafa69`, рабочая ветка `feature/stage2-catalog-crud`. **Факт на ветке:** DTO, `0002`, SQL CRUD и автономный S3/SILO CRUD с журналом восстановления и одним REST API реализованы, добавлены S3-контрактные и SILO live-тесты; **факт:** Windows-приёмка S3 PASS 20.11.2026; **факт:** 2.4 seed принят 22.11.2026 на Windows и CI; **факт:** 2.5 React CRUD и 2.6 PySide6 CRUD приняты 22.11.2026; **дальше:** 2.7 полная приёмка. Частичный API не объявлять принятым.

**Приёмка 2.1 (19.11.2026): ✅ PASS.** SQLite/SQL-контракты, реальный PostgreSQL CRUD, миграция заполненной `0001→0002`, конкурентный PATCH (412), rollback, индексы и EXPLAIN; CI на `c37edd8` — 4/4 Success; Windows — 76 passed / 6 skipped, 12 Qt tests, три Compose-профиля и три Playwright PASS. Зафиксировано **только** в рабочей ветке, `master` не изменён. Подэтап 2.3 также принят 21.11.2026; весь этап 2 ещё не принят.

**API минимум:** CRUD проектов `GET/POST/PATCH/DELETE`, связанные REST-операции доменов и классов, списки `items/total/limit/offset`; 200/201/204/401/404/409/422 и оптимистическая конкурентность с `ETag`/`If-Match` (412/428). Мягкое удаление Project, архивирование Class, запрет удаления занятой Domain. Точные поля и таблица из 15 маршрутов — в [плане этапа 2](stage2_implementation_plan.md).

**Проверки:** сохранность после перезапуска, FK/NOT NULL/UNIQUE/CHECK, транзакционный rollback, конкурирующие PATCH, отсутствие SQL в S3, N+1/пагинация, независимый seed с `--dry-run` и `--apply`. При изменении модели — новая ревизия `0002`, без правки `0001`; React и PySide6 выполняют реальный CRUD через общий API. Детальная матрица PASS/FAIL — [stage2_implementation_plan.md](stage2_implementation_plan.md).

### Этап 2.8 — текущие обязательные изменения к завершённым этапам

**Разделение статусов:** архитектура и бизнес-функции Stage 1/2 приняты по Windows; 2.8-A и 2.8-B тоже подтверждены отдельными Windows-журналами. **Не закрыты** точная воспроизводимость зависимостей (2.8-C), итоговый CI (2.8-D), публичный Git и LMS (часть 2.8-E), CD (2.8-F). **Согласование темы (2.8-E) выполнено и подтверждено.** Эти пункты **нельзя** выдавать за новые функции Stage 3.

1. **2.8-A, среда тестов — ✅ CLOSED / ACCEPTED (Windows, 29.11.2026).** После коммита `59a8548` проведено восстановление полного набора backend/PySide6 в локальной `.venv`: `No broken requirements found.` (pip check), `DEPENDENCIES PASS` (AnyIO 4.16.0/httpx2 2.16.2), отдельный backend 140/8. Повторены Stage 1 FULL MATRIX и Stage 2.4/2.6 FULL MATRIX на SQLite/PostgreSQL/S3, Qt 20/20, Playwright 9/9 **для каждой матрицы**. Предупреждений AnyIO/Starlette нет. Исторический сбой `pygments` закрыт; 21 сообщение Qt offscreen `propagateSizeHints()` не блокирует тесты. См. [acceptance.md](acceptance.md).
2. **2.8-B, инструментальный SQL statement budget — ✅ CLOSED / ACCEPTED (Windows, 29.11.2026).** SQLAlchemy `before_cursor_execute` измеряет каждый запрос в рамках вызова списка и снимает listener в `finally`. Фактические SQLite **3/3 PASS**, PostgreSQL 17 **3/3 PASS** (по `-k` ещё 6 unrelated deselected); backend **143 passed / 11 skipped**. При 1, 20, 100 записях и лимитах 1/20/100: Domain **2 SQL**, Project **2 SQL**, Class **3 SQL** независимо от числа записей; проверены `total`, `limit`, `offset`, фильтрация, архив/soft-delete, устойчивый порядок при равной дате. PG-тесты использовали одноразовый контейнер и временные схемы, контейнер остановлен. **Область доказательства — SQL repo-методы**, не полный HTTP performance benchmark. Исходный SQL-код и миграции менять не потребовалось. Подробности в [acceptance.md](acceptance.md).
3. **2.8-C, воспроизводимые сборки (P1).** Добавить проверяемый lock/constraints файл для Python dev/CI и фиксацию Node/npm lock; проверять на чистом venv. Указанные сейчас диапазоны версий удовлетворяют формальному наличию версий, но не гарантируют идентичное окружение.
4. **2.8-D, готовность учебной сдачи (P0).** GitHub Actions `push`/`pull_request`, линтер, чистая PostgreSQL того же типа, что демонстрационная, seed, реальные API-тесты; Issue № 3 пока отложен. Не менять статус на PASS без реального зелёного run.
5. **2.8-E (P0).** ✅ Согласование собственной темы с преподавателем подтверждено владельцем 30.11.2026. ☐ Аудит истории перед публикацией, открытие репозитория как public и LMS-ссылка — отдельные действия владельца.
6. **2.8-F, CD для 10/10 (P0 release).** Только после CI настроить сборку и публикацию версионированного релиз-артефакта по изменению `master` (или полноценный деплой); обеспечить инструкцию `alembic upgrade head` при установке ZIP либо автоматическое применение схемы после деплоя, минимальные permissions, GitHub Secrets.

**Выход 2.8:** новые локальные логи, тест N+1, без прежних двух предупреждений, подготовленный CI/CD и актуальный чек-лист требований. Выполненные подпункты отмечать только по доказательству, а не по наличию скрипта.

### Этап 3 — Asset-каталог и два GUI: IN PROGRESS (`stage3`)

**Подробный нормативный документ:** [stage3_implementation_plan.md](stage3_implementation_plan.md). Он содержит трассировку FR-003/010–016 и NFR, схему SQL/S3 без гибридного режима, миграционную стратегию, плановые REST-маршруты, payload/error/повторную загрузку, полный pipeline SHA-256/превью и безопасность, таблицы тестов, фактические гейты, три провайдера и условия итоговой приёмки.

**Схема работ (отдельно от учебного этапа 3.5):** 3-A — анализ/контракт/fixtures; 3-B — валидация и upload service; 3-C — SQL original/preview; 3-D — автономный S3 и M:N связи; 3-E — API каталога и 1000 Asset; 3-F — React; 3-G — PySide6 и диагностика; 3-H — нагрузка/ошибки/безопасность; 3-I — полная Windows acceptance.

**Рабочий прогресс в `stage3` (на 01.12.2026, HEAD до документационных правок `2f109b7`):** Asset REST на SQLite/PostgreSQL17/SILO-S3 принят отдельными Windows-проверками; React Chromium gallery E2E на всех трёх провайдерах **PASS** (`cf95c08`, 30.11). PySide6 на проверенном `bfc13b6`: HTTP-клиент **4/4**, локальные Qt gallery-тесты **4/4**, весь desktop **28/28**, backend **308 passed / 22 skipped**; однако live Qt SQLite E2E завершился **HTTP 422** при пустом `mime_type=`. Исправление и контрактные тесты закоммичены (`4c938d0`, `7560b4b`), документированы (`2f109b7`), но **новый Windows E2E ещё не выполнен**. Прогноз на следующую регрессию — Qt runner 9/9, desktop 29/29 и backend 310 passed / 22 skipped, не фактический PASS. PostgreSQL/SILO live Qt не запускались. В 3-H приняты отдельные NFR-05 проверки 128 МиБ и оптимизированного PostgreSQL verified GET, но нагрузка на целевой конфигурации 4 vCPU/8 GiB, параллельные передачи, глубокие fault-injection и полный 3-I остаются **OPEN**. GitHub Actions по решению владельца не запускать; `master` не менялся.

**Не начинать с GUI-заглушек.** Первые шаги — единый domain/ports, безопасная обработка изображений, контрактные тесты, рабочая бинарная функциональность и хранилища. Только затем два интерфейса. Оригинал неизменяем; preview отдельно; дедуп глобальный; удаление связи не удаляет общий blob. Таблицы Asset уже присутствуют в замороженной миграции 0001: не создавать их заново и не редактировать 0001/0002. Новая 0003 допустима **только** для обоснованных добавочных полей/ревизий и проходит clean/upgrade PostgreSQL. Сохраняется S3 single-writer и восстановление после сбоя.

**Контроль:** ≥20 разных валидных примеров (включая 16-bit TIFF); 1000 реально загруженных Asset, 1–10 МиБ на нагрузочном профиле; p95 ≤2 с для первой страницы 50 на 4 vCPU/8 ГБ/SSD после прогрева; корректные MIME/413/415/422, отсутствующие links, отказ/повтор, restart, query-count/EXPLAIN, Playwright и Qt по 3 профилям. Реальные метрики нельзя заменять предположениями. Stage 3 не утверждается как ACCEPTED до кода, тестов, полного журнала и SHA.

**Открытые требования 2.8 (не переносить на Stage 3):** 2.8-C Python/Node dependency locks и чистая сборка — OPEN/P1; 2.8-D итоговый GitHub Actions — DEFERRED/[Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3); 2.8-E тема с преподавателем — ✅ CLOSED (подтверждено владельцем 30.11.2026); публичный Git и LMS — OPEN/external; 2.8-F CD — OPEN для 10/10; дополнительные проверки исторических SQL constraints — по необходимости. Закрыты только 2.8-A и 2.8-B (по Windows).

### Этап 3.5 — формальная сдача курса (9/10 и 10/10; может быть закрыта до завершения Stage 3)

**9/10:** все пункты чек-листа курса отмечены «подтверждено»; CI по `push` и `pull_request` включает установку зависимостей, lint, миграцию **чистой PostgreSQL** и тесты прикладного API. README включает команду seed, 5–10 строк о модели, индексы и статус. Репозиторий открыт после аудита истории и тема подтверждена преподавателем.

**10/10:** после успешного CI при push/merge `master` CD автоматически **публикует версионированный GitHub Release ZIP** (или деплоит приложение). Одного ручного ZIP и одной лишь загрузки логов Actions недостаточно. Для варианта «деплой» миграции выполняются после развёртывания; для «релиз-артефакт» README явно описывает команду применения миграций при установке. Секреты/токены/CD credentials — только защищённые переменные GitHub Actions.

### Этапы 4–6 — завершение расширенного MVP

Этап 4 — классы изображений, bbox, multi-label, наборы и неизменяемые ревизии (409/422). Этап 5 — состав датасета, воспроизводимый split, публикация и статистика. Этап 6 — YOLO Detect ZIP с manifest, проверка целостности и миграция SQLite↔PostgreSQL↔S3. Все функции по мере реализации обязаны проходить одну и ту же контрактную матрицу SQL/S3 и E2E обоих клиентов.

## 4. Согласованные API и правила из лекций

Лекции МТУСИ: занятие 7, стр. 21–22 и 32 — абстракция Storage/полиморфизм и композиция; занятие 8, стр. 7/9 и 23–26/29 — модули, однонаправленные зависимости, REST, HTTP статусы и таймауты; «Базы данных SQL, SQLAlchemy, миграции», стр. 7/12/18/22/30/32–35 — ACID, ограничения, SQLAlchemy Core **или** ORM, управление соединениями, selectinload как пример N+1, исторические Alembic-миграции. В проекте не писать HTTP-сокеты/парсер вручную; использовать существующие FastAPI, `fetch`, Python HTTP-клиент и единый REST-контракт. Диагностика `POST /storage/self-test` — служебный action-endpoint, не CRUD. SQLAlchemy Core и `engine.begin()` соответствуют принципу транзакций, не требуют искусственной миграции на ORM/Session. [Полная карта соответствия](lecture_alignment.md).

## 5. Непереговорные правила разработки

1. **Данные сохраняются:** никакого `docker compose down -v`, пересоздания рабочих volume или удаления `.env`/SQLite в установочных и тестовых скриптах. Отдельные временные Compose-профили удаляются после тестов; рабочие базы не трогать.
2. **Нет переписывания истории миграций:** после этапа 1.1 каждый шаг изменения — новая Alembic-ревизия, воспроизводимая из пустой PostgreSQL и применимая к старой БД.
3. **Нет фальшивого «реализовано»:** файлы-заглушки, таблицы и будущие кнопки помечены как будущие до появления функциональных тестов.
4. **Один REST-контракт:** SQL и S3 не имеют разного публичного поведения для завершённой функции; различия целостности и конкурентности документировать.
5. **Никаких секретов в Git:** включая историю, fixtures, `.env`, журналы CI и тестовые URL с реальными паролями. Перед открытием проекта повторить аудит.
6. **Оценка привязана к проверкам:** сохранённые логи и зелёный CI подтверждают фактические операции, но не заменяют ручную демонстрацию в браузере.

## 6. Ссылки

- [ТЗ (обновлённая редакция)](TZ_Image_Dataset_Manager_v1.0.md)
- [Матрица требований курса](course_requirements.md)
- [Критерии приёмки инфраструктуры](acceptance.md)
- [Подробный план реализации этапа 2](stage2_implementation_plan.md)
- [Подробный план реализации Stage 3 и приёмочные тесты](stage3_implementation_plan.md)
- [Статус инфраструктуры](stage1_status.md)
- [API: реализовано / запланировано](api.md)
- [Руководство создания постоянных баз](database_setup.md)
- [Гайд по запуску тестов](testing_guide.md)


**Эксплуатация локального окружения (22.11.2026):** добавлены `scripts/manage_services.cmd` для диагностики, остановки и выборочного рестарта сервисов и `scripts/reset_local_storage.cmd` для отдельной очистки подтверждённых локальных тестовых БД. Для этапа **2.7** запланирована контрольная проверка этих скриптов на Windows: не трогать чужие процессы/volumes, сохранять конфигурации, не выполнять удаления без подтверждения. См. [local_services.md](local_services.md). Эти утилиты не считаются принятыми до Windows-проверки.


### Текущий переход к этапу 3 (29.11.2026)

Этапы 2.0–2.7 **приняты по Windows и объединены с `master`** через [PR № 2](https://github.com/VorotilovRoman/Dataset_manager/pull/2); 2.8-A/B приняты отдельно. **Stage 3 находится в разработке в `stage3`**: REST Asset и оба GUI прошли предыдущую Windows 3-provider E2E матрицу, однако новый код отмены запросов требует самостоятельных проверок. Полный Stage 3-I остается OPEN. Полная Stage3-I приёмка не закрыта. GitHub Actions остаются **отложенными** ([Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3)); 2.8-C/E/F требуют отдельных действий. Учебный release gate этапа 3.5 не равен подэтапам 3-A…3-I.
