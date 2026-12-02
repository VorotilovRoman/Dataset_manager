# Stage 4 — протокол испытаний

**Текущее состояние: DEVELOPMENT-HOST REGRESSION PASS, 02.12.2026.** Проверен `9f197886c27978d183734f764fd90eb94ffcb6d7`, итоговый gate 3/3, exit 0. Окончательная аттестация после проверки оставшихся строк матрицы. Предыдущие записи ниже — исторические результаты на указанных SHA, не текущие блокеры.

## 02.12.2026 — первый Windows-прогон SQL slice

Tested SHA e6180c45083e35879e68486a2225b498c604dc45. User-provided console log: local dependencies PASS; 42 passed in 5.72s; real isolated PostgreSQL17 migration 0001→0004 PASS, five Stage3 Asset cases passed in 2.74s, 10 deselected, container cleanup PASS, wrapper exit 0. **Stage4 PostgreSQL annotation test NOT RUN**: legacy runner default -k postgres_stage3 excluded the mandatory Stage4 node. Previous wrapper success marker is insufficient. Local worktree had staged deletion .run/Frontend.run.xml and untracked .run/Frontend (Vite).run.xml; no source-code changes were reported, but not a clean-tree acceptance.

Correction: explicit --stage4-annotations selects the required pytest node and requires a passing, non-skipped JUnit result. The SQL wrapper now requires both legacy PG and annotation gates; --postgres-only runs only the missing real PG scenario. Mock runner tests cover exact selection and reject skipped/missing/wrong/failure/error/malformed reports. Tests of this correction NOT RUN yet. No application code changed. Stage4 SQL partial evidence only; S3, filters, GUI, cross-operation races and query-budget gates remain open. TARGET/CI/CD Stage6.5.

## 02.12.2026 — mandatory real PostgreSQL gate PASS

Tested de4e5ee943d0e7d9d1e1abc7098879a075385e10, user Windows console: fix_portability PASS, dependencies PASS, exact PostgreSQL17 annotation parity/concurrent save collected 1, 1 passed in 1.57s, migration 0001→0004, JUnit gate accepted, disposable container stopped, exit 0. Combined with earlier local 42 and PG Asset 5 on e6180c4, initial SQL slice validated; cross-operation races, query budgets, and runner unit additions remain open. Worktree cleanliness not shown after portability repair. No TARGET/CI/CD.

## 4-C / 4-D — code update, NOT RUN

S3 journal/history and shared lock/recovery in 6964825; project-scoped current annotation filters, opt-in summary, SQLite/PG correlated EXISTS and S3 RAM summary integration, shared filter tests on three providers, exact real SILO annotation node with JUnit skip rejection, test_stage4_backend.cmd [--local]. Default Asset list omits annotation_summary; class matches latest only. New gate runs focused tests and both mandatory real-provider nodes, not full Stage3. New code and test runners NOT RUN. Remaining: physical TCP annotation journal faults, cross-domain concurrent unlink/archive/delete and corruption validation, query-budget/EXPLAIN and representative load, both embedded GUI and final regression. No claim of complete 4-C/4-D acceptance. S3 summary indexes store class IDs/digests per revision, not full historical geometry. TARGET/CI/CD unchanged.

## 02.12.2026 — backend parity slice PASS

Tested SHA e8309a66edc73cefade6f92f329ad3e75858dc40; user Windows log: 60 local passed in 5.84s; exact real PostgreSQL17 annotation parity/concurrency/filter node 1 passed in 1.82s, 0001→0004; exact disposable SILO annotation parity/concurrency/filter/restart node 1 passed in 2.10s; both JUnit gates and container cleanup PASS; wrapper exit 0. Negative 401/409/422 expected. Fake S3 pre/post phase faults covered by local suite, not physical TCP faults. Worktree reports staged .run/Frontend.run.xml deletion and untracked same path; not clean-tree acceptance. Restore index/worktree or review local config before final. Initial backend parity validated, not complete Stage4. TARGET/CI/CD remain 6.5.

React/PySide6 UI code introduced after backend PASS; no new GUI acceptance evidence yet. Tests and runner will be committed in the GUI gate package.

## 4-E / 4-F initial GUI implementation — CODE / NOT RUN

React and PySide6 permanent Annotations tab, Gallery shortcut (requires explicit selected project), first-frame display, labels and bbox pointer/numeric editing, set/history selection, dirty guard, save/conflict/explicit same-operation retry. Added native geometry/ownership/navigation tests and isolated Playwright/Qt E2E on three providers via scripts/test_stage4_gui.cmd [--local]. Existing runner default selections preserved; new --annotations modes check mandatory Playwright JUnit or native child evidence and exit. Actual Windows build, native and E2E NOT RUN. Initial E2E does not cover all 13 G categories; resize handle, uncertain write through GUI, historical rebase, archived reference refresh, filtering in Gallery itself, and native stability full gates still require Closeout. Backend PASS remains on e8309a6. No CI/CD or TARGET.

## 02.12.2026 — initial GUI gate PASS

Clean worktree at 06cdc3041114c9be5af28c22bc3ab302eebb3587. User Windows log: dependency PASS; TypeScript/Vite v6.4.6 build PASS (1590 modules, 1.02s); mandatory-result gate 5/5 in 0.04s; native geometry/ownership/navigation 5/5 in 0.075s. Real Chromium SQLite/PostgreSQL17/SILO: one mandatory case each, 1.7/1.8/1.8s (2.2s each including runner), JUnit accepted. Real native Qt SQLite/PostgreSQL17/SILO: 3/3 mandatory child markers, exit confirmed. GUI INITIAL 6/6 PASS, wrapper exit 0. SQLite temporary lock released on cleanup retry 2/12; Qt offscreen propagateSizeHints warning nonfatal. No TARGET/CI/CD. This is initial GUI acceptance only, not full Stage4.

Closeout packet: project-scoped class/state filters and summary directly in both galleries, clear on project scope change, refresh on return from annotation tab; both real E2E cases now assert gallery filtering. CODE / NOT RUN for new changes. Earlier GUI evidence remains at exact SHA above.

## Closeout packet 2 — CODE / NOT RUN

Shared cross-operation replay, independent-set and unlink/archive/kind/project-delete races on all three providers, historical restore; SQL actual 100-image fixture, 1/20/100 filtered page budget 3/4 SELECT and actual EXPLAIN on SQLite/PG; 4MiB/+1 JSON with declared and streamed bodies plus ASGI disconnect; fake corruption startup refusal; isolated physical backend→SILO TCP cuts at five annotation journal phases (PUT body prefix or DELETE pre-dispatch), audit exactly once and same operation retry, original SHA and fail-closed gates. Physical after-commit lost responses still not covered by this proxy (fake before/after faults previously PASS). scripts/test_stage4_closeout.cmd combines focused backend, six GUI groups, physical TCP, full Qt stability independently; not final Stage0–4 acceptance. All newly committed checks NOT RUN. Annotated 1000-Asset workload, remaining GUI scenarios, physical post-commit response losses, comprehensive security and final regression/audit remain open.

Closeout followup: explicit read-only reconciliation of uncertain save by operation_id, parent and canonical labels/objects in both GUIs; no implicit retry or automatic overwrite. React E2E sends real POST and discards response via Playwright; Qt E2E sends real HTTP then raises synthetic transport error at client boundary. Both confirm via history and restore historical content as a new revision. These are client-level lost-response tests, not physical post-commit S3 cuts. Gallery stale class-request guard corrected. Physical runner uses a bounded HTTP helper that preserves expected 503 status rather than success-only Stage3 request. CODE / NOT RUN.

## 02.12.2026 — focused Closeout PASS (observed Windows)

Tested clean SHA 1e5394983d4f845308b468eb8c3d49fde4038edb. User log: 70 local tests in 11.10s, real PostgreSQL17 1 passed in 7.73s (0001→0004, EXPLAIN, 3/4 SELECT limits 1/20/100), real SILO 1 passed in 3.34s (shared races/replay/filter/restart); both disposables stopped. React build PASS 1.03s, gate checks 5/5, local Qt 5/5, Chromium SQLite/PG/S3 3/3, Qt native live SQLite/PG/S3 3/3. Physical pre-commit S3 phases intent/revision/pointer/audit/delete PASS, four cuts each, pending before restart 0/1/1/1/1, all zero afterward, retry 201/200/200/200/200, cleanup true. Qt full stability 23/23 processes, 20×7+3×56=308 executions; exit 0. Outer 4/4 PASS, exit 0. Offscreen size-hint warning nonfatal; SQLite cleanup retry successful. No TARGET/CI/CD. Not final acceptance.

Next packet CODE / NOT RUN: annotated workload extends existing disposable 1000 genuine PNG fixture; seven project list/filter scenarios, exact IDs/counts/summaries, 5+30 samples, 100 historical revisions plus 10000-object append/read, CPU/RSS inherited from existing runners. Physical proxy additionally forwards interim 1xx and drops final successful PUT/DELETE response, five new post-commit cases. Prior defaults remain unchanged. Maximum label storage workload and remaining GUI/security matrix need explicit review; no final attestation inferred.

Consolidated runner: scripts/test_stage4_final.cmd --full. Group 1 focused Closeout (now 10 physical cuts); group 2 existing nine-group Stage0–3 regression with opt-in annotation augmentation of the three existing 1000-image loads (no duplicate upload corpus); group 3 clean Git and history audit. Additional actual TCP unit tests verify successful provider response loss, interim 100 and non-2xx passthrough. Domain limits 1000 labels/10000 objects and SQLite route authorization/immutability/negative schemas added. New code NOT RUN; final regression gate is not itself a claim that every matrix row is complete. Remaining verification: maximum labels persisted on each provider, UI resize/pan/invalid-display/archive and full migration/security scenario coverage, final architecture audit; review evidence before acceptance. TARGET and CI/CD remain 6.5.

Load clarification: the full annotated gate now persists and reads back 1000 distinct labels and 10000 bbox objects together, on each provider, after creating 1000 real project classes. Diagnostic smoke uses 20 historical revisions and a smaller 2-label/100-object payload, explicitly not full. Both verify exact payload and previous revision immutability. CODE / NOT RUN.

## 02.12.2026 — first consolidated Stage 0–4 regression FAILED (test contracts)

Observed Windows run on clean f2fa2c1c4dd82be8180f9637d54dd1b70d4936ed, Python 3.12.10, 24 logical CPUs / 127.37 GiB RAM, SSD TEMP. Final exit 1, outer 2/3, baseline 3/9 (groups 02, 06, 09 pass; 01, 03, 04, 05, 07, 08 fail). Do not mark Stage 4 accepted. Focused Closeout 4/4 passed: 72 local tests in 12.16s; PG17 parity 1 passed in 7.92s, SQL 3/4 SELECT budget; SILO parity 1 passed in 3.68s; React build 1.10s, both GUI provider matrices 6/6, Qt stability 23/23 processes (308 executions). Physical S3 pre/post-commit faults 10/10, four cuts per phase (40 total), journal empty after every restart, one revision/audit and preserved original SHA, cleanup true. Intent pre-commit retry HTTP 201; other nine HTTP 200. Git audit 1748 text blobs PASS. SQLite annotated load FULL PASS: 1000 PNGs; 333 unstarted / 333 empty / 334 annotated; exact pages and two sampled original SHA checks; 101 revisions; 1000 labels + 10000 objects persisted and read back; 100 historical append/read 1.945s, maximum payload append/read 0.549s; base catalogue p95 14.028ms; seven annotated p95 values 17.239 / 16.864 / 19.261 / 18.518 / 19.680 / 19.477 / 19.073ms (unfiltered/unstarted/empty/annotated/class_0/class_1/combined), all below 2000ms. Backend peak working set 136.67 MiB, CPU 37.891s, load wall 103.067s, SQLite 1024.41 MiB. PG and S3 full loads blocked before actual workload by failing wrapper unit tests; no performance claim.

Seven unique failures: two provider wrapper static tests failed because the expected full command omitted the explicit %ANNOTATION_LOAD% suffix; five legacy MemoryS3 journal tests failed in fixture construction due to missing public catalog.writer_lock. Full backend reported 478 passed / 24 skipped / 7 failed in repeated runs. Correction: synchronize the wrapper assertion with the exact opt-in flag contract, exercise annotation argument parsing, and provide the same RLock through the public fixture attribute, asserting identity. No runtime code, migration, workload threshold, or journal assertions changed. Correction NOT RUN; rerun the two focused unit modules before consolidated final regression. Existing physical evidence remains attached to the tested SHA. TARGET and CI/CD still deferred to Stage 6.5; final architecture/requirements and remaining GUI coverage review open.

## 02.12.2026 — consolidated Stage 0–4 regression PASS

Source: owner-provided Windows console log (3696 lines), command scripts/test_stage4_final.cmd --full, clean checkout SHA 9f197886c27978d183734f764fd90eb94ffcb6d7. Final GROUPS PASS=3 FAIL=0 EXPECTED=3, explicit exit 0. Previous 7 fixture/wrapper failures resolved: focused 13 passed in 0.10s. Backend full 485 passed / 24 skipped / 0 failed in four runs (39.17/42.54/35.00/35.31s); repeated suites are not distinct tests. Focused Stage4 4/4: local 72 passed in 11.68s, real PostgreSQL 1 passed in 7.62s (3/4 SELECT at page limits 1/20/100, EXPLAIN), real SILO 1 passed in 3.77s; React build 1.04s, gate 5/5, local Qt 5/5; React and Qt native live E2E 6/6 provider groups. TCP annotation pre/post-commit phases 10/10, 40 cuts, all pending journals empty afterward, retry HTTP 201 for pre-intent and 200 for others, cleanup true. Qt 23/23 subprocesses (20×7+3×56=308 executions), no nonzero exit. Offscreen size-hint and temporary SQLite cleanup retry nonfatal.

Baseline 9/9 PASS: catalog/seed/Compose, production build, three-provider GUI/TCP/HTTP faults and 128MiB boundaries, integrity and parallel 2×128MiB, real S3 journal and PG eight-client race, SQLite/PG/S3 full catalog loads, Git audit. Git audit 1755 tracked text blobs PASS, clean exit gate PASS. 24 conditional skips in generic pytest are not counted as passes; mandatory real-provider gates ran separately.

### Full annotated load on observed host

Each provider: 1000 genuine PNGs (1 MiB nominal), 333 unstarted/333 empty/334 annotated; exact pages, two sampled original SHA checks; seven query scenarios, five warmups and 30 samples each, limit50; 100 historical append/read operations and 101 total revisions including maximum snapshot, 1000 labels and 10000 bbox objects together. All three full markers PASS.

| p95 ms | SQLite | PostgreSQL17 | SILO/S3 |
|---|---:|---:|---:|
| Baseline first page | 14.088 | 17.904 | 17.423 |
| Unfiltered with summary | 16.146 | 24.813 | 27.075 |
| Unstarted | 17.724 | 25.596 | 19.792 |
| Empty | 18.567 | 32.415 | 20.976 |
| Annotated | 17.949 | 41.206 | 20.474 |
| Class 0 | 18.822 | 36.316 | 19.740 |
| Class 1 | 18.546 | 37.118 | 20.792 |
| Combined | 20.565 | 40.820 | 21.943 |

| Metric | SQLite | PostgreSQL17 | SILO/S3 |
|---|---:|---:|---:|
| 100 historical append/read, s | 2.116 | 3.324 | 7.300 |
| Max snapshot append/read, s | 0.539 | 0.947 | 1.799 |
| Full load wall, s | 102.724 | 137.355 | 249.368 |
| Backend peak working set, MiB | 136.87 | 145.36 | 147.76 |
| Backend CPU, s | 37.953 | 36.969 | 58.594 |
| Storage footprint, MiB | 1024.41 | 1073.24 | 1135.95 |

All 21 annotated p95 <= 2000ms on observed host. Storage footprint uses different provider-specific measures (SQLite file, PG database, S3 data directory); not equivalent physical disk usage. Windows 11, 24 logical CPUs, 136763199488 bytes RAM, SSD TEMP, Docker limit 62.48 GiB. Docker memory snapshots 228.7 MiB PG / 418.5 MiB S3 are not peaks. Host not TARGET 4vCPU/8GiB/SSD; no whole-host peak or Docker resource certification. TARGET and CI/CD Stage6.5 remain NOT RUN.

Decision: consolidated gate closed successfully; no blanket Stage4 acceptance or merge yet. The remaining explicit matrix coverage and architecture review are tracked in [stage4_final_audit.md](stage4_final_audit.md).

## Closeout coverage packet — CODE / NOT RUN

Extended existing mandatory React and Qt E2E (same provider/node gates) with pointer move/resize, multi-label, reclassification, overlay toggles, pan/fit invariance, explicit same-operation retry, archived class refresh/removal and classification/detection set saves. Qt local invalid display and late callback check. Existing mandatory PG node now starts with a populated 0003 schema, verifies old readiness, rejects deliberate legacy annotation row before DDL, checks unchanged catalog/assets/blobs/previews/memberships/audit across 0004 and original bytes. Tests not executed yet. No application code/migrations changed in this packet. Remaining exact evidence and gaps still tracked; no claim of full matrix acceptance.

## Audit packet follow-up (CODE / NOT RUN)

Shared six-route auth/immutability/negative schema/CORS checks on SQLite and both real provider nodes, plus actual JPEG EXIF orientation and multipage TIFF frame-0 original-pixel display/edge bbox/byte preservation checks on all three stores. Browser invalid display decode and recovery; Qt invalid display/late callback local test. Native archive call uses existing archive_class. New single command scripts/test_stage4_audit.cmd runs backend parity, GUI 6/6, full backend, full Qt stability and Git audit as independent groups. No production code change. The prior consolidated 3/3 evidence at 9f19788 remains intact; no repeat of full 1000-image load or physical TCP fault suite merely for test additions. Remaining scope includes exact GUI detach/reattach, history visual snapshot, device scale and other matrix subcases not explicitly exercised, seed dry-run and final requirements audit. Do not claim these pass by inference.

## 02.12.2026 — additional coverage gate PASS

Owner-provided Windows log (1105 logical lines), clean SHA `20754e2d70ca5d996f27a32e3e39d7c90f9f58e0`, command `scripts/test_stage4_audit.cmd`. Final GROUPS PASS=5 FAIL=0 EXPECTED=5, explicit exit 0. Group 1: local 73 passed (10.30s), real PG17 mandatory node 1 passed (8.82s), real SILO node 1 passed (4.04s), isolated containers stopped. PG populated 0003→0004 / legacy refusal marker PASS; same catalog/assets/blobs/previews/memberships/audit snapshot, unchanged original bytes, old head ready503, new head ready200. JPEG EXIF and multi-frame TIFF original-grid display/edge bbox/original bytes shared checks passed, including explicit PG and S3 markers; all six annotation routes auth missing/invalid, immutable routes 405, CORS 200/400 and malformed JSON 422 without new revision. PG EXPLAIN and fixed 3/4 SELECT at limits 1/20/100 PASS. Group 2: React build 1.12s, gate 5 passed in 0.03s, local Qt 6 passed in 0.069s, Chromium SQLite/PG/S3 3/3 (5.1/5.5/5.4s), native Qt SQLite/PG/S3 3/3. Extended cases: real pointer move/resize, reclassification, delete, multi-label, classification/detection sets, toggle labels/boxes, pan/fit invariance, same operation retry, archived object removal; invalid display browser and local Qt late callback. Group 3: full backend 486 passed / 24 skipped in 39.97s. Group 4: Qt stability 23/23 processes, 20×7 + 3×57 = 311 executions, all exit0. Group 5: Git audit 1783 tracked text blobs PASS, clean diff/tree gate PASS. SQLite temporary file lock resolved on attempt2, offscreen propagateSizeHints warning nonfatal.

GitHub comparison `9f19788..20754e2`: 3 commits, 19 changed files, none under backend/app, backend/migrations, frontend/src, frontend_2/app. Earlier full 3/3 regression and 9/9 baseline with 3 full annotated workloads and 10 physical faults remain valid evidence for unchanged runtime. No additional 1000-image workload or physical fault run was performed in this coverage gate. No TARGET or CI/CD claim.

## Residual verification packet — CODE / NOT RUN

Shared SQL rollback test injects a failure immediately after each actual INSERT revision/labels/objects, UPDATE latest CAS and INSERT audit; exact snapshots (including prior revisions/pointer/audit) and original bytes before/after, followed by successful same-command retry and idempotent replay. Runs on SQLite and real PG mandatory node. Real isolated S3: annotation-free Stage3-compatible layout created by current runtime (NOT an execution of historical Stage3 binary), byte snapshot across restart and first annotation; four corrupt/missing actual S3 documents checked for startup refusal without mutation, then deliberately damaged test object restored from exact bytes and validated; catalog/asset simulated transport failure gates annotation reads/writes and restart recovers. Expanded live GUI cases: historical actual stroke/name after rename/recolor, viewport resize, detach/reattach annotated asset via Gallery viewer, detached write rejection, reopening same set/history. No application or migration changes. These additions need actual execution; no claim of device-scale coverage or exhaustive all fine-grained matrix subcases. Existing full and additional passes remain on tested SHAs. Run the existing backend and GUI runners together; no need to repeat loads or physical TCP cuts for test-only changes.
