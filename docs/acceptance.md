# Сводная приёмка

> **12.12.2026.** Владелец принял [master](master_full_gate.md). [Stage 6.5](stage6_5_implementation_plan.md) начат в ветке `stage6.5` от `b2831bfa`. Полную приёмку повторим после слияния. [Аудит ТЗ](master_audit.md).

**Правило приёмки:** результаты новых тестов без подтверждённого полного SHA проверяемой сборки и, для ZIP/EXE, контрольной суммы артефакта не принимаются. [Проверка версии до запуска](testing_guide.md#обязательная-проверка-версии-перед-тестированием).

| Этап | Доказательство |
|---|---|
| 0–1.1 | cbafa69, PR #1, Windows 48/1 backend, Qt12/12, Compose3/3, исторический CI4/4 |
| 2.0–2.7 | PR #2, a6642fd, Windows 140/8, Qt20/20, React9/9, seed/Compose3/3 |
| 2.8-A/B, E тема | CLOSED: dependency repair и SQL 2/2/3 statement budget, подтверждение темы |
| 3 + Closeout | PR #4 MERGED; 9/9 development host |
| 4 | ACCEPTED / MERGED PR #5 — [приёмка](stage4_acceptance.md) |
| 5 | ACCEPTED / MERGED PR #6 — 14/14 [приёмка](stage5_acceptance.md) |
| 6 | 71/71 на eed70872, PR #7, [протокол](stage6_k_final_gate.md) |
| 6.5 | 6.5-B прошёл 11/11 на Windows, [ручная проверка](gui_acceptance.md) запланирована на master после слияния. TARGET перенесён на период после MVP. [CI и сборка](github_actions.md) в stage6.5, выпуск ожидает приёмки |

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

Decision: **Stage 3 / Closeout ACCEPTED on development host in implemented functional scope; TARGET and CI/CD deferred to mandatory Stage 6.5.** A-01/A-03, FR-003 UI, FR-014 date controls, FR-015 first-frame full-pixel view and membership list, description PATCH and FR-016 bounded active-asset read-only diagnostic are accepted within tested scope. A-02 improvement verified, residual fresh PG BYTEA and decoder memory risks assigned to release resource assessment; no constant-memory claim. Class/annotation filters Stage 4, full integrity/orphan jobs and repair Stage 6, target corpus/reproducible install/public delivery and CI/CD Stage 6.5. No raw 16-bit measurement or multi-frame navigation claim. CDP ingress byte counter not measured. No code changes or fresh tests in documentation acceptance commit. No merge or CI run was performed in the original acceptance iteration. Subsequently PR #4 was merged 02.12.2026; Stage 4 branch created from accepted master. CI/CD remains deferred.

## После merge
PR #4 MERGED 02.12.2026. Дерево master совпало с принятой stage3; 15 docs-only файлов после испытания. Тесты после merge заново не запускались. TARGET/CI/CD сохраняются. [История](history.md).

## 02.12.2026 — latest observed regression

Stage 0–4 final gate 3/3 PASS, baseline 9/9, focused 4/4, exit 0 at 9f197886c27978d183734f764fd90eb94ffcb6d7. Full backend 485 passed/24 skipped, both GUI matrices 6/6, physical annotation TCP 10/10, annotated 1000-Asset loads 3/3 including maximum 1000 labels + 10000 objects. [Detailed evidence](stage4_acceptance.md). This supersedes older NOT RUN/FAILED entries as current regression status, not as proof of every individual matrix row. [Remaining audit](stage4_final_audit.md); TARGET/CI/CD Stage6.5.

## 02.12.2026 — additional coverage gate PASS

Owner-provided Windows log (1105 logical lines), clean SHA `20754e2d70ca5d996f27a32e3e39d7c90f9f58e0`, command `scripts/test_stage4_audit.cmd`. Final GROUPS PASS=5 FAIL=0 EXPECTED=5, explicit exit 0. Group 1: local 73 passed (10.30s), real PG17 mandatory node 1 passed (8.82s), real SILO node 1 passed (4.04s), isolated containers stopped. PG populated 0003→0004 / legacy refusal marker PASS; same catalog/assets/blobs/previews/memberships/audit snapshot, unchanged original bytes, old head ready503, new head ready200. JPEG EXIF and multi-frame TIFF original-grid display/edge bbox/original bytes shared checks passed, including explicit PG and S3 markers; all six annotation routes auth missing/invalid, immutable routes 405, CORS 200/400 and malformed JSON 422 without new revision. PG EXPLAIN and fixed 3/4 SELECT at limits 1/20/100 PASS. Group 2: React build 1.12s, gate 5 passed in 0.03s, local Qt 6 passed in 0.069s, Chromium SQLite/PG/S3 3/3 (5.1/5.5/5.4s), native Qt SQLite/PG/S3 3/3. Extended cases: real pointer move/resize, reclassification, delete, multi-label, classification/detection sets, toggle labels/boxes, pan/fit invariance, same operation retry, archived object removal; invalid display browser and local Qt late callback. Group 3: full backend 486 passed / 24 skipped in 39.97s. Group 4: Qt stability 23/23 processes, 20×7 + 3×57 = 311 executions, all exit0. Group 5: Git audit 1783 tracked text blobs PASS, clean diff/tree gate PASS. SQLite temporary file lock resolved on attempt2, offscreen propagateSizeHints warning nonfatal.

GitHub comparison `9f19788..20754e2`: 3 commits, 19 changed files, none under backend/app, backend/migrations, frontend/src, frontend_2/app. Earlier full 3/3 regression and 9/9 baseline with 3 full annotated workloads and 10 physical faults remain valid evidence for unchanged runtime. No additional 1000-image workload or physical fault run was performed in this coverage gate. No TARGET or CI/CD claim.

## 02.12.2026 — residual verification PASS / решение о готовности к приёмке

Источник: предоставленный владельцем Windows console log (683 строки), `scripts/test_stage4_residual.cmd`, clean SHA `c8c5c037d133252f0a8607db165728f08859f34a`. Финальные маркеры `STAGE4 RESIDUAL GROUPS PASS=3 FAIL=0 EXPECTED=3`, `STAGE4 RESIDUAL VERIFICATION GATE PASS`, явный exit 0.

- Backend: 74 local passed (10.49s); PostgreSQL17 mandatory annotation node 1 passed (8.22s), real isolated SILO/MinIO mandatory node 1 passed (12.77s). Both disposable services stopped. SQLite phase rollback included in local run; PG explicit PASS for annotation_revisions, image_labels, object_annotations, annotation_sets, audit_events. Shared after_execute tests verify exact rows, previous revision, latest pointer and original bytes; audit INSERT OperationalError maps to HTTP503, rollback, successful retry and idempotent replay.
- Real S3: five actual corrupt-document scenarios missing/wrong_parent/wrong_pointer/malformed_json/malformed_intent PASS, byte snapshots unchanged by failed startup, original test bytes restored, ready/history verified; first four also verify original image bytes directly. Reverse gate catalog/asset PASS with injected boto3 EndpointConnectionError on real provider, readiness and annotation reads/writes 503, restart restores readiness and history. Annotation-free existing layout PASS; current runtime fixture, NOT historical Stage3 executable upgrade.
- GUI: production build 1.02s, mandatory-gate local 5/5, native local 6/6; Chromium SQLite/PG/S3 3/3 (5.9/6.5/6.1s), Qt native 3/3. Runner sets IDM_STAGE4_VERIFY_SCALE=1 and both cases assert actual DPR 1.25. Source assertions cover historical stroke/text after rename/recolor, viewport resize preserving geometry, read-only history, gallery detach, detached REST save 409, relink and reopen same revision history. SQLite temporary lock resolved on retry2; Qt propagateSizeHints warning nonfatal.
- Git audit 1811 tracked text blobs PASS; clean tree gate PASS. Expected injected HTTP errors are not failures. Earlier full regression and additional coverage remain linked to their own tested SHAs. GitHub compare 9f19788..c8c5c03 shows only tests, runners and documentation (21 changed files, no production/runtime/migration files); no rerun of 3000-image load, 40 physical TCP cuts or full regression merely for these changes.

**Decision:** mandatory consolidated, additional and residual execution gates all PASS on the development host. Stage 4 implementation is ready for owner acceptance in the implemented functional scope, with explicit limitations in [final audit](stage4_final_audit.md); do not claim every fine-grained planning permutation independently tested. No new product changes, no merge, no Stage 5 implementation. TARGET and CI/CD remain required Stage 6.5 (NOT RUN); backup/restore and canonical transfer remain Stage 6. The documentation-only closeout commit is not a new execution SHA.

## Stage 6.5-F.2 — локальная диагностика 16.12.2026

16.12.2026: свежий локальный Windows diagnostic run, QA `20261216-032100-662037`, source `f79158bda6641e6f5940ef83aa9cc1308a70d30f`; preflight expected = HEAD = origin, checkout clean, runtime SHA-256 verified. Runner source по контракту fresh run совпадает с tested SHA; поле runner_commit, previous_commit и артефакты ещё требуют проверки summary. Все 35 запрошенных этапов PASS, 0 FAIL/BLOCKED на верхнем уровне, включая portable-regression (15 групп по матрице), all-script-gates, ZIP repeat/verify, Windows ZIP/client E2E, Compose/MinIO, installed PG17/SILO, Setup build и Setup lifecycle. Ошибка Pascal Script предыдущего SHA больше не воспроизводится. Node diagnostic mode (--allow-newer-node). Full Windows acceptance NOT_RUN. Источник — консоль владельца, не полный набор JSON/логов; внутренние skips/warnings и хеши нового ZIP/EXE не проверены. Следующее действие — read-only verify_local_setup_evidence.py --require-expanded для этого QA и tested SHA; не повторять полный run без новой причины. Clean offline Windows, strict historical Node, визуальная приёмка, ACL/reboot, лицензии/подпись, persistent provisioning, remote TLS и полный граф остаются открытыми. Не переносить PASS на последующий documentation HEAD.

[Рабочий план CD](stage6_5_distribution_plan.md) · [Матрица](distribution_test_matrix.md). Не является разрешением на merge или публикацию.

### Сверка локальных доказательств — 16.12.2026

16.12.2026 — evidence verifier --require-expanded PASS, QA 20261216-032100-662037. Source and runner `f79158bda6641e6f5940ef83aa9cc1308a70d30f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`; 35 fresh stages, components both/web PASS, both postgres/s3 initialized/installed-attach/catalog-restart/uninstall-preserves-provider PASS. ZIP SHA-256 9da3b764cc431aa54cf88fad71841ff10be80c0e9dd4daa0c236c0ff9944db8a; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup.exe 81854695dfcd73dffb582db4fbdff1007e092a0529b7b80c32e91ee48707eebd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest cb64c19ec8f6bc855537e9f13f23a07b1d6b24c6e0fa9628384d25c8fc704bce; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope: local evidence consistency only; licenses NOT_REVIEWED, full Windows acceptance NOT_RUN, publication_authorized false. Raw per-test logs not independently inspected. No PASS transfer to a later SHA.

### CD-03.3a — Windows diagnostic and managed evidence PASS

17.12.2026 (QA started 16.12.2026): CD03-20261216-233416-770, source and runner `e096d3e3369d8b19f909958b55acdc9d26707077`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Version preflight PASS, 35/35 fresh requested stages PASS, including portable regression (16 groups), all-script-gates, Ruff, ZIP/Setup and installed providers. Evidence verifier --require-expanded --require-managed PASS. Components both/web 2/2, existing provider checks 8/8, managed checks 10/10 (provisioned, installed-attach, container-restart-preserves-data, uninstall-preserves-provider, disposable-cleanup for both PG17 and SILO). ZIP SHA-256 21f5ae29bd1779844090c77936cc6ad752341f5b21911e7becb9212648654374; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup aa0e438d94216f45a2cb621e439a7dfc5251f9f121b45c8bfacbb59773a01f2e; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 5521dc36091b817e0668e7e466f7eb94504def6e0403de0cc7c8d4a2ff347d5c; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope local evidence consistency only; raw internal logs not independently inspected; full Windows acceptance NOT_RUN, licenses NOT_REVIEWED, publication_authorized false. CD-03.3a Windows diagnostic/evidence PASS for this exact source; do not inherit PASS on later SHA. CD-03.3b wizard integration, restricted accounts, remote TLS, full graph and other strict gates remain open.

### CD-03.3b — Windows diagnostic and managed Setup evidence PASS

17.12.2026: QA CD03B-20261217-004302-271; source and runner `26a64bc5a877f308da2dd2dfe2ebf3f65dce171f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Clean version preflight PASS, 35/35 fresh requested stages PASS, portable 16 groups, all-script and Ruff PASS. Local evidence verifier --require-expanded --require-managed --require-managed-setup PASS; components 2/2, ordinary providers 8/8, managed CLI 10/10 and actual managed Setup PG17/SILO 2/2 PASS. ZIP SHA-256 8581d89483a731672f6dc8b9003ef97ee0a09f81b19619305e5a9ebe178bcdd0; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup f0e2ce3072c7d220e017f95738d789c9ed6eda7a9bcc2a2fae46119026fbd21c; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 71a4e7da95d69d79ee0b5d720deb76bc34ac3ae17ac55cec7ff5d65990a8a5c2; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95, 47 wheels. Node v24.19.0/npm 11.17.0 diagnostic policy allow-newer-same-major. Local evidence consistency only, raw per-test warnings/skips not audited, licenses NOT_REVIEWED, strict Windows acceptance NOT_RUN, publication_authorized false. CD-03.3a/b diagnostic/evidence PASS for this exact SHA. Do not transfer PASS to later code. Development cadence: consolidate remaining CD-03 security/diagnostic/graph and related CD-04 canonical maintenance/offline update, run one fresh consolidated gate after the package, not after each commit. Remote TLS, least-privilege accounts, changed-schema and strict clean-machine gates remain open.
