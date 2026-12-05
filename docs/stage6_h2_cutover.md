# Stage6 H.2.1 — managed local cutover and physical import faults

Status: CODE / NOT RUN (05.12.2026). H.1 functional gate accepted 7/7, 9/9 transfer matrix at 24be039 (acceptance docs 592097e). H.2.1 adds local managed exclusion, verified profile switch, pre-write rollback, actual process death and real S3 TCP test coverage. H.2.2 representation and remaining fault/maintenance coverage OPEN. No schema migration in this packet.

## Managed local exclusion

app/storage/maintenance_lock.py uses a persistent data/runtime/storage-maintenance.lock under the project root. POSIX flock or Windows msvcrt nonblocking exclusive byte-range lock; never unlink. Default app.main:app obtains lock before provider construction/initialization and retains it through worker shutdown/storage close; before opening provider, reload effective settings and refuse stale app configuration. Maintenance CLI check/export/restore/migrate/cutover/rollback holds same lock, except read-only standalone backup verify. Existing storage_profiles.py apply shares lock, refuses if cutover receipt exists; switch_storage.ps1 refuses receipt before stopping backend. Explicit in-process create_app(settings) and library-level maintenance functions are trusted fixture/integration APIs; not fenced unless managed_root passed or caller acquires exclusive. No global cross-checkout/container/host lease; OS lock is local per project filesystem and cooperative. External database clients, direct SDK, older binaries, alternative checkouts, running Docker deployments without same filesystem lock remain operator responsibility. Do not run production cutover while any such writer exists. Existing backend must be stopped (cooperative shutdown preferred). No new automatic Docker/service control. Container lock local to container unless shared; Compose/deployment integration and multi-writer fencing deferred.

## Verified selector

One atomic receipt at data/runtime/storage-cutover.json in ignored runtime directory. Stores source/target profile absolute path and exact raw profile SHA, package and graph hashes, before/after physical/logical view fingerprints and state activated or rolled_back, not profile credential values. Profile files themselves contain connection secrets and must remain local, access controlled, unchanged, and at original path; do not commit or send them. Settings load reads only selected verified profile, overlays storage identity on base app settings preserving API token and non-storage configuration; disables automigrate and Docker autostart/create. Base .env must remain valid for normal app configuration. Runtime pointer is authoritative once published, legacy selector cannot overwrite it; no manual editing/deletion. Limit receipt/profile 64KiB. No signature or protection against a malicious local administrator changing both files. No claim of power-loss durability.

Cutover takes a verified canonical package and explicit source/target profiles, requires active source identity match and distinct target. Deep scan exact canonical files and graph; target no issues, source may have previously documented orphan warnings. Run actual ASGI lifespan with target settings and no handler execution before publishing pointer; verify native readiness, source/target fingerprints again and package/profile unchanged. If any check or atomic replace fails, keep prior config; temporary pointer cleanup on handled exceptions. Atomic same-directory replace is final step, no implicit service restart, no writes or deletes in source/target by selector. Operator starts normal backend after success; actual startup checks same active pointer and lock. If later restart fails, explicit rollback only if both stores accessible and identical to verified package and original physical view fingerprints; otherwise fail closed. Post-cutover business writes or drift block rollback; not reverse synchronization. Fingerprints have H.1/F/G limitations (physical counts on SQL, listing metadata S3, no ABA guarantee). Rollback checks old source native startup before atomic pointer switch; repeat exact rollback allowed if unchanged. First implementation permits one receipt per project (including terminal rolled_back); repeated new cutovers/receipt history workflow not implemented. No manual deletion workaround or automatic stale receipt recovery.

## CLI (illustrative only, not production acceptance)

Use existing H.1 explicit dotenv source/target profiles. From repository root Windows PowerShell:
    $env:PYTHONPATH = "$PWD\backend"
    .\.venv\Scripts\python.exe -m app.storage.maintenance_cli cutover --input "D:\backups\copy" --source-profile "D:\profiles\source.env" --target-profile "D:\profiles\target.env" --offline-confirmed
    .\.venv\Scripts\python.exe -m app.storage.maintenance_cli rollback-cutover --input "D:\backups\copy" --offline-confirmed

Source and target must already match the package; use H.1 migrate/restore before cutover. Operator stops backend and all external writers, verifies source/target and checks receipt state, then restarts manually. Do not run on actual dataset storage before acceptance. No automatic config switch on restore or migrate. CLI return reports restart_required=true. No secrets printed in safe maintenance errors.

## Mandatory H2.1 gate

scripts/test_stage6_h2.cmd, six independent groups: dependencies, Docker, local SQLite (one exact pytest node), disposable PostgreSQL17 (one exact node), disposable real SILO (one exact node), Git audit. Each provider builds a small synthetic SQLite source with real YOLO jobs, archived project and historic annotations; H.1 large 128MiB and nine transfer gate not repeated separately.

Three cutover cases SQLite->SQLite, SQLite->PG17, SQLite->SILO: refuse empty target, running managed backend blocks cutover, lock blocks managed startup, injected startup failure, injected actual atomic replace failure and staging cleanup, stale app rejection, actual managed lifespan on selected target with API token retained, edited target profile refusal, verified rollback and repeated rollback, post-cutover actual project write prohibits rollback with pointer unchanged. Compare source and target exact canonical graph around checks. Three actual child process kill scenarios (SQLite/PG after actual rows+bytes inserted but before commit; SILO after intent and a project object PUT). Parent verifies lock held by child, kills OS process, verifies OS lock release, SQL empty rollback or S3 startup blocked, explicit restore/resume and exact graph.

Real loopback TCP proxy against disposable SILO, ten independent fresh prefix cases: intent PUT, original PUT, project record PUT, job blob manifest PUT, final intent DELETE; before completion/dispatch and after successful provider write/deletion (lost response). Assert physical cut, correct durable intent or empty/completed state, pending startup refusal, explicit exact resume, no remaining intent, exact graph. SDK exceptions only expected consequence of real socket cuts, not mocks. No physical PG TCP cut in this packet (actual PG process kill transaction covered instead). Process-kill child fixture signals after actual write, no simulated KeyboardInterrupt substitute.

Expected markers:
STAGE6 H2 CUTOVER PASS (3)
STAGE6 H2 PROCESS KILL PASS (3)
STAGE6 H2 TCP CASE PASS (10)
STAGE6 H2 TCP 10/10 PASS
STAGE6 REAL POSTGRESQL H2 PASS
STAGE6 REAL SILO H2 PASS
STAGE6 H2 GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6
STAGE6 H2 GATE PASS - OWNER LOG REVIEW REQUIRED

Required evidence both on success or fail: stage6_h2.log and summary.json from printed LOG DIRECTORY / REQUIRED FILES. No console copy or source/target profiles/backups/credentials required. Gate NOT RUN in assistant environment: git ls-remote DNS failure. Independent POSIX lock contention and release on actual process kill passed, not Windows/project acceptance.

## Remaining H.2.2 and K

Historical nonrepresentable S3 tombstones/inactive links in SQL, SQL legacy jobs/deleted assets in S3 and reserved missing audit actor representation unchanged (H.1 explicit refusal); do not silently drop data. Need additive schema/model and compatibility design or explicit agreed scope, full cross-provider historical fixture, no implicit migration during restore. Repeated verified cutover workflow, distributed/remote writer exclusion, post-publication startup failure recovery when target inaccessible, physical PostgreSQL TCP faults, remaining F/G cancellation/scale/index cases and complete regression still OPEN. H.2.1 code/test fixture is not final H acceptance. I/J GUI and K regression remain planned. Stage6.5 TARGET/CI/CD deferred. No master, SQL migration, GUI or CI changes.
