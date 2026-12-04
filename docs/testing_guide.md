# Руководство по тестированию

> **Актуально 04.12.2026:** Stage 0–5 ACCEPTED / MERGED на рабочем ПК. PR #6 merged, master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`; свежий full 14/14 на `d762679495908a8fab2b7e30a4d7fbfe5583df1e`. [Stage5 acceptance](stage5_acceptance.md). Stage6 — [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), CODE NOT STARTED. TARGET/CI/CD — Stage6.5 NOT RUN.

Все команды из корня, локальная .venv, Python 3.12, Node/npm/Chromium; Docker Linux Engine для full. После переноса — fix_test_dependencies.cmd, pip check, fix_portability.cmd. Не запускать матрицы одновременно.

| Назначение | Скрипт в scripts/ |
|---|---|
| Backend | test_backend.cmd |
| Desktop | test_frontend_2.cmd |
| Qt stability | test_qt_stability.cmd [--full / --isolate] |
| React build | test_stage3_react.cmd |
| Рабочее хранилище smoke | test_storage.cmd |
| Stage 1 | test_stage1_matrix.cmd |
| Stage 2 | test_stage2_catalog.cmd --profile all |
| Closeout local | test_stage3_closeout.cmd --local |
| Closeout full | test_stage3_closeout.cmd --full |
| Stage 4 focused | test_stage4_closeout.cmd |
| Stage 0–4 final | test_stage4_final.cmd --full |
| Stage5 full (ветка stage5) | test_stage5_full.cmd |
| Stage6 full (PLANNED, пока отсутствует) | test_stage6_full.cmd |

Full: git diff --check и 9 групп, disposable Compose/DB/volumes, seed, build, extended GUI/TCP/HTTP/128MiB, integrity/parallel, S3 journal/PG race, 3×1000 PNG, Git audit. Local не заменяет реальные provider gates.

```powershell
git rev-parse HEAD
git status --short
$env:PYTHONUNBUFFERED = "1"
cmd.exe /d /c 'scripts\test_stage3_closeout.cmd --full 2>&1' |
    Tee-Object -FilePath "$env:TEMP\stage3_closeout_full.log"
Write-Host "CLOSEOUT exit code: $LASTEXITCODE"
```

PASS = GROUPS PASS=9 FAIL=0 EXPECTED=9, DEVELOPMENT-HOST FINAL REGRESSION PASSED, exit 0. Baseline 416/22, Qt51. Точное число меняется с кодом; skipped не PASS.

## Диагностика по необходимости
- REST: test_stage3_api.cmd, test_stage3_parity.cmd; real PG/S3: test_stage3_postgres.cmd, test_stage3_minio.cmd.
- GUI: test_stage3_qt_three_providers.cmd, test_stage3_react_three_providers.cmd; extended test_stage3_i_extended_matrix.cmd --full.
- Large parallel: test_stage3_i_integrity_parallel.cmd --full; S3 TCP/PG race: test_stage3_i_store_tcp_and_sql_race.cmd.
- Load: test_stage3_h_load.cmd, test_stage3_h_postgres_load.cmd, test_stage3_h_s3_load.cmd (параметры см. скрипты).
- Docker ENGINE_UNAVAILABLE: Docker Desktop, docker version, docker info --format '{{.OSType}}' → linux. Native Qt OK + nonzero exit = FAIL; --isolate. Не отключать Git diff gate и не увеличивать timeout без диагностики.

## TARGET / CURRENT
```powershell
.\scripts\test_stage3_i_resources_current.cmd --full
.\scripts\test_stage3_i_resources_target.cmd --full
```
TARGET только 4 CPU/8 GiB/SSD с подтверждёнными Docker limits, Stage 6.5. CURRENT 6/6 ранее bda0112. --self-test измерителя не аттестация. [Метрики](stage3_i_host_resources.md). Не тестировать fault/seed на рабочей БД. История: [Closeout](stage3_closeout.md), [приёмка](acceptance.md), [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/testing_guide.md). CI/CD пока не запускать.

## Stage 4 working branch — focused gates

From clean stage4 working tree: scripts/test_stage4_backend.cmd (60 local + two real mandatory provider nodes PASS at e8309a6); scripts/test_stage4_gui.cmd (new, NOT RUN) builds React, checks exact browser result, runs Qt geometry/native tests, then six isolated E2E groups (React and Qt on SQLite/PG/SILO). --local skips live groups and is not acceptance. Keep old Stage3 default runner modes. No TARGET/CI/CD. Full Stage4 final runner remains to implement in 4-G. [Evidence](stage4_acceptance.md).

Closeout followup: explicit read-only reconciliation of uncertain save by operation_id, parent and canonical labels/objects in both GUIs; no implicit retry or automatic overwrite. React E2E sends real POST and discards response via Playwright; Qt E2E sends real HTTP then raises synthetic transport error at client boundary. Both confirm via history and restore historical content as a new revision. These are client-level lost-response tests, not physical post-commit S3 cuts. Gallery stale class-request guard corrected. Physical runner uses a bounded HTTP helper that preserves expected 503 status rather than success-only Stage3 request. CODE / NOT RUN.

Focused Closeout: scripts/test_stage4_closeout.cmd runs backend parity/limits/races/query budgets, extended GUI (6 real groups), five physical pre-commit S3 cuts, Qt full native stability. Not final Stage0–4 acceptance; full annotated workload and remaining mandatory matrix are still open.

## 02.12.2026 — focused Closeout PASS (observed Windows)

Tested clean SHA 1e5394983d4f845308b468eb8c3d49fde4038edb. User log: 70 local tests in 11.10s, real PostgreSQL17 1 passed in 7.73s (0001→0004, EXPLAIN, 3/4 SELECT limits 1/20/100), real SILO 1 passed in 3.34s (shared races/replay/filter/restart); both disposables stopped. React build PASS 1.03s, gate checks 5/5, local Qt 5/5, Chromium SQLite/PG/S3 3/3, Qt native live SQLite/PG/S3 3/3. Physical pre-commit S3 phases intent/revision/pointer/audit/delete PASS, four cuts each, pending before restart 0/1/1/1/1, all zero afterward, retry 201/200/200/200/200, cleanup true. Qt full stability 23/23 processes, 20×7+3×56=308 executions; exit 0. Outer 4/4 PASS, exit 0. Offscreen size-hint warning nonfatal; SQLite cleanup retry successful. No TARGET/CI/CD. Not final acceptance.

Next packet CODE / NOT RUN: annotated workload extends existing disposable 1000 genuine PNG fixture; seven project list/filter scenarios, exact IDs/counts/summaries, 5+30 samples, 100 historical revisions plus 10000-object append/read, CPU/RSS inherited from existing runners. Physical proxy additionally forwards interim 1xx and drops final successful PUT/DELETE response, five new post-commit cases. Prior defaults remain unchanged. Maximum label storage workload and remaining GUI/security matrix need explicit review; no final attestation inferred.

Consolidated runner: scripts/test_stage4_final.cmd --full. Group 1 focused Closeout (now 10 physical cuts); group 2 existing nine-group Stage0–3 regression with opt-in annotation augmentation of the three existing 1000-image loads (no duplicate upload corpus); group 3 clean Git and history audit. Additional actual TCP unit tests verify successful provider response loss, interim 100 and non-2xx passthrough. Domain limits 1000 labels/10000 objects and SQLite route authorization/immutability/negative schemas added. New code NOT RUN; final regression gate is not itself a claim that every matrix row is complete. Remaining verification: maximum labels persisted on each provider, UI resize/pan/invalid-display/archive and full migration/security scenario coverage, final architecture audit; review evidence before acceptance. TARGET and CI/CD remain 6.5.

## 02.12.2026 — first consolidated Stage 0–4 regression FAILED (test contracts)

Observed Windows run on clean f2fa2c1c4dd82be8180f9637d54dd1b70d4936ed, Python 3.12.10, 24 logical CPUs / 127.37 GiB RAM, SSD TEMP. Final exit 1, outer 2/3, baseline 3/9 (groups 02, 06, 09 pass; 01, 03, 04, 05, 07, 08 fail). Do not mark Stage 4 accepted. Focused Closeout 4/4 passed: 72 local tests in 12.16s; PG17 parity 1 passed in 7.92s, SQL 3/4 SELECT budget; SILO parity 1 passed in 3.68s; React build 1.10s, both GUI provider matrices 6/6, Qt stability 23/23 processes (308 executions). Physical S3 pre/post-commit faults 10/10, four cuts per phase (40 total), journal empty after every restart, one revision/audit and preserved original SHA, cleanup true. Intent pre-commit retry HTTP 201; other nine HTTP 200. Git audit 1748 text blobs PASS. SQLite annotated load FULL PASS: 1000 PNGs; 333 unstarted / 333 empty / 334 annotated; exact pages and two sampled original SHA checks; 101 revisions; 1000 labels + 10000 objects persisted and read back; 100 historical append/read 1.945s, maximum payload append/read 0.549s; base catalogue p95 14.028ms; seven annotated p95 values 17.239 / 16.864 / 19.261 / 18.518 / 19.680 / 19.477 / 19.073ms (unfiltered/unstarted/empty/annotated/class_0/class_1/combined), all below 2000ms. Backend peak working set 136.67 MiB, CPU 37.891s, load wall 103.067s, SQLite 1024.41 MiB. PG and S3 full loads blocked before actual workload by failing wrapper unit tests; no performance claim.

Seven unique failures: two provider wrapper static tests failed because the expected full command omitted the explicit %ANNOTATION_LOAD% suffix; five legacy MemoryS3 journal tests failed in fixture construction due to missing public catalog.writer_lock. Full backend reported 478 passed / 24 skipped / 7 failed in repeated runs. Correction: synchronize the wrapper assertion with the exact opt-in flag contract, exercise annotation argument parsing, and provide the same RLock through the public fixture attribute, asserting identity. No runtime code, migration, workload threshold, or journal assertions changed. Correction NOT RUN; rerun the two focused unit modules before consolidated final regression. Existing physical evidence remains attached to the tested SHA. TARGET and CI/CD still deferred to Stage 6.5; final architecture/requirements and remaining GUI coverage review open.

## 02.12.2026 — latest observed regression

Stage 0–4 final gate 3/3 PASS, baseline 9/9, focused 4/4, exit 0 at 9f197886c27978d183734f764fd90eb94ffcb6d7. Full backend 485 passed/24 skipped, both GUI matrices 6/6, physical annotation TCP 10/10, annotated 1000-Asset loads 3/3 including maximum 1000 labels + 10000 objects. [Detailed evidence](stage4_acceptance.md). This supersedes older NOT RUN/FAILED entries as current regression status, not as proof of every individual matrix row. [Remaining audit](stage4_final_audit.md); TARGET/CI/CD Stage6.5.

## Audit packet follow-up (CODE / NOT RUN)

Shared six-route auth/immutability/negative schema/CORS checks on SQLite and both real provider nodes, plus actual JPEG EXIF orientation and multipage TIFF frame-0 original-pixel display/edge bbox/byte preservation checks on all three stores. Browser invalid display decode and recovery; Qt invalid display/late callback local test. Native archive call uses existing archive_class. New single command scripts/test_stage4_audit.cmd runs backend parity, GUI 6/6, full backend, full Qt stability and Git audit as independent groups. No production code change. The prior consolidated 3/3 evidence at 9f19788 remains intact; no repeat of full 1000-image load or physical TCP fault suite merely for test additions. Remaining scope includes exact GUI detach/reattach, history visual snapshot, device scale and other matrix subcases not explicitly exercised, seed dry-run and final requirements audit. Do not claim these pass by inference.

## 02.12.2026 — additional coverage gate PASS

Owner-provided Windows log (1105 logical lines), clean SHA `20754e2d70ca5d996f27a32e3e39d7c90f9f58e0`, command `scripts/test_stage4_audit.cmd`. Final GROUPS PASS=5 FAIL=0 EXPECTED=5, explicit exit 0. Group 1: local 73 passed (10.30s), real PG17 mandatory node 1 passed (8.82s), real SILO node 1 passed (4.04s), isolated containers stopped. PG populated 0003→0004 / legacy refusal marker PASS; same catalog/assets/blobs/previews/memberships/audit snapshot, unchanged original bytes, old head ready503, new head ready200. JPEG EXIF and multi-frame TIFF original-grid display/edge bbox/original bytes shared checks passed, including explicit PG and S3 markers; all six annotation routes auth missing/invalid, immutable routes 405, CORS 200/400 and malformed JSON 422 without new revision. PG EXPLAIN and fixed 3/4 SELECT at limits 1/20/100 PASS. Group 2: React build 1.12s, gate 5 passed in 0.03s, local Qt 6 passed in 0.069s, Chromium SQLite/PG/S3 3/3 (5.1/5.5/5.4s), native Qt SQLite/PG/S3 3/3. Extended cases: real pointer move/resize, reclassification, delete, multi-label, classification/detection sets, toggle labels/boxes, pan/fit invariance, same operation retry, archived object removal; invalid display browser and local Qt late callback. Group 3: full backend 486 passed / 24 skipped in 39.97s. Group 4: Qt stability 23/23 processes, 20×7 + 3×57 = 311 executions, all exit0. Group 5: Git audit 1783 tracked text blobs PASS, clean diff/tree gate PASS. SQLite temporary file lock resolved on attempt2, offscreen propagateSizeHints warning nonfatal.

GitHub comparison `9f19788..20754e2`: 3 commits, 19 changed files, none under backend/app, backend/migrations, frontend/src, frontend_2/app. Earlier full 3/3 regression and 9/9 baseline with 3 full annotated workloads and 10 physical faults remain valid evidence for unchanged runtime. No additional 1000-image workload or physical fault run was performed in this coverage gate. No TARGET or CI/CD claim.

## Residual verification packet — CODE / NOT RUN

Shared SQL rollback test injects a failure immediately after each actual INSERT revision/labels/objects, UPDATE latest CAS and INSERT audit; exact snapshots (including prior revisions/pointer/audit) and original bytes before/after, followed by successful same-command retry and idempotent replay. Runs on SQLite and real PG mandatory node. Real isolated S3: annotation-free Stage3-compatible layout created by current runtime (NOT an execution of historical Stage3 binary), byte snapshot across restart and first annotation; four corrupt/missing actual S3 documents checked for startup refusal without mutation, then deliberately damaged test object restored from exact bytes and validated; catalog/asset simulated transport failure gates annotation reads/writes and restart recovers. Expanded live GUI cases: historical actual stroke/name after rename/recolor, viewport resize, detach/reattach annotated asset via Gallery viewer, detached write rejection, reopening same set/history. No application or migration changes. These additions need actual execution; no claim of device-scale coverage or exhaustive all fine-grained matrix subcases. Existing full and additional passes remain on tested SHAs. Run the existing backend and GUI runners together; no need to repeat loads or physical TCP cuts for test-only changes.

Residual runner: scripts/test_stage4_residual.cmd (three groups: backend, all six live GUI provider combinations at verified device scale 1.25, Git). Added actual malformed annotation-intent object in isolated real S3, and SQL OperationalError injection after executed audit INSERT with HTTP503 and unchanged rows. Device scale opt-in is confined to this runner; browser and Qt assert actual ratio. Existing test entry points are reused, including mandatory real-provider result gates. All additions CODE / NOT RUN. No changes to production runtime or migrations. Existing full 3/3 and audit 5/5 remain the latest observed results. Residual runner does not repeat full 1000-Asset loads, physical TCP suite or repeated Qt process stress. After this run, review exact coverage and outstanding fine-grained matrix subcases rather than silently treating them as tested. TARGET/CI/CD deferred.

## Stage 4 residual gate — observed PASS

`scripts/test_stage4_residual.cmd`: 3/3, exit 0 at c8c5c03, 74 local backend + mandatory PG/S3 + six real GUI cases at DPR 1.25 + Git audit. Full 3/3 and additional 5/5 retain their separate tested SHAs. No rerun solely for documentation changes. See [acceptance](stage4_acceptance.md).


Stage5 full 14/14 на d762679; runner требует stage5, не запускать напрямую на stage6. В 6-K адаптировать branch guard и S3 v2 capacity/fault tests, сохранить legacy migration fixture. [Матрица](stage6_test_matrix.md). Автоматический durable log — 6-A; Stage5 log сохранён через Tee-Object.

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.

## Stage6-A — implementation packet (04.12.2026)

[Audit/ADR and baseline gate](stage6_a_architecture_decisions.md). Added shared synthetic six-image golden graph, explicit mandatory real provider modes, durable stdout/stderr log + atomic JSON summary, exact JUnit nodes, dependency/branch/SHA/cleanup checks. Run `scripts/test_stage6_a.cmd` on clean stage6. Expected 6/6 groups (9 local nodes incl. 7 runner tests, real PG and SILO). CODE / NOT RUN; 6-A acceptance pending owner log, 6-B–K PLANNED. No production/migration changes. TARGET/CI/CD Stage6.5.

## Stage6-A — приёмка 04.12.2026

Владелец предоставил полный консольный вывод (241 строка) `test_stage6_a.cmd`, SHA `8fc1511c4a34941a548c6df20a035ca95586c4e3`, clean stage6. Все 6/6 групп PASS: dependencies, Docker Linux READY, 9/9 mandatory local (7 runner + SQLite/fake S3) 4.01s, real PG17 golden 1/1 2.19s, real SILO golden 1/1 2.28s, Git audit 2153 tracked blobs. Both disposable provider stop gates PASS. Six originals per provider and historical graph restored after restart. Intentional timeout/fail/blocked in runner unit tests and HTTP 422 invalid image are expected. Final STAGE6 A GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6 and STAGE6 A GATE PASS - OWNER LOG REVIEW REQUIRED. Log path printed under TEMP; actual saved log/summary.json not supplied independently, so no independent byte verification of those files. A01/A02 accepted in implemented scope on observed host; ≥20 real release examples and full canonical graph remain later. No additional A rerun required before B. Next 6-B. TARGET/CI/CD 6.5 NOT RUN.

## Stage6-B.1 — bounded document primitive (CODE / NOT RUN, 04.12.2026)

6-A accepted 6/6 on 8fc1511. Implemented private `backend/app/storage/s3/dataset_v2_documents.py`, **not wired into main.py or active S3DatasetRepository**. Legacy v1 remains active unchanged; no migration or activation of existing data. B.1 validates canonical UTF-8 JSON (duplicate keys, noncanonical bytes, bounds), generation/identity/counters, immutable content-addressed payload (SHA/length), compact head/locator transition, bounded intent <=64KiB, exact audit ID, full touched-key preflight and ordered locator→head→audit writes, readback, journal deletion. Caller must hold existing shared writer lock and supply actual domain/reference validation callback. Primitive checks structural transition and payload integrity; no multi-process CAS, no claim of complete graph or semantic validation. Dirty state on uncertain network failure, exact permitted prefix of old/new changes during replay; invalid/corrupt documents refused before mutations. Old payload not deleted; orphan cleanup outside scope.

Tests: 5 local mandatory cases (bounded 10k synthetic item document; 12 SDK before/after cases over payload/intent/locator/head/audit/delete; malformed/oversize JSON; corrupted payload/impossible partial order refusal and restore; validation hook refusal). One real SILO node repeats bounded document and 12 SDK cases in disposable server. 10k item payload here contains synthetic UUIDs, not 10k actual Asset; not capacity or performance acceptance. SDK failure injection is not physical TCP. No SQL production, API, migration or legacy S3 change. Proposed gate `scripts/test_stage6_b1.cmd`: 5 groups dependency, Docker, 5/5 local, real SILO 1/1, Git audit. Auto logs stage6_b1.log and summary.json. Expected STAGE6 B1 GROUPS PASS=5 FAIL_OR_BLOCKED=0 EXPECTED=5; STAGE6 B1 GATE PASS - OWNER LOG REVIEW REQUIRED. Not yet run. Full 6-B remains OPEN: real semantic validator, active v2 repository (compact indexes/bounded cache), explicit activation/migration safeguards, all Stage5 REST parity, actual TCP and real Asset scaling; B/C gate still mandatory. Do not activate private primitive on existing stores; 6-C explicit offline upgrade later. TARGET/CI/CD Stage6.5.

[Подробности B.1](stage6_b1_documents.md).

## Stage6-B.2 — candidate REST repository (CODE / NOT RUN, 04.12.2026)

B.1 ACCEPTED on 2b87c57 (5/5 groups, 24/24 SDK faults). New `backend/app/storage/s3/dataset_v2_repository.py`: candidate S3DatasetV2Repository with explicit generation supplied only in isolated tests; main.py/default repository and settings unchanged. Refactored legacy version validation into shared method without changing rules. Reuse Stage5 methods for catalog, item reads, CAS, split, validate and stats; specialize persistence and compact head transitions. Compact UUID→locator and per-dataset version ID index, no resident full payload history; LRU budget 8 MiB serialized bytes (not measured RAM). Hot mutation reads only touched payloads and latest predecessor as needed; cold get/stats/list may read metadata payloads, not original bytes. Startup validates all reachable documents one at a time. Pending intent: validate old view (overlay before pointers after verifying permitted actual order), recover via real semantic callback, scan committed graph. No automatically deleted payloads. Candidate refuses any v1 record or journal; existing data remains untouched. No settings toggle, no activation marker or upgrade yet; B.3/C must implement explicit layout selection and coexistence safeguards before production activation. Single writer required. No multi-process CAS claim; actual conditional-write capability not yet established.

Mandatory tests: 5 new fake S3 integration nodes (golden + Stage5 REST parity/catalog/races/items/split/validate/publish/statistics/security/4MiB; 4 actual small publications and key instrumentation old history unchanged/no read on subsequent mutations; head SDK failure before/after write + 503 and restart exact publish/audit; corrupted payload refusal + restoration; legacy refusal); 2 selected legacy fake S3 regression nodes due shared validator refactor; one actual disposable SILO candidate node repeats REST parity/history IO/SDK recovery without SQL fallback. Tests are NOT RUN. Run `scripts/test_stage6_b2.cmd` on clean stage6. Expected 5/5 groups incl 7/7 local and real SILO 1/1, auto stage6_b2.log + summary.json. B.2 does not prove physical TCP or 32×10k actual capacity; B remains OPEN. Need B.3 actual physical TCP, corruption against real provider, activation/marker design and C offline upgrade/scaling before acceptance. No SQL migrations, GUI, REST schema or active S3 format changes. TARGET/CI/CD Stage6.5.

[Подробности B.2](stage6_b2_repository.md).

## Stage6-B.3 — explicit empty activation and physical TCP (CODE / NOT RUN, 04.12.2026)

B.2 accepted on 03137c9: local 7/7, real SILO 1/1, all 5 groups. B.3 adds authoritative `system/datasets/layout.json` canonical JSON with schema_version=2 and generation UUID; existing unmarked v1 remains default. Unknown/malformed marker, unmarked v2 records/journal, foreign generation, or v1 records coexisting with active v2 cause startup refusal. No silent fallback. Only an initialized, empty dataset namespace can be activated explicitly while all other writers are stopped; existing other catalog/asset data is preserved. CLI `python -m app.cli activate-empty-dataset-v2 --offline --confirm-bucket <bucket> --confirm-prefix <prefix>` (cwd backend, correct profile) confirms exact active provider/bucket/prefix. **Do not run on existing working storage for this acceptance.** Conditional marker creation IfNoneMatch=* and readback; refusal if provider rejects precondition semantics; real capability test pending. Offline flag is operator attestation, not distributed lock or proof of exclusivity; one writer remains required. No automatic legacy upgrade, no destructive rollback. Do not downgrade binaries to Stage5 after activation: old binaries do not understand marker. B.3 deliberately refuses preserved legacy aggregates; C must add controlled coexistence/migration. If activation result is uncertain, stop writers and inspect marker before any retry.

Main lifespan selects layout before catalog initialization and closes storage on startup failure. Candidate tests bypass selector explicitly only; normal API uses marker. No REST schema, SQL migration or GUI change. Real SILO test exercises conditional create (second write must fail), golden through normal app startup, missing/unsupported marker, foreign generation, mixed legacy, damaged payload/missing locator, exact before/after key-byte snapshots, restore and idempotent publish. Three local new nodes plus selected SQLite and legacy regression; real node repeats layout checks. Separate disposable container/uvicorn TCP runner uses actual CLI activation, previous Stage5 proxy, before-body cut and lost successful response at each of six phases (payload, journal, locator, head, audit, journal delete). It checks controlled 503, fired proxy, durable intent presence, all readiness/dependency gates, restart, exact publication retry and audit increment, original SHA, no legacy writes, cleanup. Pending before intent absent: no visible commit, orphan staged payload permitted; after intent durable: roll-forward; after delete lost response: already committed. 12 physical cases, not SDK mocks. No claim of 32×10k actual capacity until C. Run `scripts/test_stage6_b3.cmd` (6 groups: dependencies, Docker, 5 local mandatory nodes, real layout 1/1, real TCP 12/12, Git audit). Logs stage6_b3.log and summary.json. Expected STAGE6 B3 GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6 and STAGE6 B3 GATE PASS - OWNER LOG REVIEW REQUIRED. NOT RUN. If all pass, B candidate architecture/activation accepted in tested scope; Stage6-C must still establish safe legacy upgrade, verified coexistence, restart and real capacity. TARGET/CI/CD Stage6.5.

[Подробности B.3](stage6_b3_layout_tcp.md).

## Stage6-B.3 — приёмка 04.12.2026

Owner console (402 lines), clean SHA `3565d52217c677c0b349da033408120bad4338a4`: all 6 groups PASS, local 5/5 in 2.10s, real disposable SILO layout 1/1 in 5.47s. Conditional marker creation, fail-closed startup, corrupted payload/missing locator restoration, golden graph and retry passed. Physical TCP 12/12 (four cuts each, 48 cuts total): payload, intent, locator, head, audit and journal deletion, before dispatch/body completion and after successful provider response. Pending intent absent for pre-intent failures and lost deletion response; present for durable intent cases; all pending_after=0 and retry_http=200. Runner verifies readiness gates, exact retry/audit and original SHA; cleanup=true, target_certified=false. Git audit 2218 tracked text blobs. B.3 ACCEPTED in tested scope; B.1–B.3 complete. Separate saved log and summary.json not inspected independently. Existing v1 upgrade, coexistence, 32×10000 capacity and full Stage6 gate remain open. Offline single-writer requirement remains. No repeat B gates until relevant changes or final regression; next Stage6-C. TARGET/CI/CD Stage6.5.
