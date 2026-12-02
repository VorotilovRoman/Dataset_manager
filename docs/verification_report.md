> **02.12.2026 — актуальное решение:** Stage 3 development-host regression **ACCEPTED 9/9** (tested SHA 10d7f5f), функциональная аттестация с открытыми замечаниями. По решению владельца TARGET перенесён в обязательный [предрелизный этап MVP](mvp_pre_release_plan.md) вместе с CI/CD; нормативные требования сохранены, TARGET NOT RUN. [Заключительный аудит и остаток работ](stage3_final_audit.md). Исторические статусы ниже относятся к своим SHA, а не к текущим задачам.

> **Stage 3-I, 01.12.2026:** I-2n Windows PASS на `f1f82f5`: React POST Cancel 3/3, GUI 6/6, backend 392/22. Единый `scripts/test_stage3_final.cmd` (9 групп) ожидает запуска. Target NFR 4 CPU/8 GiB/SSD OPEN; дополнительный React POST ingress-byte счётчик не измерен. [Актуальный протокол](stage3_i_acceptance_current.md).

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

## Stage 3-I — реальный S3-store TCP и PostgreSQL SHA race (01.12.2026)

**Принятый Windows SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** 12/12 SQLite contracts, 17/17 S3 fake faults, 5/5 real PG17, 6/6 real SILO, 2 × 128 МиБ parallel на каждом из трёх storage с SHA/dedup/cleanup, **344 passed / 22 skipped** backend; backend uvicorn peaks SQLite/PG/SILO **729,46 / 651,16 / 426,47 МиБ** (на хосте с 24 CPU, **не** 4 vCPU/8GiB/SSD).

**Новый CODE / WINDOWS NOT RUN:** `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — обрывы **backend→S3 PUT** и **S3→backend GET** на теле 128MiB, 503/fail-closed/restart/orphan/SHA; PG17 8 настоящих concurrent contenders на одном SHA, 1 Asset и корректные links/audits, негативная auth/SQL search, `EXPLAIN (ANALYZE, BUFFERS)` и индексы. **19** новых unit-tests, backend ориентир **363/22** (не проверено Windows). Нет автоматического merge и Actions. Сохраняющиеся ниже старые `NOT RUN` — история прежних SHA. [План](stage3_i_s3_tcp_pg_race.md).

---

## Stage 3-I — результаты Windows parallel 128 МиБ приняты (01.12.2026)

**Точный проверенный SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` PASS. SQLite contracts **12/12**, S3 fake faults **17/17**, PG17 real **5/5**, SILO real **6/6**, unit параллельной передачи **7/7**, на каждом из 3 storage одновременно отправлены и загружены **два разных файла по 128 МиБ** (SHA, 2 Asset/link, dedup, cleanup), backend **344 passed / 22 skipped**. Исторический пик RAM uvicorn SQLite/PG17/SILO **729,46 / 651,16 / 426,47 МиБ**, времена циклов **2,836 / 21,956 / 9,336 с**; target 4vCPU/8GiB/SSD **НЕ аттестован**.

**Незакрыто:** physical TCP abort между uvicorn и S3 во время 128MiB PUT/GET, journal/replay/orphan validation; PG17 dedup concurrency, SQL negative security и EXPLAIN; после них target 4vCPU/8GiB/SSD gate. Старые `CODE/WINDOWS NOT RUN` ниже относятся к прежним SHA и сохранены как история. [План](stage3_i_parallel_128.md). `master`/Actions не менять.

---

## Stage3-I — фактический Windows `--full` PASS и следующий кодовый пакет (01.12.2026)

**ACTUAL SHA `518db73ce4722df5eda49b3ef9772105c8945048`:** HTTP 23/23; PySide6 48/48 и live MainWindow SQLite/PG17/SILO 3/3; React Chromium 3/3; TCP fault/reconcile 3/3; backend 334 passed/22 skipped; 16MiB HTTP/8 clients/6 closes, SQLite/PG17/SILO single TIFF 128MiB+1B/413/SHA, PG17 5 real checks и SILO 6 real SDK fault/restart checks PASS. Финальный маркер `STAGE 3-I EXTENDED FULL EXISTING NFR05 BOUNDARY MATRIX PASSED`. CPU/RSS замеры относятся к uvicorn на фактическом Windows-хосте, не к 4vCPU/8GiB target. **NEXT CODE / WINDOWS NOT RUN:** `test_stage3_i_integrity_parallel.cmd --full`, distinct 2×128MiB ×3 providers + 10 new guards, прогноз backend 344/22 (НЕ измерено). [План и критерии](stage3_i_parallel_128.md), [acceptance](acceptance.md).

---

## Stage 3-I — фактическая Windows регрессия `9e240db` и кодовое исправление (01.12.2026)

В журнале `git pull` без изменений, worktree чист, Docker Linux READY; быстрый HTTP preflight **14 passed / 1 failed** (`HTTP/1.0 cancelled original GET`), дальнейшие TCP/PG17/SILO/Qt/React/backend/128MiB NOT RUN. Новый срез: короткий `select` polling для GET/POST headers и body, manual cancel, idle и total deadlines, `Connection: close`, `isclosed()`, Content-Length guard; 8 новых HTTP regression tests (ожидание **23 HTTP/48 PySide6**, backend ориентир **334 pass/22 skip**). **Новый код не проверен на Windows**. [План](stage3_i_batch_plan.md), [приёмка](acceptance.md); GitHub Actions выключены.

---

## Stage 3-I — проверенный Windows SHA `91139c2` (журнал 30.11.2026)

Docker Linux PASS; `--full`: 11/11 guards PASS, incomplete POST, lost 201, two concurrent duplicate POST PASS, **SQLite GET cancel FAIL**. `--local`: 6/6 guards PASS и тот же GET FAIL. Остальные TCP/Qt/React/backend/NFR в обоих прогонах не запущены из-за fail-fast. Новый код `read1` + marker body read и диагностический TCP runner, ещё 2 HTTP + 2 backend tests — **WINDOWS NOT RUN**. Прогноз: 40 PySide6 и 334 backend passed/22 skipped, не измерен. [План](stage3_i_batch_plan.md), [приёмка](acceptance.md). `master` и GitHub Actions без изменений.

---

## Stage 3-I — фактический Windows stop: Docker preflight до тестов (01.12.2026)

SHA `4835689d26558e2cee72abe2f7e349fe315a9601`, чистое дерево, `git pull --ff-only` уже актуален. `--full` вывел `[STAGE3-I MATRIX FAIL] Docker Desktop Linux Engine unavailable` **до старта TCP, Qt, React, backend и 128MiB**; новый тестовый PASS/FAIL отсутствует. Наличие/отсутствие daemon ещё не установлено, т.к. старый CMD подавлял Docker ошибки. Кодовый fix: Python preflight с классификацией причин, явный Docker-free `--local`, 8 дополнительных guards; **новый SHA ещё NOT RUN**. Ранее PG17 GET abort FAIL на `014c8b7` остаётся OPEN. Ожидаемый backend 331/22 и desktop PySide6 38 не измерены. [План](stage3_i_batch_plan.md), [протокол](acceptance.md). GitHub Actions отключены.

---

## Stage 3-I — крупный пакет после реального PostgreSQL GET failure (01.12.2026)

**ACTUAL Windows SHA `014c8b7`:** TCP safety 9/9 PASS; SQLite TCP PASS; PostgreSQL incomplete POST и lost-reply reconciliation PASS, но **cancelled GET FAIL** (`Cancelled real backend GET did not stop correctly`); SILO NOT RUN; backend **319 passed / 22 skipped**. Новый код, **WINDOWS NOT RUN**: удержание HTTP/1.0 detached socket, watchdog абсолютного deadline даже при slow-drip, 4 новых local HTTP теста, concurrent duplicate POST, truncated GET и реальный deadline на трёх backend providers. Общий `scripts/test_stage3_i_extended_matrix.cmd` выполняет TCP+Qt+React×3+backend; явный `--full` добавляет 128MiB boundary и 16MiB/8 clients. Прогноз: **13 HTTP, 5 Qt, 38 full PySide6**, backend **323 passed/22 skipped** (не измерено). Full Stage3-I остаётся OPEN для PostgreSQL/SILO TCP acceptance, S3 intent/replay, SQL security/races, parallel 128MiB, 4vCPU/8GiB/SSD. [План пакетов](stage3_i_batch_plan.md), [протокол](acceptance.md). GitHub Actions отключены, master не трогать.

---

## Промежуточная верификация Stage 3-I (01.12.2026, ветка stage3)

На проверенном Windows SHA `1d44ae3` зафиксированы real SQLite TCP abort и lost-POST-201-response reconciliation PASS, 4/4 runner-safety, backend 314 passed / 22 skipped; раньше прошли Qt и React E2E на трёх провайдерах. **Новый provider TCP runner PG17/SILO имеет статус только CODE / WINDOWS NOT RUN**: 5 новых fail-closed unit tests и отдельные `docker --rm` для каждого провайдера; общий скрипт `scripts/test_stage3_tcp_abort_three_providers.cmd`. Открыты глубокие S3/SQL faults и параллельная NFR-05 128MiB. Это приложение к историческим отчётам, не заявление о завершённой полной приёмке Stage 3-I. [План](stage3_transfer_cancellation.md), [матрица фактов](acceptance.md).

---

# Протокол проверки реализации этапа 1

Проверено в среде сборки, без запущенных Docker/PostgreSQL/MinIO сервисов. **Результат backend-тестов: 11 passed.**

| Проверка | Результат |
|---|---|
| Python-код: синтаксис/импорты | PASS (`compileall`, pytest imports) |
| SQL-схема SQLite: Alembic bootstrap, повторный запуск | PASS |
| SQL probe: JSON + binary + cleanup | PASS |
| API: `live`, `ready`, `status`, `self-test`, API-token, request_id | PASS |
| S3: имитация S3 API, schema.json, запись и чтение, cleanup | PASS (fake S3, не MinIO) |
| S3: запуск без SQL-доступа / отсутствуют локальные файлы | PASS (fake S3) |
| SQL DDL на PostgreSQL | PASS (компиляция DDL, без live PostgreSQL) |
| Docker Compose | YAML parsed; не запускалось |
| Frontend TS / TSX | Syntax parsed (TypeScript transpileModule), без npm-зависимостей |
| Реальная Vite/npm сборка | НЕ ПРОВЕРЕНА (npm registry не ответил в среде сборки) |
| Live PostgreSQL / Live MinIO | НЕ ПРОВЕРЕНЫ (Docker недоступен в среде сборки) |

Итоговая приёмка по ТЗ требует запуска **трёх реальных профилей** и smoke test в каждом. Не считать имитацию S3 равнозначной проверке MinIO.

Для команд и шагов см. [acceptance.md](acceptance.md).

## Дополнение 1.1 — изменения и границы проверки

В обновлении Python suite: **17 passed** (исходная сборка: 11 passed). Smoke test с настоящим FastAPI + SQLite выполнен отдельно.

Добавлены `scripts/switch_{sqlite,postgres,s3}.cmd`, `scripts/switch_storage.ps1`, сохраняемые локальные профили `config/storage-profiles.local.json`, `scripts/verify_stack.py`, `scripts/test_storage.cmd` и реальный Playwright E2E (`frontend/tests/e2e/storage.spec.ts`). Docker Compose S3 использует `pgsty/silo:RELEASE.2026-11-12T00-00-00Z`.

Backend/unit-тесты и локальный HTTP smoke SQLite проверяются в среде сборки. **Новые** Windows PowerShell/Docker-контейнеры и браузер Playwright необходимо проверить на компьютере пользователя; результат предыдущей ручной диагностики не является доказательством, что новые сценарии переключения уже выполнялись.

## Дополнение 1.2 — автозапуск и очистка frontend для тестов

Исправлен отказ `Frontend is not serving the expected React root` при отсутствии вручную запущенного Vite. `scripts/test_storage.ps1` теперь автоматически запускает временный Vite на свободном порту 5173, ждёт готовности и завершает созданный им процесс по окончании тестов (в том числе при ошибке). При уже работающем frontend этого проекта процесс не затрагивается. При чужом сервисе на 5173 тест выдаёт явную ошибку и не завершает посторонние процессы.

Дополнен `verify_stack.py`: HTML frontend проверяется по названию проекта, React root и скрипту `src/main.tsx`, чтобы не принять страницу другого проекта за успешный frontend. Добавлены 5 unit-проверок распознавания страницы. **Локальные Python-тесты: 22 passed.**

**Граница проверки:** PowerShell 5.1, запуск Node/Vite на Windows и Playwright Chromium в этой среде не выполнялись. Для их приёмки на Windows применяются пункты A12–A17 в [acceptance.md](acceptance.md).

## Дополнение 1.2.1 — исправление HTTP-проверки Vite

Получен Windows-лог: `switch_sqlite.cmd` успешно запустил SQLite backend, **22/22** теста прошли, PowerShell запустил временный Vite и подтвердил `[Frontend] Ready`; последующий Python smoke-test выдавал `Port 5173 does not serve this project's React/Vite page`. Причина: единый HTTP helper в `scripts/verify_stack.py` выставлял `Accept: application/json` для всех запросов, включая HTML-документ. В Vite это может приводить к ответу 404 (HTML fallback зависит от `Accept`).

Исправление: передача `Accept: text/html` при запросе frontend и сохранение `application/json` для API. Добавлен регрессионный тест имитации HTTP-сервера, отдающего HTML только по браузерному Accept. **Python-тесты в среде сборки: 23 passed**. Реальный повторный прогон `test_storage.cmd` и Playwright на Windows после данного исправления пока не подтверждён.


## Дополнение 1.2.2 — устранение неоднозначного селектора в Playwright

На Windows подтверждено: `test_storage.cmd` успешно проходит 23 Python-теста, автоматически запускает Vite, проверяет доступность React и диагностирует SQLite через API (`frontend_http=passed`, `sha256_valid=true`). Следующий браузерный тест останавливался на Playwright `strict mode violation`: текст `sqlite` одновременно отображается в карточке режима (`<small>`) и в таблице активной конфигурации (`<code>`). Это **ошибка тестового селектора**, а не хранилища или React.

В `frontend/tests/e2e/storage.spec.ts` проверка провайдера ограничена конкретной карточкой «Режим хранения» (`article.metric-card`) и проверяет как режим (`SQL` или `S3`), так и название провайдера (`sqlite`, `postgresql`, `s3-compatible`). Никакие значения в UI и логика API не изменялись.

**Приёмка исправления:** запустить `scripts\test_storage.cmd` на Windows; ожидать успешную браузерную проверку на SQLite, затем PostgreSQL и S3. Полный браузерный прогон после изменения **ещё не подтверждён**. Предупреждения pytest о зависимостях не влияют на данный сбой.

## Итоговые результаты на Windows — 17.11.2026

После исправления v1.2.2 получены реальные логи `scripts\test_storage.cmd` во всех трёх профилях:

| Профиль | Python (pytest) | HTTP backend/frontend | React Playwright | Cleanup Vite |
|---|---|---|---|---|
| SQLite | 23 PASS, 2 warnings | PASS, `provider=sqlite`, `sha256_valid=true` | 1 PASS | PASS |
| PostgreSQL | 23 PASS, 2 warnings | PASS, `provider=postgresql`, `sha256_valid=true` | 1 PASS | PASS |
| S3 / SILO | 23 PASS, 2 warnings | PASS, `provider=s3-compatible`, `sha256_valid=true` | 1 PASS | PASS |

В каждом профиле итоговое сообщение: `Storage test suite PASSED (Python + live HTTP + browser)`. Лог PySide6: `Ran 8 tests ... OK`; пользователь подтвердил обычный запуск desktop как из скрипта, так и из PyCharm. Предупреждение `QFontDatabase: Cannot find font directory` не прервало тесты; `ResourceWarning` указывает на сетевой ресурс в тестовом окружении и должен быть устранён планово.

**Интерпретация:** эти результаты заменяют устаревшие отметки «не подтверждён» в предыдущих подразделах протокола для именно тех тестов, которые затем были успешно выполнены. Они **не** доказывают физическое отключение альтернативного хранилища, работу полных Compose-профилей или успешное выполнение desktop-диагностики с каждым живым провайдером.

Актуальный перечень открытых проверок — [stage1_status.md](stage1_status.md).


## Дополнение 1.3 — подготовка полной независимой проверки

Созданы три изолированных Compose-профиля с временными ресурсами, живой PySide6 GUI acceptance против API и GitHub Actions workflow. В исходном окружении выполнены **30/30 Python-тестов**, включая новые unit-проверки формирования профилей и изоляции сервисов. `infra/compose.yml` поддерживает назначение свободных host-портов без изменения дефолтных `8000`, `5173`, `9000`, `9001`. Дополнены файлы примеров окружения для корректной интерполяции переменных во всех Compose-профилях.

**Ожидают подтверждения на Windows/CI:** реальный запуск Docker Compose, браузерная матрица и live PySide6 на всех трёх провайдерах, а также успешные jobs GitHub Actions. Не считать эти проверки пройденными по одному факту добавления кода. Подробности: [testing_guide.md](testing_guide.md).


## Итоговая локальная интеграционная приёмка — 18.11.2026

Получен журнал `scripts/test_stage1_matrix.cmd`: **46 backend pytest PASS**, **8 desktop unit/GUI PASS**, SQLite/PostgreSQL/S3 отдельными Compose-проектами, **3 Playwright PASS**, **3 PySide6 GUI live PASS**, сохранность S3-объекта после пересоздания backend, очистка собственных тестовых Compose-ресурсов. Финал: `STAGE 1 FULL MATRIX PASSED`. Более ранние пункты этого исторического протокола со статусом «не проверено» для указанных тестов больше не актуальны. GitHub Actions пока без фактического лога.

### v1.3.4 — предупреждения

Исправлены зависимости для AnyIO/Starlette, путь Qt к Windows Fonts и закрытие HTTPError. Проверка в текущей среде: 51 backend PASS; 11 desktop PASS, 1 Qt GUI SKIP (PySide6 отсутствует). **Реальная Windows-проверка устранения всех предупреждений ожидается**, как и запуск CI на GitHub. Используйте `docs/testing_guide.md` и `docs/github_actions.md`.
