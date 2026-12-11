# Stage 6-K — fresh consolidated development-host regression

Status: AUTOMATED GATE PASS (71/71, 2026-12-11, tested SHA eed70872a174a575e8af75ebb5474a557940591b); evidence reviewed. Functional acceptance limited to tested scope; residual decisions and manual GUI acceptance remain open. Stage6.5 release gate NOT RUN. No automatic merge.

## One Windows invocation

```powershell
git switch stage6
git pull --ff-only origin stage6
git rev-parse HEAD
git status --short
.\scripts\test_stage6_full.cmd
```

No partial, skip or resume argument. Existing project .venv, Node/frontend dependencies, Docker Linux engine, Chromium and sufficient temporary disk space required. Do not run alongside working backend or other test instances. All fixtures disposable; preserve working data. Full run includes resource-intensive 1000/10001 workloads and the C4 ≥32-version migration fixture, not a smoke test. Do not stop at a first failed group unless the runner itself stops for unsafe changed SHA/worktree. Independent groups continue; dependent failures explicitly BLOCKED. Historical subrunners retain their own exit/cleanup/mandatory node gates; final runner also checks same clean branch/SHA before and after each group. Full redacted combined log, atomic progress.json after each completed group, final summary.json; progress.json supplemental only if interrupted before final summary. H.1 transfers have a unique temporary package directory shared only by four H groups. Heavy K workload opt-in is passed only to the dedicated mandatory K groups; broad discovery's explicit skip does not replace their execution. No credentials, datasets, backup directories or individual nested logs required for owner review.

## Matrix

| Scope | Groups |
|---|---:|
| Dependencies, Docker | 2 |
| Full Stage0–4 regression (existing nested full gate) | 1 |
| Stage5 local/provider/TCP/1000-asset/capacity/GUI regression | 11 |
| A baseline | 3 |
| B1/B2/B3 | 7 |
| C1/C2/C3/C4 | 7 |
| D2/D3.1/D3.2/D4/D4-E | 15 |
| F/G | 3 |
| H.1 | 4 |
| H.2.1/H.2.2 | 6 |
| I/J build, local Qt and six live GUI flows | 8 |
| K new large workload and recovery | 3 |
| Git audit | 1 |
| Total | 71 |

Shared dependency/Docker/audit leaves of Stage6 packets are consolidated; previous full Stage0–4 gate retains its internal checks. C4 reuses exact legacy 10001 fixture with the old v1 capacity refusal and actual v1 restart verification before migration, so no second identical S3 v1 capacity workload. Stage5 1000-asset load on all providers and SQL 10000/10001 capacity remain. C4 checks v2 ≥32 published versions, bounded writes/journal, annotated stats, restart and original legacy graph unchanged. Existing B3 12 TCP cases, D4-E completion faults, F/G, H migration matrix (six directed + three same-provider restores), H2 10 SILO TCP cases, H22 historical compatibility/PG TCP and all GUI gates run fresh. Local broad backend runs report named skip reasons; exact mandatory real-provider/JUnit cases reject skip. The top-level group count is not the number of individual tests.

## K additional E07/F/G/H checks

Per provider SQLite, real PostgreSQL17, real SILO v2: upload 1000 distinct actual 384x384 8-bit PNGs, every image with independently pinned BBox, deterministic split 334/333/333. Published version and actual production worker export, authenticated download ≥128 MiB, length/SHA and independent ZIP CRC, manifest coverage and mapping, every original byte SHA and normalized BBox check, no mutation of published version, job descriptor after backend restart. In-process TestClient may buffer HTTP; process peak RSS and CPU reported for combined ASGI/test process, not an isolated production HTTP streaming benchmark or TARGET certification. Original large HTTP upload/fault tests retained separately. Deep inventory on this corpus; interruption after actual binary read/write, cleanup unpublished backup and repeat scan; lowered MAX_FILES/MAX_MANIFEST bounds must report inconclusive, not false PASS; full canonical backup and deep verify of source graph including large artifact. SQL actual transaction committed, then injected loss of caller acknowledgement; verify target exact, ordinary retry refused, explicit resume reports already_restored. Not a physical TCP post-COMMIT test. Physical PostgreSQL pre-COMMIT disconnect remains H22.

Expected per-provider STAGE6 K LARGE EXPORT PASS (1000, bytes>=134217728), STAGE6 K SCAN CANCEL/LIMIT PASS, STAGE6 K LARGE BACKUP PASS, STAGE6 K RESOURCE REPORT (3 each), STAGE6 K POSTCOMMIT RECONCILIATION PASS (2 SQL), STAGE6 REAL POSTGRESQL K PASS, STAGE6 REAL SILO K PASS. Final STAGE6 FULL GROUPS PASS=71 FAIL_OR_BLOCKED=0 EXPECTED=71 and STAGE6 FULL GATE PASS - OWNER LOG REVIEW REQUIRED.

## Requirements and residual policy

Audit against TZ_Image_Dataset_Manager_v1.0.md and stage6_test_matrix.md: FR-001–004/010–016/020–025/030–036 and UC01–06/08 via fresh prior full gates; FR-040–043 and UC07 via D4-E/IJ/K; FR-044 via F/G/H22/K; FR-045 and UC09/10 via H/H2/H22; FR-046 and UC11 via D2–E, B3, F/G, H2/H22, I/J/K. NFR01–03/06–09 via full regression, real providers, physical faults and audit. NFR04/05 observed-host evidence only; TARGET and representative real corpus are Stage6.5 release prerequisites. No claim of complete requirement acceptance from static inspection.

- Distributed S3 multi-writer is explicitly excluded by normative MVP TZ; local managed exclusion and PostgreSQL table locks during import covered, external writers must be stopped. Not a distributed lease.
- Opaque legacy non-null result_ref: fail closed rather than fabricate missing external bytes; null refs are supported. Migration of opaque refs is not certified; if real datasets contain them, require explicit reconciliation. No loss allowed.
- Inaccessible new provider: refuse automatic rollback if unchanged data cannot be established. Use verified restore/cutover procedure; no unsafe forced fallback. Actual inaccessible-target emergency rollback not certified.
- PG physical post-COMMIT lost response remains uncertified; K tests committed transaction + caller error and exact resume, not a network-level cut. H22 real pre-COMMIT and competing writer retained.
- FR043 supported policy: skip unsupported formats with explicit warning (PNG/JPEG 8-bit single frame unchanged). Selected conversion policy is not implemented/certified; decide if required before unconditional Stage6 acceptance. No conversion claim.
- Canonical bounds 100k files/64MiB metadata/32MiB record remain; K tests lowered bounds on populated corpus, not every real max-size adversarial permutation. No automatic repair/GC or external writer ABA proof.
- Browser 256MiB verified download cap; Qt hard-link atomic no-overwrite; pending admission key session-memory only. Manual visual acceptance/archived-project export not certified. Large ZIP is backend test, not a browser memory benchmark.
- ≥20 diverse representative real examples, independent TARGET 4vCPU/8GiB/SSD and CI/CD/release/reproducibility remain Stage6.5. No AWS or distributed deployment certification.

## Evidence and review

Full runner plan statically checked against repository: 71 unique names, 71 unique commands, dependency ordering, 45 referenced script/test paths. No runtime gate executed in assistant environment: GitHub DNS resolution for git clone failed. New tests CODE / NOT RUN. Full K PASS is necessary but not sufficient for unconditional acceptance: review log/summary, skips, resource reports, residual requirement decisions and clean SHA. PR stage6 -> master only after review and owner approval. No automatic merge.

Required evidence on success or failure: stage6_full.log and summary.json from printed LOG DIRECTORY. If terminated before final summary, send stage6_full.log and progress.json (if present). No console copy needed with files.

## First owner full-run review (2026-12-07)

Owner evidence: stage6_full.log (24,295 split lines), summary.json and progress.json. Tested and verified SHA e95069f9fd499533f0b570a256f8cfcd4431b676; all 71 groups reported; 66 PASS / 5 FAIL, zero timeouts or stream errors, elapsed 3:00:36.728. The two JSON group maps and outer gate markers agree. Failed groups: Stage0-4 full regression, Stage5 local regression, Stage5 PostgreSQL provider, D2 local, D3_1 local.

Eight distinct failing nodes across nested and top-level groups: three stale 0007 expectations for migration-to-head/current-schema seed (SQLite and PostgreSQL); two API SQL budget measurements contaminated by the asynchronous job worker (retain existing 3/4 and <=6 budgets, exclude only actual worker thread); one stale S3 job lifespan expectation (observe journal replay to running before genuine executor recovery to retryable JOB_INTERRUPTED); two nested real-SILO H2/H22 tests unconditionally recreating an already-owned disposable bucket (head first, create only for explicit missing-bucket response). Dedicated H2/H22 passed. Test-only corrections retain full mandatory gates, migration refusal and existing data checks. No production behavior or schema changed. Corrections are not runtime-verified yet.

All three dedicated K workloads passed: 1000 images each, 149406304-byte ZIPs, 12016-file backups, scan cancel/limit, three resource reports and both SQL post-commit reconciliation markers. SQLite 442.265 s / peak 241102848 bytes; PostgreSQL 617.610 s / 256425984 bytes; SILO 755.0 s / 271982592 bytes. Observed in-process ASGI fixture, not TARGET. Git audit PASS (2786 tracked text blobs). No K acceptance or PR readiness claim. First rerun failed scenarios as a short diagnostic, then execute all 71 groups on a clean single corrected SHA; historical or targeted PASS does not replace full acceptance. All residual requirements above still apply.

## Second owner full-run review (2026-12-11)

Tested and verified SHA `9bc6b1f32db19f54a6f2d7d89bedd5a01135bb67`. All 71 groups reported: 69 PASS / 2 FAIL; zero top-level timeouts or stream errors; elapsed 5:38:38.447. Both JSON group maps agree with the final log. The Stage0–4 nested regression and Stage5 local regression fail on the same seed test: `test_cli_seed_preserves_published_dataset_on_current_schema`, because CLI's explicit SQL revision allowlist stopped at 0009 while the actual schema is 0010. The Stage5 local run reports 104 passed and 1 failed. Git audit PASS (2793 tracked text blobs).

All three dedicated K workloads passed again: 1000 assets, 149406304-byte export, 12016-file backup, scan cancellation/limit, and both SQL post-COMMIT reconciliation markers. Observed in-process ASGI workload seconds/peak bytes: SQLite 689.891/239169536, PostgreSQL 1290.969/254074880, SILO 1462.906/264093696. Not TARGET certification or physical post-COMMIT TCP certification.

Remediation: `10c19038` explicitly adds known `0010_history_compat` to the seed allowlist; `f450ad8f` expands the existing migration-revision test through 0008, 0009 and 0010, preserving unknown-revision refusal and the existing published-data invariant test. Migration scripts and schema unchanged. Runtime verification pending. First run `python -m pytest backend/tests/integration/test_catalog_seed.py -q` with the project test environment, then the unchanged full 71-group runner on one clean SHA. Targeted passes are diagnostic only. K remains unaccepted; no PR/merge until full PASS and residual review.

## Third owner full-run review (2026-12-11) — PASS

All 71 groups passed on the same verified SHA `eed70872a174a575e8af75ebb5474a557940591b`; elapsed 5:54:14.358; 0 failed/blocked, 0 top-level timeouts/stream errors. The final summary and progress group maps match and the combined log ends with the expected full PASS marker. The apparent `GATE FAIL one`, `GATE BLOCKED two` and timeout text under A local are intentional runner self-test output, not top-level failures. Broad regression provider/CI-gated skips remain scoped; no claim that skips passed. Git audit 2796 tracked text blobs. Previous seed fix now runtime-confirmed.

Evidence SHA-256: log `bc9104b4502ca7dd6c3f2d0bb891db7d3fa73d608bafb333cb51313d866dfdab`; summary `8f0fa506335329389548a0faedd0f732df8130ff05b68a1598f91bd6d30e5b3f`. Logs not committed. Three K workloads each exported 1000 assets (149406304 bytes), verified backup 12016 files, cancellation/limit and restart; both SQL post-COMMIT reconciliation markers present. Observed workload seconds/peak bytes: SQLite 712.688/237318144; PostgreSQL 1192.796/253415424; SILO 1467.656/265424896. Not TARGET or physical PG post-COMMIT TCP certification.

### Residual disposition against normative TZ

- S3 distributed multi-writer excluded from MVP; offline exclusive operations required. Opaque legacy refs and inaccessible-target rollback remain fail-closed, require operator reconciliation if encountered.
- FR-043 specifies skip with report **or** conversion to selected format. Existing skip policy tested; selected-format conversion not implemented. Owner must decide whether skip-only is sufficient for intended MVP; no silent waiver or conversion claim.
- Manual visual GUI and archived-project export not certified; automatic React/Qt/provider checks passed. Physical PG post-COMMIT TCP remains unverified (logical commit/ack loss covered).
- NFR-04/05 TARGET, representative real corpus, CI/CD and reproducible/public delivery remain Stage6.5 prerequisites; no release certification.
- Automated K gate accepted within tested scope; all A–K automated packages passed. Draft PR may be prepared for review. Unconditional acceptance/merge requires owner disposition of remaining requirements. Documentation-only follow-up records tested SHA, not a new runtime run.
