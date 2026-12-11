# Stage 6-A — архитектурный аудит и ADR (04.12.2026)

**ACCEPTED — 6/6 PASS на 8fc1511**. Исходный master ff7da5f2f502f1cabcdd3855cec827dd3a0400ab, Stage5 full 14/14. Реализация продукта не менялась; решения ниже являются ограничениями для 6-B–6-K, а не заявлениями о готовности.

## 1. Фактический аудит

| Исходная точка | Факт | Действие Stage6 |
|---|---|---|
| backend/app/storage/contracts/repositories.py | DatasetRepository полный Stage5; JobRepository только get_job | Additive job port в 6-D; не менять DatasetRepository без необходимости |
| backend/app/storage/contracts/base.py | StorageBackend инфраструктурный, SCHEMA_VERSION=1 | Versioned dataset layout отдельно; canonical schema отдельно |
| backend/app/storage/factory.py | Выбирает один provider | Не создавать SQL в S3 mode |
| backend/app/main.py | Lifespan storage→catalog→assets→annotations→datasets; S3 shared lock; отдельные API errors, CORS | Jobs после готовности зависимостей; корректное закрытие при startup failure; добавить Idempotency-Key и job error contract в 6-D |
| backend/app/storage/sql/models.py, migrations | jobs table уже есть; SQL head 0007_dataset_publication | Additive 0008+ only after populated-schema proof; CLI seed revision allowlist regression |
| backend/app/storage/s3/dataset_repository.py | aggregate v1, 32 MiB cap, before/after durable intent | 6-B bounded metadata intent, separate payload; 6-C explicit upgrade |
| backend/app/domain/dataset_validation.py, datasets.py | domain-neutral pinned validation, deterministic split and publication digest | Reuse exact semantics; never substitute latest or live class |
| backend/app/imaging/inspection.py | JPEG/PNG/TIFF/WebP, actual decode all frames, original SHA and limits | Export reuse verified stream; conversion policy in 6-E |
| backend/app/cli.py | status/self-test/seed, no storage subcommands | Offline/exclusive commands 6-C/G/H; no implicit migration |
| frontend / frontend_2 | HTTP REST v1, native independent UI | Jobs/diagnostics, additive UI routes, no direct DB |
| scripts/run_stage3_*_acceptance.py | disposable Docker PG/SILO; exact node/JUnit | Add --stage6-baseline; preserve older modes |

## 2. ADR-06-01 — bounded S3 history (accepted design direction)

One provider, one writer process per prefix, shared existing lock, no distributed ACID. Introduce separately versioned generation with compact dataset head and per-version locators, immutable payload per mutation, SHA-256/length and separate domain publication digest. Published payload never overwritten. New parent does not contain history list. Intent holds only bounded touched keys, old/new compact pointer values/hash, stable audit ID; no full item lists. Proposed <=64 KiB journal and >=32 published 10k-item versions tested; actual conditional PUT support and exact key shapes verified in B. If provider does not support conditional writes, process-local single writer only; no multi-process guarantee. Staging before intent; durable intent roll forward; unknown state/corruption fails closed; no orphan auto-deletion. Source v1 remains preserved through explicit offline v2 upgrade, activation pointer only after full verification, rollback only before v2 writes. No automatic destructive downgrade.

## 3. ADR-06-02 — jobs and snapshots

Reuse existing jobs table and add fields via additive migration only when justified. Both providers keep persistent job records and result bytes; no mandatory extra broker, temporary spool not source of truth. One bounded worker, durable queue, monotonic CAS state; restart marks interrupted job retryable failed unless verified checkpoint supports resume. Same operation key + same normalized request → same job; changed request → conflict. Frozen version/revision/pins at acceptance, including explicit draft opt-in; historical snapshot not live data. Cancellation cooperative; no success until durable artifact verified. Proposed artifact retention until explicit owner policy; size and cancel/retry DTOs determined at D. API remains v1.

## 4. ADR-06-03 — export vs full backup

YOLO ZIP is training output; canonical backup is full application graph. Export preserves source bytes unless explicit conversion, coordinate frame remains original, UUID filenames, deterministic class mapping from historical UUID; multi-label separately in manifest. Explicit empty negative ≠ null unstarted; default omit unstarted from labeled training, explicit inclusion with warning only. TIFF conversion must declare frame and bit-depth transformation; no silent resize/orientation. Exact format policy and precision in E golden tests.

Canonical format versioned manifest + per-entity JSON + immutable binary files, explicit nulls, path/size/SHA/graph fingerprint, complete marker. Preserve IDs, revisions, history, original/preview/retained result bytes, audit. Reject duplicate keys/IDs, unknown version, symlinks/unsafe paths, incomplete graph. Exclude credentials/probes/indexes/raw journals; resolve pending tasks before snapshot. Exclusive source, empty staged target, verify every original hash and normalized graph, explicit cutover only; no source deletion or implicit overwrite. Six directed migrations + fresh restores. Exact schemas and golden serialization in G before importer H.

## 5. Baseline corpus and logging

Implemented test-only helper backend/tests/support/stage6_corpus.py: six synthetic originals, PNG duplicate Unicode filenames with distinct bytes, JPEG EXIF orientation, WebP, TIFF16, multi-frame TIFF; common original across two projects, historical multilabel/BBox pin, latest negative, separate empty pin, four null pins, rename/archive classes, signed64 seed, published plus next draft, unlink/archive, read reopen and six SHA. Invalid image rejection. Same expected semantic assertions across providers; API-generated UUID/time differ between stores, exact snapshots compared within same store after reopen. No claim of byte-identical whole-graph fingerprints across independent fresh fixtures. This is initial synthetic corpus, not ≥20 real release examples or full migration golden format. Extend in E/G/H.

New scripts/stage6_gate.py and run_stage6_a.py capture merged stdout/stderr as UTF-8, flush each line/fsync per group, atomic summary.json with SHA, UTC, env facts, outcomes/exit codes/timings, exact required JUnit local nodes and real provider markers. Known env credentials/common forms redacted; not a complete scanner, do not publish raw logs unreviewed. TEMP outside Git, unique run dir. Independent groups continue, dependency failures blocked. Timeout stops test process tree best effort; no PASS or claim of cleanup on timeout (inspect isolated containers). Existing Docker runners own normal cleanup. Explicit branch/remote-tracking SHA/clean tree/diff guards before/after. Run:

```powershell
git switch stage6
git pull --ff-only origin stage6
.\scripts\test_stage6_a.cmd
```

Expected 6 groups: dependency preflight, Docker preflight, 9 local mandatory tests (7 runner + SQLite/fake S3), real PG17 node, real SILO node, Git audit. Expected STAGE6 A GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6 and STAGE6 A GATE PASS - OWNER LOG REVIEW REQUIRED. Full redacted log and summary paths printed. All new tests NOT RUN; no owner gate yet. If environment/preflight cannot start Python or create TEMP directory no log can be created; report separately. Resource facts here are host metadata and durations, not full sampled peak. Later workload gates measure actual resources.

## 6. Remaining decisions

Exact v2 key/conditional support and journal serialization; max artifact/temp/backup/retention; TIFF conversion and YOLO mapping; job cancel/retry DTO; proof of exclusive maintenance; canonical schema/golden fingerprints; Stage5 pending publication UUID persistence across process restart. Decisions reviewed before affected implementation, no silent expansion of MVP. TARGET/CI/CD remain 6.5. No production edits, no Actions, no developer data touched. Stage6-A acceptance requires actual Windows gate. Next 6-B only after it passes.

## Stage6-A — приёмка 04.12.2026

Владелец предоставил полный консольный вывод (241 строка) `test_stage6_a.cmd`, SHA `8fc1511c4a34941a548c6df20a035ca95586c4e3`, clean stage6. Все 6/6 групп PASS: dependencies, Docker Linux READY, 9/9 mandatory local (7 runner + SQLite/fake S3) 4.01s, real PG17 golden 1/1 2.19s, real SILO golden 1/1 2.28s, Git audit 2153 tracked blobs. Both disposable provider stop gates PASS. Six originals per provider and historical graph restored after restart. Intentional timeout/fail/blocked in runner unit tests and HTTP 422 invalid image are expected. Final STAGE6 A GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6 and STAGE6 A GATE PASS - OWNER LOG REVIEW REQUIRED. Log path printed under TEMP; actual saved log/summary.json not supplied independently, so no independent byte verification of those files. A01/A02 accepted in implemented scope on observed host; ≥20 real release examples and full canonical graph remain later. No additional A rerun required before B. Next 6-B. TARGET/CI/CD 6.5 NOT RUN.
