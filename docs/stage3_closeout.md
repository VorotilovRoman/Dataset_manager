> **Актуально 02.12.2026:** Stage 0–3 приняты на рабочем ПК, Closeout 9/9 на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026 (`f35746ed4efc965c013a22035f121eb29989d331`). TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. [Прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/stage3_closeout.md).

# Stage 3 Closeout — implementation and verification plan

Status **DEVELOPMENT-HOST ACCEPTED — 9/9 PASS**, 02.12.2026. Tested SHA `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`. TARGET and CI/CD remain deferred to Stage 6.5. Previous 10d7f5f evidence is historical.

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

- PostgreSQL BYTEA insertion still materializes one file-sized parameter for a new Asset; no claim of constant memory in driver, decoder or browser/Qt viewer. SQLite/S3 improvement verified by observed backend lifetime peaks in the result below; whole-host TARGET remains open. An isolated Python/SQLAlchemy smoke reproduced SQLite 2,000,000-byte incremental write and JSON CAS affected rows 1/0; PostgreSQL dialect compiled a JSON integer-extraction expression, but not executed against actual PG. This is not execution of repository tests.
- Full pixel display is first frame only, not full multi-frame TIFF navigation, not a raw 16-bit measurement view; decoder limits remain, display may allocate full decoded pixel buffer. Qt client limits display to 80M pixels and bounded encoded response; browser fetch uses Blob. Tiling/advanced viewing can be developed for annotation if required.
- Full integrity inventory of orphan/unreferenced binary keys, all historical/published revisions, async jobs and repair/migration/backup belong to Stage 6. Current report is bounded read-only scan of active Assets, not a snapshot across concurrent changes and not cryptographic SQL thumbnail identity (SQL stores no thumb digest). No global garbage collection.
- Existing 0001/0002/0003 migrations unchanged. User metadata schema is additive JSON extension, rev=1 for old records; only description defined by this implementation, not arbitrary mutable keys or image facts.
- CURRENT baseline evidence remains at earlier SHA. TARGET on actual release hardware, resource measurements including PG fresh insert, release regression, CI/CD, lock/constraints, public delivery remain Stage 6.5. Stage 3 functional scope accepted on development host; full MVP release acceptance remains conditional on Stage 6.5.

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

Decision: **Stage 3 / Closeout ACCEPTED on development host in implemented functional scope; TARGET and CI/CD deferred to mandatory Stage 6.5.** A-01/A-03, FR-003 UI, FR-014 date controls, FR-015 first-frame full-pixel view and membership list, description PATCH and FR-016 bounded active-asset read-only diagnostic are accepted within tested scope. A-02 improvement verified, residual fresh PG BYTEA and decoder memory risks assigned to release resource assessment; no constant-memory claim. Class/annotation filters Stage 4, full integrity/orphan jobs and repair Stage 6, target corpus/reproducible install/public delivery and CI/CD Stage 6.5. No raw 16-bit measurement or multi-frame navigation claim. CDP ingress byte counter not measured. No code changes or fresh tests in documentation acceptance commit. No merge or CI run was performed in the original acceptance iteration. Subsequently the Stage 4 baseline was established by merged PR #4 on 02.12.2026; see current note above.
