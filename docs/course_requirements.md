> **02.12.2026 — актуальное решение:** Stage 3 development-host regression **ACCEPTED 9/9** (tested SHA 10d7f5f), функциональная аттестация с открытыми замечаниями. По решению владельца TARGET перенесён в обязательный [предрелизный этап MVP](mvp_pre_release_plan.md) вместе с CI/CD; нормативные требования сохранены, TARGET NOT RUN. [Заключительный аудит и остаток работ](stage3_final_audit.md). Исторические статусы ниже относятся к своим SHA, а не к текущим задачам.

## Stage 3-I — next: физический SILO TCP fault и PostgreSQL SHA/link race (01.12.2026)

**Windows ACCEPTED SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` PASS: 2 разных × 128 МиБ одновременно на каждом SQLite/PG17/SILO, SHA/dedup/cleanup; 12 SQLite, 17 S3 contracts, 5 PG17, 6 SILO tests PASS, backend **344 passed / 22 skipped**; uvicorn peak RSS **729,46/651,16/426,47 МиБ**, wall **2,836/21,956/9,336 с**. Host 24 CPU, target 4 vCPU / 8 ГиБ / SSD **NOT CERTIFIED**.

**Next CODE COMMITTED / WINDOWS NOT RUN:** новый единый `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — фактический S3 TCP break в теле 128MiB PUT и GET, 503/restart/orphan/sha; PG17 одновременно 8 загрузок одного SHA (same/cross project), проверки количества BLOB/link/audit, 401, SQL injection-safe search, `EXPLAIN (ANALYZE, BUFFERS)` и SHA-index, без недоказанных claims об индексе на двух строках. **19 unit-tests**, ожидаемый backend **363 pass / 22 skip** (не измерено). На следующем SHA каждый PASS требует нового Windows-лога. Дальнейшее OPEN: target environment, S3 многотранзакционный intent/replay, расширенная security/concurrency матрица. Старые статусы ниже — historical SHA. `master`/GitHub Actions не менять. [Приёмочные критерии](stage3_i_s3_tcp_pg_race.md).

---

## Проверенная матрица Stage 3-I / 01.12.2026 — следующий шаг

**Windows SHA `bac3fe1736976480801b06a3eba51502286c0d08` — ACCEPTED:** SQLite contracts 12/12, S3 fake fault 17/17, PostgreSQL17 real 5/5 (+9 deselected), SILO real 6/6, parallel unit 7/7, simultaneous **2 × 128 МиБ** independent POST/GET по SQLite/PG17/SILO с SHA, двумя Asset/link, dedup и подтверждённой очисткой. Backend **344 passed / 22 skipped**; финал `STAGE 3-I EXTENDED INTEGRITY AND PARALLEL 128MIB MATRIX PASSED`. Пик uvicorn RSS: **729,46 / 651,16 / 426,47 МиБ**, время каждого цикла **2,836 / 21,956 / 9,336 с**. Предыдущие оценки `CODE / WINDOWS NOT RUN` ниже **исторические** для SHA до `bac3fe1`.

**Открыто / план:** физический TCP outage между backend и хранилищем SILO во время S3 PUT/GET 128MiB + recovery/orphan; PG17 transaction/concurrency/dedup/negative security/EXPLAIN, затем повтор с ограничением **4 vCPU / 8 ГиБ / SSD**. Host 24 CPU; контейнерные `docker stats` snapshot, не пик. Базовый 2×128МиБ gate повторять без причины не требуется. `master` и GitHub Actions не менять. [Детали и критерии](stage3_i_parallel_128.md).

---

## Stage3-I — статус 01.12.2026

Windows SHA `518db73`: полный функциональный+boundary тест **PASS** (PySide6 48, HTTP 23, E2E/real TCP SQLite PG17 SILO, backend 334 passed/22 skipped, 128MiB single ×3, PG rollback и SILO SDK fault/replay). Новый batch `test_stage3_i_integrity_parallel.cmd --full` добавляет одновременные 2×128MiB ×3 и 10 guards, **WINDOWS NOT RUN**; target 4vCPU/8GiB/SSD остаётся OPEN. 2.8-C dependency locks, 2.8-D CI (Actions отключены), 2.8-E LMS/public, 2.8-F CD отдельно. [План](stage3_i_parallel_128.md).

---

## Stage 3-I — подтверждённый GET FAIL и новый HTTP regression gate (01.12.2026)

На `9e240db` Docker READY; быстрый HTTP 14/15 с cancelled GET FAIL, PG17/SILO/Qt/React/backend/NFR NOT RUN. Новый `select` readiness/idle/total timeout и 23 HTTP-теста в коде, ожидаются 48 PySide6 и backend 334/22, **WINDOWS NOT RUN**. Самостоятельные учебные этапы 2.8-C locks, 2.8-D CI (Actions отключены), 2.8-E public/LMS и 2.8-F CD не закрываются. [План](stage3_i_batch_plan.md).

---

## Stage 3-I — последний Windows SHA `91139c2` (30.11.2026)

Docker Linux READY; TCP guards 11/11 PASS, три SQLite POST/concurrent dedup сценария PASS, **SQLite GET cancelled FAIL** при `--full` и `--local`. Дальнейшие PG17/SILO/Qt/React/backend/NFR на этом SHA не запускались. Новый исправляющий пакет `read1` + сигнал body read + 2 HTTP и 2 backend tests **WINDOWS NOT RUN**. Ожидаемые 40 PySide6 и 334 backend passed/22 skipped не подтверждены. Отдельные требования курса 2.8-C locks, 2.8-D CI (Actions отключены), 2.8-E public/LMS, 2.8-F CD остаются отдельно. [Текущий план](stage3_i_batch_plan.md).

---

## Stage 3-I — Windows Docker preflight BLOCKED, не тестовый FAIL (01.12.2026)

SHA `4835689`: `--full` остановился до испытаний. Новый независимый Python preflight, явный режим `--local` и 8 unit guards опубликованы, **Windows NOT RUN**. Предыдущий PG17 GET cancel FAIL на `014c8b7` OPEN; прогноз 38 PySide6 и 331 backend passed/22 skipped не приёмочный результат. Вопросы курса 2.8-C locks, 2.8-D CI (Actions отложены), 2.8-E public/LMS, 2.8-F CD остаются отдельно. [Пакетный план](stage3_i_batch_plan.md).

---

## Уточнение Stage 3-I, 01.12.2026: более крупная проверочная итерация

Новый watchdog для абсолютного дедлайна slow-drip добавлен к HTTP/1.0 socket fix; 4 дополнительные локальные HTTP-проверки, backend guard tests и общий `scripts/test_stage3_i_extended_matrix.cmd` готовы, **Windows NOT RUN после нового кода**. Ожидаются 38 desktop PySide6 и 323/22 backend, числа не являются приёмочным фактом. Выбирать ровно один режим `--full` или базовый; `--full` включает действующие 128MiB boundary tests, но не заменяет parallel 128MiB на 4vCPU/8GiB. [Батч-план](stage3_i_batch_plan.md).

---

## Дополнение к курсовому статусу, 01.12.2026 — Stage 3-I

Реальная Windows TCP-матрица `014c8b7`: SQLite PASS, PostgreSQL17 две POST-проверки PASS, отмена GET **FAIL**, SILO NOT RUN; backend 319 passed / 22 skipped. После этого в `stage3` сделан клиентский HTTP/1.0 fix и расширенные tests, **пока Windows NOT RUN**. Сводный Windows запуск `scripts/test_stage3_i_extended_matrix.cmd` и тяжёлый opt-in `--full` подготовлены. Завершение Stage3-I нельзя объявить до провайдерной матрицы и глубоких S3/SQL/concurrent NFR. Курс/Stage2.8-C lock, 2.8-D CI (Actions отложены), 2.8-E public/LMS, 2.8-F CD остаются отдельно. [План](stage3_i_batch_plan.md) · [фактический протокол](acceptance.md).

---

## Дополнение Stage 3-I от 01.12.2026 — реальный TCP fault (учебные обязательства не изменены)

Windows SHA `1d44ae3` подтвердил первый изолированный SQLite real TCP abort + loss-of-reply consistency gate: 4/4 guard, все сценарии PASS и backend **314 passed / 22 skipped**. PostgreSQL17/SILO provider-runner создан, 5 новых safety tests и общий Windows CMD добавлены, **текущий статус CODE / WINDOWS NOT RUN**. Следующие инженерные проверки 128MiB, S3 recovery, SQL concurrency/security и целевая ресурсная матрица остаются OPEN. Не переносить этот результат на 2.8-C dependency locks, 2.8-D CI (Actions отложены по решению владельца), 2.8-E public/LMS или 2.8-F CD. [План](stage3_transfer_cancellation.md) · [протокол](acceptance.md).

---

## Stage 3 дополнение (01.12.2026) — успешная локальная приёмка, новые fault gates

Подтверждённые Windows-тесты клиентской отмены/timeout на SHA `f859ac9`: PySide6 14 focused, 34 full desktop, PySide6 и React E2E по трём хранилищам, backend 310 pass / 22 skip. Добавлена изолированная проверка серверной согласованности при TCP abort / lost reply, **её код ещё NOT RUN на Windows**. Ни новый код, ни успешные Stage 3 UI проверки **не меняют учебный статус** 2.8-C dependency locks, 2.8-D CI (Actions отключены по решению владельца), 2.8-E public/LMS и 2.8-F CD. [План TCP/NFR](stage3_transfer_cancellation.md) · [лог приёмки](acceptance.md).

---

## Дополнение 01.12.2026 — Stage 3-I, без подмены требований курса

В отдельной ветке `stage3` опубликована новая клиентская функция отмены бинарных HTTP запросов (PySide6 socket shutdown, React AbortController), **Windows-регрессия нового кода ещё НЕ запускалась**. Принятая ранее React/PySide6 tri-provider E2E имеет только историческое доказательство на предыдущем SHA. Открытые учебные задачи **2.8-C dependency locks**, **2.8-D итоговый CI (GitHub Actions отложены по решению владельца)**, **2.8-E public Git/LMS** и **2.8-F CD/release** не закрываются вследствие появления новых Stage 3 функций. [План HTTP cancellation и NFR](stage3_transfer_cancellation.md); [фактические испытания](acceptance.md).

---

# Матрица соответствия итоговому заданию курса — Image Dataset Manager

**Редакция:** 29.11.2026 · **Репозиторий:** `master`. **Источник требований:** предоставленный файл «Задание на итоговый проект.md», разделы «Технические требования», «Сдача работы», «Критерии оценки». Это нормативный чек-лист; учебные лекции — методические примеры, не обязательная буквальная структура файлов.

**Доказательства:** исходная Windows-приёмка Stage 1 + Stage 2 выполнена на `c0884047` (включая 8 прямых тестов PostgreSQL). **Дополнительно 29.11.2026 после исправлений зависимостей в `master`** предоставлен новый журнал: `pip check` PASS, изолированные AnyIO 4.16.0/httpx2 2.16.2, отдельный backend 140/8, Stage 1/2 Compose 3/3, PySide6 20/20 и Playwright 9/9 в каждой матрице. Подзадача **2.8-A закрыта**. Новый журнал не повторяет 8 специализированных PostgreSQL-тестов; их подтверждение остаётся из предыдущего прогона. [Протокол](acceptance.md). GitHub Actions финальной версии не подтверждён; [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3) остаётся открытой.

**Статусы:** ✅ код+проверки; ◐ частично, не подтверждено end-to-end либо зависит от внешнего действия; ❌ отсутствует; ? требуется подтверждение владельца/преподавателя. Не принимать исторические записи ниже за состояние текущего `master`.

| № | Требование итогового задания | Фактический статус | Доказательство / актуальное действие |
|---|---|---|---|
| 1 | Backend Python, веб-фреймворк | ✅ | FastAPI, REST v1, React-клиент; `backend/app/main.py`, тесты реального API |
| 2а | Постоянная БД: PostgreSQL/MySQL или допустимое NoSQL; SQLite только dev/test | ✅ | PostgreSQL 17 эталон для демонстрации и CI; данные в Docker volume переживают перезапуски; SQLite локально, S3/SILO — дополнительный режим |
| 2б | NOT NULL / UNIQUE / FK / CHECK и прикладные инварианты | ✅ для Stage 2 | SQLAlchemy Core + миграции; реальные PostgreSQL проверки ограничений и rollback. Новые модели Stage 3 проверять отдельно |
| 2в | Исторические версионные миграции, чистый разворот одной командой, без squash | ✅ | `0001_initial` → `0002_stage2_catalog`, Alembic `upgrade head`; прямые тесты чистой PG и обновления заполненной `0001` |
| 2г | ≥2 действующих индекса помимо PK, обоснование в README | ✅ | `ix_projects_domain_active_created`, `ix_classes_project_active_code`; реальные запросы/EXPLAIN в тесте `test_postgres_catalog_indexes_and_explain`; README обновлён |
| 2д | Списки с пагинацией, без N+1 | ✅ **подтверждено локально на SQLite + PostgreSQL 17** | Инструментальный SQLAlchemy `before_cursor_execute`: размеры 1/20/100, лимиты 1/20/100, offset 0/20, stable tie-break, архив/soft-delete и поиск. Фактический неизменный бюджет **Domain 2 / Project 2 / Class 3 SQL**, SQLite **3/3 PASS**, PostgreSQL 17 **3/3 PASS** на изолированном контейнере. Проверен **репозиторный SQL-слой**, не нагрузочное время HTTP. |
| 2е | Атомарность многозаписных операций, описание исключений | ✅ для Stage 2 | SQL `engine.begin()` для записи+audit; S3 журнал/компенсация без заявления многодокументного ACID, необходимо сохранить объяснение в README |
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
| 8 | Публичный Git, `.gitignore`, без секретов даже в истории, ссылка LMS | ◐ | `.gitignore` и локальный аудит истории PASS (492 blob на `c088404`); публичность и публикация ссылки требуют действия владельца |
| 9 | Собственная тема согласована с преподавателем | ✅ **согласовано и подтверждено** | Собственная тема «Image Dataset Manager» («Менеджер датасетов изображений») согласована с преподавателем; 30.11.2026 владелец проекта явно подтвердил факт согласования. Требование закрыто; отдельный подтверждающий документ к этому репозиторию не прикладывался. |

**Интерпретация оценки:** 9/10 невозможно заявить до работающего зелёного CI; 10/10 дополнительно требует работающего CD. **Незакрытые 2.8-C/D/F и часть 2.8-E (публичный Git и LMS-ссылка) сохраняются при начале Stage 3; согласование собственной темы в 2.8-E выполнено и подтверждено.** [Подробный план Stage 3](stage3_implementation_plan.md) — отдельная функциональная работа. UI изображений, аннотации, экспорт YOLO и PySide6 не указаны в нормативном минимуме курса; они остаются обязательствами **нашего расширенного ТЗ**, а не условием балла сами по себе. Не выдавать оценку преподавателя до фактической сдачи.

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

## Исторические протоколы разработки этапа 2 (до слияния)

## Приёмка 2.6 (feature-ветка, 22.11.2026)

**Подэтап 2.6 — PySide6 CRUD: ACCEPTED (22.11.2026) в `feature/stage2-catalog-crud`.** Windows `scripts/test_stage2_catalog.cmd`: backend **105 passed / 8 skipped**, PySide6 unit+Qt **20/20**, временные SQLite/PostgreSQL 17/S3-SILO Compose **3/3 PASS**, React/Playwright **9/9** (по 3 теста для каждого провайдера), живые Qt диагностика **3/3** и предметный PySide6 CRUD **3/3**. Из GUI через QThread и общий REST API проверены создание и изменение Domain/Project/Class, `If-Match` и отказ `412` при устаревшей ревизии без перезаписи, отказ `409` при удалении Domain с зависимым Project, успешное удаление свободного Domain, архивирование Class, логическое удаление Project. Повторная безопасная seed-матрица (dry-run, 3/10/30 apply, повтор без дублей, аудит, конфликт и restart) **3/3 PASS**; S3 объект и каталог пережили пересоздание backend; временные Docker-контейнеры и volumes удалены, рабочие данные не затронуты. Коммит `2bfbff1`: [GitHub Actions — 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45031980072). **Решение:** принят только подэтап 2.6; весь этап 2 не закрыт до **2.7 (финальная приёмка и проверка PR)**. PR № 2 Draft, `master` не менялся.

Статусы учебной таблицы выше относятся к принятому `master`, поэтому приёмка в feature-ветке не означает завершение всей учебной работы или автоматически принятую оценку.

## Приёмка 2.5 (feature-ветка, 22.11.2026)

**Подэтап 2.5 — React CRUD: ACCEPTED (22.11.2026) в `feature/stage2-catalog-crud`.** По предоставленному Windows-журналу `scripts/test_stage2_seed.cmd`: **105 passed / 8 skipped** (backend), **12/12** тестов PySide6 (инфраструктура, не предметный CRUD), **3/3** Compose (SQLite, PostgreSQL 17, S3/SILO), **9/9** Playwright (3 на каждый профиль), **3/3** проверок живого PySide6 GUI к диагностике и повторная seed-матрица **3/3**. Playwright подтвердил создание Domain/Project/Class из React, редактирование и `If-Match` с отказом **412** при устаревшей ревизии, архивирование класса, мягкое удаление проекта, фильтрацию и серверную пагинацию на 21 проекте. Удаление Domain, связанного с Project, отклоняется с **409**. Тестовые Docker-контейнеры и volumes очищены. Кодовый коммит `c52d87a`: [GitHub Actions 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45026607179). React CRUD E2E разрешён только в одноразовой Docker-матрице, не на обычной пользовательской базе. **Весь этап 2 не завершён:** впереди **2.6 PySide6 CRUD** и **2.7 итоговая приёмка**; PR № 2 Draft, `master` не затронут.

## Приёмка 2.4 (feature-ветка, 22.11.2026)

**Этап 2.4 — ACCEPTED (22.11.2026), только в `feature/stage2-catalog-crud`.** Windows: `scripts/test_stage2_seed.cmd` — backend **105 passed / 8 skipped**, PySide6 unit **12/12**, SQLite/PostgreSQL 17/S3-SILO Compose **3/3 PASS**, React/Playwright **3/3**, живой PySide6 REST **3/3**. На каждом профиле: `dry-run` без записи, первый `apply` **3 Domain + 10 Project + 30 Class**, повторный `apply` **0 новых записей**, конфликт с чужой записью блокируется, неверный provider отклоняется, audit и сохранность после пересоздания backend подтверждены. Временные контейнеры/тома очищены, локальные базы не затронуты. GitHub Actions на коде `0e3b7b3` — [CI 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44961255471). Пропущенные локальные PostgreSQL-тесты запускаются в изолированном CI. **Следующие задачи:** 2.5 React CRUD, 2.6 PySide6 CRUD, 2.7 итоговая приёмка; весь этап 2 ещё не принят, PR № 2 остаётся Draft, `master` не изменён.

Сведения в таблице требований выше относятся к принятому `master`, поэтому принятие подэтапа в feature-ветке не означает автоматического выполнения всего учебного проекта.

## Приёмка 2.3 (feature-ветка, 21.11.2026)

REST CRUD `Domain / Project / Class` реализован для SQL и S3 через общие 15 маршрутов. Добавлены параметризованные проверки ошибок/валидации/ETag/фильтрации/пагинации/сортировки, OpenAPI и CORS (в т.ч. доступность `ETag` и `Location` для React). PostgreSQL-контракт запускается только в изолированном CI; живой предметный HTTP-сценарий добавлен во все три Compose-профиля. **ACCEPTED 21.11.2026:** Windows REST 4 passed / 1 skipped, backend 94 passed / 7 skipped, PySide6 12, SQLite/PostgreSQL/S3 Docker Compose 3/3, Playwright 3/3, S3 persistence PASS. [CI `751940e`: 4/4 Success](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44637940328), PostgreSQL REST 5 passed. Статус относится только к feature-ветке; `master` остаётся на принятом этапе 1.1. Ещё нужны seed, предметные React/PySide6 и итоговая приёмка этапа 2.

## Протокол этапа 2.2 (рабочая feature-ветка, 20.11.2026)

**ACCEPTED только автономный S3/SILO-каталог.** Windows: 13/13 S3-тестов, backend 89 passed / 6 skipped, 12 PySide6, три Docker Compose профиля и три Playwright PASS. Реальный SILO сохранил объект и Domain/Project/Class после пересоздания FastAPI; `PATCH`/ETag, пагинация и автономность SQL-независимого S3 подтверждены. CI `8e3c042` — [4/4 Success](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44558333836). Основные требования курса в таблице ниже продолжают оцениваться относительно принятой ветки `master` (`cbafa69`) и не становятся автоматически выполненными. Необходимы seed, React/PySide6 предметный CRUD и финальная приёмка этапа 2.

## Протокол этапа 2.1 (рабочая feature-ветка, 19.11.2026)

**ACCEPTED только подэтап SQL-хранилищ 2.1.** На PostgreSQL 17 выполнены пять обязательных бизнес-тестов: CRUD, ограничения, обновление заполненной схемы, конкурентные изменения и EXPLAIN/индексы. SQLite-контракты и REST-интеграция прошли локально; полная Windows-матрица (76 passed / 6 skipped, 12 PySide6, SQLite/PostgreSQL/S3 Compose, три Playwright) — PASS. GitHub Actions для `c37edd8` — 4/4 Success. Доказательства: [подробный план 2.1](stage2_implementation_plan.md), [CI](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/44537201288). Статусы общей учебной работы в матрице ниже/выше относятся к принятому `master` и **не превращаются в ✅** до слияния полного этапа 2.

## Обновление дорожной карты (19.11.2026)

- **Этап 1.1 закрыт:** [PR № 1](https://github.com/VorotilovRoman/Dataset_manager/pull/1) слит в `master` (`cbafa69`); все 4 GitHub Actions job — Success, Windows `48 passed, 1 skipped`, 12 PySide6, все три Compose-профиля PASS. Проверки миграции PostgreSQL, Ruff и известные паттерны секретов встроены в CI.
- **Этап 2, статус «В РАЗРАБОТКЕ»:** [stage2_implementation_plan.md](stage2_implementation_plan.md) — проверенный SQL-срез Domain/Project/Class (DTO, Alembic 0002, транзакционный репозиторий, REST и тесты). SQL/S3 REST-паритет 2.3 уже принят в feature-ветке; seed принят на изолированной Windows/CI матрице; React CRUD и его живые E2E приняты; предметный PySide6 CRUD принят по Windows+CI, а итоговая приёмка этапа 2 (2.7) ещё не проводилась; в `master` код этапа 2 пока не слит.
- **Этап 3:** изображения, байтовая идентичность, дедупликация и галерея; эти задачи не смешиваются с CRUD метаданных этапа 2.
- **Этап 3.5:** согласование темы подтверждено; публичный репозиторий после проверки истории на секреты и CD остаются отдельными условиями учебной сдачи.

## 1. Минимальный демонстрационный сценарий курса

1. Открыть React и подключиться к FastAPI по `API_TOKEN`.
2. Создать проект `POST /api/v1/projects` → **201 Created**, обязательные поля валидированы.
3. Получить `GET /api/v1/projects` с `limit=20&offset=0`, `items/total`, без N+1; открыть отдельный проект `GET /api/v1/projects/{id}`.
4. Изменить `PATCH /api/v1/projects/{id}` → 200 и увидеть сохранение после перезапуска backend/PostgreSQL.
5. Проверить ошибку повторного `slug` → 409 и неверных данных → 422.
6. Удалить `DELETE /api/v1/projects/{id}` → 204, проверить повторный GET → 404; сохранить журнал тестов.
7. Загрузить изображения, проверить SHA-256, исходные байты, создание связи с проектом и просмотр каталога с пагинацией.
8. Применить миграции к **чистой PostgreSQL**, выполнить seed, проверить индексы и ограничения.
9. Отправить push/PR → CI запускает линтер, schema bootstrap и backend/UI тесты; при release CD публикует версионированный артефакт (или выполняет деплой).

**Сейчас шаги 2–8 предметной области ещё не реализованы; не использовать этот список как описание текущих возможностей.**

## 2. База данных и два непервичных индекса

В SQL сейчас есть `Domain → Project`, `Project ↔ Asset` через `project_assets`, `Project → Class`, `Project → Dataset → DatasetVersion`, разметка через `AnnotationSet → AnnotationRevision`. Исходники и превью сохраняются в той же SQL-БД как LargeBinary; при S3-режиме в bucket. Рекомендуемый основной учебный backend — PostgreSQL из-за FK, транзакций и стандартных запросов каталога. В SQL ограничения целостности выполняются в БД, межобъектные правила — в сервисах и тестах. Для S3 нет общей транзакции и классических SQL-индексов: JSON-документы плюс восстановимый индекс и порядок публикации/компенсация; при сдаче достаточно подтверждать работу учебного сценария в PostgreSQL, S3 остаётся расширенной особенностью.

Индексы, **уже объявленные в `models.py`**, но ещё не используемые предметными GET-маршрутами:

| Индекс | Планируемый реальный запрос | Проверка после реализации |
|---|---|---|
| `ix_assets_created_at` | `GET /assets?sort=created_at&limit=20&offset=0` | `EXPLAIN` плана сортировки/пагинации |
| `ix_annotation_sets_project_asset` | `GET /projects/{project_id}/assets/{asset_id}/annotation-sets` | Поиск по `(project_id,asset_id)` |
| `ix_datasets_project` | `GET /projects/{id}/datasets` | Список по `project_id` |
| `ix_dataset_items_version_split` | `GET /dataset-versions/{id}` с фильтрацией `split` | Поиск в пределах версии |

До появления запросов не заявлять «индексы оптимизированы». Индексы могут дублироваться с `UNIQUE`; планировать ревизию только после измерений, не уничтожать рабочие данные.

## 3. CI/CD — критерий оценки 9 и 10

**CI (9):** по `push` и `pull_request`, включая PR в `master`: install requirements, `ruff check`, чистая миграция PostgreSQL (не SQLite вместо неё), API CRUD/ограничения/seed, React build/e2e, PySide6 smoke, профильные SQL/S3 проверки. Непрошедший обязательный шаг делает workflow красным.

**CD (10):** после успешного CI и изменения `master` без ручного запуска появляется версионированный релиз-артефакт GitHub Release либо приложение автоматически деплоится; если деплой — схема обновляется в этом процессе, если ZIP — команда миграции задокументирована для развёртывания. Не путать GitHub Actions artifacts/логи тестов с публикуемым релизом. Публичный CI-бейдж в README с указанием workflow.

## 4. Лекция по HTTP/REST — применяемые практики

Занятие 8 МТУСИ: стр. 7 — функции разделять по ответственности, импорт не должен запускать сервер/DB; стр. 9 — избегать циклических импортов; стр. 23 — действия в HTTP-методе, сущности в URL; стр. 24 — коды ответа 2xx/4xx/5xx; стр. 25–26 — `timeout`, проверка статусов, корректная JSON-сериализация и сессии; стр. 29 — FastAPI делает маршрутизацию/валидацию тела. Не копировать учебный `socket`/`http_parser.py` в production.

## 5. Признаки приёмки и источники

- **Код:** `backend/app/api/v1`, `backend/app/services`, `backend/app/storage/{sql,s3}`, `frontend/src`, `frontend_2/app`.
- **Миграции:** `backend/migrations/versions`, `backend/alembic.ini`.
- **Тесты:** `backend/tests`, `frontend/tests/e2e`, `frontend_2/tests`, `scripts/test_stage1_matrix.cmd`.
- **CI/CD:** `.github/workflows/*.yml`, GitHub → Actions/Releases.
- **Документация:** README, [ТЗ](TZ_Image_Dataset_Manager_v1.0.md), [roadmap](roadmap.md), [acceptance](acceptance.md), [database_setup](database_setup.md).

Результат каждого нового этапа должен подтверждаться коммитом, логом PASS, записью/чтением в реальной постоянной базе и демонстрацией в GUI — не просто описанием.
