# Stage 4 — заключительный аудит: первый проход

02.12.2026. Tested code: 9f197886c27978d183734f764fd90eb94ffcb6d7. Status: DEVELOPMENT-HOST REGRESSION PASS / COVERAGE AUDIT OPEN. No merge or acceptance claim.

## Confirmed evidence

[Acceptance log summary](stage4_acceptance.md): 3/3 final, 9/9 baseline, 4/4 focused, all three annotated loads, exact maximum snapshots, physical annotation S3 TCP 10/10 and clean exit. Earlier seven test-infrastructure failures resolved. No rerun of identical full workload requested solely for documentation.

## Source-level review of remaining coverage

Compared the mandatory matrix with frontend/tests/e2e/annotations.spec.ts, scripts/run_stage4_qt_annotation_case.py, backend/tests/integration/test_annotation_migration.py, backend/tests/integration/test_annotation_api.py and migration 0004. These are coverage findings, not proof of defects in runtime code.

| Finding | Matrix | Observed source | Remaining proof |
|---|---|---|---|
| A-01 | G01/G05 | Real PNG display, fit/zoom, dimensions and persisted geometry covered in existing E2E | Invalid display disables editing; TIFF/EXIF first-frame and pan/viewport resize invariance in annotation editor |
| A-02 | G02/G03/G04/G06 | Both E2E use one both-kind class, default set, reverse draw, numeric fields, single label | Other task kinds, multiple labels, native pointer move/resize, delete/reclassify, toggle and history color snapshot |
| A-03 | G08/G09/G10/G11/G12/G13 | Real HTTP lost-response reconciliation, conflict/discard, history restore, gallery class/state filters, Qt thread cleanup | Same-operation explicit retry through GUI, archive/incompatible class and detach/reattach, additional switch/reset/late callback and paging coverage as required |
| A-04 | M02/M03/M04 | SQLite populated 0003 upgrade and legacy-row refusal explicitly tested; PG clean migration passes | Equivalent populated PostgreSQL upgrade/refusal and complete metadata/catalog/link assertions; check seed and AUTO_MIGRATE=false on both |
| A-05 | A01–A05 | SQLite route authorization, immutability and negative-schema test; shared parity includes negative results on PG/S3 | Map each remaining CORS/security/recovery assertion to existing tests before adding only missing tests |
| A-06 | L01–L03/NFR04 | All observed-host loads and inherited 128MiB regression pass | No TARGET claim; Stage6.5 retains hardware/CI/CD gate |

## Architecture review — initial observations

Migration 0004 is additive and refuses legacy annotation rows before schema mutation, avoiding invented history. SQL query plans show class indexes and set/project indexes; fixed SELECT budget proven, not evidence of arbitrary-scale cost. S3 uses process-local coordinated writer and durable journal, consistent with single-backend scope; multi-writer remains out of scope. Full architecture review must still inspect actual repository/service dependency direction, lock ordering, startup/recovery validation, API/client contract and traceability to FR-020–025/FR-014 and educational requirements.

## Next actions

1. Close missing explicit cases in one focused package; avoid repeating full load for unchanged runtime where exact SHA/diff and targeted test evidence suffice, but execute full regression if functional code changes before acceptance.
2. Trace matrix and technical requirements to exact source/tests and record result on tested SHA.
3. Only then document Stage4 acceptance and prepare PR; master remains untouched. TARGET and CI/CD remain Stage6.5.

This is an initial coverage review, not a complete repository architecture audit.

## Closeout coverage packet — CODE / NOT RUN

Extended existing mandatory React and Qt E2E (same provider/node gates) with pointer move/resize, multi-label, reclassification, overlay toggles, pan/fit invariance, explicit same-operation retry, archived class refresh/removal and classification/detection set saves. Qt local invalid display and late callback check. Existing mandatory PG node now starts with a populated 0003 schema, verifies old readiness, rejects deliberate legacy annotation row before DDL, checks unchanged catalog/assets/blobs/previews/memberships/audit across 0004 and original bytes. Tests not executed yet. No application code/migrations changed in this packet. Remaining exact evidence and gaps still tracked; no claim of full matrix acceptance.

## Audit packet follow-up (CODE / NOT RUN)

Shared six-route auth/immutability/negative schema/CORS checks on SQLite and both real provider nodes, plus actual JPEG EXIF orientation and multipage TIFF frame-0 original-pixel display/edge bbox/byte preservation checks on all three stores. Browser invalid display decode and recovery; Qt invalid display/late callback local test. Native archive call uses existing archive_class. New single command scripts/test_stage4_audit.cmd runs backend parity, GUI 6/6, full backend, full Qt stability and Git audit as independent groups. No production code change. The prior consolidated 3/3 evidence at 9f19788 remains intact; no repeat of full 1000-image load or physical TCP fault suite merely for test additions. Remaining scope includes exact GUI detach/reattach, history visual snapshot, device scale and other matrix subcases not explicitly exercised, seed dry-run and final requirements audit. Do not claim these pass by inference.
