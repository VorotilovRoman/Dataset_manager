> **Stage 3-I, 01.12.2026:** I-2m real React/Qt GET Cancel **6/6 PASS**, backend **391/22**, exit 0 на `01de8f5`. I-2n live React POST Abort/reconciliation **WINDOWS NOT RUN**, прогноз 392/22; target NFR 4 CPU/8 GiB/SSD **OPEN**. [Единый актуальный протокол и незавершённые задачи](stage3_i_acceptance_current.md). Исторический журнал ниже не является текущим backlog.

---

## Stage 3-I — I-2i actual Windows result and next GUI E2E strengthening (01.12.2026)

**FACTUALLY OBSERVED Windows host, SHA `f7c823fe9ba82fe50dfd33bfd9415c990bed3aa2`:** new hardware-profile unit guards **4 passed**; backend regression **389 passed, 22 skipped** (23.93 s); hardware snapshot: 24 logical CPUs, 136763199488 physical RAM bytes (about 127.37 GiB), OS temp-drive SSD reported; `cpu_exactly_4=false`, `ram_7_to_9_gib=false`, `host_profile_pass=false`, `full_nfr_attested=false`. Executing `scripts/test_stage3_i_target_profile.cmd --full` correctly exited before starting the workload with `NO TARGET ATTESTATION; full workload not started`. **This is expected FAIL-CLOSED for target hardware, NOT a failed unit/backend regression nor an accepted 4 CPU/8 GiB workload**.

**Next implementation I-2j — WINDOWS NOT RUN:** existing isolated React Chromium `frontend/tests/e2e/assets.spec.ts` enhanced with real 401 denial, repeated upload dedup (one SHA Asset, one membership), cross-project Project–Asset link and idempotent repeat link, membership removal reflected in React project selector/gallery, and restoration of original project's listing. Native PySide6 already tests upload, preview, SHA download, search/filter, partial batch-error, 401/network refusal, links/unlinks and stale callback on the three providers. New `scripts/test_stage3_i_gui_matrix.cmd` reuses already-existing `test_stage3_qt_three_providers.cmd` and `test_stage3_react_three_providers.cmd` on isolated SQLite/PG17/SILO with backend regression; it explicitly does NOT rerun redundant 128 MiB stress. **New GUI gate has not been run**. Real transport cancellation, target 4 CPU/8 GiB/SSD whole-system measurement, and broader image management remain separate gates. `master` and GitHub Actions stay untouched.

---

## Stage 3-I — I-2h Windows PASS; resource target-host preflight (01.12.2026)

**Фактическая Windows-приёмка на SHA `ba564574600aefabf1a7b2c1c9695c2d66b2d85c`:** 41/41 isolated unit, real SILO/S3 TCP PUT/GET 128 МиБ, link/audit/intent-delete/new-Asset record journal faults PASS, после replay нового Asset два audit (create/link), два Asset с корректными SHA и один link на новый проект. PostgreSQL17 8-client SHA/link/unlink PASS. Backend **385 passed / 22 skipped**, exit 0; пик памяти uvicorn S3 **337,97 МиБ**, PG17 **219,99 МиБ**. Windows 11 и **24 логических CPU**, `target_4vcpu_8gib_ssd_attested=false`.

**Новый код I-2i, WINDOWS NOT RUN:** read-only `scripts/stage3_i_target_profile.py` проверяет реальные 4 логических CPU хоста (без подмены процессной affinity), физическую память 7–9 GiB через Windows API и SSD-носитель временной папки через OS Storage PowerShell. Неизвестные/виртуальные диски и отсутствие метрик — FAIL CLOSED. Новый `scripts/test_stage3_i_target_profile.cmd --full` отдельно запускает 4 новых unit guards, строгий хостовый preflight и только затем существующий `test_stage3_i_integrity_parallel.cmd --full` на 3 провайдерах. Этот gate **преднамеренно провалится на имеющемся Windows/24 CPU**, это корректно. Прохождение hardware preflight + старых нагрузочных тестов **не подтверждает автоматом whole-system peak или Docker hard limits**; требуется отдельное измерение. Ожидается 4/4 новых unit и backend **389 passed / 22 skipped** (прогноз, НЕ принят). Задачи GUI E2E SQLite/PG17/SILO, полная лимитная аттестация остаются OPEN. `master` и GitHub Actions не трогать.

---

## Stage 3-I — I-2g Windows PASS; I-2h new-Asset metadata durable journal fault (01.12.2026)

**Реальный Windows PASS на SHA `2fc610b60f0601c2f97fa1390e469ac14f975285`:** 39/39 новых unit guards, SILO/S3 real 128 MiB original PUT/GET fault и три реальные durable journal точки сбоя (link JSON PUT 1 байт, audit JSON PUT 1 байт, intent DELETE до отправки); для каждой replay intent 1→0, audit +1, повторный link 200 без дублей, проверка SHA; PostgreSQL17 8 клиентов SHA/link/unlink PASS; полный backend **383 passed, 22 skipped**, exit 0. S3 backend peak WS 337,5 МиБ, PG17 217,27 МиБ (не весь хост). Windows 11, 24 logical CPUs. **Целевой 4 vCPU / 8 ГиБ / SSD НЕ аттестован**.

**Новый код I-2h, WINDOWS NOT RUN:** real disposable SILO fault на PUT `records/assets/` при **первом создании глобального Asset** после записи оригинала, thumbnail и durable intent. Используется другой 128 MiB TIFF и другой SHA; прерывание после 1 байта тела JSON, проверка 503 write-uncertain/503 recovery-required и сохранённой journal metadata с `asset_after` и **двумя** запланированными audit событиями. После перезапуска проверяются 0 intents, ровно 2 новые audit (create/link), два глобальных Assets, GET/SHA/byte_size нового оригинала и идемпотентный link 200 без дополнительных audit. Добавлены 2 isolated guards; ожидаемые **41/41 isolated**, **385 passed / 22 skipped** (прогноз, НЕ PASS). Нагрузочные ограничения 4vCPU/8GiB/SSD и финальная React/PySide6 E2E матрица OPEN. GitHub Actions отключены, master не менять.

---

## Stage 3-I — I-2f Windows PASS; I-2g S3 journal audit/intent-delete physical faults (01.12.2026)

**ПОДТВЕРЖДЕНО НА WINDOWS, SHA `0e9c7a2af49c00337eab4da7cbd59ed28714061b`:** Git clean; 36/36 isolated unit tests; физические S3 PUT/GET 128 МиБ и link metadata PUT после durable intent PASS, journal intent 1→0 после restart, +1 audit, идемпотентная link-проверка и SHA-256 PASS; PostgreSQL17 8 concurrent clients, SHA/link/unlink race PASS; backend **380 passed / 22 skipped**, exit 0. S3 backend peak working set 337,81 МиБ, PG17 217,98 МиБ, Windows 11 / 24 logical CPU. Целевой стенд **4 vCPU / 8 ГиБ / SSD НЕ АТТЕСТОВАН**.

**НОВЫЙ КОД I-2g — WINDOWS NOT RUN:** live SILO runner продолжен двумя независимыми фазами после link journal recovery: (1) физический PUT обрыв после 1 байта тела `records/audit/`, (2) физический разрыв targeted DELETE `system/assets/transactions/` **до пересылки запроса в S3**, когда link и audit уже записаны. Каждая фаза использует отдельный проект и проверяет HTTP 503 ASSET_WRITE_UNCERTAIN + ASSET_RECOVERY_REQUIRED, 1 durable intent до restart, 0 после replay, единственную новую audit-запись, повторный link HTTP 200 без дублей и SHA-256 исходника. DELETE-сценарий отдельно требует, что audit уже физически записан **до** reboot. Три новых isolated unit guards для gate и физического loopback-прокси. Ожидаются **39 isolated**, **383 passed / 22 skipped** (прогноз, НЕ подтверждение). 4 vCPU/8 ГиБ/SSD, дополнительные краевые сбои и матрица full E2E остаются OPEN. Не обновлять master и не запускать GitHub Actions.

---

## Stage 3-I — I-2e Windows PASS; I-2f physical SILO journal cut (01.12.2026)

**Подтверждено на Windows, SHA `6f9efd3cef47e5dcc6445782380079a33421caec`:** 34/34 новых unit tests PASS; реальный SILO/S3 PUT/GET TCP fault 128 МиБ PASS, recovery/sha/orphan=0 PASS; PostgreSQL17 8-client SHA/link/unlink PASS, SQL (2,2,2,9,24); backend **378 passed / 22 skipped**, exit code 0. Пиковая память uvicorn: S3 340,57 МиБ, PG 218,5 МиБ; целевой 4 vCPU/8 ГиБ/SSD **не аттестован**.

**Новый код I-2f — WINDOWS NOT RUN:** loopback TCP proxy умеет target-only fault на ключ S3 `records/asset_links/`; остальные PUT (включая durable intent) проходят без обрыва. Live runner создаёт второй проект и повторно связывает уже существующий Asset, обрывает JSON link PUT после 1 байта тела, проверяет HTTP 503 `ASSET_WRITE_UNCERTAIN` и дальнейший 503 `ASSET_RECOVERY_REQUIRED`, 1 durable intent до перезапуска, 0 после recovery, плюс ровно 1 audit, идемпотентный повторный link HTTP 200, единственный Asset и оригинальный SHA. Два новых unit guards; ориентир 36 unit, backend 380 passed / 22 skipped, но это **не измеренные результаты**. Для будущих итераций остаются физические обрывы audit/intent-delete и целевые ресурсы. GitHub Actions выключены, `master` не менять.

---

## Stage 3-I — 17ac5c7 Windows PASS; S3 durable intent replay unit gates (01.12.2026)

**Фактический Windows PASS, SHA `17ac5c782eebf2fab7dc7b73c4be716dde9d83ac`:** 29/29 isolated unit tests; реальный SILO S3 PUT/GET TCP 128 МиБ, exact GET body offset 2097152 байт, восстановление и orphan=0; PG17 восемь одновременных клиентов same/cross-project SHA, link/unlink/relink, итог SQL (2,2,2,9,24), оба SHA PASS; полная backend-регрессия **373 passed / 22 skipped**, exit code 0. S3 uvicorn peak working set 341,12 МиБ, PG17 222,34 МиБ. Windows 11, 24 logical CPU; **целевой 4 vCPU / 8 ГиБ / SSD НЕ аттестован**.

**Следующий код I-2e, WINDOWS NOT RUN:** добавлены **5 параметризованных/изолированных unit-сценариев S3 durable intent journal**: сбой записи link, сбой записи audit, сбой удаления intent после metadata commit, внешний конфликтующий link (fail-closed), повторное прерывание replay + идемпотентное восстановление аудита. Эти тесты проверяют состояние `_commit`/`_recover` и отсутствие преждевременной публикации RAM index; подменяют S3 API in-memory и **не являются** доказательством физического S3 failover/restart. Ожидаем **34 isolated** и **378 passed / 22 skipped** (не измерено). Следующая задача — physical S3 durable journal failure gates с реальным disposable SILO, затем target hardware. GitHub Actions отключены; `master` не менять.

---

## Windows I-2c PASS и следующий I-2d: точный S3 GET body fault (01.12.2026)

**Наблюдаемый Windows PASS, SHA `f60cfe07718037256ec0ec4ee304552f27ec4a15`:** 26/26 isolated unit tests; Docker Linux; 128 МиБ реальный S3 PUT/GET TCP fault и restart recovery, SHA, 0 orphan; PG17 8 клиентов SHA dedup, cross-project, concurrent `link`/ `unlink`/ `relink` PASS (по одному победителю, итог SQL `(2,2,2,9,24)`); backend **370 passed / 22 skipped**, exit 0. S3 backend peak working set **340,76 МиБ**, PG17 **213,66 МиБ**; Docker RAM — snapshot, не peak. Конфигурация Windows 11/24 logical CPUs; **4 vCPU / 8 ГиБ / SSD NOT ATTESTED**. Все временные ресурсы очищены.

**Новый код I-2d, WINDOWS NOT RUN:** исправлен S3 TCP GET fault gate: `after_bytes` отсчитывает **исключительно тело HTTP-ответа**, без заголовков, независимо от фрагментации TCP. Полные заголовки передаются без модификации, предел буфера заголовков 64 KiB, fail-closed на некорректных заголовках; PUT прежний. Добавлены три isolated unit guards, ожидаем **29/29** и **373 passed / 22 skipped** (прогноз, не измерен). Реальный full gate ещё НЕ запускался на этом commit. Целевые ресурсные лимиты, детальная S3 durable journal матрица и GUI E2E full matrix остаются OPEN; `master` и GitHub Actions не трогать.

---

## Stage 3-I — Windows PASS 4af6e21 и следующий I-2c SQL link/unlink race (01.12.2026)

**Фактический Windows PASS, SHA `4af6e21d1cdfed003b90cfdb2efe6aff2d76b9a1`:** Git clean, 22/22 новых unit-теста, Docker Linux PASS, real SILO 128MiB PUT/GET TCP fault/restart/recovery PASS, PG17 8 simultaneous same-SHA/cross-project/replay PASS, HTTP 401/SQL search/EXPLAIN PASS. Backend **366 passed / 22 skipped**, exit code 0; финал `STAGE 3-I S3 REAL 128MIB STORE TCP AND PG17 8-CLIENT SHA RACE PASSED`. PostgreSQL счётчики `assets/blob/preview/link/audit=(2,2,2,9,20)`, SHA обоих оригиналов проверены. PG17 peak uvicorn **216,39 МиБ**, S3 peak uvicorn **340,32 МиБ**; это не system peaks. Hardware Windows 11, 24 logical CPU; **4 vCPU / 8 ГиБ / SSD NOT ATTESTED**. Все disposable backend/container/temp cleaned. Предыдущий PG17 FAIL на `f2eaf11` исправлен и закрыт именно на новом SHA.

**Следующий код I-2c, WINDOWS NOT RUN:** в disposable PG17 runner добавлены конкурентные операции POST link-existing и DELETE unlink для одного Project–Asset после корректной загрузки двух SHA. Для восьми клиентов ровно один POST=201 и семь POST=200; ровно один DELETE=204 и семь DELETE=404; один повторный POST=201, поэтапные точные SQL counts/audit, оба SHA после восстановления. Четыре новых unit guards, ожидаемая backend-регрессия **370 passed / 22 skipped** (прогноз, НЕ PASS). Реальную межтранзакционную S3 intent/replay матрицу и целевой стенд оставить OPEN. Не переносить старую приёмку на новый код. `master` и GitHub Actions не затрагивать.

---

# Stage 3-I — реальные S3 TCP-обрывы и PostgreSQL SHA/link race

## Windows Stage 3-I — фактический прогон f2eaf11 и исправление SQL link-status (01.12.2026)

**Windows observed SHA `f2eaf11c30e3857735dc35add74e4bcbed9fe3c0`:**
19/19 новых unit guards PASS; Docker Linux Engine PASS; **реальный SILO/S3 128 МиБ PUT+GET TCP fault/restart/recovery PASS**. TIFF 134217728 байт, SHA `9fd9de8f2fcb9573dcd98748dae355524551057acc5f6e75005e887a8f8cdd90`; PUT обрывался 4 раза, GET 1 раз, 2097152 проксированных байт до последнего обрыва каждого типа; восстановление после перезапуска, 0 phantom Asset, 0 orphan S3 blob, повторный SHA и cleanup PASS. Пик uvicorn working set 340,4 МиБ, CPU delta 1,359 с; Windows 11, 24 logical CPUs. **Целевой профиль 4 vCPU / 8 ГиБ / SSD НЕ аттестован.**

**PG17:** волна same-project SHA прошла, во время cross-project SHA/link волны runner завершился `HTTP 201 without created Asset`. Причина — **ошибка контракта тестового runner**, где 201 ошибочно трактовался как создание глобального Asset. Реальный API возвращает 201 при создании новой связи Project–Asset, включая повторное использование глобального Asset в новом проекте. Это не доказательство сбоя транзакций PostgreSQL. Фаза 4/4 backend regression **NOT RUN** (fail-fast), общий Windows gate **FAIL**.

**Новый исправляющий код / WINDOWS NOT RUN:** runner сопоставляет 201 с `link_created=True` и 200 с `link_created=False`, отдельно требует начальную ссылку для нового Asset; unit guards усилены проверками cross-project 201, статуса 200 при idempotent повторе и запретом Asset без ссылки. Добавлена четвёртая волна concurrent cross-project replay: строго 200, без новых Asset/link/audit. После нового commit повторить единый `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full`; не объявлять PG17 PASS или 363/22 до фактического лога. `master`/GitHub Actions не трогать.

---


**Дата:** 01.12.2026. **Рабочая ветка:** `stage3`, `master` без изменений,
GitHub Actions отключены. **Новые тесты: CODE COMMITTED / WINDOWS NOT RUN.**

## Подтверждённая контрольная точка

Предыдущая полная Windows-приёмка на SHA
`bac3fe1736976480801b06a3eba51502286c0d08` завершилась PASS:

- SQLite SQL contracts 12/12, S3 fake fault/replay contracts 17/17;
- PostgreSQL17 real integrations 5/5, SILO/MinIO real integrations 6/6;
- **параллельные два разных файла по 128 МиБ на каждом** из SQLite,
  PostgreSQL17 и SILO/S3, SHA/Asset/link/dedup/cleanup 3/3;
- backend **344 passed, 22 skipped**;
- uvicorn peak working set SQLite 729,46 МиБ, PG17 651,16 МиБ,
  SILO 426,47 МиБ; общий wall каждого цикла 2,836 / 21,956 / 9,336 с.

Это доказывает одновременные **разные** SHA на испытанном 24-CPU
Windows-хосте. Не доказывает PostgreSQL гонки **одного SHA**, обрыв именно
S3-транспорта во время большого PUT/GET, 4vCPU/8GiB/SSD или полный SQL
negative/security gate.

## Пакет I-2a — физический TCP fault между uvicorn и SILO

**Код:** `scripts/stage3_i_s3_tcp_proxy.py`,
`scripts/run_stage3_i_s3_tcp_live.py`,
`backend/tests/unit/test_stage3_i_s3_tcp_proxy.py`.

Прямой endpoint boto3 в этом тесте заменяется на собственный ephemeral
прокси `127.0.0.1:random`, который переправляет запросы только в новый
SILO `docker run --rm`, опубликованный на случайном loopback-порту.
Ключи, bucket и prefix генерируются заново; заранее подтверждается пустое
хранилище. Никакой production endpoint, Compose или Docker volume не
используются.

| Шаг | Наблюдаемый критерий |
| --- | --- |
| Preflight | Только loopback, новый bucket/prefix, `state=ready`, пустой backend |
| PUT original | Реальный 128 МиБ TIFF (`--full`), прервать TCP от backend к SILO после 2 МиБ исходящего body; счётчик обрывов ≥1 |
| API fail-closed | HTTP 503 с кодом `ASSET_WRITE_UNCERTAIN`; последующие операции блокируются `ASSET_RECOVERY_REQUIRED` |
| Restart | Перезапуск только собственного uvicorn с **тем же** bucket/prefix, каталог 0 Asset и **0 orphan S3 blob** |
| Retry | Принять исходный TIFF 201 с точным SHA и размером, вернуть полный GET с проверкой SHA |
| GET original | Прервать **ответ S3→backend** внутри большого оригинала; HTTP 503 `ASSET_INTEGRITY_ERROR` |
| Recovery GET | Без инъекции восстановить оригинал по SHA, каталог по-прежнему содержит ровно 1 Asset |
| Cleanup | Только после остановки backend, собственного SILO-контейнера и очистки temp разрешён PASS |

**Отличия от прошлой приёмки:** старый клиентский TCP fault gate
обрывал HTTP **client→backend**, а реальный MinIO integration подменял
SDK `EndpointConnectionError`; ни один из них не обеспечивал
physical backend→S3 mid-object socket fault. Прокси передаёт бинарное тело
без преобразования и просит `Connection: close` для независимых
запросов. При неудаче соответствующая фаза фиксируется FAIL и остальные
проверки НЕ выполняются.

## Пакет I-2b — реальная PostgreSQL17 гонка дедупликации

**Код:** `scripts/run_stage3_i_pg_sha_race.py`,
`backend/tests/unit/test_stage3_i_pg_sha_race.py`.

- Два независимых файла с разными SHA, каждый — валидный TIFF.
- Волна 1: N клиентов через barrier одновременно отправляют **один и
  тот же TIFF в один проект**. Должно быть ровно одно HTTP 201, остальные
  HTTP 200; один Asset, один blob, один preview, одна link, **три audit** (проект: create=1; Asset: create+link=2).
- Волна 2: N клиентов одновременно отправляют **новый один и тот же**
  TIFF в N разных проектов. Один новый глобальный Asset, N новых link.
  Финальные SQL-таблицы: Assets=2, blob=2, preview=2,
  project_links=1+N, **audit=4+2N** (1 начальный project create + 2 Asset A create/link + N cross-project creates + 2 Asset B create/link + N-1 additional links).
- Волна 3: одновременный повтор из первого проекта — все HTTP 200 и ни
  одного нового Asset/link/audit.
- SHA-256 GET каждого оригинала, проверка каталога 2 Asset; отрицательная авторизация HTTP 401, параметризованный поисковый запрос с SQL-метасимволами (должен вернуть 0, не изменив БД), `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` и проверка наличия SHA-индекса без необоснованного требования `Index Scan` на маленькой таблице; измерение uvicorn CPU/peak RSS, контейнерный snapshot, удаление изолированных ресурсов.

По умолчанию — 4 конкурирующих клиента по 1 МиБ. `--full` —
**8 клиентов по 4 МиБ**, чтобы одновременно нагрузить уникальные SQL
ограничения, не дублируя принятый NFR-05 2×128 МиБ. Коды 500/409,
разный Asset ID для одного SHA, лишняя запись audit, неполная очистка
или отсутствие реальных метрик на `--full` — FAIL.

## Новый единый Windows-прогон

```powershell
git switch stage3
git pull --ff-only origin stage3
git rev-parse HEAD
git status --short

.\scripts\test_stage3_i_store_tcp_and_sql_race.cmd --full
if ($LASTEXITCODE -ne 0) {
    throw "Stage3-I physical S3 TCP and PG17 concurrency FAILED"
}
```

Этот сценарий выполняет один пакет: **19 локальных unit-tests**
(9 S3-proxy + 10 PG-race), Docker preflight, реальный SILO PUT/GET
128МиБ fault/recovery, PG17 восьмиклиентную SHA/link race и полную
backend regression. Ориентир backend **363 passed / 22 skipped**,
**НЕ ИЗМЕРЕН**. `--full` явно включает большой TIFF, без него только
smoke 4 МиБ SILO и 1 МиБ PG17. Сохранять **точный SHA, stdout/stderr
и ресурсные метрики**. После FAIL не продолжать следующую фазу.

Новые проверки пока не проходили Windows acceptance. Успешные 344/22
на прежнем `bac3fe1` остаются принятыми, но не заменяют проверку
новых кодовых файлов.

## После I-2a/I-2b

- Дополнительная PostgreSQL security/auth negative matrix, конкурентные
  unlink/relink и проверка query plans через `EXPLAIN (ANALYZE, BUFFERS)`
  на собственном наполняемом экземпляре (без заявления об индексном
  сканировании по маленьким таблицам).
- Расширение S3 fault injection на время после durable intent и
  несколько одновременных транзакций, orphan replay; не удалять
  неизвестные объекты или чужие buckets.
- Измерения на фактически ограниченном **4 vCPU / 8 ГиБ / SSD** стенде:
  полный host + backend + storage peak CPU, RSS, temp disk, descriptors,
  фатальный OOM и cleanup.
- Только после этого — актуальный консолидированный Stage 3-I
  acceptance, без преждевременного слияния в `master`.
