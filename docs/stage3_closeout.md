# Stage 3 Closeout — implementation and verification plan

Status **CODE COMMITTED / WINDOWS NOT RUN**, 02.12.2026. Code SHA `819aae62223629c4e4b5caa88aec75d19f3b0a05`. The previous final development-host regression 9/9 on `10d7f5f` remains historical evidence; closeout changes require a new regression. Branch stage3 only. TARGET and CI/CD deferred to Stage 6.5.

## Implemented against audit findings

| Finding | Implementation | Regression |
|---|---|---|
| A-01 verified streaming | AssetRepository.open_verified_original contract; service has no engine/dialect introspection. All original responses verify SHA/size before HTTP 200; owned stream closed on ASGI cancel. | Existing original/parity/cancel tests across providers |
| A-02 memory | SQLite writes using zeroblob + blobopen and 1 MiB chunks inside the existing transaction; incremental validation, source rewind, no whole buffer. S3 downloads to owned temporary spool, <=1 MiB in-memory threshold, verifies SHA before success. SQL dedup validates incrementally before looking up SHA; only fresh PG BYTEA insert binds one full payload. | Bounded source test, existing rollback/dedup/parallel 128MiB and TCP fault matrix |
| A-03 readiness | /health/ready and protected /storage/status fail closed when Asset/Catalog recovery is required; restored after successful journal replay. | S3 simulated uncertain link and metadata audit failures + restart |
| FR-003 | Protected membership list, actual attach/detach buttons in both viewers, confirmation before removal, reconcile uncertain result, no original deletion. | Shared REST parity, React E2E, actual Qt modal and controls |
| FR-014 | Both GUI date ranges, UTC day boundaries, filters reset pagination; class/annotation filters Stage 4 unchanged. | E2E date filter and clearing |
| FR-015 | Protected /assets/{id}/display generates first-frame full pixel grid PNG from SHA-verified original. No EXIF transpose on display grid; high-bit depth grayscale normalized for display only. Gallery thumbnails remain independent WebP. Qt viewer can open even if thumbnail missing; async completion guarded by current dialog/session. | 640x480 16-bit TIFF display vs 320x240 thumb, original byte equality, React 512px display, Qt real full viewer and local 640px test |
| API metadata | GET /assets/{id}/metadata, PATCH /assets/{id} with required If-Match rev-N. Description (string <=4000 or null), CAS revision; original GET schema/facts remain unchanged. SQL additive keys in existing image_metadata JSON and atomic update/audit; S3 optional user_metadata field and single-writer durable intent/replay. Older records default rev1/null. No migration rewrite. Both GUI save/reload description; stale edits rejected. | shared REST parity 428/412/422, original invariant, SQLite concurrent CAS, S3 journal failure/restart/audit once, live React/Qt description |
| FR-016 | Protected GET /assets/{id}/integrity and GET /admin/assets/integrity (limit 1–10 default5, offset). Verify original size/SHA and actual WebP format/dimensions/decode, count active project memberships. S3 additionally checks recorded preview hash. Per-item error code, no repair/delete. Viewer button per asset. | Shared parity, corrupt SQL thumbnail report, live GUI |
| A-05/06 docs | Current status, API contracts and remaining plan updated; historical protocols retained as evidence. | Documentation review |

## Verification commands

One command after clean pull: `scripts/test_stage3_closeout.cmd --full` (default same). Runs git diff --check and existing final nine groups; new tests are integrated into backend discovery, shared provider parity, Qt suite and live GUI matrix. No extra duplicated resource test campaign. Optional `--local` runs focused backend tests, Qt stability quick and React build without Docker; NOT full acceptance. Preserve full log and actual SHA. New Windows acceptance requires 9/9, no native failures, successful new assertions and cleanup. Do not assert predicted pytest total as observed. No CI run or master merge.

## Known limitations / remaining work

- PostgreSQL BYTEA insertion still materializes one file-sized parameter for a new Asset; no claim of constant memory in driver, decoder or browser/Qt viewer. SQLite/S3 improvement needs measured Windows regression. An isolated Python/SQLAlchemy smoke reproduced SQLite 2,000,000-byte incremental write and JSON CAS affected rows 1/0; PostgreSQL dialect compiled a JSON integer-extraction expression, but not executed against actual PG. This is not execution of repository tests.
- Full pixel display is first frame only, not full multi-frame TIFF navigation, not a raw 16-bit measurement view; decoder limits remain, display may allocate full decoded pixel buffer. Qt client limits display to 80M pixels and bounded encoded response; browser fetch uses Blob. Tiling/advanced viewing can be developed for annotation if required.
- Full integrity inventory of orphan/unreferenced binary keys, all historical/published revisions, async jobs and repair/migration/backup belong to Stage 6. Current report is bounded read-only scan of active Assets, not a snapshot across concurrent changes and not cryptographic SQL thumbnail identity (SQL stores no thumb digest). No global garbage collection.
- Existing 0001/0002/0003 migrations unchanged. User metadata schema is additive JSON extension, rev=1 for old records; only description defined by this implementation, not arbitrary mutable keys or image facts.
- CURRENT baseline evidence remains at earlier SHA. TARGET on actual release hardware, resource measurements including PG fresh insert, release regression, CI/CD, lock/constraints, public delivery remain Stage 6.5. No unconditional full Stage 3 acceptance until new tests pass and findings reviewed.
