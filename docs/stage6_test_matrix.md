# Stage 6 — матрица испытаний

**PLANNED / NOT RUN**. [План](stage6_implementation_plan.md), [ТЗ](TZ_Image_Dataset_Manager_v1.0.md). SQL=SQLite+реальный PostgreSQL17; S3=реальный SILO, fake дополнительно. Все mandatory nodes, evidence, SHA и cleanup фиксируются по мере реализации; проектные критерии отмечены.

| ID | Пакет/требование | Проверка | Критерий |
|---|---|---|---|
| A01 | A/NFR07 | log stdout/stderr, exit/failure/same SHA | durable redacted log, no false PASS |
| A02 | A/NFR01 | golden graph/corpus | 3 providers, hashes/snapshots |
| B01 | B/NFR02/09 | v2 create/edit/split/publish/clone/archive | Stage5 semantics, old published immutable |
| B02 | B/NFR03 | 10k bounded intent | proposed <=64KiB, independent of history |
| B03 | B/NFR03 | physical pre/post stage/intent/locator/head/audit/delete TCP | no partial success, exact recovery/audit |
| B04 | B/NFR02 | missing/corrupt payload/locator/intent/duplicate | fail closed, no mutation |
| B05 | B/NFR02 | edit/publish/clone/unlink/archive races | CAS one winner |
| C01 | C/NFR08 | real v1 near-cap→v2 | all IDs/revisions/pins/digests/audit/statistics |
| C02 | C/NFR03 | interruption/checkpoints/activation/retry | no loss, exact replay |
| C03 | C/NFR06 | unknown/mixed layout, corruption/collision | no activation/deletion |
| C04 | C/NFR04 | ≥32×10k proposed, 1000 annotated | beyond old cap, bounded writes, p95 stats ≤2s |
| D01 | D/FR046 | SQL schema clean/populated, seed | additive upgrade, preserve data |
| D02 | D/FR046 | jobs lifecycle all 3 | durable status/result/error |
| D03 | D/NFR03 | duplicate idempotency/race | same job or 409 |
| D04 | D/NFR03 | restart/cancel/retry/faults | no false completed, no stuck running |
| D05 | D/NFR05/06 | 128MiB+ artifact, corruption/auth | verified SHA/length, safe streaming |
| E01 | E/FR040 | published/draft snapshot CAS | exact pins, no mutation |
| E02 | E/FR041 | mapping/history/geometry | deterministic, reconstruct within rounding |
| E03 | E/FR042 | multilabel/empty/null | no false negative |
| E04 | E/FR043 | TIFF 16-bit/multi/EXIF skip/convert | explicit warning, source unchanged |
| E05 | E/NFR06 | filenames/ZIP/YAML injection/limits | safe archive and schema |
| E06 | E/NFR03 | corrupt source/disk/crash/cancel | no partial result |
| E07 | E/NFR05 | 1000 assets and >=128MiB all 3 | independent parse CRC/SHA, resources |
| F01 | F/FR044 | full inventory/graph all 3 | all refs/digests/bytes |
| F02 | F/FR044 | actual corrupt/missing/orphan | issue codes, no writes |
| F03 | F/NFR07 | drift/restart/limits | consistent or inconclusive |
| G01 | G/FR045/NFR08 | backup each source | complete manifest/graph/SHA |
| G02 | G/NFR06 | malformed JSON/duplicate/path/symlink/version | refusal before import |
| G03 | G/NFR03 | interrupted backup/disk/writer | incomplete rejected, unchanged source |
| H01 | H/FR045 | SQLite→PG17 | graph/SHA/API equal |
| H02 | H/FR045 | PG17→SQLite | same |
| H03 | H/FR045 | SQLite→SILO | same |
| H04 | H/FR045 | SILO→SQLite | same |
| H05 | H/FR045 | PG17→SILO | same |
| H06 | H/FR045 | SILO→PG17 | same |
| H07 | H/NFR08 | round trips, fresh restore each | history/audit/artifacts retained |
| H08 | H/NFR06 | nonempty/same target/collision/bad package | safe refusal |
| H09 | H/NFR03 | TCP/rollback/resume/repeat | no partial active target or duplicates |
| H10 | H/UC09–10 | isolated cutover/restart/failure | only verified target, rollback before writes |
| I01–03 | I/FR040–046 | React 3 providers | export/download/diagnosis/reopen/errors |
| J01–03 | J/FR040–046 | Qt 3 providers | equivalent native GUI |
| K01 | K/NFR01–09 | full fresh Stage0–6 | all mandatory groups, same SHA |
| K02 | K/NFR06/07 | Git/docs/security/contract | clean SHA, exact evidence |

Layers: domain/unit, local SQL/fake S3, REST parity, real PG/SILO, physical faults, native Qt/Chromium, workload. Preserve legacy v1 fixture for upgrade; adapt final Stage5 capacity and faults to v2. Resource process peaks ≠ provider snapshots ≠ TARGET. Explicit named skips; mandatory real cases cannot skip. Proposed test_stage6_a.cmd … test_stage6_j.cmd and test_stage6_full.cmd (not present). Automatic logs outside repository. All new gates NOT RUN.

## Stage6-A — implementation packet (04.12.2026)

[Audit/ADR and baseline gate](stage6_a_architecture_decisions.md). Added shared synthetic six-image golden graph, explicit mandatory real provider modes, durable stdout/stderr log + atomic JSON summary, exact JUnit nodes, dependency/branch/SHA/cleanup checks. Run `scripts/test_stage6_a.cmd` on clean stage6. Expected 6/6 groups (9 local nodes incl. 7 runner tests, real PG and SILO). CODE / NOT RUN; 6-A acceptance pending owner log, 6-B–K PLANNED. No production/migration changes. TARGET/CI/CD Stage6.5.

## Stage6-A — приёмка 04.12.2026

Владелец предоставил полный консольный вывод (241 строка) `test_stage6_a.cmd`, SHA `8fc1511c4a34941a548c6df20a035ca95586c4e3`, clean stage6. Все 6/6 групп PASS: dependencies, Docker Linux READY, 9/9 mandatory local (7 runner + SQLite/fake S3) 4.01s, real PG17 golden 1/1 2.19s, real SILO golden 1/1 2.28s, Git audit 2153 tracked blobs. Both disposable provider stop gates PASS. Six originals per provider and historical graph restored after restart. Intentional timeout/fail/blocked in runner unit tests and HTTP 422 invalid image are expected. Final STAGE6 A GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6 and STAGE6 A GATE PASS - OWNER LOG REVIEW REQUIRED. Log path printed under TEMP; actual saved log/summary.json not supplied independently, so no independent byte verification of those files. A01/A02 accepted in implemented scope on observed host; ≥20 real release examples and full canonical graph remain later. No additional A rerun required before B. Next 6-B. TARGET/CI/CD 6.5 NOT RUN.

## Stage6-B.1 — bounded document primitive (CODE / NOT RUN, 04.12.2026)

6-A accepted 6/6 on 8fc1511. Implemented private `backend/app/storage/s3/dataset_v2_documents.py`, **not wired into main.py or active S3DatasetRepository**. Legacy v1 remains active unchanged; no migration or activation of existing data. B.1 validates canonical UTF-8 JSON (duplicate keys, noncanonical bytes, bounds), generation/identity/counters, immutable content-addressed payload (SHA/length), compact head/locator transition, bounded intent <=64KiB, exact audit ID, full touched-key preflight and ordered locator→head→audit writes, readback, journal deletion. Caller must hold existing shared writer lock and supply actual domain/reference validation callback. Primitive checks structural transition and payload integrity; no multi-process CAS, no claim of complete graph or semantic validation. Dirty state on uncertain network failure, exact permitted prefix of old/new changes during replay; invalid/corrupt documents refused before mutations. Old payload not deleted; orphan cleanup outside scope.

Tests: 5 local mandatory cases (bounded 10k synthetic item document; 12 SDK before/after cases over payload/intent/locator/head/audit/delete; malformed/oversize JSON; corrupted payload/impossible partial order refusal and restore; validation hook refusal). One real SILO node repeats bounded document and 12 SDK cases in disposable server. 10k item payload here contains synthetic UUIDs, not 10k actual Asset; not capacity or performance acceptance. SDK failure injection is not physical TCP. No SQL production, API, migration or legacy S3 change. Proposed gate `scripts/test_stage6_b1.cmd`: 5 groups dependency, Docker, 5/5 local, real SILO 1/1, Git audit. Auto logs stage6_b1.log and summary.json. Expected STAGE6 B1 GROUPS PASS=5 FAIL_OR_BLOCKED=0 EXPECTED=5; STAGE6 B1 GATE PASS - OWNER LOG REVIEW REQUIRED. Not yet run. Full 6-B remains OPEN: real semantic validator, active v2 repository (compact indexes/bounded cache), explicit activation/migration safeguards, all Stage5 REST parity, actual TCP and real Asset scaling; B/C gate still mandatory. Do not activate private primitive on existing stores; 6-C explicit offline upgrade later. TARGET/CI/CD Stage6.5.

[Подробности B.1](stage6_b1_documents.md).

## Stage6-B.1 — приёмка 04.12.2026

Owner Windows console, clean SHA `2b87c57b54c3dbf8d24b6ff06f3b2f34a7e92ce8`: 5/5 groups PASS, 5/5 local in 0.50 s, mandatory real SILO 1/1 in 3.33 s, 12/12 SDK failure scenarios per fake and real provider (24/24 total), 10k synthetic items and immutable previous publication passed. Durable intent absent: no visible commit; present: exact roll-forward, old payload preserved. Docker stop gate passed, Git audit 2173 text blobs. B.1 ACCEPTED in primitive scope. Automatic log path printed; separate log/summary bytes not supplied. Physical TCP, active repository integration, domain validation, real Asset capacity, legacy upgrade and Stage6 full remain pending. No B.1 rerun required before B.2; TARGET/CI/CD Stage6.5.

## Stage6-B.2 — candidate REST repository (CODE / NOT RUN, 04.12.2026)

B.1 ACCEPTED on 2b87c57 (5/5 groups, 24/24 SDK faults). New `backend/app/storage/s3/dataset_v2_repository.py`: candidate S3DatasetV2Repository with explicit generation supplied only in isolated tests; main.py/default repository and settings unchanged. Refactored legacy version validation into shared method without changing rules. Reuse Stage5 methods for catalog, item reads, CAS, split, validate and stats; specialize persistence and compact head transitions. Compact UUID→locator and per-dataset version ID index, no resident full payload history; LRU budget 8 MiB serialized bytes (not measured RAM). Hot mutation reads only touched payloads and latest predecessor as needed; cold get/stats/list may read metadata payloads, not original bytes. Startup validates all reachable documents one at a time. Pending intent: validate old view (overlay before pointers after verifying permitted actual order), recover via real semantic callback, scan committed graph. No automatically deleted payloads. Candidate refuses any v1 record or journal; existing data remains untouched. No settings toggle, no activation marker or upgrade yet; B.3/C must implement explicit layout selection and coexistence safeguards before production activation. Single writer required. No multi-process CAS claim; actual conditional-write capability not yet established.

Mandatory tests: 5 new fake S3 integration nodes (golden + Stage5 REST parity/catalog/races/items/split/validate/publish/statistics/security/4MiB; 4 actual small publications and key instrumentation old history unchanged/no read on subsequent mutations; head SDK failure before/after write + 503 and restart exact publish/audit; corrupted payload refusal + restoration; legacy refusal); 2 selected legacy fake S3 regression nodes due shared validator refactor; one actual disposable SILO candidate node repeats REST parity/history IO/SDK recovery without SQL fallback. Tests are NOT RUN. Run `scripts/test_stage6_b2.cmd` on clean stage6. Expected 5/5 groups incl 7/7 local and real SILO 1/1, auto stage6_b2.log + summary.json. B.2 does not prove physical TCP or 32×10k actual capacity; B remains OPEN. Need B.3 actual physical TCP, corruption against real provider, activation/marker design and C offline upgrade/scaling before acceptance. No SQL migrations, GUI, REST schema or active S3 format changes. TARGET/CI/CD Stage6.5.

[Подробности B.2](stage6_b2_repository.md).

## Stage6-B.2 — приёмка 04.12.2026

Owner console (2163 lines), clean SHA `03137c988300cccb39e2f148337285e4beb85f93`: 5/5 mandatory groups PASS; local 7/7 3.13s, real SILO candidate 1/1 14.95s; Git audit 2194 tracked blobs. Golden graph, REST parity incl security/4MiB/races, four publications/history IO, head SDK before/after recovery and exact retry/audit passed on fake and real SILO. Local corruption refusal/restoration and legacy refusal plus two legacy regression nodes passed. B.2 ACCEPTED in candidate scope. No active layout selection, physical TCP or capacity acceptance yet. Separate saved log/summary not independently inspected. Next B.3; no isolated B.2 rerun until relevant changes/full final gate. TARGET/CI/CD Stage6.5.

## Stage6-B.3 — explicit empty activation and physical TCP (CODE / NOT RUN, 04.12.2026)

B.2 accepted on 03137c9: local 7/7, real SILO 1/1, all 5 groups. B.3 adds authoritative `system/datasets/layout.json` canonical JSON with schema_version=2 and generation UUID; existing unmarked v1 remains default. Unknown/malformed marker, unmarked v2 records/journal, foreign generation, or v1 records coexisting with active v2 cause startup refusal. No silent fallback. Only an initialized, empty dataset namespace can be activated explicitly while all other writers are stopped; existing other catalog/asset data is preserved. CLI `python -m app.cli activate-empty-dataset-v2 --offline --confirm-bucket <bucket> --confirm-prefix <prefix>` (cwd backend, correct profile) confirms exact active provider/bucket/prefix. **Do not run on existing working storage for this acceptance.** Conditional marker creation IfNoneMatch=* and readback; refusal if provider rejects precondition semantics; real capability test pending. Offline flag is operator attestation, not distributed lock or proof of exclusivity; one writer remains required. No automatic legacy upgrade, no destructive rollback. Do not downgrade binaries to Stage5 after activation: old binaries do not understand marker. B.3 deliberately refuses preserved legacy aggregates; C must add controlled coexistence/migration. If activation result is uncertain, stop writers and inspect marker before any retry.

Main lifespan selects layout before catalog initialization and closes storage on startup failure. Candidate tests bypass selector explicitly only; normal API uses marker. No REST schema, SQL migration or GUI change. Real SILO test exercises conditional create (second write must fail), golden through normal app startup, missing/unsupported marker, foreign generation, mixed legacy, damaged payload/missing locator, exact before/after key-byte snapshots, restore and idempotent publish. Three local new nodes plus selected SQLite and legacy regression; real node repeats layout checks. Separate disposable container/uvicorn TCP runner uses actual CLI activation, previous Stage5 proxy, before-body cut and lost successful response at each of six phases (payload, journal, locator, head, audit, journal delete). It checks controlled 503, fired proxy, durable intent presence, all readiness/dependency gates, restart, exact publication retry and audit increment, original SHA, no legacy writes, cleanup. Pending before intent absent: no visible commit, orphan staged payload permitted; after intent durable: roll-forward; after delete lost response: already committed. 12 physical cases, not SDK mocks. No claim of 32×10k actual capacity until C. Run `scripts/test_stage6_b3.cmd` (6 groups: dependencies, Docker, 5 local mandatory nodes, real layout 1/1, real TCP 12/12, Git audit). Logs stage6_b3.log and summary.json. Expected STAGE6 B3 GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6 and STAGE6 B3 GATE PASS - OWNER LOG REVIEW REQUIRED. NOT RUN. If all pass, B candidate architecture/activation accepted in tested scope; Stage6-C must still establish safe legacy upgrade, verified coexistence, restart and real capacity. TARGET/CI/CD Stage6.5.

[Подробности B.3](stage6_b3_layout_tcp.md).

## Stage6-B.3 — приёмка 04.12.2026

Owner console (402 lines), clean SHA `3565d52217c677c0b349da033408120bad4338a4`: all 6 groups PASS, local 5/5 in 2.10s, real disposable SILO layout 1/1 in 5.47s. Conditional marker creation, fail-closed startup, corrupted payload/missing locator restoration, golden graph and retry passed. Physical TCP 12/12 (four cuts each, 48 cuts total): payload, intent, locator, head, audit and journal deletion, before dispatch/body completion and after successful provider response. Pending intent absent for pre-intent failures and lost deletion response; present for durable intent cases; all pending_after=0 and retry_http=200. Runner verifies readiness gates, exact retry/audit and original SHA; cleanup=true, target_certified=false. Git audit 2218 tracked text blobs. B.3 ACCEPTED in tested scope; B.1–B.3 complete. Separate saved log and summary.json not inspected independently. Existing v1 upgrade, coexistence, 32×10000 capacity and full Stage6 gate remain open. Offline single-writer requirement remains. No repeat B gates until relevant changes or final regression; next Stage6-C. TARGET/CI/CD Stage6.5.

## Stage6-C.1 — read-only legacy upgrade preflight (CODE / NOT RUN, 04.12.2026)

6-B.3 accepted on 3565d52: 6/6 groups, 12/12 real TCP scenarios (48 cuts). C is divided into C.1 read-only preflight, C.2 verified backup and durable staged/resumable copy with pending legacy recovery runbook, C.3 explicit activation and coexistence/rollback rules, C.4 real capacity/near-limit legacy migration (17×10k fixture to ≥32×10k) and full C acceptance. All remain required; no weakening of Stage6 requirements.

C.1 adds `backend/app/storage/s3/dataset_upgrade.py`: offline exact source inventory (keys, raw lengths, streamed SHA-256, 1 MiB blocks), graph checks through existing catalog/asset/annotation validators and per-aggregate legacy dataset validator, duplicate dataset names/version IDs, historical pins, publication digest and split provenance. All referenced original and preview bytes compared to metadata including unlinked originals. Candidate head/locator/payload computed deterministically, without changing IDs, UTC, revision, items, publication or audit. Source and candidate fingerprints are length-framed ordered hashes; candidate uses generation-relative paths. Retains compact inventory/hash metadata and ordinary catalog/asset/annotation indexes in RAM, parses one bounded legacy aggregate at a time (not measured RAM). Source bytes and candidate raw bytes reported, excluding disk filesystem/manifest overhead. Source key list rechecked before return; same-key concurrent mutation is not a proven consistent snapshot: **offline exclusive access is mandatory**. No write permitted by repository client wrapper. Active v2, unmarked v2, pending catalog/asset/annotation/dataset intents, missing source or corrupt referenced bytes fail closed. Pending intents must be recovered separately using supported legacy startup, followed by new preflight; no implicit recovery during dry-run. No audit graph deep validation, orphan classification, backup files, actual v2 copy, migration marker, rollback or activation yet. Those belong to C.2–C.4/F/G. No production S3 layout or SQL schema changes in C.1.

CLI (from backend, correct S3 profile, backend and all other writers stopped): `python -m app.cli plan-dataset-v2-upgrade --offline --confirm-bucket <bucket> --confirm-prefix <prefix>`. Reports source/candidate hashes/counts/bytes, backup_created=false, activated=false. No need to run on user's actual storage for acceptance. Test runner `scripts/test_stage6_c1.cmd`: 5 mandatory groups, 3 local pytest nodes and real disposable SILO 1/1. Golden archived dataset, published historical pins/null/empty and draft, six originals/previews, repeat identical plan, exact before/after raw snapshots, pending journals refusal (4 domains), original corruption, duplicate JSON fields, semantic equality with byte-only change (source hash changes, candidate hash stable), restore. Local additional active v2 and missing source refusal. Real provider repeats shared preflight without SQL. Expected STAGE6 C1 GROUPS PASS=5 FAIL_OR_BLOCKED=0 EXPECTED=5; STAGE6 C1 GATE PASS - OWNER LOG REVIEW REQUIRED. NOT RUN. Logs stage6_c1.log and summary.json. TARGET/CI/CD Stage6.5.

[Подробности C.1](stage6_c1_preflight.md).

## Stage6-C.1 — приёмка 04.12.2026

Owner console (315 lines), clean SHA `412f9ddc538df2b8a6a3de7fe3f9c4df2877bb0b`: 5/5 groups PASS, local 3/3 in 2.10s, real disposable SILO 1/1 in 5.15s, Git audit 2240 tracked blobs. Shared golden legacy preflight, exact source and candidate fingerprints, original/preview integrity, pending intent and corruption refusal, byte-only change detection and unchanged storage passed. Local active v2 and missing source refusal passed. Stop gate passed. C.1 ACCEPTED in read-only scope. Separate saved stage6_c1.log and summary.json not supplied independently. No actual backup, copy or activation yet; C.2–C.4 remain mandatory. TARGET/CI/CD Stage6.5.

## Stage6-C.2 — exact backup and resumable staging (CODE / NOT RUN, 04.12.2026)

C.1 accepted on 412f9dd: 5/5 groups, local 3/3 and real SILO 1/1. C.2 implements `dataset_upgrade_copy.py`: local byte-exact backup of every object under the confirmed source prefix, including historical dataset aggregates, originals, previews, catalog/annotation and audit records, with generation-independent inventory fingerprint. Stream blocks of 1 MiB; content-addressed filenames avoid mapping arbitrary S3 keys to local paths; manifest records original relative keys, sizes and SHA-256. New directory only, no overwrite, free space precheck, fsync individual files, atomic manifest rename; verify all unique blobs and manifest inventory. 64 MiB manifest limit; raw source size is conservative space estimate but excludes filesystem/manifest overhead. Directory must be private, trusted, on a separate reliable disk if possible; Windows ACL and encryption are operator responsibilities. Incomplete backups cannot be used for staging; use a new directory after a failed backup. Backup is provider-specific exact-byte snapshot, not canonical neutral format Stage6-G, not a certified restore path or full filesystem power-loss guarantee.

Staging requires a verified backup whose exact source fingerprint and candidate inventory match a fresh offline preflight. Immutable conditional `system/datasets/upgrade.json` binds generation, source, candidate and backup hashes; `system/datasets/upgrade-ready.json` is created only after full readback and source recheck. Existing matching objects are reused; foreign, missing-after-ready, corrupt or unexpected bytes refused without overwrite; repeat with same backup after uncertain SDK response. No deletes of legacy or staged S3 objects. Both pending and ready upgrade markers block normal app startup and empty activation, including before the first candidate is written. Staging does not activate v2; normal API stays unavailable until C.3 explicit cutover. No rollback implementation yet. All other writers must remain stopped from preflight through cutover; no distributed locking. Do not run on a working user store until C.3/C.4 accepted. If a legacy pending intent exists, before starting C.2 use the existing supported legacy backend startup on the same confirmed profile (single writer) to replay it, verify readiness and expected operation result, stop all processes again and repeat C.1; never delete intent manually. After upgrade intent exists, do not start legacy binary or attempt manual cleanup; resume the same backup, fail closed on source drift.

CLI from backend with active S3 profile:
- `python -m app.cli backup-dataset-v1 --offline --confirm-bucket <bucket> --confirm-prefix <prefix> --backup-dir <new-directory>`
- `python -m app.cli stage-dataset-v2-upgrade --offline --confirm-bucket <bucket> --confirm-prefix <prefix> --backup-dir <verified-directory>`

Mandatory gate `scripts/test_stage6_c2.cmd`: 5 groups, 5 local nodes (2 new backup/copy + 3 relevant preflight regression due internal filtering refactor), real disposable SILO 1/1. Shared small golden corpus: exact byte backup and hash check, overwrite refusal, corruption refusal, six SDK before/after write failures (intent, document, ready), source drift and staged corruption refusal, read-only exact repeat, all source bytes preserved, no implicit activation. Local simulated manifest write failure rejects incomplete backup. SDK failures here are not physical TCP; B.3 TCP acceptance remains separate. No new real large load or activation, pending-intent recovery fixture and near-limit legacy corpus still mandatory in C.3/C.4. Expected STAGE6 C2 GROUPS PASS=5 FAIL_OR_BLOCKED=0 EXPECTED=5; STAGE6 C2 GATE PASS - OWNER LOG REVIEW REQUIRED. NOT RUN. Automatic logs stage6_c2.log and summary.json. SQL migrations, GUI and REST schema unchanged. TARGET/CI/CD Stage6.5.

[Подробности C.2](stage6_c2_backup_copy.md).

## Stage6-C.2 — приёмка 04.12.2026

Owner console (892 lines incl previous C.1; C.2 lines 315–892), clean SHA `9e9e0b7ce90142412534db41168bb721072287af`: all 5 groups PASS; local 5/5 in 2.85s, real SILO 1/1 in 9.95s, Git audit 2265 tracked text blobs. Shared exact backup, six SDK failures before/after intent/document/ready, conflicts, exact resume and no activation passed; local preflight regression and incomplete backup disk failure passed. Disposable server stopped. C.2 ACCEPTED within tested small-corpus scope. Separate saved log/summary not independently supplied. No actual activation, physical TCP migration-specific gate, large capacity or certified restore yet. C.3/C.4 remain open. TARGET/CI/CD Stage6.5.
