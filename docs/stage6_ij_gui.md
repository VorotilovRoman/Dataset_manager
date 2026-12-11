# Stage 6-I + J — React and PySide6

Status: FUNCTIONAL GATE ACCEPTED / K RESIDUALS OPEN. Combined GUI implementation, based on accepted H.2.2 and schema 0010. No schema migration or master/CI/CD changes.

## Functional contract

Both clients expose "Экспорт и задания" and a navigation entry from storage diagnostics. Select project, dataset, and version (published by default; draft requires explicit opt-in); allow-unannotated is explicit. Submit YOLO Detect export or deep integrity job, view paginated history, filter by state, refresh automatically or manually, cancel/retry eligible jobs, view errors, progress, and verified artifact descriptors. Admission retains the exact request and idempotency key on an uncertain response; replay uses the same key. CAS actions reconcile against server state. Pending admission is session-memory only, not a cross-restart transaction journal; durable accepted jobs remain discoverable in server history. Display provider identity and point to offline CLI for maintenance; no direct storage writes or provider switching in GUI.

New additive authenticated GET /api/v1/jobs/{job_id}/export-summary?limit=20&offset=0 returns a bounded verified ZIP manifest summary, snapshot SHA, counts, warnings/skips and paginated class mapping. Existing issues endpoint provides integrity findings; severity filtering in GUI applies to the displayed page. Clients do not reconstruct YOLO labels or integrity results.

React: abortable requests, visible-view polling, stale-response protection, exact-key replay, WebCrypto SHA-256 and byte count before browser download. Limit 256 MiB; larger archives use desktop/CLI. Browser download naming/overwrite policy belongs to browser, not application. Secure context required for WebCrypto.

PySide6: queued workers and session guards, cancellation, streamed verified download to same-directory temporary file, atomic no-replace publication using hard link (requires supporting filesystem), 300-second transfer deadline. Temporary file cleanup on failure. Existing original download transport retained through shared helper.

## Mandatory owner gate

Run on Windows from repo root, clean stage6:

```powershell
git switch stage6
git pull --ff-only origin stage6
git rev-parse HEAD
git status --short
.\scripts\test_stage6_ij.cmd
```

11 groups: dependencies, Docker preflight, React build, 36 local Qt regression nodes, React SQLite/PG17/SILO v2, PySide6 SQLite/PG17/SILO v2, Git history audit. GUI scenarios use disposable actual backend/provider and real Chromium/offscreen Qt. The GUI-only factory has a controlled cancellable wait and first-attempt retryable error in designated draft export cases; it does not change production worker behavior. Scenarios cover published/draft selection, historical annotation pins, auth, admission accepted then response lost, same-key replay, cancel/retry, verified download, manifest/report, history reopening and cleanup. Browser corrupt response and Qt wrong expected SHA descriptor cases differ; Qt verifies actual successful ZIP bytes/pin/BBox and no overwrite. All six provider/client runs mandatory; missing tests/skips are not PASS.

Expected final: STAGE6 IJ GROUPS PASS=11 FAIL_OR_BLOCKED=0 EXPECTED=11 and STAGE6 IJ GATE PASS - OWNER LOG REVIEW REQUIRED. Send both stage6_ij.log and summary.json from printed LOG DIRECTORY, whether PASS or FAIL. No need to paste console or send production data or credentials.

## Limits and next stage

Owner full I/J gate passed on the tested SHA; evidence below. No independent local build in assistant environment. No manual visual acceptance. Archive selection is supported in UI but archived-project exports are not certified. Offline CLI remains the maintenance boundary. K must rerun affected backend/provider/GUI regressions including 0010 migration matrix, physical fault cases and residual F/G/H checks, and classify unresolved opaque legacy result_ref, inaccessible-target rollback, distributed external writer fencing and post-COMMIT acknowledgement loss. Stage6.5 TARGET/CI/CD remain deferred.

## Owner acceptance — 05.12.2026 UTC

Reviewed complete stage6_ij.log (97 physical lines) and summary(7).json (summary.json). Tested and verified SHA `111cfa56c507bcfc5ff455e182b0ecd45c37762a`; clean stage6. 11/11 groups PASS, all exit 0, no timeout/stream error, all markers present, elapsed 174.870 s. Qt 36 passed + 14 subtests (JUnit verified), three Chromium nodes and three native Qt flows on SQLite/PG17/SILO v2 PASS. Vite build 1.13 s, 1598 modules. Git audit 2755 blobs PASS. SQLite cleanup succeeded on attempt 2. I/J functional gate accepted within tested scope. No rerun needed solely for documentation. Existing limits remain; K fresh regression and residual policy mandatory. No production code, migration, master or CI/CD changes.

## Stage 6-K — consolidated final regression prepared (CODE / NOT RUN)

The I/J gate passed 11/11 at 111cfa56c507bcfc5ff455e182b0ecd45c37762a. New mandatory `scripts/test_stage6_full.cmd` runs 71 groups fresh on one clean stage6 SHA: Stage0–5 full regression and all Stage6 A–J leaf gates, C4 real legacy capacity restart/migration/v2 capacity, new K 1000 pinned PNG / >=128MiB verified YOLO export / canonical backup per provider, cancellation and bounds, SQL actual COMMIT then lost caller acknowledgement and exact resume, Git audit. Shared preflight/audit consolidated; S3 legacy capacity is reused in C4, with explicit v1 restart before upgrade. Full log + atomic progress and final JSON, no partial or resume mode. See [stage6_k_final_gate.md](stage6_k_final_gate.md) for exact matrix, requirements coverage, evidence, residual scope and limitations. Static matrix audit: 71 unique groups/commands, correct dependency order and 45 referenced paths verified. Runtime NOT RUN; local GitHub DNS unavailable. Required owner files `stage6_full.log` and `summary.json` from printed directory on PASS/FAIL; if interrupted before summary, log and progress.json if present. No production code, schema, GUI, master or CI/CD changes. Distributed S3 multi-writer excluded by TZ; opaque result_ref and unavailable-target fallback fail closed; physical PG post-COMMIT acknowledgement loss, conversion policy, manual GUI/archived-project scope and remaining bounds not unconditionally accepted. Stage6.5 TARGET/CI/CD/release corpus deferred. No PR/merge until reviewed full gate and residual decisions.
