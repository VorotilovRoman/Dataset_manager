# Stage 4 — матрица тестирования и приёмки

**FULL 3/3 + ADDITIONAL 5/5 + RESIDUAL 3/3 PASS, 02.12.2026. READY FOR OWNER ACCEPTANCE.** См. [свежий протокол](stage4_acceptance.md) и [аудит покрытия](stage4_final_audit.md). Описание исходной матрицы ниже сохраняется как исходный план. [Технический план](stage4_implementation_plan.md). Baseline master 893cbeee023b6d2180de7bdd2ddd4da929e6c3b6. Строки таблицы — исходные обязательства; PASS агрегированного gate не означает автоматический PASS каждой строки. Предыдущий Closeout 9/9 PASS на 6e33d7e; не переносить PASS на будущий код. TARGET/CI/CD — Stage 6.5.

## 1. Общие правила и фикстуры
Shared deterministic corpus: 3 active projects P1/P2/P3, deleted project fixture; Asset A linked P1/P2, B linked P1, C unlinked, D linked only P2; 640×480 PNG, 16-bit TIFF first frame, valid JPEG/WebP and asymmetric EXIF image (verify no transpose); 5 classes per project with image/object/both, archived and other-project class. Sets classification/detection/mixed, independent names, first/null, nonempty/empty/latest states, >=3 revisions incl logical same bbox id, snapshots across class rename/color/kind/archive. Use unique temp paths/prefixes, random IDs with fixed data seed, real PG17 and disposable SILO; fake S3 only for precise injection. No fixtures on working data. Verify original SHA and memberships before/after relevant mutations, audit event count and rows/keys exact. For read-only expected errors assert no mutation. Same shared contract assertions for 3 providers, no provider-specific relaxation.

## 2. Mandatory test inventory

| ID | Requirement / scenario | Assertion | Layer |
|---|---|---|---|
| U01 | Geometry min/max edges, fractional, reversed drag via UI | valid bounds exact, no hidden rounding | domain + GUI math |
| U02 | Negative, zero width/height, x+w>W, y+h>H, NaN/Inf/bool/string/null | 422; no partial mutation | unit/REST |
| U03 | image/object/both × classification/detection/mixed | only allowed class use | unit/contract |
| U04 | UUID duplicates, unknown geometry kind/fields, invalid name/control, oversized lists | 422 | unit/REST |
| U05 | Empty snapshot, first base null; missing base | empty vs unstarted, 422 missing | unit/contract |
| M01 | Clean upgrade 0001→0002→0003→0004 | tables/index/constraints ready, SQLite/PG | real SQL |
| M02 | Populated 0003 → 0004 | original bytes, SHA, metadata, catalog, seed, links identical | real SQL |
| M03 | Unsupported legacy annotation rows | migration fail before change, source preserved; valid backfill only if separately designed | real SQL |
| M04 | AUTO_MIGRATE=false old revision; seed dry-run/apply/idempotency on 0004 | readiness fails old head; compatible seed and no dry-run writes | real SQL/CLI |
| R01 | Create named set, read/list/pagination | 201+Location, stable counts/ordering, duplicate name 409 | all 3 |
| R02 | Multiple sets same Asset, independent revisions | no cross-set interference | all 3 |
| R03 | P1/P2 same SHA original, different classes and labels | project isolation, no new binary | all 3 |
| R04 | First save, second save, same logical object ID | 1/2, parent correct, fresh SQL PK, old unchanged | all 3 |
| R05 | Restore historical payload as new revision | append, latest moves forward, old unchanged | all 3 |
| R06 | Stale/mismatched base, missing base | 409/422, no rows/audit changes | all 3 |
| R07 | Replay same operation_id, changed payload same ID | 200 same rev, 409 on mismatch, audit once, latest unchanged | all 3 |
| R08 | Empty saved revision after annotated | latest counts zero, history retains labels/bbox | all 3 |
| R09 | Foreign/unknown/archived/incompatible class | reject, no partial write | all 3 |
| R10 | Rename/recolor/archive/class kind change | historical snapshot unchanged; new save validates current class | all 3 |
| R11 | Unlink with history, read-only, reattach | no delete original/history, 409 save detached, edit after relink | all 3 |
| R12 | Project soft-delete | 404 API access, rows/docs preserved | all 3 |
| R13 | Restart after success | same latest/history/counts/snapshot/SHA | all 3 |
| R14 | Concurrent same base from 2/8 clients, first save null | exactly one new rev, other 409; audit once | SQLite/real PG/real S3 |
| R15 | Concurrent duplicate operation_id | exactly one commit; replays same revision | all 3 |
| R16 | Concurrent unlink vs save/create | serial outcome, no new save after unlink; prior history intact | all 3 |
| R17 | Concurrent archive/PATCH kind/project delete vs save | serial outcome, no invalid new references; historic snapshots safe | all 3 |
| R18 | Simultaneous saves on independent sets | both succeed, no global lost updates | all 3 |
| R19 | Inject failure after revision/labels/objects/CAS/audit | rollback whole SQL transaction, no phantom revision | SQLite/PG |
| R20 | Unique conflicts vs unexpected integrity errors/DB busy | expected 409, unexpected safe failure, no swallow | SQL |
| R21 | S3 failure intent PUT/revision PUT/set pointer PUT/audit PUT/intent DELETE, before and after server applied | 503 uncertain, shared dirty gate, restart exact once | fake + real SILO TCP |
| R22 | S3 corrupt intent/keys, before/after mismatch, corrupt/missing revision, broken chain | fail closed, no destructive repair | fake + disposable real |
| R23 | Cross-component recovery gating | annotation failure blocks catalog/asset and vice versa, readiness/status503; replay restores all | S3 |
| R24 | Stage3-only S3 bucket upgrade/restart | old docs/objects intact, no SQL | real SILO |
| F01 | unstarted/empty/annotated across 0/1/multiple sets | correct aggregate current state | all 3 |
| F02 | class matches labels/bbox in latest only; old-only not matched | no duplicate Asset/count | all 3 |
| F03 | class + state + search/MIME/date + project + pagination/sort | AND, exact total and stable tie-break | all 3 |
| F04 | unknown/foreign class, filters without scope; archive filter allowed | 422/no cross-project leakage | all 3 |
| F05 | Default Stage3 list unchanged; optional summary | prior shape and 2/3 budget, summary only opt-in | all 3 |
| F06 | SQL query budget 1/20/100, EXPLAIN, no blob read | bounded counts (plan §5), justified indices | SQLite/PG |
| F07 | S3 current filter/read summary | no per-asset GET/LIST during list, no original reads | fake instrumentation + real |
| A01 | auth missing/wrong token on every route, CORS | 401, preflight allowed, no secrets | REST |
| A02 | Request 4MiB/+1 actual bytes, Content-Length and chunked, interrupted body | 413 before writes, cleanup, valid bounded payload | ASGI/TCP |
| A03 | nested/unknown fields, malformed UUID/JSON, task/status | standardized error + request_id | REST |
| A04 | latest/history read-only, protected mutation paths | no unintended PATCH/DELETE routes, never update old rev | REST/contract |
| A05 | Backend unavailable/recovery; GET original/readiness compatibility | safe 503, no broken 200 stream; health/live unaffected | all 3 |
| G01 | Open actual full display with W/H, first frame | not thumbnail; geometry aligns; invalid display disables edit | both GUI |
| G02 | Create classification/mixed/detection sets via UI | real POST, list/selection and task-specific controls | both GUI ×3 |
| G03 | Select multi-label, remove/change, save and reopen | real persisted revision and history | both GUI ×3 |
| G04 | Draw bbox both drag directions, move/resize/class/Del, manual numeric | real pointer interactions; persisted original coords | both GUI ×3 |
| G05 | Fit/zoom/pan/resize/device scale | inverse transform, geometry unchanged after viewport actions | both GUI math/E2E |
| G06 | Toggle bbox/labels, class color, selected object/history snapshot | visual overlay correct, no mutation | both GUI |
| G07 | Conflict caused by second real REST/client save | 409, draft retained, explicit reload/rebase only | both GUI ×3 |
| G08 | Network timeout/lost response, operation reconciliation | no silent new write, explicit retry same id | both GUI ×3 |
| G09 | Unsaved close/set/project switch, cancel/save | no lost changes silently, no commit on cancel | both GUI |
| G10 | Archive/incompatible class during edit, unlink/reattach | read-only history, validation message, new save blocked | both GUI ×3 |
| G11 | Real class/state filter, reset and search/paging | server results and summary refreshed after save | both GUI ×3 |
| G12 | React AbortController and Qt stale session/worker cleanup | no late update into closed editor, no native nonzero exit | both GUI |
| G13 | Qt repeated annotation page activation/reset, overlay replacement | stable item ownership, deferred deletes, stability | Qt |
| L01 | 1000 genuine 1MiB PNG each provider + deterministic annotation states | first page50, 5 warmups+30 p95 unfiltered/filtered, full counts/pages/SHA sample | SQLite/PG/S3 |
| L02 | Revision 1/20/100 and max valid labels/objects; reads/append/filters | no N+1, bounded payload; record wall/RSS | all 3 |
| L03 | Stage3 128MiB +1, 2×128MiB, cancellation/faults | old Closeout unchanged and PASS | all 3 |
| Z01 | Full Stage0–3 Closeout | 9/9 baseline groups on current Stage4 SHA | Windows |
| Z02 | git diff --check, tracked history audit, no test data/secret, cleanup | clean tree, exact actual SHA | final |

## 3. Proposed test files / commands

Names are proposed, create with code. Reuse existing fixtures, scripts and contract support rather than duplicate environment setup.

| Location | Coverage |
|---|---|
| backend/tests/unit/test_annotation_geometry.py, test_annotation_domain.py | U01–U05 |
| backend/tests/contract/test_annotation_repository.py and support/annotation_parity.py | R01–R13, F01–F05 shared |
| backend/tests/integration/test_annotation_sql.py, test_annotation_postgres.py, test_annotation_migration.py | M, races, rollback, budget, real PG |
| backend/tests/integration/test_annotation_s3.py, test_annotation_minio.py | fake/real parity, recovery, gating, restart |
| backend/tests/integration/test_annotation_api.py | REST envelope/auth/limits, shared profile parity |
| backend/tests/unit/test_annotation_body_limit.py | ASGI actual size and disconnect |
| frontend/tests/e2e/annotations.spec.ts | React live editor, all 3 |
| frontend_2/tests/test_annotation_geometry.py, test_annotation_api.py, test_annotation_ui.py | pure/HTTP/local Qt |
| scripts/run_stage4_qt_gui_case.py | real Qt embedded tab controls, same scenarios |
| scripts/run_stage4_annotation_load.py | load and metrics |
| scripts/run_stage4_s3_faults.py | physical fault injection; reuse existing TCP proxy/gates |
| scripts/test_stage4_final.cmd + runner module | grouped execution and reports |

## 4. Full gate design (single user command)
Proposed scripts/test_stage4_final.cmd --full (no args equivalent; --local optional targeted no Docker; --profile sqlite/postgres/s3 optional partial diagnostics explicitly NOT FULL). Preflight: clean Git, diff check against origin/master, dependencies, Docker Linux Engine, Node/Chromium. No TARGET/CI/CD execution. Sequential groups, each runs despite independent group failure, with exit/status/elapsed; setup/cleanup failure fails its group. Suggested 9 groups (Stage3 nested counts remain separate):
1. Stage 0–3 Closeout full existing 9/9 (including old 1000/128MiB/Qt).
2. Stage4 unit/domain/body limits and SQL migration/SQLite contracts (reuse discovered tests where already run but explicit mandatory gates).
3. Real PG annotation parity, migration, constraints, races and EXPLAIN.
4. Real SILO annotation parity/restart and physical journal faults.
5. Shared REST/security/filter parity all 3 (do not claim duplicate as extra unique tests).
6. React editor E2E all 3; production build covered by group1 unless new code built separately for diagnostic.
7. PySide6 live editor all 3 + stability with new module discovered; native exits checked.
8. Annotated 1000-Asset catalog performance all 3 plus max payload and bounded queries.
9. Final architecture/data integrity/Git clean audit; aggregate JSON summary.

Exact group decomposition can be optimized during 4-G to avoid duplicate suites while preserving every mandatory scenario. Proposed final marker STAGE 0-4 DEVELOPMENT-HOST FINAL REGRESSION PASSED; groups PASS=9 FAIL=0 EXPECTED=9 for this proposed layout; runner determines actual counts, never fake markers. Exit 0 only all mandatory groups passed and cleanup/clean tree confirmed. Skipped allowed for irrelevant profiles in generic suite, but required real-provider/GUI gate cannot skip. Separate --local not acceptance.

## 5. Measurement and evidence
Use same Stage3 workload convention (1000 genuine 1MiB PNG per provider, not inserted metadata only; deterministic 0/empty/annotated distributions and >1 set per some assets; record actual distribution, class UUID filters). 30 first-page timings after 5 warmups, page size50, p50/p95/max unfiltered and class/state filtered; verify complete pagination and sample original SHA. Measure backend peak RSS and wall; no whole-host certification claim. p95 2s is normative target; observe on dev host and flag any breach for investigation; target hardware still 6.5. Annotation payload max/boundary measured separately; record DB queries and S3 request counts. SQL bounded budgets in plan, use real PG EXPLAIN and representative fixtures. Avoid duplicate huge runs during development; use full final once after all fixes, targeted reruns when fail. Resource/cleanup measurements recorded without leaking secrets.

Each result: exact SHA and dirty status, command line, provider/version, host/Docker profile, pass/fail/skips and reason, group time, negative expected status, trace location, original SHA and audit count, cleanup, process exit. Save temp logs/JSON and add concise evidence to docs/stage4_acceptance.md after actual execution; no forecast counts. CI/CD/TARGET NOT RUN status unchanged. PR only after final audit and owner approval.

UI supplement: G01/G09/G12 must include direct permanent Annotations tab entry, gallery-to-tab navigation, independent asset paging, tab switch with unsaved draft, disconnect/reset and no separate modal editor. Test actual controls.

## 02.12.2026 — первый Windows-прогон SQL slice

Tested SHA e6180c45083e35879e68486a2225b498c604dc45. User-provided console log: local dependencies PASS; 42 passed in 5.72s; real isolated PostgreSQL17 migration 0001→0004 PASS, five Stage3 Asset cases passed in 2.74s, 10 deselected, container cleanup PASS, wrapper exit 0. **Stage4 PostgreSQL annotation test NOT RUN**: legacy runner default -k postgres_stage3 excluded the mandatory Stage4 node. Previous wrapper success marker is insufficient. Local worktree had staged deletion .run/Frontend.run.xml and untracked .run/Frontend (Vite).run.xml; no source-code changes were reported, but not a clean-tree acceptance.

Correction: explicit --stage4-annotations selects the required pytest node and requires a passing, non-skipped JUnit result. The SQL wrapper now requires both legacy PG and annotation gates; --postgres-only runs only the missing real PG scenario. Mock runner tests cover exact selection and reject skipped/missing/wrong/failure/error/malformed reports. Tests of this correction NOT RUN yet. No application code changed. Stage4 SQL partial evidence only; S3, filters, GUI, cross-operation races and query-budget gates remain open. TARGET/CI/CD Stage6.5.

## 4-E / 4-F initial GUI implementation — CODE / NOT RUN

React and PySide6 permanent Annotations tab, Gallery shortcut (requires explicit selected project), first-frame display, labels and bbox pointer/numeric editing, set/history selection, dirty guard, save/conflict/explicit same-operation retry. Added native geometry/ownership/navigation tests and isolated Playwright/Qt E2E on three providers via scripts/test_stage4_gui.cmd [--local]. Existing runner default selections preserved; new --annotations modes check mandatory Playwright JUnit or native child evidence and exit. Actual Windows build, native and E2E NOT RUN. Initial E2E does not cover all 13 G categories; resize handle, uncertain write through GUI, historical rebase, archived reference refresh, filtering in Gallery itself, and native stability full gates still require Closeout. Backend PASS remains on e8309a6. No CI/CD or TARGET.

## 02.12.2026 — initial GUI gate PASS

Clean worktree at 06cdc3041114c9be5af28c22bc3ab302eebb3587. User Windows log: dependency PASS; TypeScript/Vite v6.4.6 build PASS (1590 modules, 1.02s); mandatory-result gate 5/5 in 0.04s; native geometry/ownership/navigation 5/5 in 0.075s. Real Chromium SQLite/PostgreSQL17/SILO: one mandatory case each, 1.7/1.8/1.8s (2.2s each including runner), JUnit accepted. Real native Qt SQLite/PostgreSQL17/SILO: 3/3 mandatory child markers, exit confirmed. GUI INITIAL 6/6 PASS, wrapper exit 0. SQLite temporary lock released on cleanup retry 2/12; Qt offscreen propagateSizeHints warning nonfatal. No TARGET/CI/CD. This is initial GUI acceptance only, not full Stage4.

Closeout packet: project-scoped class/state filters and summary directly in both galleries, clear on project scope change, refresh on return from annotation tab; both real E2E cases now assert gallery filtering. CODE / NOT RUN for new changes. Earlier GUI evidence remains at exact SHA above.

Closeout followup: explicit read-only reconciliation of uncertain save by operation_id, parent and canonical labels/objects in both GUIs; no implicit retry or automatic overwrite. React E2E sends real POST and discards response via Playwright; Qt E2E sends real HTTP then raises synthetic transport error at client boundary. Both confirm via history and restore historical content as a new revision. These are client-level lost-response tests, not physical post-commit S3 cuts. Gallery stale class-request guard corrected. Physical runner uses a bounded HTTP helper that preserves expected 503 status rather than success-only Stage3 request. CODE / NOT RUN.

## 02.12.2026 — focused Closeout PASS (observed Windows)

Tested clean SHA 1e5394983d4f845308b468eb8c3d49fde4038edb. User log: 70 local tests in 11.10s, real PostgreSQL17 1 passed in 7.73s (0001→0004, EXPLAIN, 3/4 SELECT limits 1/20/100), real SILO 1 passed in 3.34s (shared races/replay/filter/restart); both disposables stopped. React build PASS 1.03s, gate checks 5/5, local Qt 5/5, Chromium SQLite/PG/S3 3/3, Qt native live SQLite/PG/S3 3/3. Physical pre-commit S3 phases intent/revision/pointer/audit/delete PASS, four cuts each, pending before restart 0/1/1/1/1, all zero afterward, retry 201/200/200/200/200, cleanup true. Qt full stability 23/23 processes, 20×7+3×56=308 executions; exit 0. Outer 4/4 PASS, exit 0. Offscreen size-hint warning nonfatal; SQLite cleanup retry successful. No TARGET/CI/CD. Not final acceptance.

Next packet CODE / NOT RUN: annotated workload extends existing disposable 1000 genuine PNG fixture; seven project list/filter scenarios, exact IDs/counts/summaries, 5+30 samples, 100 historical revisions plus 10000-object append/read, CPU/RSS inherited from existing runners. Physical proxy additionally forwards interim 1xx and drops final successful PUT/DELETE response, five new post-commit cases. Prior defaults remain unchanged. Maximum label storage workload and remaining GUI/security matrix need explicit review; no final attestation inferred.

Consolidated runner: scripts/test_stage4_final.cmd --full. Group 1 focused Closeout (now 10 physical cuts); group 2 existing nine-group Stage0–3 regression with opt-in annotation augmentation of the three existing 1000-image loads (no duplicate upload corpus); group 3 clean Git and history audit. Additional actual TCP unit tests verify successful provider response loss, interim 100 and non-2xx passthrough. Domain limits 1000 labels/10000 objects and SQLite route authorization/immutability/negative schemas added. New code NOT RUN; final regression gate is not itself a claim that every matrix row is complete. Remaining verification: maximum labels persisted on each provider, UI resize/pan/invalid-display/archive and full migration/security scenario coverage, final architecture audit; review evidence before acceptance. TARGET and CI/CD remain 6.5.

Load clarification: the full annotated gate now persists and reads back 1000 distinct labels and 10000 bbox objects together, on each provider, after creating 1000 real project classes. Diagnostic smoke uses 20 historical revisions and a smaller 2-label/100-object payload, explicitly not full. Both verify exact payload and previous revision immutability. CODE / NOT RUN.

## 02.12.2026 — first consolidated Stage 0–4 regression FAILED (test contracts)

Observed Windows run on clean f2fa2c1c4dd82be8180f9637d54dd1b70d4936ed, Python 3.12.10, 24 logical CPUs / 127.37 GiB RAM, SSD TEMP. Final exit 1, outer 2/3, baseline 3/9 (groups 02, 06, 09 pass; 01, 03, 04, 05, 07, 08 fail). Do not mark Stage 4 accepted. Focused Closeout 4/4 passed: 72 local tests in 12.16s; PG17 parity 1 passed in 7.92s, SQL 3/4 SELECT budget; SILO parity 1 passed in 3.68s; React build 1.10s, both GUI provider matrices 6/6, Qt stability 23/23 processes (308 executions). Physical S3 pre/post-commit faults 10/10, four cuts per phase (40 total), journal empty after every restart, one revision/audit and preserved original SHA, cleanup true. Intent pre-commit retry HTTP 201; other nine HTTP 200. Git audit 1748 text blobs PASS. SQLite annotated load FULL PASS: 1000 PNGs; 333 unstarted / 333 empty / 334 annotated; exact pages and two sampled original SHA checks; 101 revisions; 1000 labels + 10000 objects persisted and read back; 100 historical append/read 1.945s, maximum payload append/read 0.549s; base catalogue p95 14.028ms; seven annotated p95 values 17.239 / 16.864 / 19.261 / 18.518 / 19.680 / 19.477 / 19.073ms (unfiltered/unstarted/empty/annotated/class_0/class_1/combined), all below 2000ms. Backend peak working set 136.67 MiB, CPU 37.891s, load wall 103.067s, SQLite 1024.41 MiB. PG and S3 full loads blocked before actual workload by failing wrapper unit tests; no performance claim.

Seven unique failures: two provider wrapper static tests failed because the expected full command omitted the explicit %ANNOTATION_LOAD% suffix; five legacy MemoryS3 journal tests failed in fixture construction due to missing public catalog.writer_lock. Full backend reported 478 passed / 24 skipped / 7 failed in repeated runs. Correction: synchronize the wrapper assertion with the exact opt-in flag contract, exercise annotation argument parsing, and provide the same RLock through the public fixture attribute, asserting identity. No runtime code, migration, workload threshold, or journal assertions changed. Correction NOT RUN; rerun the two focused unit modules before consolidated final regression. Existing physical evidence remains attached to the tested SHA. TARGET and CI/CD still deferred to Stage 6.5; final architecture/requirements and remaining GUI coverage review open.

## 02.12.2026 — latest observed regression

Stage 0–4 final gate 3/3 PASS, baseline 9/9, focused 4/4, exit 0 at 9f197886c27978d183734f764fd90eb94ffcb6d7. Full backend 485 passed/24 skipped, both GUI matrices 6/6, physical annotation TCP 10/10, annotated 1000-Asset loads 3/3 including maximum 1000 labels + 10000 objects. [Detailed evidence](stage4_acceptance.md). This supersedes older NOT RUN/FAILED entries as current regression status, not as proof of every individual matrix row. [Remaining audit](stage4_final_audit.md); TARGET/CI/CD Stage6.5.

## Closeout coverage packet — CODE / NOT RUN

Extended existing mandatory React and Qt E2E (same provider/node gates) with pointer move/resize, multi-label, reclassification, overlay toggles, pan/fit invariance, explicit same-operation retry, archived class refresh/removal and classification/detection set saves. Qt local invalid display and late callback check. Existing mandatory PG node now starts with a populated 0003 schema, verifies old readiness, rejects deliberate legacy annotation row before DDL, checks unchanged catalog/assets/blobs/previews/memberships/audit across 0004 and original bytes. Tests not executed yet. No application code/migrations changed in this packet. Remaining exact evidence and gaps still tracked; no claim of full matrix acceptance.

## 02.12.2026 — additional coverage gate PASS

Owner-provided Windows log (1105 logical lines), clean SHA `20754e2d70ca5d996f27a32e3e39d7c90f9f58e0`, command `scripts/test_stage4_audit.cmd`. Final GROUPS PASS=5 FAIL=0 EXPECTED=5, explicit exit 0. Group 1: local 73 passed (10.30s), real PG17 mandatory node 1 passed (8.82s), real SILO node 1 passed (4.04s), isolated containers stopped. PG populated 0003→0004 / legacy refusal marker PASS; same catalog/assets/blobs/previews/memberships/audit snapshot, unchanged original bytes, old head ready503, new head ready200. JPEG EXIF and multi-frame TIFF original-grid display/edge bbox/original bytes shared checks passed, including explicit PG and S3 markers; all six annotation routes auth missing/invalid, immutable routes 405, CORS 200/400 and malformed JSON 422 without new revision. PG EXPLAIN and fixed 3/4 SELECT at limits 1/20/100 PASS. Group 2: React build 1.12s, gate 5 passed in 0.03s, local Qt 6 passed in 0.069s, Chromium SQLite/PG/S3 3/3 (5.1/5.5/5.4s), native Qt SQLite/PG/S3 3/3. Extended cases: real pointer move/resize, reclassification, delete, multi-label, classification/detection sets, toggle labels/boxes, pan/fit invariance, same operation retry, archived object removal; invalid display browser and local Qt late callback. Group 3: full backend 486 passed / 24 skipped in 39.97s. Group 4: Qt stability 23/23 processes, 20×7 + 3×57 = 311 executions, all exit0. Group 5: Git audit 1783 tracked text blobs PASS, clean diff/tree gate PASS. SQLite temporary file lock resolved on attempt2, offscreen propagateSizeHints warning nonfatal.

GitHub comparison `9f19788..20754e2`: 3 commits, 19 changed files, none under backend/app, backend/migrations, frontend/src, frontend_2/app. Earlier full 3/3 regression and 9/9 baseline with 3 full annotated workloads and 10 physical faults remain valid evidence for unchanged runtime. No additional 1000-image workload or physical fault run was performed in this coverage gate. No TARGET or CI/CD claim.

## Residual verification packet — CODE / NOT RUN

Shared SQL rollback test injects a failure immediately after each actual INSERT revision/labels/objects, UPDATE latest CAS and INSERT audit; exact snapshots (including prior revisions/pointer/audit) and original bytes before/after, followed by successful same-command retry and idempotent replay. Runs on SQLite and real PG mandatory node. Real isolated S3: annotation-free Stage3-compatible layout created by current runtime (NOT an execution of historical Stage3 binary), byte snapshot across restart and first annotation; four corrupt/missing actual S3 documents checked for startup refusal without mutation, then deliberately damaged test object restored from exact bytes and validated; catalog/asset simulated transport failure gates annotation reads/writes and restart recovers. Expanded live GUI cases: historical actual stroke/name after rename/recolor, viewport resize, detach/reattach annotated asset via Gallery viewer, detached write rejection, reopening same set/history. No application or migration changes. These additions need actual execution; no claim of device-scale coverage or exhaustive all fine-grained matrix subcases. Existing full and additional passes remain on tested SHAs. Run the existing backend and GUI runners together; no need to repeat loads or physical TCP cuts for test-only changes.

Residual runner: scripts/test_stage4_residual.cmd (three groups: backend, all six live GUI provider combinations at verified device scale 1.25, Git). Added actual malformed annotation-intent object in isolated real S3, and SQL OperationalError injection after executed audit INSERT with HTTP503 and unchanged rows. Device scale opt-in is confined to this runner; browser and Qt assert actual ratio. Existing test entry points are reused, including mandatory real-provider result gates. All additions CODE / NOT RUN. No changes to production runtime or migrations. Existing full 3/3 and audit 5/5 remain the latest observed results. Residual runner does not repeat full 1000-Asset loads, physical TCP suite or repeated Qt process stress. After this run, review exact coverage and outstanding fine-grained matrix subcases rather than silently treating them as tested. TARGET/CI/CD deferred.

## Final coverage disposition (02.12.2026)

| Matrix | Evidence / status |
|---|---|
| R19 | DIRECT PASS SQLite and PG, five actual SQL phases, exact rollback and retry. |
| R20 | PASS tested OperationalError and normal conflict paths; exhaustive unexpected IntegrityError / real DB busy variants not individually demonstrated. |
| R21 | DIRECT PASS on earlier full regression: 10 physical pre/post-commit phase cases, 40 cuts; not repeated. |
| R22 | DIRECT PASS for five real corrupt cases plus earlier fake corruption; not every key or before/after mismatch permutation independently mapped to real bucket. |
| R23 | PASS in tested scope, forward physical annotation recovery and reverse simulated transport gate on real provider. |
| R24 | PASS compatible annotation-free layout in current runtime; historical Stage3 binary not executed. |
| G05/G06 | PASS tested actual 125% DPR, viewport resize, geometry preservation, historical SVG stroke/text and Qt pen/text, overlay toggles and pan/fit; not exhaustive visual screenshots or all DPI values. |
| G10 | PASS detach/relink through real gallery in six provider/client cases, REST blocked save 409 and same history reopened; previous archive cases PASS. |
| G09/G11/G12/G13 | Core dirty guard, filter, history, stale callback and native cleanup/stability covered by earlier gates; not every exact project/set switch, cancel/save, reset/search/paging or repeated activation permutation individually established. |
| U/R/F/A remaining | Core geometry, history, current filters, auth/CORS/negative schema, request limits and recovery tested. Fine-grained combinations such as 16-bit editor rendering, combined date/sort, exact 2/8-client annotation concurrency counts not all independently established; no blanket per-row PASS. |
| M01–M04 | Clean/populated migrations and refusal, seed and old readiness evidence retained from previous gates. |

FR-024 now has direct visual property evidence in both live clients (historical color/text) and actual DPR; FR-014 and FR-020–025 accepted-scope recommendation based on combined gates, not every possible combination. These bounded residual evidence limitations are disclosed for owner decision; no further mandatory execution packet recommended absent a concrete defect or changed runtime. Distributed multiple writers, final backup/restore, TARGET and CI/CD remain outside Stage 4 functional acceptance scope. No master merge or owner approval asserted.

Execution details: [Stage 4 acceptance](stage4_acceptance.md), tested c8c5c03, exit 0.
