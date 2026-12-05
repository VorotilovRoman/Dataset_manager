# Stage 6-I + J — React and PySide6

Status: CODE / NOT RUN. Combined GUI implementation, based on accepted H.2.2 and schema 0010. No schema migration or master/CI/CD changes.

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

Full build and gate not run in assistant environment (GitHub DNS unavailable for local clone, no project Qt environment). Code published through repository connector; no claim of verified build, GUI acceptance or runtime test PASS yet. No manual visual acceptance. Archive selection is supported in UI but archived-project exports are not certified. Offline CLI remains the maintenance boundary. K must rerun affected backend/provider/GUI regressions including 0010 migration matrix, physical fault cases and residual F/G/H checks, and classify unresolved opaque legacy result_ref, inaccessible-target rollback, distributed external writer fencing and post-COMMIT acknowledgement loss. Stage6.5 TARGET/CI/CD remain deferred.
