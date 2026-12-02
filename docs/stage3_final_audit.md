> **02.12.2026 — Stage 3 Closeout ACCEPTED (development host), 9/9 PASS** на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`. Backend 416 passed/22 skipped, PySide6 51/51, Qt stability 8/8, React 12/12 выполненных E2E, live gallery обоих GUI на всех трёх хранилищах, seed 3/3, 1000 PNG и 2×128 МиБ на каждом, Git audit 1512 blobs PASS. Функциональный объём Stage 3 принят в испытанных границах; TARGET/CI/CD — обязательный Stage 6.5, NOT RUN. [Протокол и ограничения](stage3_closeout.md). Следующий функциональный этап — Stage 4. Исторические записи ниже сохраняются для трассировки SHA.

# Stage 3 — заключительный аудит и решение об аттестации

02.12.2026. Ветка stage3. Проверенный исходный снимок `0fea22b2305ec8a26c9817597498906eb26e4fc3`; код Windows PASS 9/9 — `10d7f5f6fd97d699fa7ceb4b44ad3efd155c97bc`. Между ними только документирование результатов. Master `d15245b7dfe78bdde8521bd6e596e54e2e0802b4`, stage3 ahead 269 / behind 0; compare 151 changed files, historical migrations 0001/0002 not in changed files. Repository private. GitHub tree read without truncation (375 entries including directories). No merge, no CI execution, no application/test code changes in this audit.

## Historical audit decision (before Closeout)

**Stage 3 DEVELOPMENT-HOST REGRESSION ACCEPTED (9/9); FUNCTIONAL ATTESTATION WITH OPEN FINDINGS; TARGET DEFERRED TO MVP PRE-RELEASE by owner on 02.12.2026.** This closes the repeated development-host test campaign, not every clause of the specification. TARGET is no longer a prerequisite to progressing Stage 4; it is a mandatory MVP release gate together with CI/CD. Do not change normative FR/NFR or claim hardware certification. Additional functional findings below require closure or explicit scope decision, not silent deferral. Stage 3 may be reviewed as the tested baseline; full unconditional acceptance not asserted.

Sources: original course file «Задание на итоговый проект.md» (read in full); [ТЗ](TZ_Image_Dataset_Manager_v1.0.md), [course matrix](course_requirements.md), [implementation plan](stage3_implementation_plan.md), actual [acceptance](stage3_i_acceptance_current.md); final Windows log stage3_final_v7.log (1987 lines, 9/9, exit 0). Source audit is targeted static review of entrypoint, routers, domain/contracts, asset service, SQL/S3 adapters, model/schema, frontend gallery, test sources, Compose and dependencies; not exhaustive manual review of all 151 changed files, independent penetration test or fresh test execution. The final runner was run by owner, not audit environment.

## 1. Functional traceability

| Requirement | Status | Evidence / gap |
|---|---|---|
| FR-001,002,004 | PASS | Domain/Project/Class CRUD, seed and persistence 3 profiles, live GUI 9 React catalog/diagnostic tests and 3 native catalog cycles, 412 stale/409 reference conflict |
| FR-003 | PASS API, UI gap | Link/unlink, global dedup, other link survives; assets.spec.ts uses request.post/delete for cross-project membership, not actual user-facing attach/unlink actions; gallery source lacks controls. Implement independent UI actions on both clients. |
| FR-010 | PASS tested formats/partial batch | AssetService, actual inspection, valid/invalid multipart, size/MIME/format handling; exact trace for minimum 20 diverse real examples not enumerated in final summary, preserve corpus manifest before release |
| FR-011–013 | PASS tested scope | Exact original bytes/SHA, 16-bit TIFF retained, preview independent, SQL/S3 dedup and 8-client PG race |
| FR-014 | PARTIAL | API supports project/name/MIME/date/sort/pagination (created_from/to); both UI galleries omit date-range controls; class/annotation filters explicitly assigned to Stage 4 in original plan, not passed |
| FR-015 | PARTIAL | React PNG/JPEG/WebP uses original; TIFF uses thumbnail. PySide6 modal always uses WebP thumb (default max edge 320). Zoom/pan does not equal full resolution; downloads SHA PASS. No complete list of project memberships in asset card; GET /assets/{id} returns asset facts. Add full-resolution display path incl. TIFF, membership list + tests. |
| FR-016 | PARTIAL | missing/corrupt original/preview detection on read, link/replay/rollback and orphan fault scenarios PASS. No comprehensive read-only inventory/diagnostic report to user; stage 6 full integrity jobs planned. Do not equate /storage/self-test probe with Asset integrity scan. |
| API §6.2 PATCH /assets/{id} | OPEN | GET exists; no PATCH route for mutable user metadata. Define non-immutable metadata contract and revision semantics, preserve original facts/SHA. |
| FR-020–025 | Stage 4 | Not implemented; SQL placeholders do not count as functions. |
| FR-030–036 | Stage 5 | Not implemented. |
| FR-040–046 | Stage 6 | Partial primitives (audit/errors); export, full integrity, jobs, migration/restore not complete. |

## 2. NFR traceability

| Requirement | Status |
|---|---|
| NFR-01 | PASS SQLite/PG17/actual SILO/MinIO-compatible isolated profiles and shared v1 behavior; real AWS S3 not claimed |
| NFR-02/03 | PASS for Stage 3 asset original/retry/dedup/rollback; published revision/import/export invariants belong to stages 4–6 |
| NFR-04 | PASS observed host: 1000 genuine 1MiB PNG each; p95 16.112/20.588/13.749 ms. Target hardware and complete release corpus coverage deferred; no target PASS |
| NFR-05 | boundary +1 byte 413, SHA, parallel 2x128MiB all PASS observed host; CURRENT 6/6 separately at bda0112. SQL upload full-buffer and S3 download full-buffer remain memory risks; bounded streaming/target assessment open |
| NFR-06 | authentication, MIME, filename, limits, negative scenarios and historical signature scan PASS in tested scope. Before public release check secrets incl. binary/other patterns, dependency/security audit, network configuration; no guarantee all vulnerabilities absent |
| NFR-07 | structured errors/request_id/logging and basic readiness implemented; S3 readiness during uncertain writes gap |
| NFR-08 | Stage 6 export/import backup and real restore open |
| NFR-09 | common v1 and parity PASS in tested scope |
| NFR-10 | docs exist; stale historical blocks and full current contract/docs sync open; this report supersedes old current status banners |

## 3. Architecture findings

- Good: FastAPI lifespan composition, provider factory, separate domain DTOs, service/imaging, SQL and S3 repositories, three independent profiles. SQL LargeBinary, FK/UNIQUE/CHECK, migration chain; S3 JSON/objects, shared writer RLock, durable intent/replay and RAM index. No hybrid SQL requirement in S3. S3 single process/single writer per prefix is a required deployment constraint, not distributed ACID. Preserve this.
- A-01 P1: backend/app/services/assets_service.py methods open_sqlite_original_for_download and open_verified_original_for_download inspect repository.engine.dialect and dynamically dispatch via getattr; AssetRepository protocol lacks uniform verified-stream method. Move capability into contract and implementations; test all three without provider branch in service.
- A-02 P1: backend/app/storage/sql/asset_repository.py create_linked_asset reads source.read() whole file; backend/app/storage/s3/asset_repository.py read_original capture=True returns bytes; API fallback returns whole bytes. SQL verified read spooling exists. Do not describe whole path as constant-memory. Use bounded streaming/spool and measure on release target; preserve SHA-before-success semantics and cleanup. No architecture rewrite or switch to external binary filesystem.
- A-03 P1: backend/app/api/v1/system.py readiness calls only storage.check_ready(); S3Backend checks head_bucket + schema, not catalog/asset dirty status. Data routes correctly 503 after uncertain writes in tests, but /health/ready may still signal ready. Add readiness regression on dirty/recovered state, fail closed.
- A-04 P1: actual GUI E2E covers upload/view/search/download/cancel; FR-003 membership mutations performed through REST fixture requests rather than UI. FR-014/015 gaps described above. Close viewer/date/membership controls before declaring unconditional Stage 3 FR completion.
- A-05 P2: audit docs have long duplicated historic records. Maintain one current status/short remaining work list; retain historical evidence separately rather than deleting logs.
- A-06 P2: /assets batch OpenAPI summary still says SQL slice although both providers implemented. Refresh OpenAPI docs, list explicit unsupported/pending endpoints, correct old status banners.
- Git audit script expressly lightweight: signature-based tracked text reachable history, 1421 blobs PASS in final log, not exhaustive binary secret scanning. No new local git diff --check run in connector; require before PR. 22 skipped in ordinary backend suite not all counted as passed; separate real provider runners passed selected cases, exact skip inventory needed before release. No new performance/security promises.

## 4. Original course requirements (not expanded dataset MVP)

| Course clause | Status at stage3 |
|---|---|
| Python web backend | PASS FastAPI; React is web client, PySide6 independent supplement |
| persistent production-grade database | PASS PostgreSQL 17; SQLite dev/test; SILO optional |
| constraints and atomic writes | PASS tested SQL constraints/references/rollback; S3 recovery/single writer documented, no multi-key ACID claim |
| ordered migrations / empty database setup | PASS 0001 -> 0002 -> 0003, no historical changes in branch compare |
| >=2 non-PK indices justified | PASS ix_projects_domain_active_created, ix_classes_project_active_code, asset indices; existing EXPLAIN tests; not every query guaranteed index scan |
| pagination and N+1 | PASS observed SQL query budget, Asset 2 global / 3 project queries on SQLite; PG race/EXPLAIN + earlier catalog budget; audit does not claim every possible query constant |
| seed | PASS three profiles dry-run/apply 3/10/30/repeat/restart |
| CRUD JSON HTTP status | PASS live real resource, not just diagnostic |
| README, model explanation, setup, versioned dependencies | PRESENT; final readme cleanup, Python exact constraints/fresh install pending (Node package-lock exists) |
| env/example/gitignore | PRESENT; audit text guard PASS; public release review remains |
| modular code | PASS with architecture findings above |
| CI (for 9–10) | DEFERRED to pre-release; workflow present; no new run, Issue 3 |
| CD (for 10) | DEFERRED to pre-release; not implemented/verified |
| pipeline badge/secrets | existing badge/pipeline description per course matrix; verify actual green CI and secret permissions before release |
| public Git + LMS | OPEN, repository currently private, external owner action |
| own topic agreement | confirmed by owner 30.11.2026; no independent instructor document |

No grade assigned. The original assignment requires public repo and LMS submission; course minimum is not the complete expanded MVP. See [MVP pre-release gate](mvp_pre_release_plan.md).

## 5. Historical findings before Closeout

Stage 3 closeout P1: A-01/02/03 and FR-003 UI, FR-014 date, FR-015 full-resolution/membership, FR-016 basic inventory/diagnostic boundary and API metadata PATCH (confirm exact placement; full jobs in Stage 6). Implement focused regression tests for fixes and rerun relevant groups; no repeated full test campaign solely for documentation. Stage 4 class/annotation filters + annotation/revisions; Stage 5 dataset versions/split; Stage 6 exports/integrity/migration/restore. New pre-release gate after Stage 6, containing TARGET, CI/CD, reproducibility and public release review. No change to master; owner authorizes only TARGET transfer, no implied waiver of other findings.

## 6. Final Closeout disposition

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

Decision: **Stage 3 / Closeout ACCEPTED on development host in implemented functional scope; TARGET and CI/CD deferred to mandatory Stage 6.5.** A-01/A-03, FR-003 UI, FR-014 date controls, FR-015 first-frame full-pixel view and membership list, description PATCH and FR-016 bounded active-asset read-only diagnostic are accepted within tested scope. A-02 improvement verified, residual fresh PG BYTEA and decoder memory risks assigned to release resource assessment; no constant-memory claim. Class/annotation filters Stage 4, full integrity/orphan jobs and repair Stage 6, target corpus/reproducible install/public delivery and CI/CD Stage 6.5. No raw 16-bit measurement or multi-frame navigation claim. CDP ingress byte counter not measured. No code changes or fresh tests in documentation acceptance commit. No merge or CI run. Stage 4 may be planned from this baseline; formal PR/merge requires owner decision.

