# Stage 3-I — параллельные 128 МиБ, согласованность и ресурсы

## Stage 3-I — next: физический SILO TCP fault и PostgreSQL SHA/link race (01.12.2026)

**Windows ACCEPTED SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` PASS: 2 разных × 128 МиБ одновременно на каждом SQLite/PG17/SILO, SHA/dedup/cleanup; 12 SQLite, 17 S3 contracts, 5 PG17, 6 SILO tests PASS, backend **344 passed / 22 skipped**; uvicorn peak RSS **729,46/651,16/426,47 МиБ**, wall **2,836/21,956/9,336 с**. Host 24 CPU, target 4 vCPU / 8 ГиБ / SSD **NOT CERTIFIED**.

**Next CODE COMMITTED / WINDOWS NOT RUN:** новый единый `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — фактический S3 TCP break в теле 128MiB PUT и GET, 503/restart/orphan/sha; PG17 одновременно 8 загрузок одного SHA (same/cross project), проверки количества BLOB/link/audit, 401, SQL injection-safe search, `EXPLAIN (ANALYZE, BUFFERS)` и SHA-index, без недоказанных claims об индексе на двух строках. **19 unit-tests**, ожидаемый backend **363 pass / 22 skip** (не измерено). На следующем SHA каждый PASS требует нового Windows-лога. Дальнейшее OPEN: target environment, S3 многотранзакционный intent/replay, расширенная security/concurrency матрица. Старые статусы ниже — historical SHA. `master`/GitHub Actions не менять. [Приёмочные критерии](stage3_i_s3_tcp_pg_race.md).

---

## Проверенная матрица Stage 3-I / 01.12.2026 — следующий шаг

**Windows SHA `bac3fe1736976480801b06a3eba51502286c0d08` — ACCEPTED:** SQLite contracts 12/12, S3 fake fault 17/17, PostgreSQL17 real 5/5 (+9 deselected), SILO real 6/6, parallel unit 7/7, simultaneous **2 × 128 МиБ** independent POST/GET по SQLite/PG17/SILO с SHA, двумя Asset/link, dedup и подтверждённой очисткой. Backend **344 passed / 22 skipped**; финал `STAGE 3-I EXTENDED INTEGRITY AND PARALLEL 128MIB MATRIX PASSED`. Пик uvicorn RSS: **729,46 / 651,16 / 426,47 МиБ**, время каждого цикла **2,836 / 21,956 / 9,336 с**. Предыдущие оценки `CODE / WINDOWS NOT RUN` ниже **исторические** для SHA до `bac3fe1`.

**Открыто / план:** физический TCP outage между backend и хранилищем SILO во время S3 PUT/GET 128MiB + recovery/orphan; PG17 transaction/concurrency/dedup/negative security/EXPLAIN, затем повтор с ограничением **4 vCPU / 8 ГиБ / SSD**. Host 24 CPU; контейнерные `docker stats` snapshot, не пик. Базовый 2×128МиБ gate повторять без причины не требуется. `master` и GitHub Actions не менять. [Детали и критерии](stage3_i_parallel_128.md).

---

**Обновлено:** 01.12.2026. **Ветка:** `stage3`. Контрольная точка предыдущей
Windows-приёмки: `518db73ce4722df5eda49b3ef9772105c8945048`.
Все новые скрипты этого документа: **CODE COMMITTED / WINDOWS NOT RUN**.
`master` не менять; GitHub Actions отключены.

## I-1 — принятые факты одного полного Windows-прогона

Команда `scripts/test_stage3_i_extended_matrix.cmd --full` завершилась
`STAGE 3-I EXTENDED FULL EXISTING NFR05 BOUNDARY MATRIX PASSED`.

| Проверка | Факт на SHA 518db73 | Решение |
| --- | --- | --- |
| Реальный HTTP cancellation / timeout | 23/23 | PASS |
| PySide6 (локально) | 48/48; Qt gallery 5/5 | PASS |
| PySide6 MainWindow SQLite / PostgreSQL17 / SILO | 3/3 | PASS |
| React Chromium E2E SQLite / PostgreSQL17 / SILO | 3/3 | PASS |
| Real TCP incomplete POST / lost reply / concurrent dedup / truncated GET / timeout / cancelled GET | 3 storage providers PASS | PASS |
| Backend regression | 334 passed, 22 skipped | PASS (пропуски не скрыты) |
| HTTP abort / concurrent GET | SQLite 16 МиБ, 8 GET clients, 6 client TCP close, SHA verified | PASS в объёме теста |
| SQLite/PG17/SILO — ровно 128 МиБ, +1 byte/413, SHA | 3/3 | PASS для **одиночного** boundary |
| PG17 atomic rollback | 5 real integration selected tests PASS | PASS в объёме тестов |
| Real SILO/S3 transport injection, restart/replay, integrity | 6 real MinIO integration PASS | PASS в объёме инъекций |
| Concurrent distinct 128 МиБ uploads/GET на каждом provider | Ранее не тестировалось | **OPEN → NEW CODE** |
| Целевой 4 vCPU / 8 ГиБ / SSD | Не ограничивался / не аттестовался | **OPEN** |
| Реальные S3 TCP outage во время 128 МиБ PUT/GET, orphan/replay under concurrent failures | Не покрыто boundary runner; сценарии SDK injection не эквивалентны TCP outage | **OPEN** |

### Измерения предыдущего прогона

Один файл 128 МиБ, действительный RGB TIFF, подтверждённый SHA
`c21d9549d5f8949cd7dca0f40f7a63f87fe3b8cef18b71da9f9ecd08a2a2281d`.

- SQLite: peak backend working set около **470.76 МиБ**; размер SQLite файла 128.38 МиБ.
- PostgreSQL17: peak backend working set **364.36 МиБ**; storage db около 141.11 МиБ.
- SILO/S3: peak backend working set **341.72 МиБ**; data dir около 128.22 МиБ.
- Системное измерение относится к Windows-процессу uvicorn; `docker stats` был разовым
  снимком текущего потребления, не историческим максимумом контейнера. CPU count 24
  логических процессора — **не** целевой 4-vCPU режим.

## I-2 / I-3 — новый пакет реализации

`scripts/run_stage3_i_parallel_nfr.py` и
`scripts/test_stage3_i_parallel_three_providers.cmd` добавляют:

1. Один **новый disposable** backend и хранилище для каждого provider (SQLite
   temp, PostgreSQL17 `docker run --rm`, SILO `docker run --rm` с новым bucket/prefix).
   Перед тестом требуется пустое хранилище. Нельзя запускать на рабочем профиле.
2. **Два разных** валидных TIFF по 128 МиБ каждый (`--full`). Генерация в чанках
   по 1 МиБ, отдельный SHA-256; не держим весь TIFF в памяти Python-клиента.
   Можно указать `--workers 3` или `--workers 4` при прямом запуске runner,
   но основной Windows gate фиксирует **2** для воспроизводимости.
3. `threading.Barrier` перед обоими POST: настоящая параллельная передача,
   а не последовательные 128 МиБ. У каждого ответа проверяются 201, новый
   Asset ID, новый link, точный SHA и размер. Суммарный каталог = 2 без phantom.
4. Два **одновременных** GET на оригиналы, каждый stream SHA и byte size;
   повтор одного POST после завершения проверяет dedup (HTTP 200, никаких
   новых Asset/link).
5. CPU и максимальный рабочий набор **именно uvicorn**, раздельный одноразовый
   Docker snapshot, wall time POST/GET. Отсутствие обязательных CPU/RSS на `--full`
   трактуется как FAIL. **Целевой 4 vCPU / 8 ГиБ / SSD не симулируется**.
6. Fail-closed: при невалидной Docker identity, непустом хранилище,
   несовпадении SHA/link, отказе воркера или неподтверждённой очистке PASS
   запрещён. JSON PASS печатается только после остановки backend/container и
   очистки собственной временной директории.

`scripts/test_stage3_i_integrity_parallel.cmd` выполняет **один крупный
Windows цикл**, но без повторного запуска уже принятого полного React/PySide6:

- SQLite SQL Asset contracts и negative/rollback;
- S3 Asset contracts (in-memory fault injection) и реальный SILO/MinIO
  с восстановлением;
- реальные PostgreSQL17 интеграционные проверки;
- новые parallel 128 МиБ на SQLite, PG17 и SILO;
- backend regression со всеми новыми guards.

Все новые тесты имеют статус **NOT RUN на Windows**. В backend добавлено
**10 unit guards** (7 для parallel runner, 3 для batch matrix), ориентир
backend regression **344 passed / 22 skipped** (не измерено).

## Один следующий Windows-прогон

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
git status --short

# Сначала новый крупный пакет (старые GUI не запускаются повторно)
.\scripts\test_stage3_i_integrity_parallel.cmd --full
if ($LASTEXITCODE -ne 0) { throw "Stage3-I integrity/parallel matrix FAILED" }
```

Режим без `--full` выполняет **2 × 4 МиБ** для каждого провайдера и не
считается NFR-05. Для получения метрик на конкретном провайдере можно
запустить `python -m scripts.run_stage3_i_parallel_nfr --provider postgres --full`
и задать `--report-json` с существующей директорией, но после общего успешного
прогона это необязательно.

Результат считать PASS только после получения трёх
`STAGE 3-I <provider> PARALLEL 128MIB NFR05 PASSED`, общего
`STAGE 3-I THREE-PROVIDER PARALLEL 128MIB SHA AND RESOURCE MATRIX PASSED`,
завершающего интеграционного маркера и полного backend regression на
одном и том же SHA. Если какой-либо runner FAIL, оставшиеся проверки имеют
статус NOT RUN, а ресурсные цифры не переносятся на другие провайдеры.

## Следующие открытые работы

После успешного I-2/I-3: разработать **реальные** mid-128MiB TCP outages
PUT/GET на SILO, restart/replay + orphan verification, негативную матрицу
конкурентного SQL race/de-dup/authorisation, EXPLAIN индексов. Затем
запустить одновременные transfer на изолированном лимитированном
**4 vCPU / 8 ГиБ / SSD** стенде с peak CPU/RSS/temp/handles и отчётом,
свести статус и зафиксировать финальную приёмку Stage 3-I.
