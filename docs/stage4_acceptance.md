# Stage 4 — протокол испытаний

## 02.12.2026 — первый Windows-прогон SQL slice

Tested SHA e6180c45083e35879e68486a2225b498c604dc45. User-provided console log: local dependencies PASS; 42 passed in 5.72s; real isolated PostgreSQL17 migration 0001→0004 PASS, five Stage3 Asset cases passed in 2.74s, 10 deselected, container cleanup PASS, wrapper exit 0. **Stage4 PostgreSQL annotation test NOT RUN**: legacy runner default -k postgres_stage3 excluded the mandatory Stage4 node. Previous wrapper success marker is insufficient. Local worktree had staged deletion .run/Frontend.run.xml and untracked .run/Frontend (Vite).run.xml; no source-code changes were reported, but not a clean-tree acceptance.

Correction: explicit --stage4-annotations selects the required pytest node and requires a passing, non-skipped JUnit result. The SQL wrapper now requires both legacy PG and annotation gates; --postgres-only runs only the missing real PG scenario. Mock runner tests cover exact selection and reject skipped/missing/wrong/failure/error/malformed reports. Tests of this correction NOT RUN yet. No application code changed. Stage4 SQL partial evidence only; S3, filters, GUI, cross-operation races and query-budget gates remain open. TARGET/CI/CD Stage6.5.

## 02.12.2026 — mandatory real PostgreSQL gate PASS

Tested de4e5ee943d0e7d9d1e1abc7098879a075385e10, user Windows console: fix_portability PASS, dependencies PASS, exact PostgreSQL17 annotation parity/concurrent save collected 1, 1 passed in 1.57s, migration 0001→0004, JUnit gate accepted, disposable container stopped, exit 0. Combined with earlier local 42 and PG Asset 5 on e6180c4, initial SQL slice validated; cross-operation races, query budgets, and runner unit additions remain open. Worktree cleanliness not shown after portability repair. No TARGET/CI/CD.

## 4-C / 4-D — code update, NOT RUN

S3 journal/history and shared lock/recovery in 6964825; project-scoped current annotation filters, opt-in summary, SQLite/PG correlated EXISTS and S3 RAM summary integration, shared filter tests on three providers, exact real SILO annotation node with JUnit skip rejection, test_stage4_backend.cmd [--local]. Default Asset list omits annotation_summary; class matches latest only. New gate runs focused tests and both mandatory real-provider nodes, not full Stage3. New code and test runners NOT RUN. Remaining: physical TCP annotation journal faults, cross-domain concurrent unlink/archive/delete and corruption validation, query-budget/EXPLAIN and representative load, both embedded GUI and final regression. No claim of complete 4-C/4-D acceptance. S3 summary indexes store class IDs/digests per revision, not full historical geometry. TARGET/CI/CD unchanged.

## 02.12.2026 — backend parity slice PASS

Tested SHA e8309a66edc73cefade6f92f329ad3e75858dc40; user Windows log: 60 local passed in 5.84s; exact real PostgreSQL17 annotation parity/concurrency/filter node 1 passed in 1.82s, 0001→0004; exact disposable SILO annotation parity/concurrency/filter/restart node 1 passed in 2.10s; both JUnit gates and container cleanup PASS; wrapper exit 0. Negative 401/409/422 expected. Fake S3 pre/post phase faults covered by local suite, not physical TCP faults. Worktree reports staged .run/Frontend.run.xml deletion and untracked same path; not clean-tree acceptance. Restore index/worktree or review local config before final. Initial backend parity validated, not complete Stage4. TARGET/CI/CD remain 6.5.

React/PySide6 UI code introduced after backend PASS; no new GUI acceptance evidence yet. Tests and runner will be committed in the GUI gate package.

## 4-E / 4-F initial GUI implementation — CODE / NOT RUN

React and PySide6 permanent Annotations tab, Gallery shortcut (requires explicit selected project), first-frame display, labels and bbox pointer/numeric editing, set/history selection, dirty guard, save/conflict/explicit same-operation retry. Added native geometry/ownership/navigation tests and isolated Playwright/Qt E2E on three providers via scripts/test_stage4_gui.cmd [--local]. Existing runner default selections preserved; new --annotations modes check mandatory Playwright JUnit or native child evidence and exit. Actual Windows build, native and E2E NOT RUN. Initial E2E does not cover all 13 G categories; resize handle, uncertain write through GUI, historical rebase, archived reference refresh, filtering in Gallery itself, and native stability full gates still require Closeout. Backend PASS remains on e8309a6. No CI/CD or TARGET.

## 02.12.2026 — initial GUI gate PASS

Clean worktree at 06cdc3041114c9be5af28c22bc3ab302eebb3587. User Windows log: dependency PASS; TypeScript/Vite v6.4.6 build PASS (1590 modules, 1.02s); mandatory-result gate 5/5 in 0.04s; native geometry/ownership/navigation 5/5 in 0.075s. Real Chromium SQLite/PostgreSQL17/SILO: one mandatory case each, 1.7/1.8/1.8s (2.2s each including runner), JUnit accepted. Real native Qt SQLite/PostgreSQL17/SILO: 3/3 mandatory child markers, exit confirmed. GUI INITIAL 6/6 PASS, wrapper exit 0. SQLite temporary lock released on cleanup retry 2/12; Qt offscreen propagateSizeHints warning nonfatal. No TARGET/CI/CD. This is initial GUI acceptance only, not full Stage4.

Closeout packet: project-scoped class/state filters and summary directly in both galleries, clear on project scope change, refresh on return from annotation tab; both real E2E cases now assert gallery filtering. CODE / NOT RUN for new changes. Earlier GUI evidence remains at exact SHA above.

## Closeout packet 2 — CODE / NOT RUN

Shared cross-operation replay, independent-set and unlink/archive/kind/project-delete races on all three providers, historical restore; SQL actual 100-image fixture, 1/20/100 filtered page budget 3/4 SELECT and actual EXPLAIN on SQLite/PG; 4MiB/+1 JSON with declared and streamed bodies plus ASGI disconnect; fake corruption startup refusal; isolated physical backend→SILO TCP cuts at five annotation journal phases (PUT body prefix or DELETE pre-dispatch), audit exactly once and same operation retry, original SHA and fail-closed gates. Physical after-commit lost responses still not covered by this proxy (fake before/after faults previously PASS). scripts/test_stage4_closeout.cmd combines focused backend, six GUI groups, physical TCP, full Qt stability independently; not final Stage0–4 acceptance. All newly committed checks NOT RUN. Annotated 1000-Asset workload, remaining GUI scenarios, physical post-commit response losses, comprehensive security and final regression/audit remain open.

Closeout followup: explicit read-only reconciliation of uncertain save by operation_id, parent and canonical labels/objects in both GUIs; no implicit retry or automatic overwrite. React E2E sends real POST and discards response via Playwright; Qt E2E sends real HTTP then raises synthetic transport error at client boundary. Both confirm via history and restore historical content as a new revision. These are client-level lost-response tests, not physical post-commit S3 cuts. Gallery stale class-request guard corrected. Physical runner uses a bounded HTTP helper that preserves expected 503 status rather than success-only Stage3 request. CODE / NOT RUN.
