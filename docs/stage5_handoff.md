# Image Dataset Manager — сводка и передача Stage 5

Актуально 04.12.2026. Рабочая ветка `stage5`. Репозиторий https://github.com/VorotilovRoman/Dataset_manager. Master `d4aec67013f6f8c773d64953c26c8c4ff4e33ee0` не изменялся при текущей проверке. Актуальный HEAD проверять через GitHub / git rev-parse; этот документ не содержит SHA собственного коммита.

## Текущее состояние

Stage 0–4 приняты в проверенном объёме (PR #2/#4/#5 merged). Stage 2: каталог Domain/Project/Class. Stage 3: оригиналы, превью, SHA-256/dedup, проектные связи, SQLite/PostgreSQL17/SILO-S3 и оба GUI. Stage 4: classification и BBox, immutable revisions, editor в обоих GUI, исторические snapshots, транзакции, аудит, реальные provider gates. TARGET/CI/CD не выполнены и перенесены на 6.5.

Stage 5 FR-030–036: backend 5-A–5-H реализован; приёмочные gates PASS на указанных SHA, точечный review fix также принят по результатам повторного gate. 9 из 11 пакетов прошли свои исходные gates; весь Stage 5 не принят. Не суммировать перекрывающиеся регрессии.

| Пакет | Результат | Evidence |
|---|---|---|
| 5-A | Domain, split, validation primitives | 17 local PASS, точный SHA не предоставлен |
| 5-B | SQL catalog/CRUD, empty draft, migration 0005 | ceda2b3: 38 local + 1 PG17 |
| 5-C | S3 catalog parity, journal/recovery | 2c77255: 38 local + 1 SILO |
| 5-D | Draft item composition, pinned revision, manual split | 624c2dd: 39 local + 1 PG17 + 1 SILO |
| 5-E | Детерминированный split, seed/provenance, migration 0006 | c9d3622: 62 + 1 + 1 |
| 5-F | Read-only validate, policy, classes_snapshot | c20dd8b: 66 + 1 + 1 |
| 5-G | Publish atomically, immutable metadata, idempotent retry, next draft, migration 0007 | 8f2a95b: 77 + 1 + 1 |
| 5-H | Stats по pinned revisions, split/state/class и bytes, no blob reads | 0cda04d: 84 + 1 + 1 = 86 PASS |
| Review fix | Structured 503 for malformed historical UUID; 4 new tests | 0cda04d: PASS (4 additional cases) |
| 5-I | React — вкладка «Датасеты и версии» | ACCEPTED — extended 3/3 PASS on b3251b3 |
| 5-J | PySide6 — аналогичная встроенная вкладка | Initial CODE / NOT RUN |
| 5-K | Полная аттестация и PR | OPEN |

Последний фактический backend Windows gate: `0cda04da983ca8544fa190267751519353680677`, clean tree, 84 in 11.51s, PG17 1 in 4.01s, SILO 1 in 12.69s; cleanup and STAGE5 STATISTICS THREE PROVIDERS GATE PASS. 86/86. Review fix `2ff1ee611ff663835cdc06e635f32db19d9ab744` принят. Негативные HTTP 401/409/422/503 ожидаемы. Предыдущий gate 82/82 на dded3d8 сохранён в evidence.

## Немедленное продолжение

5-I React: extended gate 3/3 PASS on b3251b3. Next: 5-J initial code published; run `scripts/test_stage5_qt.cmd`. No isolated React/statistics rerun on unchanged code. Stage 5 not fully accepted.

## 5-I / 5-J — функциональные требования GUI

Изучить текущие React и PySide6, их API-клиенты, навигацию, Stage 4 editor/галерею, existing test infrastructure; не проектировать третий frontend или отдельный backend. Встроенная вкладка «Датасеты и версии»: выбор проекта, список/CRUD/архив datasets, версии и создание draft, пагинированный выбор изображений из галереи, выбор annotation set и конкретной исторической revision, явный null pin, удаление из состава (не физическое удаление), редактирование split, auto split с целочисленными процентами и signed 64-bit seed (строка на JS wire), отчёт validate errors/warnings, explicit allow_unannotated default false, подтверждение публикации и стабильный UUIDv4 operation_id на повторе, read-only published history, next draft, статистика/таблицы. CAS expected_revision, ETag, dirty guard, cancel, пагинация с проверкой revision, conflict и uncertain outcome reconcile, защита от stale async callbacks. Не заменять закреплённые ревизии на latest. Для published имена классов брать из classes_snapshot, для draft не скрывать конфликты исторических метаданных. Доменная логика только backend. Реализовать и протестировать оба GUI, затем 6 live provider/client combinations.

## 5-K — оставшиеся обязательные проверки

- D/R/M/G/F из [матрицы](stage5_test_matrix.md): полная трассировка требований с конкретным evidence, включая все шесть GUI/provider комбинаций; не выдавать частичное покрытие за полный PASS.
- Реальная нагрузка 1000 assets на каждом хранилище (текущий 1000-item test только domain), SQL SELECT budget/EXPLAIN, p95 <=2s на рабочем ПК, peak resource metrics, реальные предельные 10k items / 4 MiB request, S3 32 MiB before/after journal и масштабирование истории. Измерить также validation/publish (они читают pinned revisions). Если ёмкость S3 расходится с нормативом, устранить или явно согласовать границы; не ослаблять проверки.
- Физические TCP pre/post commit/lost response на реальном SILO; recovery/retry, corrupt documents. SQL rollback после фактических фаз publish, расширенная конкурентная матрица edit/publish/create/unlink/archive/delete; populated 0006→0007 upgrade, legacy refusal, исходные SHA и refs. Проверить защиту ссылок на будущий GC. Никаких заявлений о полном byte-level integrity без теста.
- Consolidated Windows runner с dependency checks, mandatory exact provider nodes/JUnit, cleanup, Stage 0–4 regression + Stage 5 focused + GUI E2E + security/audit/git diff --check. Привязать к чистому SHA и фактическим логам. TARGET/CI/CD сейчас не включать. После приёмки подготовить PR stage5→master, не сливать без владельца.

## После Stage 5

Stage 6 FR-040–046 / NFR-08: YOLO Detect ZIP + manifest, jobs, integrity/orphans, canonical migration SQL↔S3 и SQLite↔PG, backup/restore с проверкой. Stage 6.5: TARGET (4 logical CPU, 8 GiB, SSD), reproducible dependencies, CI/CD (Issue #3; только после разрешения), release regression, audit, public delivery. Stage 7–8 после MVP: Segment/OBB/COCO, ML. Возможная учебная точка 3.5 отдельно.

## Инварианты и документация

- Работать только в stage5; master не менять. Не запускать GitHub Actions. SQL и S3 независимы, общий API v1, React основной, PySide6 независимый frontend_2. Миграции только additive; 0001–0007 не переписывать.
- Один draft; version_id и revision CAS; unique asset per version; null pin unstarted, saved empty negative; history survives unlink/archive; no blob duplication; split SHA256 + largest remainder; manual replacement invalidates provenance; publish revalidates and freezes refs/snapshot/policy/digest; exact retry by operation_id; stats depend on pinned metadata.
- S3 single writer shared lock, journal/readiness fail closed, RAM index rebuilt on startup; stats intentionally no GET, live external tampering not detected on stats path. SQL stats uses grouped counts and coherent version lock, logical bytes not disk usage. No claim of complete corruption detection or production performance.
- Источники: [roadmap](roadmap.md), [implementation plan](stage5_implementation_plan.md), [test matrix](stage5_test_matrix.md), [API](api.md), [MVP gates](mvp_pre_release_plan.md), [Stage 4 acceptance](stage4_acceptance.md), [Stage 4 audit](stage4_final_audit.md), actual code/tests and normative TZ in repo. Earlier NOT RUN entries describe historical states. Each new commit update docs; do not mark unexecuted tests PASS.

## Stage 5-H review retest acceptance — 2026-12-03

Owner-supplied Windows log, clean HEAD `0cda04da983ca8544fa190267751519353680677`, `scripts/test_stage5_statistics.cmd`: 84 local passed in 11.51 s (including four added negative cases), mandatory real PostgreSQL 17 1 passed in 4.01 s, mandatory real SILO/S3 1 passed in 12.69 s. Dependency checks PASS, migrations through 0007, both disposable cleanup markers and STAGE5 STATISTICS THREE PROVIDERS GATE PASS. 86/86 PASS, no failures or skips reported. Review fix accepted; earlier NOT RUN is superseded. No further isolated retest needed on unchanged code. Next 5-I React, 5-J PySide6, 5-K full acceptance. Residual load, fault, migration, history capacity and GUI matrix remain open; TARGET/CI/CD not run.

## Stage 5-I — initial React implementation (2026-12-03)

CODE / NOT RUN. Embedded datasets workspace, project/catalog/archive, version selection and draft creation, paginated project asset selection, explicit historical pin/null, local composition and split changes, guarded save/cancel, revisioned reads with ETag and consistent item pagination, auto split with string seed, validation and explicit policy, confirmed publication with stable in-memory operation UUID and retry/reconcile, published read-only history, next draft, totals/split/class statistics. No backend or migration changes. Initial browser lifecycle test includes historical pin, dirty navigation, int64 seed, lost publish response and next draft. Run `scripts/test_stage5_react.cmd` (build plus isolated SQLite/PostgreSQL17/SILO; mandatory JUnit). `--local` build only. Remaining coverage: catalog edit/archive, pagination race, conflicting writes, explicit null and invalid report, detailed stats and full G01–G04, richer gallery preview/metadata and persisted uncertain operation across browser reload; not accepted. Stage 5-J/K remain open; TARGET/CI/CD deferred.

## Stage 5-I — first Windows E2E result and selector fix (2026-12-03)

Owner-provided log, clean SHA `5e13fc8db773b8c8e6baaf6ee70db87ba9ac04d7`: dependency checks and TypeScript/Vite build PASS; three isolated provider startups and API proxies verified. React E2E FAIL 0/3: every run reached the save-composition step and then timed out on `getByLabel('Версия', { exact: true }).inputValue()` (120 s per provider). Publication and later steps NOT RUN. Static diagnosis: implicit wrapping label contains select option texts; add explicit accessible names to all five dataset selectors, verify version combobox by exact accessible role/name, assert UUID before REST requests, limit individual locator actions to 10 s. No assertions removed, backend and migrations untouched. Fix CODE / NOT RUN; repeat `scripts/test_stage5_react.cmd`. Prior 5-H acceptance remains valid. Stage 5-I acceptance and remaining G01–G04 coverage open.

## Stage 5-I — initial gate PASS / extended React packet (2026-12-04)

Owner Windows log, clean SHA `543b4f49f17c05319cfcc539e5dc5c2901bef108`, `scripts/test_stage5_react.cmd`: dependencies PASS, TypeScript/Vite production build PASS (5.61 s), SQLite Chromium 1 PASS (test 7.3 s, total 9.7 s; temporary backend/Vite stopped), PostgreSQL17 Chromium 1 PASS (7.3/8.9 s), real SILO/S3 Chromium 1 PASS (6.0/7.7 s); final STAGE 5 REACT INITIAL 3/3 PROVIDER GROUPS PASS, no failures/skips reported. Selector fix accepted and initial lifecycle PASS: historical pin, dirty navigation, signed int64 upper boundary, publication after lost response reconciliation, immutable history and next draft. Not full G01–G04 acceptance.

Extended React packet CODE / NOT RUN: shared authenticated thumbnail (abort/object URL cleanup), gallery applied search separate from input and zero-count display, explicit null selection (no accidental clear), coherent dataset/version/item/stats reads and parent revision recheck before committing UI state, revision/ETag conflicts block writes until refresh, archive retains selected history, validation split counts. Same mandatory browser node now additionally exercises metadata update, 21-image actual gallery pagination, cancelled delayed read, explicit null and policy blocking/opt-in, class/BBox/byte statistics, real competing CAS write, real provider pagination race with page size forced to one by browser interception, local removal cancel and persisted exclusion without asset deletion, exact publish retry after dropped response, historical class rename, archive/history and project switch. `scripts/test_stage5_react.cmd` remains the consolidated entry point; no repeated isolated 5-H gate. No backend/migration/CI changes. Browser-reload persistence of pending publication UUID remains out of scope of this packet (only same-page retry, after reload inspect server state); real restart and all six GUI/provider combinations, remaining fault/load/security gates at 5-J/K. Stage 5-I extended gate and full Stage 5 remain NOT RUN / not accepted.

## Stage 5-I — extended Windows run / asynchronous archive filter test fix (2026-12-04)

Owner-supplied Windows log: clean HEAD `421b995adfb4240f4f5904ccd46077ee7e5ce89e`; `scripts/test_stage5_react.cmd`: dependency checks and TypeScript/Vite build PASS (5.36 s); all three isolated Chromium nodes reached line 346 and failed on `locator.check` for the controlled archive filter (SQLite 23.0 s, PG17 27.1 s, real SILO/S3 25.4 s). Final marker FAIL, failed provider groups=3. Earlier assertions in the expanded lifecycle completed on all three, including historical pins, explicit null/policy, actual gallery pagination and cancellation, competing CAS, mixed-revision pages, exact publish retry, stats, archive and initial project switch; the complete mandatory node remains FAIL, final archive-filter/re-entry assertions not reached. Diagnosis from React source: checked state commits only after async REST load; Playwright check() requires immediate checked state. Test-only fix: click and wait for checked state and enabled controls; explicitly wait for committed project selection; assert archived dataset hidden with filter off, visible with filter on, isolated across projects, and readable after return. No sleep, assertion removal, production/backend/schema/CI changes. Fix NOT RUN; rerun `scripts/test_stage5_react.cmd` once. Initial gate 3/3 PASS on 543b4f4 and 5-H evidence remain valid; full 5-I acceptance open.

## Stage 5-I — extended React gate acceptance (2026-12-04)

Owner Windows clean SHA `b3251b39d742cb71d7419ca1cecc14615834ebd2`, `scripts/test_stage5_react.cmd`: dependencies and TypeScript/Vite build PASS (5.16 s); mandatory SQLite Chromium 1 PASS (20.0 s, total 24.0 s), PostgreSQL17 1 PASS (27.9/31.6 s), real SILO/S3 1 PASS (25.4/29.2 s); SQLite temporary file lock released on cleanup attempt 2, all three final provider markers and STAGE 5 REACT INITIAL 3/3 PROVIDER GROUPS PASS. No failures/skips reported. Extended lifecycle accepted in implemented scope; earlier FAIL superseded. G01–G03 React evidence and three G04 combinations covered by this node, not full six-client/provider matrix or real restart/fault/load coverage. Same-page publish replay/reconciliation only; browser reload requires inspecting durable server state. 5-I accepted in tested scope; next 5-J PySide6, then 5-K. No isolated React or 5-H rerun needed on unchanged code before final regression.

## Stage 5-J — initial native PySide6 implementation (2026-12-04)

CODE / NOT RUN. New embedded `DatasetPage` (MainWindow index 5), provider-neutral `frontend_2/app/api/datasets.py`, additive optional ETag check in existing HTTP client, bounded revision-consistent pagination and coherent parent/version/items/stats reads. Project/catalog/archive, paginated authenticated thumbnail gallery, local composition and explicit historical/null pin, manual/automatic split (int64 seed string), server validate and policy, confirmation, stable in-memory publish command and replay/GET reconciliation, immutable published/archived history, next draft, statistics using historical snapshot, dirty navigation/disconnect/close guards. Existing MainWindow workers deliver GUI-thread callbacks; cancellation is cooperative between requests and suppresses late result after in-flight urllib response/timeout, not physical socket interruption. New mandatory local unittest file (7 test methods including ETag, page revisions, cancel, serialization, tab/dirty guard, callback lifecycle, uncertain write) and isolated native lifecycle on SQLite/PG17/SILO via `scripts/test_stage5_qt.cmd`; runner checks provider-specific marker and cleanup. No backend/schema or Actions changes. Remaining: execute gate on clean Windows SHA, static/coverage follow-up, live mixed-revision and cancellation checks (currently local), explicit GET publish reconciliation, provider restart/full G04, pending UUID persistence across process exit (both clients require server inspection), then 5-K full regression. 5-I extended gate accepted on b3251b3; no isolated React/5-H retest required now.
