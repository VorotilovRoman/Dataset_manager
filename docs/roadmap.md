# Дорожная карта Image Dataset Manager

03.12.2026: Stage 0–4 ACCEPTED в реализованном функциональном объёме на рабочем ПК. PR #5 MERGED, SHA `27c2a5da4bf8b0d0dd93eb1c41257ffbea32acc6`. Full 3/3, audit 5/5, residual 3/3. [История прежней дорожной карты](https://github.com/VorotilovRoman/Dataset_manager/blob/27c2a5da4bf8b0d0dd93eb1c41257ffbea32acc6/docs/roadmap.md).

| Этап | Статус |
|---|---|
| 0–4 | ACCEPTED, PR #2/#4/#5 merged |
| 5 | IN PROGRESS — 5-A–5-H gates PASS на проверенных SHA; review fix PASS (86/86); 5-I React extended 3/3 PASS; accepted scope; 5-J PySide6 extended 10/10 PASS; 5-K closeout 8/8 PASS; capacity 4/4 PASS; final CODE / NOT RUN |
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

## Stage 5-J — initial Windows acceptance / extended native gate (2026-12-04)

Owner-supplied log, clean HEAD `66082d804b40dcf980fb14c15f517e13a40331c1`, `scripts/test_stage5_qt.cmd`: dependency checks PASS; 7 mandatory local tests PASS in 4.366 s; real offscreen MainWindow E2E PASS on SQLite, PostgreSQL17 and SILO/S3, each provider-specific marker and final STAGE 5 QT INITIAL 3/3 PROVIDER GROUPS PASS. 10/10 (7 local + 3 provider scenarios), no failures/skips reported. Initial scope accepted; all six client/provider combinations now have live initial/extended evidence on their respective SHAs. Do not add overlapping scenario counts to backend test totals.

Extended Qt gate CODE / NOT RUN: same real provider child adds a held actual gallery HTTP response with cooperative cancellation and assertions of unchanged visible rows/search/metadata, real two-page mixed-revision race (force limit=1 at HTTP client boundary and commit competing PUT before second GET), fail-closed UI write guards and coherent reload, pre-send uncertain publication with GET-only unchanged-draft reconciliation and explicit abandonment, real committed publication with lost response and GET-only operation-id reconciliation plus navigation guard. Existing lifecycle assertions retained, no mocked provider data, no production or migration changes. These are client-boundary injections, not physical TCP interruption or provider restart. Execute `scripts/test_stage5_qt.cmd` once; expected final marker STAGE 5 QT EXTENDED 3/3 PROVIDER GROUPS PASS. Stage 5-J extended gate pending; Stage 5-K still open (restart, fault, load, migrations, full regression); no isolated React/5-H repeat required. TARGET/CI/CD deferred to 6.5.

## Stage 5-J — extended native gate acceptance (2026-12-04)

Owner Windows log, clean HEAD `20c0229f44c38013512ec4fdf9c40e459b9a2cc5`, `scripts/test_stage5_qt.cmd`: dependencies PASS, seven local tests PASS in 0.263 s, SQLite/PG17/real SILO native E2E all PASS. Each provider printed real gallery cancel/late-result rejection, mixed-revision HTTP-page rejection and coherent reload, both uncertain outcomes and GET-only reconciliation; final STAGE 5 QT EXTENDED 3/3 PROVIDER GROUPS PASS. 10/10, no failure/skip reported. 5-J accepted in implemented scope. All six GUI/provider combinations exercised (React SHA b3251b3; Qt SHA 20c0229). G03 restart and complete final matrix still require 5-K; client UUID persistence across process restart is not certified. Do not repeat isolated GUI gates on unchanged code before final regression.

## Stage 5-K — closeout packet (CODE / NOT RUN)

Run `scripts/test_stage5_closeout.cmd` on clean stage5 HEAD. Eight groups execute sequentially without stopping after an independent group failure: focused backend suite (mandatory JUnit, zero skips, >=88 nodes including 4 new SQLite nodes), mandatory real PG17 and SILO nodes extended with new checks, 8 physical SILO TCP publication cuts (intent/record/audit/delete before completion and after upstream success before response), real 1000-Asset HTTP load for each of SQLite/PG17/SILO, Git diff/history/clean-SHA audit. All new checks NOT RUN. Existing provider helpers create disposable containers, random ports/tokens and verify empty providers; no developer data touched. SQL rollback injections after actual version UPDATE, parent UPDATE, audit INSERT; populated 0006->0007 using official reversible migration with legacy published refusal and original preservation; exact 4 MiB JSON and +1 byte; edit/publish, archive/publish, unlink/publish, concurrent next draft. Load uses 1000 unique genuine 64x48 PNGs (not Stage3 large-image throughput), null/negative/annotated pins, exact item pages and class/split/state/bytes, 30 timed draft/published stats + validate requests (5 warmups), three actual publications and exact replay; stats p95 <=2000 ms on observed host, validate/publish timing reported separately, actual process CPU/peak working set and Docker snapshots, SQL captured SELECT plans and <=6 budget, restart backend then verify all 1000 original SHA-256 and all three published histories. No claim of TARGET or Docker peak. TCP checks use real socket proxy, backend restart, journal cleanup, immutable history, exact operation retry/audit and original checksum. Remaining mandatory before full 5-K: actual 10k/10k+1 valid-reference capacity on all providers, S3 32 MiB history limit and corruption/recovery expansion, remaining concurrency/deletion/security matrix and final Stage0–5 regression/GUI restart verification. Closeout success marker is explicitly a partial packet, not final attestation; PR not yet authorized by evidence. No production/schema changes; TARGET/CI/CD remain 6.5.

## Stage 5-K — Closeout acceptance, capacity packet (2026-12-04)

Owner-supplied Windows log, clean SHA `d8f54245c9b5edd2aa6f3208ab1dede6ec63c5fd`: scripts/test_stage5_closeout.cmd 8/8 groups PASS; 88 local tests in 55.38s, mandatory PostgreSQL17 1 in 21.31s, real SILO 1 in 54.57s; physical TCP 8/8 (4 cuts per case, pending_after=0, retry HTTP 200, cleanup true); all three 1000-asset load groups PASS, 3000 originals verified by SHA-256 after restart, 9 published versions, 2059 audited text blobs, clean SHA. SQL actual post-DML rollback, populated 0006→0007, exact JSON size/+1, cross races accepted in tested scope. R05 stats p95 threshold <=2000ms met on observed host; SQL SELECT budget 5/6 both engines, 5 EXPLAIN plans each; S3 no SQL. Results do not certify TARGET.

| Metric | SQLite | PostgreSQL17 | SILO/S3 |
|---|---:|---:|---:|
| Draft stats p95 ms | 97.490 | 191.851 | 85.607 |
| Published stats p95 ms | 161.177 | 189.529 | 82.670 |
| Validate p95 ms | 1661.259 | 8885.835 | 5390.397 |
| Publish ms (3 actual operations) | 1621.223 / 1567.138 / 1500.567 | 6443.020 / 6601.816 / 6156.843 | 15808.553 / 16165.442 / 17039.878 |
| Peak backend working set bytes | 105623552 | 111681536 | 104423424 |
| Backend CPU seconds | 111.09375 | 179.984375 | 251.546875 |
| Workload wall seconds | 150.499 | 459.466 | 518.061 |

Validation/publish are slower than stats (SQL per-pin queries, S3 publication includes full journal/aggregate verification); timings only, no separate SLA or TARGET claim. Do not rerun accepted 1000-item gates absent relevant production changes.

Capacity packet CODE / NOT RUN: `scripts/test_stage5_capacity.cmd`, 4 groups (3 real providers + Git). Reuses isolated load harness, 10,001 actual unique small PNG uploads per provider, exact 10,000 composition, valid-reference 10,001 schema rejection and unchanged parent/version/items, exact pages/stats, validation, publication and clone. Null pins explicitly allowed; this tests cardinality, not 10k fully annotated performance. On SILO grow real aggregate until actual 32 MiB before/after history limit returns DATASET_HISTORY_LIMIT; verify persisted aggregate bytes and audit count unchanged, no pending journal, readiness, histories and sample original SHA after process restart. May leave last draft at capacity; report refusal phase, no claim of unlimited history. 1800s startup wait for large real S3 rebuild; no reduced journal cap or fake provider. 64 iterations maximum, failure if real limit never reached. SQL two published versions. Remaining: real corruption/recovery, negative/security and GUI restart matrix, final Stage0–5 regression and audit/PR. No production or migration modifications; no CI/CD or TARGET.

## Stage 5-K — Capacity acceptance and final regression packet (2026-12-04)

Owner Windows log, clean SHA `9255d6435e18e26ba4565abbf6a68e9d9207111e`: `scripts/test_stage5_capacity.cmd` 4/4 groups PASS, SQLite/PG17/real SILO each 10,001 genuine PNG assets, 10,000 accepted and 10,001 rejected atomically, restart and 3 SHA samples/provider PASS; 2067 tracked text blobs audit PASS. No TARGET claim. 30,003 uploads; 21 published versions total. This is null-pin capacity with explicit allow_unannotated, not fully annotated 10k benchmark.

| Metric | SQLite | PG17 | SILO/S3 |
|---|---:|---:|---:|
| Replace 10k ms | 142.701 | 579.874 | 608.138 |
| Published versions | 2 | 2 | 17 |
| First publish ms | 154.3 | 250.5 | 932.4 |
| Last publish ms | 167.5 | 403.8 | 16404.9 |
| Backend peak working set bytes | 120332288 | 124137472 | 245325824 |
| Workload seconds before restart | 203.349 | 272.839 | 1046.883 |

S3: actual DATASET_HISTORY_LIMIT on next draft (v18) with aggregate 16,498,462 bytes, 17 intact published versions; no draft created, journal empty, audit unchanged, readiness and restart PASS. 32 MiB before/after journal cap is enforced safely, not unlimited history. Observed v17 publish 17.6x first. More/larger pinned data can reach limit earlier. Architectural limitation must be explicitly accepted by owner before Stage5 PR or addressed via version-separated documents and bounded intent in a separately tested change; no limit increase or unapproved redesign here. Document API 422 and remedy; do not represent 17 as a fixed universal maximum.

Final packet CODE / NOT RUN: `scripts/test_stage5_final.cmd` seven independent groups: focused local (>=89 mandatory unskipped), real PG17 and SILO nodes extended with auth missing/invalid across all dataset routes, strict/malformed payloads, pagination/unknown IDs, unchanged rejected state, no physical delete route and unlink retention; real SILO persistent digest and dataset identity corruption plus corrupted genuine pending publish intent, startup refusal, unchanged object snapshot, restoration, replay, exact audit and original; full existing Stage0–4 development-host final regression, both Stage5 GUI provider matrices with fresh browser document/MainWindow reopening archived published history, final Git audit/clean SHA. This GUI check is not process-persistent pending UUID storage or backend restart inside GUI; backend restart already verified by Closeout/Capacity. Actual future GC, canonical migration and TARGET/CI/CD remain later stages. Earlier physical TCP, 1000 load and 10k capacity evidence remain applicable because production code unchanged. No full acceptance until final logs and owner decision on S3 limitation; no PR yet.
