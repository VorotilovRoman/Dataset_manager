# Stage 4 — заключительный аудит: сводка доказательств и границ

02.12.2026. **DEVELOPMENT-HOST REGRESSION PASS + ADDITIONAL COVERAGE PASS.** Full regression tested `9f197886c27978d183734f764fd90eb94ffcb6d7`; additional gate tested `20754e2d70ca5d996f27a32e3e39d7c90f9f58e0`. No master merge. The prior preliminary audit is retained in Git history at [9296b96](https://github.com/VorotilovRoman/Dataset_manager/blob/9296b9670b2e805dd70f1051816fd2171f66dd86/docs/stage4_final_audit.md).

## Evidence hierarchy

- [Acceptance](stage4_acceptance.md): full 3/3; baseline 9/9; focused 4/4; all three annotated 1000-image workloads; 101 revisions, max 1000 labels + 10000 BBox, 21 p95 scenarios below 2s, 10/10 physical TCP faults. Additional gate 5/5, 486 backend passed, 24 conditional skips, expanded 6/6 real GUI.
- Runtime diff between these tested SHAs is empty in production paths. No claim of TARGET or CI/CD. No skip counted as a passing test.
- Mandatory test matrix remains the original planning inventory, not a claim that every subcase is independently proven. This review distinguishes explicit proof, indirect/partial coverage, deferred product scope.

## Requirements traceability

| Requirement | Implementation | Direct evidence | Status |
|---|---|---|---|
| FR-014 project/class/state filters, search and pagination | SQL Asset list subqueries/indexes, S3 current_summary RAM index, both gallery and annotation tab | shared exercise_annotation_filters / exercise_sql_annotation_budget, three annotated full workloads, both GUI cases | PASS core |
| FR-020 multi-label | domain/annotations.py and RevisionCreate; both tab controls | extended GUI saves/reopens multiple labels on 3 providers, max payload load | PASS |
| FR-021 BBox CRUD and original coordinates | AnnotationCanvas.tsx; annotations/canvas.py; geometry validators | both E2E draw/reverse/move/resize/reclassify/delete/manual values, original-grid JPEG/TIFF backend cases | PASS core |
| FR-022 independent sets | AnnotationRepository and SQL/S3 adapters | shared parity, both GUI classification/detection/mixed, independent concurrent saves | PASS |
| FR-023 immutable history + 409 | SQL transaction/CAS, S3 intent, operation_id; history/rebase/reconcile UI | shared parity/races, real fault cuts, lost-response and explicit retry in both GUI, 101 revisions load | PASS core |
| FR-024 overlay visibility and common colors, adaptive sizes | SVG vector-effect / screen CTM, Qt cosmetic pen, transform-independent text, snapshot colors | both E2E toggle and pan/fit, local geometry; historic snapshot server equality | PARTIAL direct visual evidence |
| FR-025 geometry and empty/damaged sets | domain validation; SQL _read_revision, S3 _decode_revision/initialize; protected display | negative geometry, empty state filters, corrupted S3 fixtures, invalid display checks | PASS tested scope |

## Architecture review of changed annotation paths

REST v1 annotations router depends on AnnotationRepository protocol, receives closed DTOs, invokes provider adapter through application state; no SQL/S3 branching in the route. main.py is composition root; UI clients consume only HTTP. Domain geometry and class/task validation shared in app/domain/annotations.py. SQL adapter _write uses transaction/BEGIN IMMEDIATE or PostgreSQL row locks; append locks project, active membership, set, sorted classes, validates snapshot, inserts revision/labels/objects, CAS latest and audit in one transaction. Prior revision rows are not updated. Existing SQLite audit-failure rollback test proves one late failure; do not extrapolate to every injection point or PostgreSQL without separate evidence. S3 adapter shares catalog.writer_lock with Asset, validates durable intent before put, applies and indexes, gates uncertain state with require_recovery; initialize checks keys, IDs, ordered parent chain and latest pointer, replay before readiness. 10 actual TCP scenarios support recovery before/after provider commit; distributed multi-writer outside single-backend scope. No general assertion of cross-database ACID for S3.

Migration 0004 additive, clean PG and SQLite, populated PG exact snapshots/refusal before DDL, populated SQLite original preserved/refusal, old head readiness503 on both. Existing seed test test_cli_seed_compatible_catalog_revisions explicitly covers 0004 on SQLite; full baseline 9/9 includes real provider seed CLI dry-run/apply/idempotency. Hence M04 already has evidence; do not add duplicate solely for test count. SQL query count fixed 3/4 at limits 1/20/100; EXPLAIN class/set indexes, some sequential scans at small fixture sizes. Not proof of unlimited scalability.

## Remaining direct evidence (not established by aggregate PASS)

| Priority | Matrix | Residual |
|---|---|---|
| Focused GUI | G05/G06/G10 | Device-pixel ratio / viewport resize, visual historical colors after rename/recolor, detach/reattach through gallery with existing annotations; API detach/reattach and legacy gallery native controls already passed separately. |
| Focused GUI | G09/G11/G12/G13 | Exact remaining project/set switches, annotation pagination/reset/search and repeated activation subcases beyond existing guarded tab switch, filter and native cleanup cases. |
| SQL | R19/R20 | Real PG annotation-specific rollback injection at each planned phase; direct existing SQLite audit failure; unexpected integrity / DB busy error categorization not mapped to every branch. |
| Integrity | R22/R23/R24 | Fake S3 corrupt/missing revision/geometry/chain/pointer startup refusal and real TCP journal cuts passed; direct corrupt-document real bucket, reverse dirty gate and dedicated Stage3-only bucket upgrade fixture not fully mapped. |
| Matrix | U/R/F/A | Further fine-grained exact subcases (e.g. 16-bit display in editor, full combined date sort, two-client count, malformed intent) require precise source-to-test mapping rather than assumed PASS. |
| Release | NFR04/NFR08, course | TARGET 4vCPU/8GiB/SSD and backup/export restore + CI/CD/exact dependency lock/public submission remain later stages. |

The two successful gates establish strong core functionality on development hardware. They do not authorize declaring every originally specified scenario PASS. No full re-run is needed solely for documentation. If further coverage is required before formal acceptance, use isolated focused tests for the remaining cases; do not broaden the MVP or merge without owner approval. Course traceability supplement: [course_requirements.md](course_requirements.md).

## 02.12.2026 — additional coverage gate PASS

Owner-provided Windows log (1105 logical lines), clean SHA `20754e2d70ca5d996f27a32e3e39d7c90f9f58e0`, command `scripts/test_stage4_audit.cmd`. Final GROUPS PASS=5 FAIL=0 EXPECTED=5, explicit exit 0. Group 1: local 73 passed (10.30s), real PG17 mandatory node 1 passed (8.82s), real SILO node 1 passed (4.04s), isolated containers stopped. PG populated 0003→0004 / legacy refusal marker PASS; same catalog/assets/blobs/previews/memberships/audit snapshot, unchanged original bytes, old head ready503, new head ready200. JPEG EXIF and multi-frame TIFF original-grid display/edge bbox/original bytes shared checks passed, including explicit PG and S3 markers; all six annotation routes auth missing/invalid, immutable routes 405, CORS 200/400 and malformed JSON 422 without new revision. PG EXPLAIN and fixed 3/4 SELECT at limits 1/20/100 PASS. Group 2: React build 1.12s, gate 5 passed in 0.03s, local Qt 6 passed in 0.069s, Chromium SQLite/PG/S3 3/3 (5.1/5.5/5.4s), native Qt SQLite/PG/S3 3/3. Extended cases: real pointer move/resize, reclassification, delete, multi-label, classification/detection sets, toggle labels/boxes, pan/fit invariance, same operation retry, archived object removal; invalid display browser and local Qt late callback. Group 3: full backend 486 passed / 24 skipped in 39.97s. Group 4: Qt stability 23/23 processes, 20×7 + 3×57 = 311 executions, all exit0. Group 5: Git audit 1783 tracked text blobs PASS, clean diff/tree gate PASS. SQLite temporary file lock resolved on attempt2, offscreen propagateSizeHints warning nonfatal.

GitHub comparison `9f19788..20754e2`: 3 commits, 19 changed files, none under backend/app, backend/migrations, frontend/src, frontend_2/app. Earlier full 3/3 regression and 9/9 baseline with 3 full annotated workloads and 10 physical faults remain valid evidence for unchanged runtime. No additional 1000-image workload or physical fault run was performed in this coverage gate. No TARGET or CI/CD claim.

## Residual verification packet — CODE / NOT RUN

Shared SQL rollback test injects a failure immediately after each actual INSERT revision/labels/objects, UPDATE latest CAS and INSERT audit; exact snapshots (including prior revisions/pointer/audit) and original bytes before/after, followed by successful same-command retry and idempotent replay. Runs on SQLite and real PG mandatory node. Real isolated S3: annotation-free Stage3-compatible layout created by current runtime (NOT an execution of historical Stage3 binary), byte snapshot across restart and first annotation; four corrupt/missing actual S3 documents checked for startup refusal without mutation, then deliberately damaged test object restored from exact bytes and validated; catalog/asset simulated transport failure gates annotation reads/writes and restart recovers. Expanded live GUI cases: historical actual stroke/name after rename/recolor, viewport resize, detach/reattach annotated asset via Gallery viewer, detached write rejection, reopening same set/history. No application or migration changes. These additions need actual execution; no claim of device-scale coverage or exhaustive all fine-grained matrix subcases. Existing full and additional passes remain on tested SHAs. Run the existing backend and GUI runners together; no need to repeat loads or physical TCP cuts for test-only changes.
