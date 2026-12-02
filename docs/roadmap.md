# Дорожная карта Image Dataset Manager

> **Актуально 02.12.2026:** Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — все три заключительные группы испытаний PASS (full 3/3, audit 5/5, residual 3/3); рекомендован к приёмке в реализованном функциональном объёме на рабочем ПК, утверждение владельцем и merge ещё не выполнены. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/roadmap.md).

| Рубеж | Состояние |
|---|---|
| Stage 0–1.1 | ACCEPTED — проектирование, инфраструктура, миграции |
| Stage 2.0–2.7 | ACCEPTED, MERGED PR #2 — Domain/Project/Class, seed, оба GUI |
| Stage 2.8-A/B, E (тема) | CLOSED — среда, N+1, согласование темы |
| Stage 3 + Closeout | ACCEPTED на рабочем ПК, MERGED PR #4 |
| Stage 4 | READY FOR OWNER ACCEPTANCE — full 3/3, audit 5/5, residual 3/3 |
| Stage 5 | PLANNED — датасеты, split, версии и публикация |
| Stage 6 | PLANNED — YOLO, jobs, целостность, миграция, backup/restore |
| Stage 6.5 | REQUIRED / OPEN — TARGET, CI/CD, воспроизводимость, публичная поставка |
| Stage 7–8 | После MVP — дополнительные форматы, ML |

## Только незавершённые задачи

| Этап | Содержание | Критерий |
|---|---|---|
| 4 | Заключительный аудит FR-020–025, FR-014 | Утвердить документированные границы приёмки и PR; [аудит](stage4_final_audit.md) |
| 5 | FR-030–036 | CRUD датасетов, draft/split, deterministic seed, pinned revisions/classes_snapshot, immutable published version, stats |
| 6 | FR-040–046, NFR-08 | YOLO Detect ZIP + manifest, integrity/orphan jobs, SQL↔S3 и SQLite↔PG, проверенный restore |
| 6.5 | TARGET NFR-04/05; 2.8-C/D/E/F | R1–R6 [предрелизного плана](mvp_pre_release_plan.md), PASS на release SHA |
| 7/8 | Segment/OBB/COCO и ML | После MVP |

Stage 3.5 — возможная более ранняя учебная сдача: применимые R2/R3/R4/R6 выполнить раньше при необходимости. Не считать локальный PASS подтверждением CI/CD. Согласование темы закрыто.

## Правила
Рабочая ветка от принятого master. stage4 создана от f35746ed4efc965c013a22035f121eb29989d331; до начала реализации синхронизировать документацию master. Сохранять независимые SQL/S3, общий API v1, два GUI; миграции только 0004+ без правки 0001–0003. Тесты и документацию добавлять вместе с кодом, фиксировать SHA, фактический результат и cleanup. Skipped/NOT RUN не PASS. Не повторять полную нагрузку без причины. Завершённые планы: [Stage 1](stage1_status.md), [Stage 2](stage2_implementation_plan.md), [Stage 3](stage3_implementation_plan.md).

Stage 4: подготовлены [технический план](stage4_implementation_plan.md) и [матрица испытаний](stage4_test_matrix.md). Статус PLAN / NOT IMPLEMENTED; следующий шаг — 4-A/B/D согласно плану после проверки проектных решений.

Stage 4 packet 1: SQL slice CODE / NOT RUN (3583043 + tests). S3, filters and embedded Annotations tabs remain planned. [Current plan](stage4_implementation_plan.md).

Stage 4 packet 1: local SQL/domain gate 42/42 PASS and legacy PostgreSQL Asset regression 5/5 PASS at e6180c4. Mandatory PG annotation test deselected; explicit gate corrected, rerun pending. No full SQL acceptance yet.

## 4-C / 4-D — code update, NOT RUN

S3 journal/history and shared lock/recovery in 6964825; project-scoped current annotation filters, opt-in summary, SQLite/PG correlated EXISTS and S3 RAM summary integration, shared filter tests on three providers, exact real SILO annotation node with JUnit skip rejection, test_stage4_backend.cmd [--local]. Default Asset list omits annotation_summary; class matches latest only. New gate runs focused tests and both mandatory real-provider nodes, not full Stage3. New code and test runners NOT RUN. Remaining: physical TCP annotation journal faults, cross-domain concurrent unlink/archive/delete and corruption validation, query-budget/EXPLAIN and representative load, both embedded GUI and final regression. No claim of complete 4-C/4-D acceptance. S3 summary indexes store class IDs/digests per revision, not full historical geometry. TARGET/CI/CD unchanged.

## 02.12.2026 — backend parity slice PASS

Tested SHA e8309a66edc73cefade6f92f329ad3e75858dc40; user Windows log: 60 local passed in 5.84s; exact real PostgreSQL17 annotation parity/concurrency/filter node 1 passed in 1.82s, 0001→0004; exact disposable SILO annotation parity/concurrency/filter/restart node 1 passed in 2.10s; both JUnit gates and container cleanup PASS; wrapper exit 0. Negative 401/409/422 expected. Fake S3 pre/post phase faults covered by local suite, not physical TCP faults. Worktree reports staged .run/Frontend.run.xml deletion and untracked same path; not clean-tree acceptance. Restore index/worktree or review local config before final. Initial backend parity validated, not complete Stage4. TARGET/CI/CD remain 6.5.

Stage 4 as of 02.12.2026: initial backend parity PASS at e8309a6; React and PySide6 embedded editor initial implementation and E2E code committed, NOT RUN. Next: initial GUI gate then close remaining Stage 4 matrix, audit/PR. Stage 5 not started; Stage 6.5 unchanged.

## 02.12.2026 — initial GUI gate PASS

Clean worktree at 06cdc3041114c9be5af28c22bc3ab302eebb3587. User Windows log: dependency PASS; TypeScript/Vite v6.4.6 build PASS (1590 modules, 1.02s); mandatory-result gate 5/5 in 0.04s; native geometry/ownership/navigation 5/5 in 0.075s. Real Chromium SQLite/PostgreSQL17/SILO: one mandatory case each, 1.7/1.8/1.8s (2.2s each including runner), JUnit accepted. Real native Qt SQLite/PostgreSQL17/SILO: 3/3 mandatory child markers, exit confirmed. GUI INITIAL 6/6 PASS, wrapper exit 0. SQLite temporary lock released on cleanup retry 2/12; Qt offscreen propagateSizeHints warning nonfatal. No TARGET/CI/CD. This is initial GUI acceptance only, not full Stage4.

Closeout packet: project-scoped class/state filters and summary directly in both galleries, clear on project scope change, refresh on return from annotation tab; both real E2E cases now assert gallery filtering. CODE / NOT RUN for new changes. Earlier GUI evidence remains at exact SHA above.

Stage 4 update 02.12.2026: full development-host regression 3/3 and additional audit 5/5 PASS, 486 backend tests, 6/6 expanded GUI groups. Current evidence and remaining direct subcases: [Stage 4 final audit](stage4_final_audit.md). Not merged or formally accepted yet.

Stage 4: residual 3/3 PASS на c8c5c03; все предусмотренные заключительные gates завершены. Следующий шаг — решение владельца и PR в master; Stage 5 ещё не начат. [Итоговый аудит](stage4_final_audit.md).
