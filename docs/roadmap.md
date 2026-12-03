# Дорожная карта Image Dataset Manager

03.12.2026: Stage 0–4 ACCEPTED в реализованном функциональном объёме на рабочем ПК. PR #5 MERGED, SHA `27c2a5da4bf8b0d0dd93eb1c41257ffbea32acc6`. Full 3/3, audit 5/5, residual 3/3. [История прежней дорожной карты](https://github.com/VorotilovRoman/Dataset_manager/blob/27c2a5da4bf8b0d0dd93eb1c41257ffbea32acc6/docs/roadmap.md).

| Этап | Статус |
|---|---|
| 0–4 | ACCEPTED, PR #2/#4/#5 merged |
| 5 | IN PROGRESS — 5-A–5-H gates PASS на проверенных SHA; review fix PASS (86/86); 5-I React extended 3/3 PASS; accepted scope; 5-J PySide6 initial CODE / NOT RUN; 5-K OPEN |
| 6 | PLANNED — FR-040–046, NFR-08: YOLO ZIP, jobs, integrity, migration, backup/restore |
| 6.5 | REQUIRED / OPEN — [R1–R6](mvp_pre_release_plan.md), TARGET, CI/CD, release |
| 7–8 | После MVP — Segment/OBB/COCO и ML |

Stage 3.5 — возможная ранняя учебная сдача; применимые R2/R3/R4/R6 выполнить раньше при необходимости.

Правила: рабочая ветка от master, независимые SQL/S3, общий REST API v1, два GUI. Миграции additive 0005+, 0001–0004 неизменны. Документировать SHA, результаты, cleanup; SKIP/NOT RUN не PASS. Не повторять нагрузку без причины. [Приёмка Stage 4](stage4_acceptance.md), [границы](stage4_final_audit.md). TARGET/CI/CD NOT RUN; CI/CD только с разрешения владельца.

## История выполнения Stage 5 (прежние статусы — на дату соответствующей записи)

Stage 5: [план](stage5_implementation_plan.md), [матрица](stage5_test_matrix.md). 5-A: 17 PASS (Windows log, SHA not supplied). 5-B: SQL CRUD/empty draft/0005 and mandatory PG gate CODE / NOT RUN. Next: execute focused gate, then 5-C S3 parity.

Stage 5-B SQL catalog gate PASS at ceda2b3: 38 local, 1 real PostgreSQL17, cleanup PASS. Stage 5-C S3 catalog CODE / NOT RUN; subsequent item/split/publication work remains open.

5-C S3 gate PASS at 2c77255 (38 local + 1 real SILO); 5-D draft items CODE / NOT RUN. Auto split, validation, publish, stats and both clients remain open.

5-D composition gate PASS at 624c2dd: 39 local + 1 PG17 + 1 SILO; 5-E automatic split and additive 0006 CODE / NOT RUN.

5-E split gate PASS at c9d3622 (62 local + 1 PG17 + 1 SILO); 5-F read-only validation and candidate historical class snapshot CODE / NOT RUN.

## Stage 5-F acceptance — 2026-12-03

Owner-supplied Windows execution log, clean working tree, HEAD c20dd8bc61c1b475756273b9975d60798b09d681, scripts/test_stage5_validation.cmd: dependency checks PASS; 66 local tests passed in 8.76 s; mandatory real PostgreSQL 17 test passed in 2.92 s; mandatory real SILO/S3 test passed in 6.69 s; both disposable-container cleanup markers and STAGE5 VALIDATION THREE PROVIDERS GATE PASS observed. Total 68 passed, no skips reported. Stage 5-F accepted in implemented scope; earlier CODE / NOT RUN entries are historical. No claim of byte-level original verification, full load or physical TCP fault coverage. Stage 5-G publication and next draft cloning not implemented at this SHA. Next: implementation and mandatory publication acceptance. TARGET/CI/CD not run.

5-G publication and next draft implementation CODE / NOT RUN. Run scripts/test_stage5_publication.cmd; after successful acceptance, continue 5-H statistics. S3 history scalability and remaining fault/load scenarios still open.

5-G publication gate PASS at 8f2a95b (77 local + 1 PG17 + 1 SILO). 5-H stats CODE / NOT RUN; run scripts/test_stage5_statistics.cmd. Full R05 load and physical TCP, S3 version history capacity remain open. Next 5-I/J GUI and 5-K acceptance.

## Stage 5-H acceptance and review — 2026-12-03

Owner Windows clean HEAD `dded3d89eae5c2a9f84cd73c46d83fdefda4274e`: `scripts/test_stage5_statistics.cmd` — dependency checks PASS, 80 local passed in 11.12 s, mandatory real PostgreSQL17 1 passed in 4.18 s, real SILO/S3 1 passed in 12.65 s, both disposable-container cleanup markers and STAGE5 STATISTICS THREE PROVIDERS GATE PASS. Total 82/82, no skips reported. D10 and initial R05 query-budget scope accepted on that SHA. This is not a 1000-asset provider load certification.

Static review follow-up `2ff1ee611ff663835cdc06e635f32db19d9ab744`: malformed/noncanonical persisted SQL item UUIDs and domain class UUIDs now mapped to structured 503 instead of uncaught ValueError/422; reject bool label count. Added three parametrized domain negative cases and one SQLite corruption/recovery test. CODE / NOT RUN; run the existing consolidated statistics gate once on new HEAD before advancing acceptance. No schema change, no blob reads. This does not certify detection of all out-of-band corruption (S3 RAM snapshot is not a live tamper detector; SQL metadata digest is not a blob digest). Full R05 actual load, physical TCP, migrations and remaining concurrency/history capacity still open for 5-K. Next: 5-I React, 5-J PySide6, then 5-K. See [handoff](stage5_handoff.md).

## Stage 5-H review retest acceptance — 2026-12-03

Owner-supplied Windows log, clean HEAD `0cda04da983ca8544fa190267751519353680677`, `scripts/test_stage5_statistics.cmd`: 84 local passed in 11.51 s (including four added negative cases), mandatory real PostgreSQL 17 1 passed in 4.01 s, mandatory real SILO/S3 1 passed in 12.69 s. Dependency checks PASS, migrations through 0007, both disposable cleanup markers and STAGE5 STATISTICS THREE PROVIDERS GATE PASS. 86/86 PASS, no failures or skips reported. Review fix accepted; earlier NOT RUN is superseded. No further isolated retest needed on unchanged code. Next 5-I React, 5-J PySide6, 5-K full acceptance. Residual load, fault, migration, history capacity and GUI matrix remain open; TARGET/CI/CD not run.

## Stage 5-I — initial React implementation (2026-12-03)

CODE / NOT RUN. Embedded datasets workspace, project/catalog/archive, version selection and draft creation, paginated project asset selection, explicit historical pin/null, local composition and split changes, guarded save/cancel, revisioned reads with ETag and consistent item pagination, auto split with string seed, validation and explicit policy, confirmed publication with stable in-memory operation UUID and retry/reconcile, published read-only history, next draft, totals/split/class statistics. No backend or migration changes. Initial browser lifecycle test includes historical pin, dirty navigation, int64 seed, lost publish response and next draft. Run `scripts/test_stage5_react.cmd` (build plus isolated SQLite/PostgreSQL17/SILO; mandatory JUnit). `--local` build only. Remaining coverage: catalog edit/archive, pagination race, conflicting writes, explicit null and invalid report, detailed stats and full G01–G04, richer gallery preview/metadata and persisted uncertain operation across browser reload; not accepted. Stage 5-J/K remain open; TARGET/CI/CD deferred.

## Stage 5-I — first Windows E2E result and selector fix (2026-12-03)

Owner-provided log, clean SHA `5e13fc8db773b8c8e6baaf6ee70db87ba9ac04d7`: dependency checks and TypeScript/Vite build PASS; three isolated provider startups and API proxies verified. React E2E FAIL 0/3: every run reached the save-composition step and then timed out on `getByLabel('Версия', { exact: true }).inputValue()` (120 s per provider). Publication and later steps NOT RUN. Static diagnosis: implicit wrapping label contains select option texts; add explicit accessible names to all five dataset selectors, verify version combobox by exact accessible role/name, assert UUID before REST requests, limit individual locator actions to 10 s. No assertions removed, backend and migrations untouched. Fix CODE / NOT RUN; repeat `scripts/test_stage5_react.cmd`. Prior 5-H acceptance remains valid. Stage 5-I acceptance and remaining G01–G04 coverage open.

## Stage 5-I — initial gate PASS / extended React packet (2026-12-04)

Owner Windows log, clean SHA `543b4f49f17c05319cfcc539e5dc5c2901bef108`, `scripts/test_stage5_react.cmd`: dependencies PASS, TypeScript/Vite production build PASS (5.61 s), SQLite Chromium 1 PASS (test 7.3 s, total 9.7 s; temporary backend/Vite stopped), PostgreSQL17 Chromium 1 PASS (7.3/8.9 s), real SILO/S3 Chromium 1 PASS (6.0/7.7 s); final STAGE 5 REACT INITIAL 3/3 PROVIDER GROUPS PASS, no failures/skips reported. Selector fix accepted and initial lifecycle PASS: historical pin, dirty navigation, signed int64 upper boundary, publication after lost response reconciliation, immutable history and next draft. Not full G01–G04 acceptance.

Extended React packet CODE / NOT RUN: shared authenticated thumbnail (abort/object URL cleanup), gallery applied search separate from input and zero-count display, explicit null selection (no accidental clear), coherent dataset/version/item/stats reads and parent revision recheck before committing UI state, revision/ETag conflicts block writes until refresh, archive retains selected history, validation split counts. Same mandatory browser node now additionally exercises metadata update, 21-image actual gallery pagination, cancelled delayed read, explicit null and policy blocking/opt-in, class/BBox/byte statistics, real competing CAS write, real provider pagination race with page size forced to one by browser interception, local removal cancel and persisted exclusion without asset deletion, exact publish retry after dropped response, historical class rename, archive/history and project switch. `scripts/test_stage5_react.cmd` remains the consolidated entry point; no repeated isolated 5-H gate. No backend/migration/CI changes. Browser-reload persistence of pending publication UUID remains out of scope of this packet (only same-page retry, after reload inspect server state); real restart and all six GUI/provider combinations, remaining fault/load/security gates at 5-J/K. Stage 5-I extended gate and full Stage 5 remain NOT RUN / not accepted.

## Stage 5-I — extended Windows run / asynchronous archive filter test fix (2026-12-04)

Owner-supplied Windows log: clean HEAD `421b995adfb4240f4f5904ccd46077ee7e5ce89e`; `scripts/test_stage5_react.cmd`: dependency checks and TypeScript/Vite build PASS (5.36 s); all three isolated Chromium nodes reached line 346 and failed on `locator.check` for the controlled archive filter (SQLite 23.0 s, PG17 27.1 s, real SILO/S3 25.4 s). Final marker FAIL, failed provider groups=3. Earlier assertions in the expanded lifecycle completed on all three, including historical pins, explicit null/policy, actual gallery pagination and cancellation, competing CAS, mixed-revision pages, exact publish retry, stats, archive and initial project switch; the complete mandatory node remains FAIL, final archive-filter/re-entry assertions not reached. Diagnosis from React source: checked state commits only after async REST load; Playwright check() requires immediate checked state. Test-only fix: click and wait for checked state and enabled controls; explicitly wait for committed project selection; assert archived dataset hidden with filter off, visible with filter on, isolated across projects, and readable after return. No sleep, assertion removal, production/backend/schema/CI changes. Fix NOT RUN; rerun `scripts/test_stage5_react.cmd` once. Initial gate 3/3 PASS on 543b4f4 and 5-H evidence remain valid; full 5-I acceptance open.

## Stage 5-I — extended React gate acceptance (2026-12-04)

Owner Windows clean SHA `b3251b39d742cb71d7419ca1cecc14615834ebd2`, `scripts/test_stage5_react.cmd`: dependencies and TypeScript/Vite build PASS (5.16 s); mandatory SQLite Chromium 1 PASS (20.0 s, total 24.0 s), PostgreSQL17 1 PASS (27.9/31.6 s), real SILO/S3 1 PASS (25.4/29.2 s); SQLite temporary file lock released on cleanup attempt 2, all three final provider markers and STAGE 5 REACT INITIAL 3/3 PROVIDER GROUPS PASS. No failures/skips reported. Extended lifecycle accepted in implemented scope; earlier FAIL superseded. G01–G03 React evidence and three G04 combinations covered by this node, not full six-client/provider matrix or real restart/fault/load coverage. Same-page publish replay/reconciliation only; browser reload requires inspecting durable server state. 5-I accepted in tested scope; next 5-J PySide6, then 5-K. No isolated React or 5-H rerun needed on unchanged code before final regression.

## Stage 5-J — initial native PySide6 implementation (2026-12-04)

CODE / NOT RUN. New embedded `DatasetPage` (MainWindow index 5), provider-neutral `frontend_2/app/api/datasets.py`, additive optional ETag check in existing HTTP client, bounded revision-consistent pagination and coherent parent/version/items/stats reads. Project/catalog/archive, paginated authenticated thumbnail gallery, local composition and explicit historical/null pin, manual/automatic split (int64 seed string), server validate and policy, confirmation, stable in-memory publish command and replay/GET reconciliation, immutable published/archived history, next draft, statistics using historical snapshot, dirty navigation/disconnect/close guards. Existing MainWindow workers deliver GUI-thread callbacks; cancellation is cooperative between requests and suppresses late result after in-flight urllib response/timeout, not physical socket interruption. New mandatory local unittest file (7 test methods including ETag, page revisions, cancel, serialization, tab/dirty guard, callback lifecycle, uncertain write) and isolated native lifecycle on SQLite/PG17/SILO via `scripts/test_stage5_qt.cmd`; runner checks provider-specific marker and cleanup. No backend/schema or Actions changes. Remaining: execute gate on clean Windows SHA, static/coverage follow-up, live mixed-revision and cancellation checks (currently local), explicit GET publish reconciliation, provider restart/full G04, pending UUID persistence across process exit (both clients require server inspection), then 5-K full regression. 5-I extended gate accepted on b3251b3; no isolated React/5-H retest required now.
