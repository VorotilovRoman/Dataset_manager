> **Актуально 02.12.2026:** Stage 0–3 приняты на рабочем ПК, Closeout 9/9 на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026 (`f35746ed4efc965c013a22035f121eb29989d331`). TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. [Прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/mvp_pre_release_plan.md).

# MVP pre-release — обязательная аттестация перед релизом

Решение владельца 02.12.2026: TARGET пока провести невозможно; перенести вместе с CI/CD в отдельную предрелизную контрольную точку после функциональных этапов 4–6 и до релиза MVP. Существующий учебный этап 3.5 не отменён как возможная более ранняя сдача; его инфраструктурные обязательства консолидированы здесь и должны быть завершены раньше, если учебная сдача произойдёт раньше MVP. Нормативные требования не изменяются.

| Gate | Статус | Условие закрытия |
|---|---|---|
| R1 TARGET NFR-04/05 | DEFERRED / NOT RUN | Windows 4 logical CPU, 8 GiB (runner accepts 7–8 visible), SSD TEMP and Docker backing disk, verify effective Docker CPU/RAM limits. Run `scripts/test_stage3_i_resources_target.cmd --full`, 6/6 actual workloads: 2x128MiB and 1000 assets each, SHA, cleanup, p95 ≤2s, whole-host samples. Use actual release code SHA and preserve JSON+logs; verify 1–10 MB representative corpus per TZ and memory behavior. No certification solely from host preflight or smoke. |
| R2 Reproducibility / 2.8-C | OPEN | exact Python constraints and Node lock, clean environment installation, pip check, dependency preflight, migrations and seed from empty PostgreSQL, documented install and versions |
| R3 CI / 2.8-D, Issue #3 | DEFERRED | activate only on owner approval; automatic push/PR installs dependencies, Ruff, production-type PG17 clean migration, tests; green run on actual release commit; frontend build/typecheck and appropriate gates; account for all skips |
| R4 CD / 2.8-F | DEFERRED | after green CI and main-branch merge automatically publish versioned release artifact or deploy; migration application at deployment or documented artifact install, protected secrets/least privilege; demonstrate actual release |
| R5 Final regression & scope | OPEN | final requirements traceability, full functional Stage 4–6 coverage and backup/restore, both storage modes, verify retained Stage 3 Closeout contracts and residual limitations, final regression on release SHA, git diff --check, cleanup evidence |
| R6 Public delivery / 2.8-E | OPEN | full history/publication security review, .gitignore, example config, README/model/indexes/CI badge and migration/seed documentation; public repo and LMS link by owner. Topic agreement already confirmed. |

CURRENT 6/6 was observed on bda0112, development-host final Closeout 9/9 on 6e33d7e (previous baseline 10d7f5f); neither replaces TARGET. No need to rerun on unchanged code now. Target script intentionally reports target_certified=false until separate hardware and result review; do not remove safeguards or simulate target via a simple process affinity setting. No CI/CD changes/Actions runs in this planning commit. See [audit](stage3_final_audit.md).

Closeout: release TARGET must remeasure current code after SQLite incremental write and S3 download spool. Fresh PG BYTEA binding and decoded full-display memory remain measurable risks; don't assume constant memory or remove actual hardware gate. R5 includes new Closeout parity and GUI tests. Closeout development-host PASS and merge do not close the release gates.

## Stage 5-J — extended native gate acceptance (2026-12-04)

Owner Windows log, clean HEAD `20c0229f44c38013512ec4fdf9c40e459b9a2cc5`, `scripts/test_stage5_qt.cmd`: dependencies PASS, seven local tests PASS in 0.263 s, SQLite/PG17/real SILO native E2E all PASS. Each provider printed real gallery cancel/late-result rejection, mixed-revision HTTP-page rejection and coherent reload, both uncertain outcomes and GET-only reconciliation; final STAGE 5 QT EXTENDED 3/3 PROVIDER GROUPS PASS. 10/10, no failure/skip reported. 5-J accepted in implemented scope. All six GUI/provider combinations exercised (React SHA b3251b3; Qt SHA 20c0229). G03 restart and complete final matrix still require 5-K; client UUID persistence across process restart is not certified. Do not repeat isolated GUI gates on unchanged code before final regression.

## Stage 5-K — closeout packet (CODE / NOT RUN)

Run `scripts/test_stage5_closeout.cmd` on clean stage5 HEAD. Eight groups execute sequentially without stopping after an independent group failure: focused backend suite (mandatory JUnit, zero skips, >=88 nodes including 4 new SQLite nodes), mandatory real PG17 and SILO nodes extended with new checks, 8 physical SILO TCP publication cuts (intent/record/audit/delete before completion and after upstream success before response), real 1000-Asset HTTP load for each of SQLite/PG17/SILO, Git diff/history/clean-SHA audit. All new checks NOT RUN. Existing provider helpers create disposable containers, random ports/tokens and verify empty providers; no developer data touched. SQL rollback injections after actual version UPDATE, parent UPDATE, audit INSERT; populated 0006->0007 using official reversible migration with legacy published refusal and original preservation; exact 4 MiB JSON and +1 byte; edit/publish, archive/publish, unlink/publish, concurrent next draft. Load uses 1000 unique genuine 64x48 PNGs (not Stage3 large-image throughput), null/negative/annotated pins, exact item pages and class/split/state/bytes, 30 timed draft/published stats + validate requests (5 warmups), three actual publications and exact replay; stats p95 <=2000 ms on observed host, validate/publish timing reported separately, actual process CPU/peak working set and Docker snapshots, SQL captured SELECT plans and <=6 budget, restart backend then verify all 1000 original SHA-256 and all three published histories. No claim of TARGET or Docker peak. TCP checks use real socket proxy, backend restart, journal cleanup, immutable history, exact operation retry/audit and original checksum. Remaining mandatory before full 5-K: actual 10k/10k+1 valid-reference capacity on all providers, S3 32 MiB history limit and corruption/recovery expansion, remaining concurrency/deletion/security matrix and final Stage0–5 regression/GUI restart verification. Closeout success marker is explicitly a partial packet, not final attestation; PR not yet authorized by evidence. No production/schema changes; TARGET/CI/CD remain 6.5.

## Stage 5-K — Closeout acceptance, capacity packet (2026-12-04)

Owner-supplied Windows log, clean SHA `d8f54245c9b5edd2aa6f3208ab1dede6ec63c5fd`: scripts/test_stage5_closeout.cmd 8/8 groups PASS; 88 local tests in 55.38s, mandatory PostgreSQL17 1 in 21.31s, real SILO 1 in 54.57s; physical TCP 8/8 (4 cuts per case, pending_after=0, retry HTTP 200, cleanup true); all three 1000-asset load groups PASS, 3000 originals verified by SHA-256 after restart, 9 published versions, 2059 audited text blobs, clean SHA. SQL actual post-DML rollback, populated 0006→0007, exact JSON size/+1, cross races accepted in tested scope. R05 stats p95 threshold <=2000ms met on observed host; SQL SELECT budget 5/6 both engines, 5 EXPLAIN plans each; S3 no SQL. Results do not certify TARGET.

| Metric | SQLite | PostgreSQL17 | SILO/S3 |
|---|---:|---:|---:|
| Draft stats p95 ms | 97.490 | 191.851 | 85.607 |
| Published stats p95 ms | 161.177 | 189.529 | 82.670 |
| Validate p95 ms | 1661.259 | 8885.835 | 5390.397 |
| Publish ms (3 actual operations) | 1621.223 / 1567.138 / 1500.567 | 6443.020 / 6601.816 / 6156.843 | 15808.553 / 16165.442 / 17039.878 |
| Peak backend working set bytes | 105623552 | 111681536 | 104423424 |
| Backend CPU seconds | 111.09375 | 179.984375 | 251.546875 |
| Workload wall seconds | 150.499 | 459.466 | 518.061 |

Validation/publish are slower than stats (SQL per-pin queries, S3 publication includes full journal/aggregate verification); timings only, no separate SLA or TARGET claim. Do not rerun accepted 1000-item gates absent relevant production changes.

Capacity packet CODE / NOT RUN: `scripts/test_stage5_capacity.cmd`, 4 groups (3 real providers + Git). Reuses isolated load harness, 10,001 actual unique small PNG uploads per provider, exact 10,000 composition, valid-reference 10,001 schema rejection and unchanged parent/version/items, exact pages/stats, validation, publication and clone. Null pins explicitly allowed; this tests cardinality, not 10k fully annotated performance. On SILO grow real aggregate until actual 32 MiB before/after history limit returns DATASET_HISTORY_LIMIT; verify persisted aggregate bytes and audit count unchanged, no pending journal, readiness, histories and sample original SHA after process restart. May leave last draft at capacity; report refusal phase, no claim of unlimited history. 1800s startup wait for large real S3 rebuild; no reduced journal cap or fake provider. 64 iterations maximum, failure if real limit never reached. SQL two published versions. Remaining: real corruption/recovery, negative/security and GUI restart matrix, final Stage0–5 regression and audit/PR. No production or migration modifications; no CI/CD or TARGET.

## Stage 5-K — Capacity acceptance and final regression packet (2026-12-04)

Owner Windows log, clean SHA `9255d6435e18e26ba4565abbf6a68e9d9207111e`: `scripts/test_stage5_capacity.cmd` 4/4 groups PASS, SQLite/PG17/real SILO each 10,001 genuine PNG assets, 10,000 accepted and 10,001 rejected atomically, restart and 3 SHA samples/provider PASS; 2067 tracked text blobs audit PASS. No TARGET claim. 30,003 uploads; 21 published versions total. This is null-pin capacity with explicit allow_unannotated, not fully annotated 10k benchmark.

| Metric | SQLite | PG17 | SILO/S3 |
|---|---:|---:|---:|
| Replace 10k ms | 142.701 | 579.874 | 608.138 |
| Published versions | 2 | 2 | 17 |
| First publish ms | 154.3 | 250.5 | 932.4 |
| Last publish ms | 167.5 | 403.8 | 16404.9 |
| Backend peak working set bytes | 120332288 | 124137472 | 245325824 |
| Workload seconds before restart | 203.349 | 272.839 | 1046.883 |

S3: actual DATASET_HISTORY_LIMIT on next draft (v18) with aggregate 16,498,462 bytes, 17 intact published versions; no draft created, journal empty, audit unchanged, readiness and restart PASS. 32 MiB before/after journal cap is enforced safely, not unlimited history. Observed v17 publish 17.6x first. More/larger pinned data can reach limit earlier. Architectural limitation must be explicitly accepted by owner before Stage5 PR or addressed via version-separated documents and bounded intent in a separately tested change; no limit increase or unapproved redesign here. Document API 422 and remedy; do not represent 17 as a fixed universal maximum.

Final packet CODE / NOT RUN: `scripts/test_stage5_final.cmd` seven independent groups: focused local (>=89 mandatory unskipped), real PG17 and SILO nodes extended with auth missing/invalid across all dataset routes, strict/malformed payloads, pagination/unknown IDs, unchanged rejected state, no physical delete route and unlink retention; real SILO persistent digest and dataset identity corruption plus corrupted genuine pending publish intent, startup refusal, unchanged object snapshot, restoration, replay, exact audit and original; full existing Stage0–4 development-host final regression, both Stage5 GUI provider matrices with fresh browser document/MainWindow reopening archived published history, final Git audit/clean SHA. This GUI check is not process-persistent pending UUID storage or backend restart inside GUI; backend restart already verified by Closeout/Capacity. Actual future GC, canonical migration and TARGET/CI/CD remain later stages. Earlier physical TCP, 1000 load and 10k capacity evidence remain applicable because production code unchanged. No full acceptance until final logs and owner decision on S3 limitation; no PR yet.
