> **02.12.2026 — Stage 3 Closeout ACCEPTED (development host), 9/9 PASS** на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`. Backend 416 passed/22 skipped, PySide6 51/51, Qt stability 8/8, React 12/12 выполненных E2E, live gallery обоих GUI на всех трёх хранилищах, seed 3/3, 1000 PNG и 2×128 МиБ на каждом, Git audit 1512 blobs PASS. Функциональный объём Stage 3 принят в испытанных границах; TARGET/CI/CD — обязательный Stage 6.5, NOT RUN. [Протокол и ограничения](stage3_closeout.md). Следующий функциональный этап — Stage 4. Исторические записи ниже сохраняются для трассировки SHA.

# Stage 3-I — текущая приёмка и только открытые проверки

Дата актуализации: 02.12.2026. Git SHA каждого PASS фиксирует **именно испытанный
код**. Новые коммиты не получают статус PASS автоматически.

## 02.12.2026 — финальная регрессия Stage 1–3: 9/9 PASS (development host)

Испытанный SHA `10d7f5f6fd97d699fa7ceb4b44ad3efd155c97bc`, чистый worktree перед запуском. Источник: пользовательский Windows-журнал `stage3_final_v7.log` (вставленный текст 20261202-090438, 1987 строк). Команда `scripts/test_stage3_final.cmd`; exit 0, GROUPS PASS=9 FAIL=0 EXPECTED=9. Windows 11 / 24 logical CPU / 136763199488 bytes RAM (~127.37 GiB), TEMP SSD, Docker Linux reported memory 62.48 GiB. Это не целевой стенд.

| Группа | Фактический результат |
|---|---|
| 01 | PASS: Stage 1–2, изолированные Compose SQLite/PG17/S3, REST, React 9/9 + 3 intentional gallery skips, PySide6, seed full 3/3 (dry-run/apply/idempotency/conflict/restart), disposable cleanup. |
| 02 | PASS: TypeScript/Vite production build. |
| 03 | PASS: real TCP faults 3/3, Qt live gallery 3/3, React live gallery 3/3, local HTTP 23/23, backend 411 passed/22 skipped, SQLite 16MiB/8 clients/6 real socket closes, exact 128MiB boundary/+1 byte 413/SHA all three. |
| 04 | PASS: SQL/S3 integrity, migrations, rollback, parallel distinct 2x128MiB all three, SHA/dedup/cleanup. |
| 05 | PASS: physical S3 backend-to-store PUT/GET and journal TCP faults, restart/replay, no phantom/orphan in tested scenario, PG17 8-client SHA/link/unlink race and EXPLAIN. |
| 06–08 | PASS: 1000 genuine 1MiB PNG per provider, page size 50, 5 warmups, 30 timings, complete pagination and 2 sample SHA per provider. |
| 09 | PASS: 1421 tracked text blobs, no known secret patterns/private files. |

Backend 411/22 twice (26.44 and 23.56 s; same suite, not 822 unique tests), Qt local 50/50 and stability 4/4 twice. React POST Cancel real network abort and reconciliation, committed_membership=0 all providers. CDP does not measure bytes accepted at server ingress. Earlier Qt native failure and HTTP timeouts not reproduced; precise historical root causes not proven. SQLite, PostgreSQL and S3 seed and stale-revision regression now verified on same SHA. Expected negative HTTP responses in fault tests are not group failures.

| Metric | SQLite | PostgreSQL17 | SILO/S3 |
|---|---:|---:|---:|
| Catalog wall s | 52.100 | 66.808 | 143.474 |
| Catalog p50 ms | 14.561 | 17.263 | 12.687 |
| Catalog p95 ms | 16.112 | 20.588 | 13.749 |
| Catalog max ms | 16.306 | 39.532 | 14.012 |
| Catalog uvicorn peak MiB | 101.55 | 107.05 | 96.88 |
| Single exact 128MiB POST s | 0.960 | 9.645 | 3.379 |
| Single boundary uvicorn lifetime peak MiB | 470.74 | 364.68 | 341.38 |
| Parallel 2x128MiB cycle s | 2.962 | 21.909 | 8.818 |
| Parallel uvicorn lifetime peak MiB | 729.33 | 650.79 | 426.23 |

NFR-04 p95 below 2000 ms on observed development host; NFR-05 exact size, rejection +1 byte and integrity PASS on observed host. These process peaks are not whole-system peaks, Docker stats are snapshots. CURRENT whole-host 6/6 PASS was obtained separately at `bda0112bec28fe1f6be920610b9bd1b075fe6a16` on 20-CPU/31.64-GiB host; do not combine hardware or imply latest full matrix measured whole-host resources. TARGET workload still NOT RUN, full certification NOT granted. On suitable Windows 4-logical-CPU / 8 GiB / SSD host with matching local Docker limits run `scripts/test_stage3_i_resources_target.cmd --full` and retain summary JSON and log; verify SSD backing Docker data and effective limits separately. Final requirements/architecture/documentation audit, diff check and formal acceptance/PR remain open. No merge, no GitHub Actions. No additional mandatory functional scope introduced. Prior dated entries are historical evidence, not current pending actions.

## Принято на Windows

| Пакет | Испытанный SHA | Подтверждённый результат |
| --- | --- | --- |
| **I-2m — реальная отмена React GET** | `01de8f51c21839f448d844b823a4f5e2d3148399` | **6/6 GUI E2E PASS** (React/Chromium + PySide6 × SQLite/PG17/SILO); TypeScript PASS, backend **391 passed / 22 skipped**, exit 0. Для каждого React провайдера CDP `Network.loadingFailed` после настоящих байтов HTTP-ответа, исходный файл повторно скачан byte-exact. React SQLite Fetch/CDP 26 186/27 686 байт; PG17 26 186/26 186; SILO 27 686/29 186 |
| **I-2l — реальная отмена PySide6 GET** | `7c29c2d415c70ef96843139d6e4033524396a090` | Qt TCP body stall, пользовательская кнопка Cancel, сохранённый destination, без `.part`, QThread завершён, повторный SHA/byte-exact GET на всех трёх хранилищах; 390/22 |
| **I-2k — React проверка оригинала** | `f00341b90296f512c83c3835c9dc925202dadd0b` | Ошибки SHA-256 и размера блокируют выдачу скачивания; восстановление через реальный backend; 6/6 E2E; 389/22 |
| **I-2h — S3 journal, PG17 concurrency** | `ba564574600aefabf1a7b2c1c9695c2d66b2d85c` | S3 PUT/GET 128 МиБ, физические отказы journal/link/audit/intent-delete/new Asset с replay без дублей, SHA; PostgreSQL 17 SHA/dedup/link/unlink race, 8 клиентов; 385/22 |
| **I-2i — Windows hardware preflight** | `f7c823fe9ba82fe50dfd33bfd9415c990bed3aa2` | 4/4 unit PASS, текущий Windows-хост — 24 logical CPU, 136763199488 байт RAM и SSD. Корректный FAIL-CLOSED для цели 4 CPU/8 GiB/SSD. Нагрузочная аттестация целевого профиля НЕ выполнялась |

Windows-журналы I-2m: `stage3_i_react_fetch_telemetry.log`,
`stage3_i_react_tcp_full_matrix.log`. Предыдущие два FAIL I-2m
(`480aae5` — сохранённый поисковый фильтр; `fed91bc` — недостаточная
CDP-телеметрия) исправлены и перепроверены: подтверждение относится
только к `01de8f5`. Начальное PowerShell `NativeCommandError` для
`unittest` — вывод stderr при `2>&1`; тесты закончились `OK`, exit 0.

## I-2n — Windows PASS (01.12.2026)

Испытанный SHA `f1f82f597ebb9bad59c15f6e7751a97373d5b083`.
Логи `stage3_i_post_cancel_sqlite.log` и `stage3_i_post_cancel_full.log`.
Подтверждены TypeScript, 6/6 GUI E2E, Qt local 48/48, React safety 6/6,
backend **392 passed / 22 skipped (24.33 s)**, exit 0.
React POST: SQLite, PostgreSQL 17 и SILO/S3 — настоящие HTTP-запросы,
`net::ERR_ABORTED`, UI Cancel, reconciliation PASS,
`committed_membership=0` у всех трёх. React GET и Qt GET также PASS.
CDP не измеряет количество байтов, фактически принятых сервером в POST;
не считать его доказательством этой величины. I-2n CLOSED в проверенном объёме.

## Финальная матрица — единый запуск

`scripts/test_stage3_final.cmd` — последовательный запуск 9 независимых
групп: Stage 1/2 (Stage 2 full seed/catalog включает проверки Stage 1
на тех же изолированных Compose-профилях), React build, Stage 3 extended
GUI/TCP/HTTP fault + 128MiB boundary, integrity/parallel 2x128MiB,
S3 physical journal/PG race, три полных каталожных нагрузочных прогона,
Git audit. Каждая группа использует существующие сценарии; никаких новых
функциональных требований не добавлено. Отдельные группы могут повторять
backend regression; их результаты не суммировать как уникальные тесты.
Wrapper подтверждён финальным прогоном 9/9 на SHA 10d7f5f; исторические отказы см. ниже. Записывать точный HEAD,
все PASS/FAIL, итог 9/9 и exit code. Независимые группы продолжаются
после отдельного FAIL, но финальная матрица не получает PASS при любом FAIL.
Требуются существующие зависимости, запущенный Docker Linux Engine, Node,
Chromium и чистый Git. Не запускать несколько матриц одновременно.

## Оставшиеся критерии (историческая запись; новое решение в начале)

- **Выполнено:** финальный Windows development-host прогон единой матрицы 9/9.
- **Перенесено в MVP pre-release (NFR-04/05):** выделенный 4 vCPU/8GiB/SSD стенд и ресурсные
  пики всей системы при 2x128MiB. Текущий 24-CPU/127GiB хост не подходит.
  `test_stage3_i_resources_target.cmd --full` измеряет whole-host peaks;
  доказательство SSD Docker data и эффективных ограничений отдельно. Аттестация DEFERRED / NOT RUN до MVP pre-release.
- **Дополнительный:** server-ingress счётчик реально принятых POST bytes
  непосредственно для React UI Cancel. Отдельный существующий
  `test_stage3_tcp_abort_three_providers.cmd` уже проверяет неполный
  multipart, отсутствие phantom Asset и lost-response reconciliation
  на всех трёх провайдерах; browser POST Cancel подтверждён I-2n.
  Новую расширенную инструментацию не включать в обязательную
  функциональную регрессию без отдельного требования.

Не добавлять новые необязательные функциональные этапы перед приёмкой.
`master` не менять; GitHub Actions не запускать.

## Инструментарий whole-host resource sampling (02.12.2026)

Добавлены два режима current/target, общий монитор и unit/self-test, smoke/full
на трёх провайдерах для NFR-04 и NFR-05. [Инструкция и ограничения](stage3_i_host_resources.md).
CURRENT full 6/6 подтверждён на bda0112; TARGET full NOT RUN. Финальная девятигрупповая матрица остаётся независимой.

## 02.12.2026 — фактический Windows прогон c34855c

SHA `c34855c69b1ab08879d613a9393d84bb1356b9dd`, Windows 20 logical CPUs / 33968644096 bytes RAM / TEMP SSD. Final **6/9 PASS**: 02–05, 07, 09; 01 FAIL (48 Qt tests OK, process exit 3221226356 / 0xC0000374, later same 48 PASS in group 03), 06 FAIL (SQLite POST #250, 249 confirmed, WinError 10060), 08 FAIL (S3 POST after >=130, WinError 10060). Backend 404/22; real Qt/React E2E and all exact 128MiB boundary and parallel tests PASS. PG17 catalog 1000, p95 64.943 ms. CURRENT self-test + TARGET self-test each 16/16 unit + native sampling PASS. CURRENT full: all three parallel workloads PASS; SQLite/PG/S3 catalog launcher import failures before load, overall FAIL. TARGET correctly rejected 20 CPU/31.64 GiB host before load; target workload NOT RUN. Whole-host sampled RAM peaks for parallel SQLite/PG/S3: 26955452416/27266740224/27078393856 bytes; CPU peaks 62.90/100/87.69 percent; minimum commit headroom 3601924096/1694519296/2596319232 bytes. Not an attribution of all host use to IDM. Logs supplied by user: stage3_final.log, stage3_resources_current.log, stage3_resources_target.log.

Correction: use existing direct-file entrypoints for catalog and retain module entrypoint for parallel. New subprocess --help regression checks actual imports without workload. Add HTTP phase/elapsed and provider upload index/backend tail diagnostics, no retry or timeout relaxation. Native heap corruption and catalog timeout root causes remain OPEN. Windows verification of correction NOT RUN; no claims of new PASS. Re-run failed groups and CURRENT, target separately on suitable host.

## 02.12.2026 — CURRENT full accepted on bda0112

User Windows log: `Вставленный текст(20261202-000537).txt`, exact tested SHA `bda0112bec28fe1f6be920610b9bd1b075fe6a16`. 17/17 resource/target unit tests, Docker Linux READY, six workload runs PASS, [RESOURCE FINAL] PASS, exit 0. All catalog entrypoints now execute; prior SQLite/S3 POST timeouts not reproduced (root cause remains unproven). 1000 genuine 1MiB PNG per provider, complete pagination, two sample SHA checks per provider, 30 latency measurements. Parallel distinct 2x128MiB, SHA/dedup/cleanup PASS for each provider.

| Provider | Workload | Load wall s | p95 ms | Host peak CPU % | Host mean CPU % | Host peak used RAM bytes | Host RAM delta bytes | Minimum commit headroom bytes | Backend peak MiB | Samples |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SQLite | parallel | 15.495 | — | 63.46 | 28.33 | 25746853888 | 1144025088 | 3527692288 | 730.06 | 120 |
| SQLite | catalog | 215.223 | 45.005 | 88.97 | 30.31 | 25373941760 | 1040687104 | 3012898816 | 104.27 | 1080 |
| PostgreSQL17 | parallel | 113.882 | — | 87.55 | 34.31 | 27074420736 | 2482438144 | 1652363264 | 657.23 | 639 |
| PostgreSQL17 | catalog | 261.475 | 59.309 | 100 | 34.84 | 27881418752 | 2725445632 | 47271936 | 109.89 | 1352 |
| SILO/S3 | parallel | 29.753 | — | 100 | 51.69 | 28215140352 | 573485056 | 1216745472 | 427.04 | 225 |
| SILO/S3 | catalog | 382.589 | 34.465 | 100 | 35.76 | 26697445376 | 1058004992 | 3205517312 | 99.89 | 1918 |

Host: 20 logical CPUs, 33968644096 bytes physical RAM. Measurements include unrelated host processes and Docker VM. Sampled maxima, not continuous peaks; largest sample interval 0.547 s. PostgreSQL catalog minimum commit headroom only 47271936 bytes (~45 MiB), environmental risk, not proven cause of previous failures. CURRENT accepted on observed host; no claim of 4CPU/8GiB certification. TARGET rejection already verified at c34855c. Stage1/2 rerun and consolidated final 9/9 remain open; native Qt heap corruption not proven fixed. Target full remains open. No new functional scope.

## Repeated Stage1/2 Qt native shutdown failure

User rerun: backend 405 passed / 22 skipped; all 48 desktop assertions OK, then Windows exit 3221226356 (0xC0000374), regression exit 1. Compose acceptance not reached. Candidate fix: explicitly queued QObject slots for worker callbacks and finish, wait for native thread termination before release, refuse close if wait times out; explicit deferred deletion in desktop test and GUI-thread callback regression. Stage1 runner aligns offscreen/no-user-site environment with desktop wrapper and enables faulthandler. No exit-code suppression. Root cause not proven; Windows validation pending. CURRENT evidence remains at bda0112; because production Qt code changed, repeat Qt live tests and final matrix before acceptance.

## Gallery isolation on 578caec

Python 3.12.10 x64, PySide6/Shiboken 6.12.0. User supplied qt_isolation.log and empty qt_windows_crash.log. 20/21 independent module processes exit 0; gallery second run exits -1073741819 after all five assertions OK, faulthandler reports access violation and heap corruption without Python frame. Other six modules 3/3 each. Earlier full suite 49 assertions OK but two native failures in three observed runs. No specific DLL or exact corrupting operation established. Candidate correction: gallery tests explicitly close and delete owned widgets with deferred-delete dispatch and validate native wrapper invalidation, add repeated viewer lifecycle test; retain a single scene-owned pixmap item on replacement; release closed modal viewers rather than accumulate parent-owned dialogs. No dependency downgrade, no process exit masking. Windows verification pending; isolated gallery and combined Qt suite must both exit 0 before final acceptance. CURRENT resource results unchanged as backend/storage untouched.

## Permanent Qt stability gate

`scripts/test_qt_stability.cmd` defaults to three fresh gallery processes and one full Qt suite. `--full` runs 20 gallery + 3 full suites; `--isolate` runs each discovered test module three times. All runs continue after failure, any nonzero native exit or timeout fails the gate. Integrated default gate in Stage1/2 and test_frontend_2 (thus Stage3 Qt/final). Existing nine final groups unchanged. No Docker required for standalone gate. Windows validation pending. Full diagnostic command: `scripts/test_qt_stability.cmd --full`. Unit tests cover scheduling, native failure propagation, timeout and success.

## Windows acceptance on 3a724af

Standalone Qt stability: full 23/23 twice, quick 4/4, isolate 21/21, total 71/71 processes exit zero (758 repeated test executions). Integrated quick gates in groups 01 and 03 also PASS; real Qt gallery E2E all three providers PASS. Backend 409 passed/22 skipped. Final matrix 8/9 PASS: groups 02–09 PASS including all three 1000-image catalogs and 128MiB scenarios; group 01 fails SQLite CLI seed after successful REST/React/Qt catalog checks: Unsupported catalog migration revision: 0003_asset_search. Root cause: CLI explicitly allowed only 0002; allow both known compatible revisions, preserve read-only/no auto-migration and unknown revision rejection. Add real SQLite CLI regression for both revisions, dry-run/apply/repeat and unknown revision. New correction not yet executed on Windows. Target profile remains unverified (24 CPU, 136763199488 bytes RAM, SSD observed). Qt crash not reproduced in observed runs; exact native root cause not proven.

## Stage1/2 rerun on d6ad22d

Windows: backend 411 passed/22 skipped, Qt quick 4/4 and 50 tests OK, SQLite full Compose/REST/React/Qt/seed PASS (dry-run, 3/10/30 apply, idempotency, audit, foreign conflict and restart). PostgreSQL React catalog E2E fails after refresh and second edit: updated project button not found within 5s, 2 passed/1 failed/1 skipped. PG seed and S3 not reached; overall exit 1. Source review identifies stale rows remaining actionable during asynchronous refresh, permitting edit with old revision. Candidate fix immediately invalidates displayed page on reload and disables edit/delete during loading. Existing browser regression now holds real project GET requests until stale rows are proven unavailable, then verifies second PATCH HTTP 200 and returned name. Original trace not supplied, so exact cause of observed failure remains unconfirmed until rerun. No timeout increase or retry. Windows and build verification pending.

## PostgreSQL rerun on 63ea242

Windows: 411 passed/22 skipped, Qt quick 4/4, Compose PostgreSQL and storage self-test PASS. Browser CRUD fails in new test interception with `route.continue: Route is already handled!`; other two browser tests PASS, gallery intentionally skipped. Seed not reached; exit 1. Test harness correction: one-shot route scoped to table GET URL (limit=20), explicit interception barrier before checking stale rows, release without concurrent unroute, assert returned revision before second PATCH. Application code unchanged; original UI race fix remains pending full E2E verification. No retry or timeout relaxation. Windows rerun required.

## PostgreSQL acceptance on 217d7df — PASS

User Windows log, clean worktree, exact SHA `217d7df539de08c664f50b2133af5c4aa947e546`. `test_stage2_catalog.cmd --profile postgres`: exit 0. Backend 411 passed / 22 skipped (22.87 s), Qt stability 4/4 processes and full 50/50 tests (17.217 s). PostgreSQL isolated Compose, storage self-test, React CRUD including controlled refresh/revision regression and successful second PATCH, pagination/search, storage diagnostic: 3 passed / 1 intentional gallery skip (4.1 s). Real PySide6 GUI and catalog CRUD, stale 412, referenced Domain 409, archive, soft-delete, QThread and SHA-256 PASS. PostgreSQL seed dry-run, 3/10/30 apply, idempotency, audit, foreign conflict, REST and restart PASS; temporary containers and volumes removed. Both PARTIAL MATRIX PASSED markers expected for single profile. No application or test code changed in this documentation commit. Prior SQLite seed evidence at d6ad22d; all-profile regression and consolidated 9/9 on final code remain required, including S3 seed and React catalog regression. Target 4vCPU/8GiB/SSD attestation remains OPEN; observed Qt stability does not establish exact historical crash root cause.

## Closeout implementation, 02.12.2026

Code changed after accepted 10d7f5f. Commits e9ccdf5 (repository streaming/SQLite/readiness/display/membership), f4fb75d (GUI date/membership/full display), 22c7405 (metadata CAS/journal + integrity inventory), 9e80a0b (both GUI metadata and live controls, PG dedup memory), 819aae6 (lifecycle safeguards, acceptance runner). [Details and limits](stage3_closeout.md). All new repository and real provider tests NOT RUN. New full regression one command test_stage3_closeout.cmd --full. TARGET and CI/CD unchanged deferred Stage 6.5. Prior 9/9 retained as historical, not current PASS.

## 02.12.2026 — Closeout Windows acceptance: 9/9 PASS

Tested SHA `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`. Source: owner-provided `stage3_closeout_full.log`, command `scripts/test_stage3_closeout.cmd --full`. Git diff gate passed (matrix started); final marker GROUPS PASS=9 FAIL=0 EXPECTED=9 and DEVELOPMENT-HOST FINAL REGRESSION PASSED. Shell exit-code line is not included in this attachment; successful final marker is present. Windows 11, 24 logical CPUs, 136763199488 bytes RAM, TEMP SSD; Docker memory limit reported 62.48 GiB. Not target hardware.

| Group | Observed |
|---|---|
| 01 | PASS: 416 passed/22 skipped, Qt 51/51, stability 4/4, SQLite/PG/S3 Compose, catalog REST, React 9 executed E2E + 3 intentional gallery skips, native catalog CRUD, seed full 3/3, cleanup |
| 02 | PASS: tsc and Vite production build |
| 03 | PASS: TCP faults 3 providers, local HTTP 23/23, Qt gallery 7/7, Qt full 51/51 and stability 4/4, Qt and React live galleries 3/3 each, backend 416/22 repeated, 16MiB eight-client GET/six socket closes, 128MiB boundaries and SHA all three, real PG Asset 5 passed, real MinIO 6 passed |
| 04 | PASS: SQL/S3 integrity and rollback, query budget, fake-S3 metadata recovery/readiness, 2x128MiB distinct Assets, SHA/dedup and cleanup all three |
| 05 | PASS: physical S3 PUT/GET/link/audit/intent-delete/new-Asset journal TCP faults and replay, PG17 eight-client SHA/link/unlink race |
| 06–08 | PASS: 1000 genuine 1MiB PNG per provider, 50 per page, five warmups, 30 timings, complete pages, two sample SHA each |
| 09 | PASS: 1512 tracked text blobs, no known secret patterns/private files |

New actual PySide6 gallery scenarios explicitly report full-display/membership/metadata/integrity/date-filter/disconnect PASS for all three providers. React gallery E2E passes all three; the test exercises actual membership buttons and description/integrity/date filter. Shared REST parity confirms membership, display, integrity report, metadata ETag / HTTP 428/412/422 and original bytes, including real PG and real MinIO. Local tests include TIFF original dimensions, bounded SQLite source reads, metadata CAS, corrupt preview and fake-S3 metadata journal recovery. Real physical S3 journal tests are existing create/link fault scenarios, not a dedicated physical TCP failure during user-description PATCH. Expected 401/412/413/422/428/503 are negative scenarios, not failed groups. Qt 8/8 stability processes over two embedded gates; no observed native crash. Temporary SQLite lock released on second cleanup attempt. Ordinary backend suite ran twice (27.78/27.74s); do not sum repeated tests or count 22 skipped as pass.

| Metric | SQLite | PostgreSQL17 | SILO/S3 |
|---|---:|---:|---:|
| Catalog wall s | 50.067 | 68.796 | 148.032 |
| Catalog p50 ms | 13.199 | 17.680 | 12.880 |
| Catalog p95 ms | 17.336 | 20.236 | 14.149 |
| Catalog max ms | 33.545 | 20.258 | 14.737 |
| Catalog backend peak MiB | 100.00 | 106.70 | 98.43 |
| Single 128MiB POST s | 1.211 | 10.715 | 3.644 |
| Single boundary backend lifetime peak MiB | 343.75 | 366.06 | 255.79 |
| Parallel 2x128MiB cycle s | 3.301 | 20.781 | 9.218 |
| Parallel backend lifetime peak MiB | 427.79 | 652.56 | 427.04 |

Compared with 10d7f5f on same reported host class, SQLite parallel peak 729.33 -> 427.79 MiB (-41.35%), single boundary 470.74 -> 343.75 (-26.98%); S3 single boundary 341.38 -> 255.79 (-25.07%), parallel essentially unchanged 426.23 -> 427.04; PG parallel 650.79 -> 652.56. These are separate observed runs, not controlled benchmark repeats; backend lifetime RSS only, not whole-host or container peaks. All p95 below 2000ms; +1 byte 413 and original SHA PASS. No target certification. Earlier CURRENT 6/6 at bda0112 remains separate historical evidence.

Decision: **Stage 3 / Closeout ACCEPTED on development host in implemented functional scope; TARGET and CI/CD deferred to mandatory Stage 6.5.** A-01/A-03, FR-003 UI, FR-014 date controls, FR-015 first-frame full-pixel view and membership list, description PATCH and FR-016 bounded active-asset read-only diagnostic are accepted within tested scope. A-02 improvement verified, residual fresh PG BYTEA and decoder memory risks assigned to release resource assessment; no constant-memory claim. Class/annotation filters Stage 4, full integrity/orphan jobs and repair Stage 6, target corpus/reproducible install/public delivery and CI/CD Stage 6.5. No raw 16-bit measurement or multi-frame navigation claim. CDP ingress byte counter not measured. No code changes or fresh tests in documentation acceptance commit. No merge or CI run. Stage 4 may be planned from this baseline; formal PR/merge requires owner decision.

