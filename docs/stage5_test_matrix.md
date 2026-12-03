# Stage 5 — матрица испытаний

Статус: 5-A–5-H пройдены в реализованном объёме; 5-H review fix PASS (86/86), остаточная матрица и GUI открыты. Таблица задаёт целевые сценарии; фактическое покрытие — в evidence ниже и [handoff](stage5_handoff.md). Параметры и evidence привязывать к SHA. SQLite, PostgreSQL17, SILO/S3 — обязательные реальные provider gates; fake S3 дополнительно, не замена реального.

| ID | FR | Сценарий / ожидаемый результат |
|---|---|---|
| D01 | 030 | CRUD, project scope, duplicate normalized name 409, stale revision 409, archive retains history |
| D02 | 031 | Draft empty/create, add/remove/replace items atomically; duplicate asset rejected, foreign asset/revision/set rejected |
| D03 | 031 | Select historical revision, empty saved revision vs null, latest edit does not alter selected reference |
| D04 | 032 | Ratios sum 100, reject bool/float/negative/out-of-range seed, empty input, zero split, tiny N, all 100%, largest remainder ties |
| D05 | 032 | Golden split vector, permuted input, repeat seed, cross-provider equality; manual edits invalidate split provenance |
| D06 | 033 | Validate missing/damaged references, detached membership, unassigned, empty dataset, null policy, empty split warnings; no mutation |
| D07 | 034 | Publish fixes items/split/revision IDs/class snapshots, conflict of historical class metadata blocks, archive/rename later does not alter published version |
| D08 | 034 | All mutation endpoints reject published changes; physical asset deletion cannot break version, unlink preserves history |
| D09 | 035 | Next draft from published, copy references without blob duplication; edit next draft does not change prior version; competing create |
| D10 | 036 | Exact counts per split/class/state, distinct images vs labels/bboxes, sum bytes, historical stats stable |
| M01 | 030–036 | Empty DB migrate 0001→0005; populated 0004 upgrade preserves prior records, original SHA; old head readiness fails; legacy rows handled without loss |
| M02 | 030–036 | Existing S3 layout upgrade, startup/restart restores index, dirty and corrupt documents fail closed |
| R01 | 030–036 | Auth missing/invalid, CORS, malformed JSON, request bounds, 404/409/422/503 and structured errors |
| R02 | 031–035 | Parallel edit/publish/next draft/unlink/archive/delete, one successful CAS, no lost update or broken refs |
| R03 | 034 | SQL injected failure after actual writes at every publish phase, exact rollback/audit/original bytes, successful retry |
| R04 | 034 | S3 physical TCP pre/post commit cuts and lost response, restart recovery, idempotent retry, corrupt snapshot/pointer/intent rejection |
| R05 | 036 | SQL SELECT budgets/EXPLAIN, S3 RAM index, no blob GET for stats; representative 1000 asset workload; p95 <=2s observed host, resource metrics |
| G01 | 030–031 | React and Qt CRUD, gallery selection, historical revision selection, draft save/cancel and dirty guard |
| G02 | 032–033 | Both GUI manual and automatic split, seed, validation warnings/errors, conflict reconciliation |
| G03 | 034–036 | Both GUI publish confirmation, read-only version, next draft, stable stats, error recovery after restart |
| G04 | 030–036 | All six live client/provider combinations, project switches/pagination/stale callback, cleanup and Qt stability |
| F01 | all | Stage 0–4 regression, Stage 5 focused suite, actual provider markers, Git audit, clean tree, no unaccounted skips |

TARGET, CI/CD, canonical migration, backup/restore and export jobs remain later stages. Distinguish direct test evidence, partial combinations and untested. No claim of PASS for this plan.


## 03.12.2026 — evidence mapping
D04/D05 partial domain: user Windows log 17 passed in 0.08s after aade4cf, exact SHA not supplied. D01 and D02 empty draft, R02 initial races, M01 and R03 initial rollback: SQL test code added, NOT RUN. Full D02–D10, real S3, publication and GUI remain open. Run scripts/test_stage5_sql.cmd (local + exact real PG mandatory node), no full Stage 4 rerun needed at this initial slice.

SQL D01/empty draft D02/initial R02/rollback/legacy refusal M01: PASS on ceda2b3 (38 local + 1 mandatory PG17; Windows clean tree). S3 catalog parity, replay and corruption tests planned with 5-C; NOT RUN.

5-C test packet: shared CRUD/race/restart, eight fake S3 pre/post write phases, four startup corruption cases, real SILO mandatory node with four injected transport failures and restart, skip rejection, prior S3 annotation/asset regression. All CODE / NOT RUN. Physical TCP and publication-specific faults remain 5-G/5-K. Run scripts/test_stage5_s3.cmd.

5-C PASS on 2c77255: 38 local + 1 mandatory real SILO; clean SHA, container stop PASS. D01 and empty draft D02 parity established across three providers. 5-D draft items code NOT RUN; tests follow. No full publication/TCP/GUI claim.

5-D gate: scripts/test_stage5_items.cmd, local SQLite/fake S3 plus mandatory PG and SILO nodes extended with shared item parity. Tests for historical/foreign/missing refs, duplicate, split, pagination revision, unlink/clear/archive, race, SQL rollback, S3 uncertain item write, restart, encoded body cap. CODE / NOT RUN. Limit boundary and resource load not yet proven. No automatic split or publish claim.

5-D D02/D03 and initial R02/R03/R04: PASS on clean 624c2dd (39 local, 1 PG17, 1 SILO; cleanup PASS). Actual 10k boundary, TCP and complete race matrix still open. 5-E automatic split and 0006 CODE / NOT RUN.

5-E split gate: scripts/test_stage5_split.cmd. Golden UUID vector, strict seed round-trip signed 64-bit and invalid forms, provider HTTP parity, empty split, pinned revisions, repeatable seed, manual invalidation, stale/race, detached membership, restart and fake S3 corrupt provenance rejection. Migration 0006 schema and prior compatibility checks. All CODE / NOT RUN; actual cross-provider identical fixed UUID dataset and dedicated split fault phases remain later coverage.

5-E PASS clean c9d3622: 62 local + 1 PG17 + 1 SILO; final gate and cleanup. 5-F validation/snapshot code NOT RUN; publish and full integrity/load still open.

5-F gate: scripts/test_stage5_validation.cmd includes prior split/migration/local regression and mandatory real PG/SILO nodes, historical rename/archive and conflict, strict policy, null vs saved negative, empty/unassigned, detached/relink, read-only state and restart; SQLite malformed snapshot and fake S3 live tamper negative tests. CODE / NOT RUN. No blob byte-level verification or publication yet; performance and all fault permutations remain open.

## Stage 5-F acceptance — 2026-12-03

Owner-supplied Windows execution log, clean working tree, HEAD c20dd8bc61c1b475756273b9975d60798b09d681, scripts/test_stage5_validation.cmd: dependency checks PASS; 66 local tests passed in 8.76 s; mandatory real PostgreSQL 17 test passed in 2.92 s; mandatory real SILO/S3 test passed in 6.69 s; both disposable-container cleanup markers and STAGE5 VALIDATION THREE PROVIDERS GATE PASS observed. Total 68 passed, no skips reported. Stage 5-F accepted in implemented scope; earlier CODE / NOT RUN entries are historical. No claim of byte-level original verification, full load or physical TCP fault coverage. Stage 5-G publication and next draft cloning not implemented at this SHA. Next: implementation and mandatory publication acceptance. TARGET/CI/CD not run.

5-G publication gate: scripts/test_stage5_publication.cmd. CODE / NOT RUN. Shared SQLite/real PG17/fake and real SILO checks: valid/invalid policy, concurrent exact retry, mismatched retry, immutable item/split/validate endpoints, copied draft, unlink/archive history, restart; SQL post-audit injected rollback; eight fake S3 before/after intent/record/audit/delete cases, four real S3 injected cases, fake S3 digest corruption. Includes preceding Stage 5 and migration regression. Physical TCP, full write-phase/race matrix, load and populated 0006 upgrade coverage remain open. Not an acceptance claim.

5-G PASS clean 8f2a95b: 77 local + 1 PG17 + 1 SILO, cleanup and publication gate. D07/D08/D09 in implemented scope, R02/R03/R04 partial injected cases, no physical TCP or full deletion matrix claim.

5-H D10/R05 initial gate CODE / NOT RUN: scripts/test_stage5_statistics.cmd includes exact three-image fixture (PNG/TIFF/JPEG, 2 classes, 1 label, 3 BBoxes, all annotation states, byte totals and split buckets), historical latest/class/archive/unlink/next draft/restart stability, auth/404, <=6 SQL SELECTs and no blob/preview query, no S3 GET/PUT/DELETE during stats, synthetic 1000-item domain fixture. Full actual 1000-asset provider load, EXPLAIN, p95/resource measurements and S3 history scaling remain open for 5-K. Previous Stage 5 tests included.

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
