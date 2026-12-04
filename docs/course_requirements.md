# Матрица соответствия итоговому заданию курса — Image Dataset Manager

**Актуализация:** 04.12.2026 · **Репозиторий:** `master`. **Источник требований:** предоставленный файл «Задание на итоговый проект.md», разделы «Технические требования», «Сдача работы», «Критерии оценки». Это нормативный чек-лист; учебные лекции — методические примеры, не обязательная буквальная структура файлов.

**Доказательства:** исходная Windows-приёмка Stage 1 + Stage 2 выполнена на `c0884047` (включая 8 прямых тестов PostgreSQL). **Дополнительно 29.11.2026 после исправлений зависимостей в `master`** предоставлен новый журнал: `pip check` PASS, изолированные AnyIO 4.16.0/httpx2 2.16.2, отдельный backend 140/8, Stage 1/2 Compose 3/3, PySide6 20/20 и Playwright 9/9 в каждой матрице. Подзадача **2.8-A закрыта**. Новый журнал не повторяет 8 специализированных PostgreSQL-тестов; их подтверждение остаётся из предыдущего прогона. [Протокол](acceptance.md). GitHub Actions финальной версии не подтверждён; [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3) остаётся открытой.

**Статусы:** ✅ код+проверки; ◐ частично, не подтверждено end-to-end либо зависит от внешнего действия; ❌ отсутствует; ? требуется подтверждение владельца/преподавателя. Не принимать исторические записи ниже за состояние текущего `master`.

| № | Требование итогового задания | Фактический статус | Доказательство / актуальное действие |
|---|---|---|---|
| 1 | Backend Python, веб-фреймворк | ✅ | FastAPI, REST v1, React-клиент; `backend/app/main.py`, тесты реального API |
| 2а | Постоянная БД: PostgreSQL/MySQL или допустимое NoSQL; SQLite только dev/test | ✅ | PostgreSQL 17 эталон для демонстрации и CI; данные в Docker volume переживают перезапуски; SQLite локально, S3/SILO — дополнительный режим |
| 2б | NOT NULL / UNIQUE / FK / CHECK и прикладные инварианты | ✅ в испытанном объёме Stage 0–3 | SQLAlchemy Core + миграции; реальные PostgreSQL проверки ограничений и rollback. Asset integrity/rollback/PG concurrency проверены в Closeout |
| 2в | Исторические версионные миграции, чистый разворот одной командой, без squash | ✅ | `0001_initial` → `0002_stage2_catalog` → `0003_asset_search`, Alembic `upgrade head`; прямые тесты чистой PG и обновления заполненной `0001` |
| 2г | ≥2 действующих индекса помимо PK, обоснование в README | ✅ | `ix_projects_domain_active_created`, `ix_classes_project_active_code`; реальные запросы/EXPLAIN в тесте `test_postgres_catalog_indexes_and_explain`; README обновлён |
| 2д | Списки с пагинацией, без N+1 | ✅ **подтверждено локально на SQLite + PostgreSQL 17** | Инструментальный SQLAlchemy `before_cursor_execute`: размеры 1/20/100, лимиты 1/20/100, offset 0/20, stable tie-break, архив/soft-delete и поиск. Фактический неизменный бюджет **Domain 2 / Project 2 / Class 3 SQL**, SQLite **3/3 PASS**, PostgreSQL 17 **3/3 PASS** на изолированном контейнере. Проверен **репозиторный SQL-слой**, не нагрузочное время HTTP. |
| 2е | Атомарность многозаписных операций, описание исключений | ✅ в испытанном объёме Stage 0–3 | SQL `engine.begin()` для записи+audit; S3 журнал/компенсация без заявления многодокументного ACID, необходимо сохранить объяснение в README |
| 2ж | Seed script/command | ✅ | CLI dry-run/apply 3/10/30, идемпотентность, audit, 3/3 живых профиля |
| 2з | README «Хранилище и модель данных» (5–10 строк), целостность и NoSQL | ✅ | 10 кратких пунктов о связях, PostgreSQL/S3 и ограничениях; активные индексы описаны |
| 3 | REST GET / POST / PATCH(или PUT) / DELETE, JSON, HTTP status | ✅ | 15 маршрутов Domain/Project/Class; 200/201/204/401/404/409/412/422/428 |
| 4 | Зависимости с указанием версий | ✅ с риском воспроизводимости | `backend/requirements*.txt`, `frontend_2/requirements.txt`, `frontend/package.json`; диапазоны версий. **P1:** lock/constraints для точного воспроизводимого CI |
| 5 | Секреты только окружение и `.env.example` | ✅ | `pydantic-settings`, `.env.example`, локальные профили исключены из Git; проверять всю историю перед публичным доступом |
| 6 | Разделение на модули и понятные имена | ✅ | Domain/Services/Storage/REST отдельно; React и PySide6 независимы, делят HTTP API |
| 7а | CI на каждом push/PR: dependencies, lint, чистая **производственная** БД, tests | ◐ / **обязательный P0** | `.github/workflows/stage1.yml` содержит шаги, но **итоговый успешный прогон на master не подтверждён**; восстановление [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3) |
| 7б | Автоматический CD для 10/10 | ❌ / **P0 перед сдачей на 10** | Создать workflow публикации версионированного GitHub Release ZIP или деплоя после CI; документировать миграции после установки/деплоя |
| 7в | CI secrets в защищённом хранилище | ◐ | Секреты в исходниках не хранить; для CD использовать GitHub Secrets/ограниченные permissions; проверить перед запуском |
| 7г | Бейдж CI и описание пайплайна в README | ✅ | Бейдж и workflow описание есть; не выдавать исторический CI за успех текущего SHA |
| 8 | Публичный Git, `.gitignore`, без секретов даже в истории, ссылка LMS | ◐ | `.gitignore` и локальный аудит PASS (1512 text blobs Closeout; не исчерпывающий); публичность и публикация ссылки требуют действия владельца |
| 9 | Собственная тема согласована с преподавателем | ✅ **согласовано и подтверждено** | Собственная тема «Image Dataset Manager» («Менеджер датасетов изображений») согласована с преподавателем; 30.11.2026 владелец проекта явно подтвердил факт согласования. Требование закрыто; отдельный подтверждающий документ к этому репозиторию не прикладывался. |

**Интерпретация оценки:** 9/10 невозможно заявить до работающего зелёного CI; 10/10 дополнительно требует работающего CD. **Незакрытые 2.8-C/D/F и часть 2.8-E (публичный Git и LMS-ссылка) перенесены в Stage 6.5 (или раньше для учебной сдачи); согласование собственной темы в 2.8-E выполнено и подтверждено.** [Подробный план Stage 3](stage3_implementation_plan.md) — завершённая функциональная работа. UI изображений, аннотации, экспорт YOLO и PySide6 не указаны в нормативном минимуме курса; они остаются обязательствами **нашего расширенного ТЗ**, а не условием балла сами по себе. Не выдавать оценку преподавателя до фактической сдачи.

## Текущие изменения к уже реализованным этапам (2.8, обязательные; CI/CD консолидированы в MVP pre-release)

- [x] Обновить формальную матрицу требований и связать 2+ **работающих** индекса с реальными SQL-запросами и EXPLAIN (это изменение документации).
- [x] Добавить в `master` `scripts/fix_test_dependencies.cmd` и `scripts/check_test_dependencies.py`: AnyIO ≥4.15 и httpx2 ≥2 **именно внутри `.venv`**, защита от пользовательского site-packages; добавить preflight к основным тестам.
- [x] **2.8-A закрыт по Windows:** полный `fix_test_dependencies.cmd` → `pip check` PASS → `DEPENDENCIES PASS` → отдельный backend 140/8 → Stage 1 FULL MATRIX PASS → Stage 2 FULL MATRIX PASS. Журнал 29.11.2026 после `59a8548`, подробности в [acceptance.md](acceptance.md).
- [x] **2.8-B — CLOSED / ACCEPTED (Windows, 29.11.2026).** Инструментальный счётчик SQLAlchemy `before_cursor_execute` для Domain/Project/Class подтвердил неизменные **2/2/3 SQL statements** на 1/20/100 записях. SQLite `test_sql_catalog_query_budget.py`: **3 passed**; PostgreSQL `test_postgres_stage2_catalog.py -k pagination_uses_bounded_queries`: **3 passed / 6 deselected**, реальная одноразовая PG 17. Backend с новыми тестами: **143 passed / 11 skipped**. Результаты и ограничения в [acceptance.md](acceptance.md); оставшиеся шесть тестов PG-файла этим выборочным запуском не переоценивались.
- [ ] При необходимости усилить автоматические тесты схемы/ограничений текущих объектов, не меняя принятых миграций.
- [ ] Сформировать проверяемую политику lock/constraints для Python/Node CI; проверить воспроизводимость на новом окружении.
- [ ] Восстановить и подтвердить GitHub Actions на итоговом master (Issue № 3; отложено владельцем — не отмечать PASS заранее).
- [x] **2.8-E / согласование темы:** собственная тема Image Dataset Manager согласована с преподавателем; подтверждено владельцем проекта 30.11.2026.
- [ ] **2.8-E / публикация для сдачи:** после аудита истории открыть публичный Git и предоставить LMS-ссылку; эти внешние действия выполняет владелец проекта отдельно.
- [ ] Реализовать CD release/deploy для цели 10/10, с гарантией воспроизводимой схемы PostgreSQL.

## Связь с материалами лекций

Точная сравнительная карта: [lecture_alignment.md](lecture_alignment.md). Лекция 7 обосновывает полиморфизм хранилищ и композицию, лекция 8 — модульность и REST, лекция о SQL — Core/ORM, транзакции, ограничения, предотвращение N+1 и последовательность Alembic. **Не переписывать SQLAlchemy Core на ORM, FastAPI на `http.server`, React на учебный CLI или автономное S3 на JSON-файл только ради внешнего сходства с примерами.**

---



Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — все три заключительные группы испытаний PASS (full 3/3, audit 5/5, residual 3/3); рекомендован к приёмке в реализованном функциональном объёме на рабочем ПК, утверждение владельцем и merge ещё не выполнены.

Открытые gates: [Stage 6.5](mvp_pre_release_plan.md). [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/course_requirements.md).
## Stage 4 supplement (branch stage4, 02.12.2026)

Current branch evidence, not a master release: full 3/3 at 9f19788; additional 5/5 at 20754e2. Python/FastAPI, PostgreSQL17, SQLite dev and optional SILO, API DTO/repository boundaries preserved. Migration chain now includes additive 0004_annotation_revisions, populated PostgreSQL upgrade and unsupported legacy refusal verified; schema and old records remain unchanged after rejection. Class/set indexes and 3/4 SELECT budget demonstrate pagination/no N+1 for current annotations filters. SQL append+CAS+audit transaction and S3 durable intent/replay tested in stated scope; S3 single-process writer only, no distributed ACID claim. Existing CLI seed 0004 compatibility and three-provider full seed matrix PASS. Additional 486 backend pass /24 conditional skips and 6/6 native/browser provider groups. See [Stage 4 audit](stage4_final_audit.md) and [acceptance](stage4_acceptance.md). This strengthens rows 2b–2ж/3/6; remaining precise Stage4 evidence tracked separately. CI on push/PR, CD, exact reproducibility, target machine, public repo/LMS and final backup/restore remain open; no course grade claim.

Residual gate 3/3 at c8c5c03 confirms SQL atomic rollback on SQLite/PG and real S3 corruption/recovery, six GUI cases with historical snapshots and device scale. Ready for owner acceptance on stage4; not a master release or course-grade claim. [Final audit](stage4_final_audit.md).


Stage5 14/14 и PR #6 merged; [приёмка](stage5_acceptance.md). Учебные обязательства CI/CD, публичной поставки и воспроизводимости не считаются выполненными. Stage6 functional MVP planned; Stage6.5 mandatory.

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.
