> **Stage 3 Closeout (02.12.2026): CODE / WINDOWS NOT RUN.** Реализован пакет исправлений по замечаниям заключительного аудита: единый verified stream, SQLite incremental write, S3 bounded spool/readiness, full-resolution first-frame display, принадлежности/даты/описание/целостность в обоих GUI и расширенная регрессия. Предыдущие 9/9 на 10d7f5f относятся к прежнему коду. Проверка: `scripts/test_stage3_closeout.cmd --full`. TARGET и CI/CD остаются на Stage 6.5. [Реализация и ограничения](docs/stage3_closeout.md).

> **02.12.2026 — актуальное решение:** Stage 3 development-host regression **ACCEPTED 9/9** (tested SHA 10d7f5f), функциональная аттестация с открытыми замечаниями. По решению владельца TARGET перенесён в обязательный [предрелизный этап MVP](docs/mvp_pre_release_plan.md) вместе с CI/CD; нормативные требования сохранены, TARGET NOT RUN. [Заключительный аудит и остаток работ](docs/stage3_final_audit.md). Исторические статусы ниже относятся к своим SHA, а не к текущим задачам.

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

**СЛЕДУЮЩИЙ CODE COMMITTED / WINDOWS NOT RUN:** `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — настоящий socket cut **backend↔S3** посреди 128MiB `PUT` и `GET`, 503 fail-closed, restart/recovery, 0 phantom/orphan и повторный SHA; PostgreSQL17 **8 конкурентных клиентов с одинаковым SHA**, ровно один глобальный Asset и корректные links/audits, негативная авторизация/SQL query, `EXPLAIN (ANALYZE, BUFFERS)` без искусственного требования `Index Scan`. Добавлены **19 unit tests**; backend ориентир **363 passed / 22 skipped**, не проверен на Windows. Остаются target hardware 4vCPU/8GiB/SSD и расширенные cross-transaction S3/SQL fault matrices. Старые `NOT RUN` ниже относятся к предыдущим коммитам, не к `bac3fe1`. `master` и GitHub Actions не трогать. [Актуальный план](docs/stage3_i_s3_tcp_pg_race.md).

---

## Stage 3-I — фактическая приёмка параллельных 128 МиБ (Windows, 01.12.2026)

**ACCEPTED на SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` — 12/12 SQLite SQL contracts, 17/17 S3 fault contracts, real PG17 5/5, real SILO 6/6, parallel runners 7/7 unit и 2 × 128 МиБ **на каждом из трёх хранилищ** (SHA, два независимых Asset/link, dedup, cleanup), backend **344 passed / 22 skipped**. Циклы SQLite/PG17/SILO **2,836 / 21,956 / 9,336 с**, пик RSS отдельного uvicorn **729,46 / 651,16 / 426,47 МиБ**. **Проверено на Windows-хосте с 24 логическими CPU; не аттестовано на 4 vCPU / 8 ГиБ / SSD.**

**Остаётся OPEN:** реальный TCP-обрыв между backend и SILO непосредственно при 128MiB S3 PUT/GET + restart/replay/orphan; расширенная PostgreSQL race/security/EXPLAIN матрица; ограниченная целевая аппаратная конфигурация. Новые проверки не считать PASS до запуска. Предыдущие `CODE/NOT RUN` ниже — история других SHA. `master` и GitHub Actions не менять. [Подробный план](docs/stage3_i_parallel_128.md).

---

## Актуальная приёмка и следующий крупный пакет — 01.12.2026

**ACTUAL Windows SHA `518db73ce4722df5eda49b3ef9772105c8945048`:**
`test_stage3_i_extended_matrix.cmd --full` **PASS от начала до конца**:
Docker Linux, HTTP **23/23**, PySide6 **48/48**, Qt live E2E и React Chromium E2E **по 3/3 SQLite/PG17/SILO**, реальные TCP abort/commit-reconciliation **3/3 providers**, backend **334 passed / 22 skipped**, отдельные SQLite/PG17/SILO **128 МиБ +1 байт/413 + SHA**, SQLite HTTP 16 МиБ/8 клиентов/6 TCP closes, PostgreSQL real rollback и SILO real integration fault/restart-replay. Команда выдала `STAGE 3-I EXTENDED FULL EXISTING NFR05 BOUNDARY MATRIX PASSED`. Старые FAIL и «WINDOWS NOT RUN» ниже — **история прежних SHA**, не текущая неисправность.

**NEXT CODE COMMITTED / WINDOWS NOT RUN:** `scripts/run_stage3_i_parallel_nfr.py` — два **разных** 128 МиБ TIFF отправляются одновременно и затем одновременно скачиваются на SQLite/PostgreSQL17/SILO; проверяются SHA-256, каталог, ссылки, dedup повтора, CPU/peak RSS uvicorn, disposable cleanup. Новые **10 unit guards**, общее число backend ожидается **344 passed / 22 skipped** (не измерено). Главный следующий gate — `scripts/test_stage3_i_integrity_parallel.cmd --full`: SQL/S3 fault/recovery + parallel три провайдера + backend regression, **без повторного запуска уже принятого React/PySide6**. Старый `test_stage3_i_extended_matrix.cmd --full` **не проверяет** одновременные 128 МиБ. Отдельный план: [parallel 128 МиБ и метрики](docs/stage3_i_parallel_128.md). Подтверждение именно целевой системы **4vCPU/8ГиБ/SSD**, настоящих S3 mid-transfer outages при 128 МиБ и полной SQL race/security matrix остаётся **OPEN**. Нельзя переносить PASS с прошлой версии на новые скрипты. `master` и GitHub Actions без изменений.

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

## Stage 3-I — исправление Docker preflight и единый большой прогон (01.12.2026)

**Последний Windows-прогон (01.12.2026, SHA `4835689d26558e2cee72abe2f7e349fe315a9601`):** `git pull --ff-only` без изменений, `git status --short` пустой. `scripts/test_stage3_i_extended_matrix.cmd --full` остановился **на Docker preflight до первого теста**: `[STAGE3-I MATRIX FAIL] Docker Desktop Linux Engine unavailable.` Реальная доступность Engine **не установлена**: прежний CMD использовал `docker info --format "{{.OSType}}" 2>nul | findstr ...`, скрывая ошибку и смешивая выход Docker с состоянием фильтра. **Никаких новых PASS/FAIL функциональных тестов на SHA `4835689` нет.** Это не доказывает поломку кода или PG17/SILO.

**Исправление в новой ветке `stage3`:** `scripts/stage3_docker_preflight.py` вызывает `docker info --format {{.OSType}}` через `subprocess` без shell/pipes, различает отсутствие CLI, daemon failure, Windows containers, timeout, unexpected output; `scripts/test_stage3_i_extended_matrix.cmd` теперь поддерживает `--local` (SQLite real TCP + PySide6 local + React SQLite Chromium + backend без Docker) и прежние default/`--full` (3-provider; `--full` дополнительно 128 МиБ boundary/HTTP stress). Добавлены **6 unit-тестов Docker preflight и 2 unit-теста матрицы**; новые изменения **CODE COMMITTED / WINDOWS NOT RUN**. Прогноз полной backend-регрессии после всех предыдущих добавлений: **331 passed / 22 skipped**, не измерено. Исторический реальный PG17 cancelled GET FAIL на SHA `014c8b7` остаётся **OPEN** до повторного реального прогона; изменения TCP socket/watchdog, 38 ожидаемых PySide6 тестов пока не приняты.

**Правило безопасности:** `--local` никогда не подтверждает PG17/SILO, 128 МиБ на трёх хранилищах или полную Stage 3-I. При ошибке Docker команда `--full` должна завершаться с ненулевым кодом и понятной диагностикой; не переключаться на `--local` неявно. Рабочие БД/Compose/volumes/buckets не изменять. `master` и GitHub Actions не затрагивать.

Запуск на обновлённой ветке: `python -m scripts.stage3_docker_preflight` (через проектный Python); затем **один** `scripts/test_stage3_i_extended_matrix.cmd --full` при доступном Linux Engine или `--local` для частичной SQLite/Qt/React/backend проверки без Docker. Отдельные старые документы содержат исторические статусы своих SHA; текущий план [здесь](docs/stage3_i_batch_plan.md).

**Stage 3-I — актуальный статус 01.12.2026.** Windows SHA `014c8b7`: TCP guard **9/9 PASS**, SQLite real abort/reconcile **PASS**, PostgreSQL incomplete POST и lost server reply **PASS**, но **PostgreSQL cancelled GET FAIL**, SILO **NOT RUN**; backend **319 passed / 22 skipped**. В новом коде устранён вероятный дефект: удерживается TCP socket даже если `HTTPConnection.getresponse()` отсоединил его при HTTP/1.0 `Connection: close`. Добавлены 4 delayed HTTP local tests, включая slow-drip total deadline watchdog, реальные parallel dedup/truncated GET/deadline сценарии, 4 backend unit guards и единый Windows batched gate. **Новый код пока NOT RUN.** Ожидаемые счётчики: desktop PySide6 38, backend 323/22 (не подтверждены). Запустить `scripts/test_stage3_i_extended_matrix.cmd`; `--full` отдельно включает уже существующие 128MiB SQLite/PG17/SILO NFR boundary и 16MiB/8-client HTTP tests. [Единый крупный план](docs/stage3_i_batch_plan.md), [протокол](docs/acceptance.md). `master` и Actions без изменений.

## Stage 3-I — TCP resilience: SQLite ACCEPTED, PG17/SILO next (01.12.2026)

**Windows результат на SHA `1d44ae3`:** реальный SQLite TCP-abort/lost-POST-response/GET recovery **PASS**, защитные тесты **4/4**, backend **314 passed/22 skipped**. Клиентские отмены и функциональные E2E React/PySide6 на SQLite/PG17/SILO приняты ранее. **Новая разработка после этого SHA:** `scripts/run_stage3_tcp_abort_provider.py`, 5 guard tests и объединённый `scripts/test_stage3_tcp_abort_three_providers.cmd` для реальных PG17 и SILO/S3 — **CODE / WINDOWS NOT RUN**. Выполнить новый изолированный gate и backend regression (ориентир 319/22). Затем S3 fault/recovery, SQL security/concurrency, parallel 128MiB/4vCPU/8GiB/SSD. [Подробный план](docs/stage3_transfer_cancellation.md) · [протокол](docs/acceptance.md) · [инструкция](docs/testing_guide.md). `master` и GitHub Actions без изменений.

## Stage 3-I — Windows PASS отмены + новый изолированный TCP fault gate (01.12.2026)

На подтверждённом SHA `f859ac9`: отмена/timeout PySide6 HTTP+Qt **14/14**, весь desktop **34/34**, Qt и React E2E **по 3/3 SQLite/PG17/SILO**, backend **310 passed / 22 skipped**. **Следующий кодовый срез:** `scripts/test_stage3_tcp_abort_sqlite.cmd` и `scripts/run_stage3_tcp_abort_sqlite.py` проверяют настоящий обрыв multipart POST до commit, потерю ответа после commit и повтор с дедупликацией, управляемый TCP stall GET и сохранность файла/SHA на отдельном disposable SQLite backend. Новый gate и его 4 safety unit **ещё НЕ запускались на Windows**; backend 314/22 — ориентир, не измеренный PASS. [Нормативный план](docs/stage3_transfer_cancellation.md), [приёмка](docs/acceptance.md), [запуск](docs/testing_guide.md). Stage3-I остаётся OPEN для PG17/SILO faults, parallel 128 MiB и 4vCPU/8GiB; `master` и Actions не трогать.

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

**НОВЫЙ СРЕЗ STAGE 3-I (01.12.2026): код отмены бинарных HTTP upload/download опубликован в `stage3`; Windows-проверки на изменённом коде ещё НЕ ВЫПОЛНЕНЫ.** PySide6: `TransferControl`/socket shutdown, timeout, `.part` cleanup, отмена в галерее и модальном просмотре. React: `AbortController` и отмена upload/download, timeout 300 с. Есть локальные delayed HTTP/Qt и browser controlled-route тесты; **новый PASS не заявлен**. Старые React/PySide6 E2E по 3 хранилищам сохраняют исторический PASS на предыдущем SHA. **Дальше:** Windows 34 ожидаемых PySide6 теста, оба GUI на SQLite/PG17/SILO и backend; затем истинные TCP faults, SQL/S3 recovery, concurrent 128 МиБ и целевые ресурсы. [Нормативный план отмены и тесты](docs/stage3_transfer_cancellation.md) · [приёмка](docs/acceptance.md). `master` и Actions не затрагивать.

**Исторический протокол предыдущего Windows-прогона (до получения PySide6 tri-provider PASS):** SQLite PySide6 live E2E **PASS дважды** после исправления `mime_type=`, Qt runner **9/9**, PySide6 **29/29**, SQLite MIME/Qt contract bundle **31/31**, backend **310 passed / 22 skipped**. PostgreSQL17 PySide6 E2E **BLOCKED: Docker Engine unavailable**, SILO/S3 **NOT RUN**, общий tri-provider gate **OPEN**. Docker необходим только для двух оставшихся провайдеров; после запуска Linux Engine проверить их отдельно и повторить итоговый CMD. [Приёмочный протокол](docs/acceptance.md), [команды](docs/testing_guide.md). GitHub Actions отключены; `master` не изменялся.

# Image Dataset Manager

## Актуальный статус Stage 3-I (Windows, 30.11.2026)

**Новый Windows-журнал `Вставленный текст(20261130-220640).txt` (30.11.2026):** `git pull --ff-only origin stage3` — Already up to date; Docker Linux Engine — `docker info --format '{{.OSType}}'` → `linux`. Самостоятельные реальные PySide6 MainWindow/QThread E2E на **PostgreSQL 17** и **SILO/S3** — оба **PASS**, с точными маркерами `STAGE 3-I PYSIDE6 POSTGRESQL17 ISOLATED LIVE GALLERY E2E PASSED` и `STAGE 3-I PYSIDE6 REAL SILO/S3 ISOLATED LIVE GALLERY E2E PASSED`. Объединённый `scripts/test_stage3_qt_three_providers.cmd` дополнительно прошёл: runner safety **9/9 PASS (0.40 s)**, local PySide6 HTTP **5/5 PASS (2.891 s)**, Qt offscreen gallery **4/4 PASS (0.344 s)**, полный `frontend_2` **29/29 PASS (10.827 s)**, после чего **SQLite, PostgreSQL17, SILO/S3 — каждый отдельный live GUI E2E PASS**. Получен финальный точный маркер `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED` и команда завершилась с кодом `0`. Тестовый сценарий включает реальную загрузку PNG, WebP preview, zoom/reset, скачивание оригинала и проверку SHA, поиск/MIME, дедупликацию, batch partial error, HTTP 401/connection refused с восстановлением, межпроектные ссылки и сброс устаревших Qt callbacks. Тестовые одноразовые хранилища и backend завершились с успешной проверкой cleanup, иначе runner не напечатал бы PASS-маркеры.

**Решение:** **Stage 3-G / Stage 3-I PySide6 gallery native E2E — ACCEPTED (Windows, 3 providers) для испытанного сценария.** Ранее принятый React Chromium Asset Gallery E2E на SQLite/PG17/SILO также остаётся PASS. **Полный Stage 3-I проекта — OPEN:** тест подавления устаревших Qt callback не является физическим прерыванием HTTP-загрузки/скачивания; ещё требуются реальные TCP outages и отмены, расширенная S3 fault injection/recovery, конкурентные SQL операции и безопасность, одновременные 128 MiB GET/POST, ограничения 4 vCPU/8 GiB/SSD, затем сводная итоговая матрица. `master` не изменялся; GitHub Actions по решению владельца не запускать. **Граница SHA:** в новом журнале нет `git rev-parse HEAD`; перед испытанием актуальный `origin/stage3` был `d047b19`, предыдущий журнал подтверждал `fd469dd`. Для трассировки точной версии следует записывать `git rev-parse HEAD` при следующем прогоне. Backend 310 passed / 22 skipped — результат **предыдущего Windows-журнала**, в новом журнале backend regression отдельно не запускалась; не приписывать новый прогон всему backend.


**Stage 3-I PySide6 (30.11.2026):** новый Windows журнал SHA `bfc13b6` подтвердил **8/8 runner**, **28/28 desktop**, **308 passed/22 skipped backend**; live SQLite GUI E2E **FAIL HTTP 422** при запросе списка с пустым `mime_type=`. Ошибка локализована и исправлена в PySide6-клиенте: пустые фильтры не отправляются, строгий backend MIME-контракт сохранён. Добавлены 2 backend и 1 Qt-контрактный тест; **новая версия ещё не проверена Windows**, прогноз 9/9, 29/29, 310/22. Полная PySide6 E2E SQLite/PG/SILO остаётся OPEN. [Протокол](docs/acceptance.md), [Windows-команды](docs/testing_guide.md).

**Stage 3-I PySide6 (30.11.2026):** на SHA `0c832b2` unit 6/6 и backend **306 passed / 22 skipped** реально PASS, но live Qt SQLite E2E остановился при ожидании PNG в галерее; PostgreSQL/SILO не запускались. В `stage3` добавлена диагностика фактических UI/QThread и backend-данных + 2 unit; **ещё не проверена Windows**. Следующее действие — быстрый Qt SQLite-прогон, [протокол](docs/acceptance.md) и [команды](docs/testing_guide.md).

**Stage 3-I PySide6, обновление 30.11.2026:** тесты 5/5 защитных, 4/4 HTTP, 4/4 галереи, 28/28 desktop и backend **305 passed / 22 skipped** реально прошли на Windows SHA `a9f24e1`; трёхпровайдерный Qt E2E остановился при запуске SQLite из-за `ModuleNotFoundError: frontend_2`. Исправлен запуск дочернего модуля через `python -m`, добавлен 1 import-path unit и устойчивые GUI assertions — **изменения ещё НЕ проверены на Windows**, ожидается 6 unit и 306/22 backend только при успешном новом прогоне. PostgreSQL/SILO Qt E2E пока не запускались; см. [протокол](docs/acceptance.md) и [инструкцию](docs/testing_guide.md).

**Статус проекта (29.11.2026): ЭТАП 2.0–2.7 ПРИНЯТ ПО WINDOWS И ОБЪЕДИНЁН С `master`.** [PR № 2](https://github.com/VorotilovRoman/Dataset_manager/pull/2) закрыт со слиянием; коммит [`a6642fd`](https://github.com/VorotilovRoman/Dataset_manager/commit/a6642fdfc61941bfc91b3100df36cb6094a0528a). Реализованы Domain/Project/Class CRUD, SQLite/PostgreSQL 17/S3-SILO, REST, seed, React и PySide6. Итоговая Windows-матрица: backend **140 passed / 8 skipped**, Qt **20/20**, Playwright **9/9**, Compose **3/3**. **GitHub Actions на итоговой версии этапа 2 не подтверждён как PASS**; восстановление и проверка отложены в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3). Это не готовность к релизу/сдаче.

**Готовность к сдаче курса:** этапы 1/2 реализованы; помимо первоначального Windows PASS на `c088404`, **после исправлений зависимостей `59a8548` обе полные матрицы Stage 1 и 2 и отдельный backend повторно прошли локально на Windows** с полноценным `pip check`, без прежних предупреждений AnyIO/Starlette. **2.8-A CLOSED**. **Учебные блокеры:** итоговый CI GitHub Actions не подтверждён, CD для 10/10 отсутствует, **собственная тема согласована с преподавателем — ПОДТВЕРЖДЕНО**; публичная публикация Git-репозитория и LMS-ссылка пока открыты, инструментальная проверка N+1 **подтверждена**: SQLite 3/3 и реальная одноразовая PostgreSQL 17 3/3, на 1/20/100 записях Domain/Project/Class выполняют 2/2/3 SQL запроса на страницу. Подробности: [course_requirements.md](docs/course_requirements.md).

**Состояние документации (30.11.2026, `stage3`):** собственная тема согласована с преподавателем (подтверждено владельцем); локальная Git HTTPS-аутентификация восстановлена. Stage 3-H: SQLite/PG17/SILO проверены по NFR-04 с 1000 Asset на каждом провайдере; для PostgreSQL p95 **20,329 мс**, SILO/S3 p95 **13,956 мс** (30 запросов, лимит 2000 мс, наблюдаемый Windows-хост), backend **287 passed / 19 skipped** на SHA `5a823747`. Это не завершает NFR-05, целевую конфигурацию 4 vCPU/8 ГБ и полную 3-I приёмку. 2.8-E: согласование темы CLOSED, публичный Git/LMS — OPEN; 2.8-C/D/F остаются открытыми. [План](docs/stage3_implementation_plan.md); `master` не изменён.

**Последняя проверка Stage 3 (Windows, 30.11.2026):** на SHA `cf95c08e81a69385064b7de609e4d42b95a0da8c` реальный Chromium Playwright E2E галереи React **PASS на SQLite, PostgreSQL 17 и SILO/S3**; новая безопасность runner **4/4**, SQLite runner **10/10**, общая регрессия backend **300 passed / 22 skipped**. PostgreSQL 128 МиБ + SHA и оптимизированный GET ранее приняты (пиковый Working Set 365,26 МиБ против прежних 1115,27 МиБ). **PySide6 E2E на трёх хранилищах, отмены и полная Stage 3-I матрица остаются открытыми.** [Протокол](docs/acceptance.md), [план](docs/stage3_implementation_plan.md); GitHub Actions отключены, `master` не изменён.

**Stage 3-I / PySide6 (30.11.2026):** новый реальный offscreen MainWindow + QThread gallery E2E на SQLite/PostgreSQL17/SILO реализован, но ещё НЕ запускался на Windows. Старый React Chromium E2E 3 хранилищ PASS; последнее измерение backend 300 passed/22 skipped. Новые 5 unit дают условный прогноз 305/22, а не подтверждённый PASS. Смотри [протокол](docs/acceptance.md) и [команды](docs/testing_guide.md). GitHub Actions не запускались.

[![GitHub Actions: master](https://github.com/VorotilovRoman/Dataset_manager/actions/workflows/stage1.yml/badge.svg?branch=master)](https://github.com/VorotilovRoman/Dataset_manager/actions/workflows/stage1.yml)

**Image Dataset Manager** — приложение для управления датасетами изображений. В одном проекте находятся сервер и два независимых клиента:

```text
Dataset_manager/
├── backend/                  Python / FastAPI / SQLAlchemy / Alembic / boto3
├── frontend/                 React / TypeScript / Vite / Playwright
├── frontend_2/               Python / PySide6 (настольный интерфейс)
├── infra/                    Docker Compose: SQLite, PostgreSQL, S3/SILO
├── scripts/                  Установка, переключение и тесты
├── config/                   Примеры профилей хранения
├── docs/                     ТЗ, архитектура, инструкции, приёмка
├── .run/                     Переносимые Run/Debug конфигурации PyCharm
└── .env.example              Образец локальных настроек
```

Оба интерфейса общаются **только с REST API FastAPI** и могут работать одновременно. Сервер выбирает один из автономных вариантов хранения:

| Режим | Бинарные данные и метаданные | Внешняя зависимость |
|---|---|---|
| SQL / SQLite | В SQLite (в том числе BLOB) | Не требуется |
| SQL / PostgreSQL | В PostgreSQL (в том числе бинарные данные) | PostgreSQL |
| S3 / SILO | Объекты S3 и JSON-метаданные | S3-совместимое хранилище; **SQL не требуется** |

В `master` реализован **Domain/Project/Class CRUD в обоих клиентах**. **Загрузка пользовательских изображений, галерея, разметка и экспорт** — следующие этапы; наличие таблиц не означает реализацию этих функций. **Переключение хранилища не переносит данные между ними.**

## Дорожная карта и требования итоговой работы

**Собственная тема итогового проекта — «Image Dataset Manager» («Менеджер датасетов изображений») — согласована с преподавателем; факт согласования подтверждён владельцем проекта (30.11.2026).** Повторное согласование не требуется. Это не заменяет отдельные требования публичного Git и LMS-ссылки. Внешние требования к сдаче и детальная матрица соответствия: **[docs/course_requirements.md](docs/course_requirements.md)**. Актуальная последовательность работ и Definition of Done: **[docs/roadmap.md](docs/roadmap.md)**. **Детальный план этапа 2:** [docs/stage2_implementation_plan.md](docs/stage2_implementation_plan.md) (принятый каталог). **Детальный план этапа 3:** [docs/stage3_implementation_plan.md](docs/stage3_implementation_plan.md) (3-A…3-I: API, изображения, SQL/S3, оба GUI, безопасность, нагрузка, критерии PASS; пока без кода). Расширенное ТЗ: **[docs/TZ_Image_Dataset_Manager_v1.0.md](docs/TZ_Image_Dataset_Manager_v1.0.md)** (ред. 1.1).

| Рубеж | Что означает | Статус на 29.11.2026 (`master`, если не оговорено иное) |
|---|---|---|
| Этап 1 | Infra: SQL/S3, два клиента, диагностические API, тестовая матрица | ✅ Локально и GitHub Actions SUCCESS `015a166` |
| Этап 1.1 | Замороженная `0001`, Ruff, проверки PostgreSQL и истории Git | ✅ ПРИНЯТО `cbafa69` |
| Этап 2 | Domain/Project/Class, REST CRUD, seed, SQL/S3 и два GUI | ✅ **2.0–2.7 ACCEPTED (Windows), MERGED** — [PR № 2](https://github.com/VorotilovRoman/Dataset_manager/pull/2), [`a6642fd`](https://github.com/VorotilovRoman/Dataset_manager/commit/a6642fdfc61941bfc91b3100df36cb6094a0528a); итоговый GitHub Actions **отложен** ([Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3)) |
| Этап 3 | Изображения, Asset каталог, WebP, React/PySide6, 1000 Assets, SQLite/PostgreSQL/S3 | 3-F React ACCEPTED Windows: 10 runner+1 Chromium, backend 248/19; 3-G PySide6 code prepared, 8 tests NOT RUN. 3-H load/NFR, 3-I acceptance open. [План](docs/stage3_implementation_plan.md) |
| Этап 2.8 | Обязательные текущие исправления и доказательства Stage 1/2 | ✅ **2.8-A** dependency repair; ✅ **2.8-B** SQLite/PG17 N+1; ✅ **2.8-E: тема согласована с преподавателем (подтверждено)**; 🔄 2.8-E: публичный Git/LMS, 2.8-C locks/constraints, 2.8-D CI, 2.8-F CD остаются открытыми |
| Этап 3.5 | Учебный релиз: все обязательные условия, публичный Git и автоматический CD для 10/10 | ❌ Не реализовано |
| Этапы 4–6 | Разметка, версии датасетов, YOLO-экспорт и миграция SQL↔S3 | ❌ Расширенный MVP |

**Не путать** успешные CI отдельных предыдущих подэтапов с подтверждением CI итоговой версии: предметный CRUD/пагинация Domain/Project/Class, seed, React CRUD и PySide6 CRUD приняты по Windows и находятся в `master`. **Загрузка изображений, итоговая учебная сдача и релиз ещё впереди.** CI финального этапа 2 отложен в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3); CD не настроен, репозиторий пока private. Изменение `.env` или переключение хранилища не переносит данные.

## Хранилище и модель данных

- Эталонное хранилище **для учебной демонстрации — PostgreSQL 17**, потому что оно поддерживает FK, транзакции и индексы; SQLite используется для локальной разработки/тестов.
- Альтернативный независимый режим — S3/SILO: JSON-метаданные и неизменяемые файлы хранятся только в bucket, без обязательной SQL-БД.
- Модель: `Domain → Project`; `Project ↔ Asset` через `project_assets`; `Project → Class` и `Project → Dataset → DatasetVersion`.
- Разметка связана через `AnnotationSet → AnnotationRevision`; двоичные изображения и превью в SQL хранятся в `asset_blobs` и `asset_previews`.
- `NOT NULL`, `UNIQUE`, `FK`, `CHECK` защищают схему в БД; межсущностные и геометрические правила должны дополнительно проверять сервисы.
- Индекс **`ix_projects_domain_active_created`** обслуживает `GET /api/v1/projects?domain_id=…&limit=20&offset=0`: ограничение по `domain_id`, исключение логически удалённых и сортировка по `created_at`.
- Индекс **`ix_classes_project_active_code`** предназначен для `GET /api/v1/classes?project_id=…&sort=code`: активные классы конкретного проекта по `code`.
- Эти индексы **уже существуют и проверены** на PostgreSQL: `test_postgres_catalog_indexes_and_explain` проверяет определение индексов, реальные планы EXPLAIN и их применимость (не требует, чтобы оптимизатор всегда выбирал index scan).
- Дополнительные индексы `ix_assets_created_at` и `ix_annotation_sets_project_asset` предназначены для следующих этапов; не выдаются за обоснование текущих маршрутов.
- Начальная схема создаётся при `AUTO_MIGRATE=true` (команда `scripts\switch_postgres.cmd`); безопасный seed доступен в CLI (`scripts\seed.cmd`), автоматическая приёмка — `scripts\test_stage2_seed.cmd`.

**Развёртывание чистой PostgreSQL:** настроить `.env` и локальный профиль, включить Docker Desktop, выполнить `.\scripts\switch_postgres.cmd`; backend автоматически применит Alembic `upgrade head`. Подробные создание, схемы, проверка/бэкап: [docs/database_setup.md](docs/database_setup.md). **Тестовая матрица** `.\scripts\test_stage1_matrix.cmd` создаёт отдельные временные базы и удаляет их после тестов; она НЕ создаёт постоянную рабочую базу.

## С чего начать

<details>
<summary><strong>Новый компьютер / первое клонирование проекта</strong></summary>

В PowerShell из корня проекта:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
.\scripts\fix_portability.cmd
```

После установки задайте `API_TOKEN` в `.env`, выберите `.venv\Scripts\python.exe` в PyCharm и запустите SQLite. Три XML-конфигурации запуска: `.run/Backend.run.xml`, `.run/Frontend.run.xml`, `.run/Frontend_2_PySide6.run.xml`:

```powershell
.\scripts\switch_sqlite.cmd
```

Основной React-клиент запускается через `.\scripts\start_frontend.cmd`, настольный PySide6 — через `.\scripts\start_frontend_2.cmd`.

**Полная пошаговая инструкция с примерами, адресами, настройками и устранением ошибок:** [Установка и первый запуск на Windows](docs/first_run_windows.md).

</details>

<details>
<summary><strong>Проект уже установлен: запуск и тесты</strong></summary>

Переключение хранилища (выберите **одну** команду):

```powershell
.\scripts\switch_sqlite.cmd
.\scripts\switch_postgres.cmd
.\scripts\switch_s3.cmd
```

Проверка текущего запущенного backend и React (Vite включится автоматически):

```powershell
.\scripts\test_storage.cmd
```

Полная автономная проверка **SQLite + PostgreSQL + S3/SILO, Docker Compose, React и PySide6**:

```powershell
.\scripts\test_stage1_matrix.cmd
```

**Все режимы тестирования с ожидаемыми результатами и пояснениями:** [Руководство по тестированию](docs/testing_guide.md). После переноса проекта или изменения Python-зависимостей выполните `scripts\fix_test_dependencies.cmd`, затем `scripts\test_backend.cmd`: предварительная проверка требует AnyIO ≥4.15 и httpx2 ≥2 **из локальной `.venv`** и не скрывает предупреждения. [Сверка с учебными лекциями](docs/lecture_alignment.md). **CI на GitHub:** [Проверка GitHub Actions](docs/github_actions.md).

</details>

## Локальные сервисы

| Компонент | Адрес / запуск |
|---|---|
| FastAPI REST API | `http://127.0.0.1:8000` |
| Swagger/OpenAPI | `http://127.0.0.1:8000/docs` |
| React/Vite | `http://127.0.0.1:5173` / `scripts\start_frontend.cmd` |
| PySide6 | Отдельное окно / `scripts\start_frontend_2.cmd` |
| PostgreSQL локального профиля | `127.0.0.1:5433` (внутри контейнера `5432`) |
| S3/SILO | API `127.0.0.1:9000`, консоль `127.0.0.1:9001` |

`127.0.0.1` — **сетевой адрес компьютера**, а не абсолютный файловый путь. Проект можно размещать на разных дисках и под разными именами папок. На каждом ПК создавайте **свои** `.venv`, `.env` и локальные профили, не переносите их из другого компьютера.

## Что протестировано, а что ещё ожидает подтверждения

**Подтверждено на двух компьютерах Windows:** локальная полная матрица `test_stage1_matrix.cmd` прошла для SQLite, PostgreSQL и S3/SILO: FastAPI, React/Playwright, PySide6 и сохранность S3-объекта после пересоздания backend. На втором ПК после обновлений выполнены 46 backend-тестов и 12 desktop unit/GUI-тестов; устранены ошибки переносимости `.run`.

**GitHub Actions:** workflow `Stage 1 - SQL, S3, React and PySide6` завершился **Success** для merge-коммита `cbafa69` на `master`: 4/4 jobs (backend/Qt/React, три Compose-профиля). Включены Ruff, аудит истории и тест чистой PostgreSQL; Windows-матрица после слияния — 48 passed, 1 skipped, 12 desktop passed, три профиля PASS. Это подтверждает этапы 1 и 1.1, но не прикладной CRUD.

Точные статусы и история: [статус этапа 1](docs/stage1_status.md), [отчёт о проверках](docs/verification_report.md), [критерии приёмки](docs/acceptance.md).

## Документация

| Файл | Содержание |
|---|---|
| **[docs/first_run_windows.md](docs/first_run_windows.md)** | **Установка с нуля, PyCharm, API_TOKEN, запуск трёх компонентов, переключение хранилищ, ошибки** |
| **[docs/roadmap.md](docs/roadmap.md)** | **Дорожная карта с приоритетом требований курса и критериями каждого этапа** |
| **[docs/stage2_implementation_plan.md](docs/stage2_implementation_plan.md)** | **Пошаговое ТЗ этапа 2: Domain/Project/Class, REST CRUD, SQL/S3, seed, React, PySide6, тесты и DoD** |
| **[docs/course_requirements.md](docs/course_requirements.md)** | **Матрица соответствия учебным условиям, недоработки и контрольные тесты** |
| **[docs/database_setup.md](docs/database_setup.md)** | **Создание постоянных SQLite, PostgreSQL и S3/SILO, настройка учётных данных, проверка структуры, резервное копирование и восстановление** |
| **[docs/testing_guide.md](docs/testing_guide.md)** | **Все автотесты: unit, React E2E, PySide6, Compose-матрица, CI, примеры PASS/FAIL** |
| [docs/portability.md](docs/portability.md) | Три переносимые Run/Debug XML (Backend, Vite, PySide6), исправление `Unknown` и `.venv` |
| [docs/storage_switching.md](docs/storage_switching.md) | Хранилища, контейнеры, локальные профили и управление backend |
| [docs/github_actions.md](docs/github_actions.md) | Проверка GitHub Actions, список jobs, просмотр ошибок и повторный запуск |
| [docs/frontend_2.md](docs/frontend_2.md) | Устройство и функции PySide6-клиента |
| [docs/architecture.md](docs/architecture.md) | Архитектура, назначение модулей и границы слоёв |
| [docs/api.md](docs/api.md) | Доступные маршруты FastAPI |
| [docs/TZ_Image_Dataset_Manager_v1.0.md](docs/TZ_Image_Dataset_Manager_v1.0.md) | ТЗ, редакция 1.1: учебные требования и расширенный MVP |

## Безопасность при переносе и запуске

Файлы `.env`, `config/storage-profiles.local.json`, содержимое `data/`, `.venv/` и `node_modules/` **не должны коммититься**. Секретный `API_TOKEN`, пароль PostgreSQL и ключи S3 должны оставаться локальными. Перед публикацией журнала удаляйте из него секреты. Изменение текущего режима хранения не перемещает файлы/записи и не заменяет полноценные backup/restore или миграцию данных.

## Preflight при запуске Backend (FastAPI)

При запуске из PyCharm, `scripts\start_backend.cmd` и `scripts\switch_*.cmd` теперь выполняется общая проверка выбранного хранилища. SQLite не зависит от Docker; локальные PostgreSQL и S3/SILO могут автоматически запускать **свои проверенные** остановленные контейнеры; удалённые подключения Docker не вызывают. Неисправность Docker или подключения показывается коротким сообщением без длинного traceback. Подробное описание, `.env`-параметры, сценарии и ошибки: [docs/startup_preflight.md](docs/startup_preflight.md).

## CI/CD и сдача

Workflow `Stage 1 - SQL, S3, React and PySide6` предусмотрен для `push`, `pull_request` и ручного запуска; включает проверки Python/Node, Ruff, аудит Git-истории и Docker Compose-матрицу. **Исторический результат этапа 1.1:** на коммите `cbafa69` получено **4/4 SUCCESS**. **Итоговый Stage 2:** Windows-приёмка PASS и PR № 2 объединён с `master`, но GitHub Actions **не был успешно подтверждён** на финальном коде; обязательная повторная проверка отслеживается в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3). **CD ещё не реализован**; этап 3.5 предусматривает автоматическую публикацию и окончательную учебную приёмку. Перед публикацией репозитория необходимо исключить секреты также из истории коммитов.


### Этап 2.4 — демонстрационный каталог (ACCEPTED 22.11.2026)

Безопасный seed с предпросмотром и повторным применением реализован в `master`. Подробные команды и эксплуатационные ограничения: [docs/seed.md](docs/seed.md). Пример из Windows (активный профиль SQLite):

```cmd
scripts\seed.cmd --namespace stage2-demo --projects 10 --dry-run
scripts\seed.cmd --namespace stage2-demo --projects 10 --apply --confirm-provider sqlite
```

Не запускать `--apply` в рабочем хранилище без проверки выбранного профиля и предварительного просмотра. Seed не меняет и не удаляет пользовательские записи. Этап 2.4 принят по итогам Windows и GitHub Actions: 105 backend passed / 8 skipped, Qt 12, Compose 3/3, Playwright 3/3, seed без дублей, чужие записи сохранены.


Автоматизированная приёмка этапа **2.4** на временных реальных хранилищах SQLite, PostgreSQL 17 и S3/SILO (Docker Desktop, Node.js и Chromium Playwright):

```cmd
scripts\test_stage2_seed.cmd
```

Каждый профиль проверяет dry-run, первый и повторный apply, отказ при неверном provider, конфликт с чужой записью, аудит, REST и сохранность после пересоздания backend. Создаются только одноразовые Compose-проекты с собственными томами; локальные базы и `.env` не затрагиваются. Возможны `--profile sqlite`, `--profile postgres`, `--profile s3`. Подробности — [docs/seed.md](docs/seed.md). **Приёмка 2.4 подтверждена 22.11.2026:** [CI 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44961255471). Это исторический протокол приёмки 2.4; полный этап 2 впоследствии принят по Windows и объединён с `master`.


### Этап 2.5 — React CRUD (ACCEPTED 22.11.2026)

В навигации React доступен предметный каталог Domain/Project/Class: формы создания/изменения, подтверждение удаления/архивирования, серверные поиск/фильтры/пагинация, безопасный конфликт `If-Match` / 412. Приёмка по реальному Windows-прогону `scripts\test_stage2_seed.cmd`: backend 105 passed / 8 skipped, Qt 12/12 (инфраструктура), Playwright 9/9 и Compose 3/3 для SQLite, PostgreSQL 17 и S3/SILO, seed регрессия PASS. [GitHub Actions 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45026607179). Это историческая приёмка 2.5; позднее 2.6–2.7 приняты по Windows, а PR № 2 объединён с `master`.


### Этап 2.6 — PySide6 CRUD (ACCEPTED 22.11.2026)

Независимый `frontend_2` содержит страницы Domain/Project/Class, формы, связи, сортировку/поиск, серверную пагинацию, подтверждение удаления/архивации. Все запросы идут через `ApiClient` и QThread к общему REST API. Windows `scripts\\test_stage2_catalog.cmd`: backend 105 passed / 8 skipped, PySide6 20/20, Compose SQLite/PostgreSQL 17/S3 3/3, Playwright 9/9 и живой Qt CRUD 3/3, seed и перезапуск PASS, временные Docker volumes очищены. [GitHub Actions — 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45031980072). Это историческая приёмка только 2.6; итоговая Windows-приёмка 2.7 и слияние PR № 2 выполнены 29.11.2026.


### PyCharm — запуск React/Vite без npm-плагина

Конфигурация `.run/Frontend.run.xml` использует стандартный Python Run Configuration и `scripts/run_frontend.py`, который запускает `npm run dev` из каталога `frontend/`. Достаточно выбрать локальную `.venv` как Project Interpreter и открыть **Frontend (Vite)** в Run/Debug Configurations. Аналогичная команда на Windows — `scripts\\start_frontend.cmd`. Если порт 5173 уже занят Vite этого проекта, скрипт сообщает его URL и не запускает второй экземпляр. При стороннем процессе он ничего не завершает, а показывает способ определить владельца порта. Повреждённый XML старого типа `js.build_tools.npm` восстановит `scripts\\fix_portability.cmd`; исходный файл сохраняется в `data/runtime/run-config-backups/`.


### Локальные сервисы: диагностика и сброс тестовых БД

Команда `scripts\manage_services.cmd -Action status` показывает владельцев основных портов и состояние локальных Docker-контейнеров. Явные stop/restart доступны через `-Action stop|restart -Service frontend|backend|postgres|s3`. Для очистки только локальной тестовой БД предусмотрен отдельный `scripts\reset_local_storage.cmd --mode sqlite|postgres|s3`: по умолчанию просмотр, фактический сброс только через `--apply --confirm DELETE-LOCAL-<mode>`. См. [docs/local_services.md](docs/local_services.md).


**Актуальные инструкции:** [три XML PyCharm](docs/portability.md), [первый запуск React/Vite](docs/first_run_windows.md), [порты, перезапуск и безопасная очистка](docs/local_services.md), [проверки React/PySide6 CRUD на трёх хранилищах](docs/testing_guide.md). Исторические протоколы сохраняют статусы на даты своих испытаний и не заменяют текущий план.


### Docker Desktop при запуске тестовой матрицы

По умолчанию `scripts\test_stage2_catalog.cmd` не изменяет состояние Docker Desktop и требует уже работающий Linux Engine. На Windows можно явно разрешить запуск остановленного Desktop: `scripts\test_stage2_catalog.cmd --start-docker`. Дополнительный `--stop-started-docker` останавливает Desktop только после успешной матрицы, если его запуск выполнен и подтверждён через Docker Desktop CLI и нет работающих контейнеров. Для установок без Desktop CLI добавлен резервный запуск `Docker Desktop.exe`; после такого запуска Docker **остаётся работающим** независимо от флага остановки. Заранее запущенный Docker также не выключается. Это управление **только движком**, а не сброс баз или volumes. [Подробности и ограничения](docs/testing_guide.md).


**Холодный запуск Docker Desktop:** появление окна не означает готовность Linux Engine. Матрица повторяет `docker info` до общего лимита 360 секунд; если загрузка медленная, используйте `scripts\test_stage2_catalog.cmd --start-docker --docker-startup-timeout 600`. Внутренний таймаут одного запроса больше не обрывает тесты. Флаги запуска Docker не превращают полный 3-профильный прогон в частичный. [Подробности](docs/testing_guide.md).

**Финальная приёмка этапа 2.7 (29.11.2026):** по решению владельца **ACCEPTED по Windows** (backend 140/8, Qt 20/20, React 9/9, Compose 3/3, seed/S3 persistence/очистка PASS). GitHub Actions для `b4e7058` завершился до выполнения тестовых шагов; проверка перенесена в [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3) следующего этапа. Это не CI PASS и не релизная приёмка; [протокол](docs/acceptance.md).
