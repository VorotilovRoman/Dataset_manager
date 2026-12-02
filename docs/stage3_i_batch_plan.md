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

## Windows Stage 3-I — фактический прогон f2eaf11 и исправление SQL link-status (01.12.2026)

**Windows observed SHA `f2eaf11c30e3857735dc35add74e4bcbed9fe3c0`:**
19/19 новых unit guards PASS; Docker Linux Engine PASS; **реальный SILO/S3 128 МиБ PUT+GET TCP fault/restart/recovery PASS**. TIFF 134217728 байт, SHA `9fd9de8f2fcb9573dcd98748dae355524551057acc5f6e75005e887a8f8cdd90`; PUT обрывался 4 раза, GET 1 раз, 2097152 проксированных байт до последнего обрыва каждого типа; восстановление после перезапуска, 0 phantom Asset, 0 orphan S3 blob, повторный SHA и cleanup PASS. Пик uvicorn working set 340,4 МиБ, CPU delta 1,359 с; Windows 11, 24 logical CPUs. **Целевой профиль 4 vCPU / 8 ГиБ / SSD НЕ аттестован.**

**PG17:** волна same-project SHA прошла, во время cross-project SHA/link волны runner завершился `HTTP 201 without created Asset`. Причина — **ошибка контракта тестового runner**, где 201 ошибочно трактовался как создание глобального Asset. Реальный API возвращает 201 при создании новой связи Project–Asset, включая повторное использование глобального Asset в новом проекте. Это не доказательство сбоя транзакций PostgreSQL. Фаза 4/4 backend regression **NOT RUN** (fail-fast), общий Windows gate **FAIL**.

**Новый исправляющий код / WINDOWS NOT RUN:** runner сопоставляет 201 с `link_created=True` и 200 с `link_created=False`, отдельно требует начальную ссылку для нового Asset; unit guards усилены проверками cross-project 201, статуса 200 при idempotent повторе и запретом Asset без ссылки. Добавлена четвёртая волна concurrent cross-project replay: строго 200, без новых Asset/link/audit. После нового commit повторить единый `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full`; не объявлять PG17 PASS или 363/22 до фактического лога. `master`/GitHub Actions не трогать.

---

# Stage 3-I — крупные пакеты разработки и комплексная Windows-матрица

## E. Следующий пакет — реальные S3 store TCP и PostgreSQL SHA/race

`scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` использует disposable SILO и PG17 для двух новых проверок: обрыв между uvicorn и SILO внутри 128MiB original PUT/GET с restart/sha и гонка 8 клиентов за одним PostgreSQL SHA + проверка 401/SQL/EXPLAIN. **CODE, WINDOWS NOT RUN**, 19 guards, backend ожидается 363/22. [Полный план](stage3_i_s3_tcp_pg_race.md).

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

## Исторический Windows журнал: SQLite GET cancel FAIL, Docker PASS (SHA `91139c2`)

**Фактический журнал `Вставленный текст(20261130-233754).txt`:** точный SHA `91139c2a45df7a14e0c484810806b35229f3644f`, ветка `stage3` актуальна, Docker Desktop **4.99.0**, Linux Engine **29.9.3** (`desktop-linux`); новый Python preflight **PASS**. Полная матрица `--full` выполнила **11/11 TCP guard PASS (1.61 с)**, затем SQLite real incomplete POST **PASS**, lost HTTP 201 response / catalogue+SHA/dedup **PASS**, два одновременных duplicate POST/one Asset/link **PASS**, но **FAIL `Cancelled real backend GET did not stop correctly`**. Реальные truncated GET и timeout после этого шага **не выполнялись**, PostgreSQL17/SILO TCP, PySide6 GUI ×3, React ×3, backend regression и 128 МиБ **не запускались из-за fail-fast**. Повтор `--local` дал **6/6 SQLite TCP guards PASS (1.27 с)** и тот же **SQLite GET FAIL** до локальной Qt/React/backend. **Нельзя переносить на этот SHA** старые 319/22 backend, 34/34 GUI или заявлять Docker unavailable.

**Следующий большой кодовый пакет в `stage3`, пока WINDOWS NOT RUN:** `download_original()` теперь получает оригинал через `HTTPResponse.read1(CHUNK)` с проверкой отмены между реально полученными фрагментами, а не `read(CHUNK)`, которое может ждать 1 МиБ; `TransferControl` сигнализирует именно переход клиента к чтению тела. Live TCP runner ожидает этот сигнал перед cancel, а если GET снова не прервался, выводит `thread_alive`, `codes`, `other_errors`, `cancelled`, `elapsed` вместо недиагностируемого FAIL. Добавлены тесты сигнализации состояния, полной SHA-проверки оригинала больше 2 МиБ и отмены большой неполной передачи; единую матрицу предваряет быстрый HTTP набор, чтобы не создавать дорогие контейнеры при локальном регрессионном сбое. **Прогноз:** 15 local HTTP tests, 5 Qt gallery tests, всего 40 PySide6; backend 334 passed/22 skipped — **НЕ фактические результаты**.

**Ближайший единый Windows gate:** `git pull --ff-only origin stage3`, `git rev-parse HEAD`, затем `scripts/test_stage3_i_extended_matrix.cmd --full` при наличии ресурсов (или `--local` для частичной диагностики). Full по-прежнему покрывает 3-provider TCP, PySide6, React, backend и opt-in существующие 128 МиБ boundary. Никакой PASS для исправленной отмены не объявлять до реального Windows-журнала. Следующие пакеты остаются **OPEN**: глубокий S3 intent/replay/recovery, SQL concurrency/security, *одновременные* 128 МиБ, 4 vCPU/8 ГиБ/SSD и итоговая Stage 3-I. `master` не изменять, GitHub Actions не запускать.


---

## Исторический статус SHA 4835689: Docker preflight без запуска тестов (Windows, 01.12.2026)

**Последний Windows-прогон (01.12.2026, SHA `4835689d26558e2cee72abe2f7e349fe315a9601`):** `git pull --ff-only` без изменений, `git status --short` пустой. `scripts/test_stage3_i_extended_matrix.cmd --full` остановился **на Docker preflight до первого теста**: `[STAGE3-I MATRIX FAIL] Docker Desktop Linux Engine unavailable.` Реальная доступность Engine **не установлена**: прежний CMD использовал `docker info --format "{{.OSType}}" 2>nul | findstr ...`, скрывая ошибку и смешивая выход Docker с состоянием фильтра. **Никаких новых PASS/FAIL функциональных тестов на SHA `4835689` нет.** Это не доказывает поломку кода или PG17/SILO.

**Исправление в новой ветке `stage3`:** `scripts/stage3_docker_preflight.py` вызывает `docker info --format {{.OSType}}` через `subprocess` без shell/pipes, различает отсутствие CLI, daemon failure, Windows containers, timeout, unexpected output; `scripts/test_stage3_i_extended_matrix.cmd` теперь поддерживает `--local` (SQLite real TCP + PySide6 local + React SQLite Chromium + backend без Docker) и прежние default/`--full` (3-provider; `--full` дополнительно 128 МиБ boundary/HTTP stress). Добавлены **6 unit-тестов Docker preflight и 2 unit-теста матрицы**; новые изменения **CODE COMMITTED / WINDOWS NOT RUN**. Прогноз полной backend-регрессии после всех предыдущих добавлений: **331 passed / 22 skipped**, не измерено. Исторический реальный PG17 cancelled GET FAIL на SHA `014c8b7` остаётся **OPEN** до повторного реального прогона; изменения TCP socket/watchdog, 38 ожидаемых PySide6 тестов пока не приняты.

**Правило безопасности:** `--local` никогда не подтверждает PG17/SILO, 128 МиБ на трёх хранилищах или полную Stage 3-I. При ошибке Docker команда `--full` должна завершаться с ненулевым кодом и понятной диагностикой; не переключаться на `--local` неявно. Рабочие БД/Compose/volumes/buckets не изменять. `master` и GitHub Actions не затрагивать.

**Быстрая диагностика в PowerShell:**

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
.\.venv\Scripts\python.exe -m scripts.stage3_docker_preflight

# Если Linux Engine работает — один крупный запуск:
.\scripts\test_stage3_i_extended_matrix.cmd --full
if ($LASTEXITCODE -ne 0) { throw "Stage3 full matrix FAIL" }

# Если Docker отсутствует/не работает — независимая частичная матрица:
# .\scripts\test_stage3_i_extended_matrix.cmd --local
# if ($LASTEXITCODE -ne 0) { throw "Stage3 local matrix FAIL" }
```

`docker context show`, `docker version` и `docker info --format '{{.OSType}}'` позволяют вручную диагностировать daemon/контекст. **Выбирать один режим**, не повторять базовые E2E. Приёмочный журнал должен содержать диагностический код и все реальные маркеры PASS/FAIL.

---

**Состояние на 01.12.2026. Рабочая ветка:** `stage3`, `master` не изменяется. GitHub Actions отключены по решению владельца. Ниже разделены **ACTUAL** из Windows-логов и **CODE / NOT RUN** нового среза.

## A. Факты последнего прогона, SHA `014c8b79a37e8ad0be01fcbf19f6e8599569c609`

- `git pull --ff-only` без изменений, рабочее дерево чистое, Docker Linux Engine готов.
- `scripts/test_stage3_tcp_abort_three_providers.cmd`: **9/9 safety unit PASS (0.84 с)**; SQLite real HTTP incomplete POST / lost reply after commit / cancelled GET — **PASS**.
- Реальный **PostgreSQL 17**: incomplete POST / no phantom Asset **PASS**; потерянный ответ после подтверждённого commit / SHA / повторная дедупликация **PASS**; **FAIL при реальном cancelled GET**: `AssertionError: Cancelled real backend GET did not stop correctly`. Скрипт завершился с ненулевым кодом. **SILO/S3 NOT RUN** из-за fail-fast.
- Backend regression `scripts/test_backend.cmd`: **319 passed / 22 skipped (54.72 с)**. Ошибка TCP gate не является ошибкой backend-regression и не меняет её результат.
- Ранее React Chromium и PySide6 MainWindow на SQLite/PostgreSQL17/SILO прошли E2E 3/3 каждый на SHA `f859ac9`. Эти PASS остаются историческими для того SHA.

## B. Текущий крупный кодовый пакет — требуется Windows-проверка

1. **Исправление HTTP/1.0 socket cancellation (PySide6):** `frontend_2/app/api/transfer.py` запоминает сам TCP socket в `track_socket()` непосредственно после отправки запроса; `http.client.getresponse()` может обнулить `HTTPConnection.sock` при `Connection: close`, сохранив ещё читающий поток `HTTPResponse.fp`. `cancel()` вызывает shutdown удержанного socket и соединения; deadline также ограничивает блокирующий socket recv, не только проверку между чанками. Изменён `frontend_2/app/api/assets.py` для GET и POST.
2. **Новые тесты транспорта:** ещё **4 delayed-loopback теста** (HTTP/1.0 GET cancel, stalled POST cancel, blocked GET deadline и slow-drip deadline) для немедленной отмены HTTP/1.0 GET при клиентском socket timeout 25 с, абсолютного дедлайна, включая 1-byte slow-drip на HTTP/1.0 body и немедленной отмены зависшего POST. Ожидается локально **13 HTTP + 5 Qt = 18**, полный PySide6 **38** (прежде 34). **Ожидание, не PASS.** Независимый daemon watchdog прерывает блокирующее чтение в установленный абсолютный срок даже при trickle-потоке, сбрасывающем socket timeout.
3. **Глубокий повторяемый реальный TCP fault suite** на SQLite, PG17, SILO: к трём исходным сценариям добавлены **две одновременные повторные загрузки одного оригинала** и инвариант одного Asset/link, **усечённое Content-Length GET** и проверка неизменности destination/отсутствия `.part`, **абсолютный deadline** на stalled HTTP/1.0 read при большом socket timeout с последующей повторной byte-exact загрузкой. Два новых backend guard tests покрывают concurrent dedup result и режимы fault proxy.
4. **Общая Windows-матрица** `scripts/test_stage3_i_extended_matrix.cmd`: проверяет чистое дерево и записывает точный Git SHA, Docker Linux Engine, выполняет 3-provider TCP, 3-provider native Qt, 3-provider React Chromium, полный backend; останавливается при первом FAIL. `--full` дополнительно запускает уже существующие **16 MiB/8 HTTP clients** и **128 МиБ boundary-upload, +1 B, SHA и provider fault/rollback** на SQLite, PostgreSQL17, SILO/S3 через отдельные disposable ресурсы. Это **не** испытание *одновременных* 128 МиБ передач. Два unit guard test проверяют состав и opt-in тяжёлого режима.
5. **Прогноз тестов после кода:** backend **323 passed / 22 skipped** (319 + 2 TCP runner + 2 matrix guards). Не писать PASS до фактического запуска на SHA после коммита документации. GitHub Actions не запускать.

## C. Один Windows-прогон вместо множества мелких

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
git status --short
$dockerOs = docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0 -or $dockerOs -ne 'linux') {
    throw 'Docker Linux Engine unavailable'
}

# ВЫБРАТЬ РОВНО ОДНУ команду, чтобы не повторять GUI/TCP дважды:
# A. Полная матрица одним прогоном (при достаточном месте и ресурсах):
.\scripts\test_stage3_i_extended_matrix.cmd --full
if ($LASTEXITCODE -ne 0) { throw 'Stage 3-I extended full matrix FAILED' }

# B. Альтернатива для быстрого прогона без тяжёлых NFR:
# .\scripts\test_stage3_i_extended_matrix.cmd
# if ($LASTEXITCODE -ne 0) { throw 'Stage 3-I functional matrix FAILED' }
```

**Оптимальный порядок:** выбирайте **один** режим на итерацию. Если достаточно места и ресурсов, сразу `--full`: он выполняет всё базовое один раз и после PASS добавляет тяжёлые испытания. Иначе обычный режим. Не запускать оба последовательно без причины — это дублирует дорогостоящие E2E. В каждом прогоне сохранять **точный SHA, PASS/FAIL, фазу отказа, реальные stdout/stderr и подтверждение cleanup**. Ни один тест не должен очищать рабочую БД, Compose, чужой Docker volume или bucket. При FAIL не переходить к следующему сценарию, пока не исправлена причина.

## D. Матрица крупных пакетов: выполнено и открыто

| Пакет | Объём изменений и проверок | Критерий завершения | Статус |
|---|---|---|---|
| **I-1: HTTP/TCP + client GUI** | HTTP/1.0+1.1 cancel, 23 local HTTP, Qt 48, оба GUI ×3, real TCP ×3, backend 334/22 | Полная `--full` матрица на SHA `518db73` | **ACCEPTED / Windows PASS** |
| **I-2: SQL/S3 integrity** | PG17 rollback и реальные SILO fault-injection/restart-replay уже PASS на `518db73`; остаются настоящие mid-transfer S3 128MiB outages, SQL race/security/EXPLAIN | Расширенная негативная матрица и orphan/recovery под конкурентной нагрузкой | **PASS observed host, 10d7f5f** |
| **I-3: Parallel NFR-05** | Реальные 2×128MiB POST/GET ×3 storage, SHA/dedup, CPU/RSS и cleanup | Windows `test_stage3_i_integrity_parallel.cmd --full` PASS на bac3fe1 | **ACCEPTED (observed host); target 4vCPU/8GiB OPEN** |
| **I-4: Target environment / consolidated acceptance** | Реальные 4vCPU/8GiB/SSD + >=1000 Assets, React/Qt parity, S3 recovery, security, retained SHA reports, документация | Сводный PASS на зафиксированном SHA и целевом профиле; `Stage 3-I ACCEPTED` | Development-host 9/9 PASS; аудит выполнен с замечаниями; TARGET DEFERRED to MVP pre-release |

### Что завершено и не требуется переделывать без регрессии

- Stage 2 (в `master`) и прежние GUI 3-provider E2E на проверенных SHA;
- Local PySide6 cancellation и React controlled-route cancellation на SHA `f859ac9`;
- SQLite real incomplete POST / lost 201 / GET cancelled gate на SHA `1d44ae3`;
- PG17 incomplete multipart и lost-response/dedup на SHA `014c8b7` (но не GET cancel);
- Backend 319/22 на SHA `014c8b7` (исторический результат); **более новый PASS 334/22 на `518db73`**.
- Полная прежняя `--full` матрица на `518db73` — ACCEPTED; заново требуется проверить только новую параллельную и расширенную fault-нагрузку.

**Связанные документы:** [acceptance](acceptance.md), [stage3 implementation](stage3_implementation_plan.md), [roadmap](roadmap.md), [testing guide](testing_guide.md), [transfer details](stage3_transfer_cancellation.md), [architecture](architecture.md), [storage](storage.md). Каждую следующую крупную итерацию синхронизировать с README, техническим заданием и обоими GUI README; старые статусы оставлять помеченными как `HISTORICAL SHA`.
