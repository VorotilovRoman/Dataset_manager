# Image Dataset Manager — сводка и передача Stage 5

Актуально 03.12.2026. Рабочая ветка `stage5`. Репозиторий https://github.com/VorotilovRoman/Dataset_manager. Master `d4aec67013f6f8c773d64953c26c8c4ff4e33ee0` не изменялся при текущей проверке. Актуальный HEAD проверять через GitHub / git rev-parse; этот документ не содержит SHA собственного коммита.

## Текущее состояние

Stage 0–4 приняты в проверенном объёме (PR #2/#4/#5 merged). Stage 2: каталог Domain/Project/Class. Stage 3: оригиналы, превью, SHA-256/dedup, проектные связи, SQLite/PostgreSQL17/SILO-S3 и оба GUI. Stage 4: classification и BBox, immutable revisions, editor в обоих GUI, исторические snapshots, транзакции, аудит, реальные provider gates. TARGET/CI/CD не выполнены и перенесены на 6.5.

Stage 5 FR-030–036: backend 5-A–5-H реализован; приёмочные gates PASS на указанных SHA, точечный review fix после последнего gate ещё NOT RUN. 8 из 11 пакетов прошли свои исходные gates; весь Stage 5 не принят. Не суммировать перекрывающиеся регрессии.

| Пакет | Результат | Evidence |
|---|---|---|
| 5-A | Domain, split, validation primitives | 17 local PASS, точный SHA не предоставлен |
| 5-B | SQL catalog/CRUD, empty draft, migration 0005 | ceda2b3: 38 local + 1 PG17 |
| 5-C | S3 catalog parity, journal/recovery | 2c77255: 38 local + 1 SILO |
| 5-D | Draft item composition, pinned revision, manual split | 624c2dd: 39 local + 1 PG17 + 1 SILO |
| 5-E | Детерминированный split, seed/provenance, migration 0006 | c9d3622: 62 + 1 + 1 |
| 5-F | Read-only validate, policy, classes_snapshot | c20dd8b: 66 + 1 + 1 |
| 5-G | Publish atomically, immutable metadata, idempotent retry, next draft, migration 0007 | 8f2a95b: 77 + 1 + 1 |
| 5-H | Stats по pinned revisions, split/state/class и bytes, no blob reads | dded3d8: 80 + 1 + 1 = 82 PASS |
| Review fix | Structured 503 for malformed historical UUID; 4 new tests | 2ff1ee6: CODE / NOT RUN |
| 5-I | React — вкладка «Датасеты и версии» | OPEN |
| 5-J | PySide6 — аналогичная встроенная вкладка | OPEN |
| 5-K | Полная аттестация и PR | OPEN |

Последний фактический Windows gate: `dded3d89eae5c2a9f84cd73c46d83fdefda4274e`, clean tree, 80 in 11.12s, PG17 1 in 4.18s, SILO 1 in 12.65s; cleanup and STAGE5 STATISTICS THREE PROVIDERS GATE PASS. Негативные HTTP 401/409/422/503 ожидаемы. Исправление `2ff1ee611ff663835cdc06e635f32db19d9ab744` устраняет нештатный 500/422 для повреждённых сохранённых идентификаторов; новых результатов ещё нет.

## Немедленное продолжение

На Windows PowerShell из корня проекта:

```powershell
git switch stage5
git pull --ff-only origin stage5
git rev-parse HEAD
git status --short
.\scripts\test_stage5_statistics.cmd
```

Ожидается 84 local (80 + 4 новых случая), 1 PG17, 1 SILO; это прогноз, не результат. После фактического PASS обновить evidence; при ошибке исправить и повторить. Не повторять отдельно 5-B–G, поскольку они входят в gate.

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
