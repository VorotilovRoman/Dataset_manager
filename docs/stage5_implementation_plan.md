# Stage 5 — технический план

Статус на 03.12.2026: 5-A–5-H gates PASS в проверенном объёме; 5-H review fix PASS (86/86); 5-I/J/K OPEN. Последняя сводка: [stage5_handoff.md](stage5_handoff.md). История ниже. База master d4aec67013f6f8c773d64953c26c8c4ff4e33ee0. Норматив: FR-030–036, §6.4–6.5, UC-06–08 ТЗ. Экспорт и перенос — Stage 6; TARGET/CI/CD — 6.5.

## Архитектурные решения
- Существующие datasets/dataset_versions/dataset_items (0001) расширить миграцией 0005, не менять 0001–0004. Проверить наличие legacy rows до DDL; несовместимые данные не удалять автоматически. Добавить optimistic revision для dataset и draft, split seed/ratios/algorithm version, признаки архивирования и publication metadata по необходимости.
- Domain records/commands/errors независимы от FastAPI/SQLAlchemy/boto3. Расширить DatasetRepository, factory и readiness; SQL и S3 самостоятельно реализуют общий контракт. REST v1 единственный интерфейс React и PySide6.
- Один активный draft на датасет (предлагаемое ограничение MVP); монотонные номера версий, создание следующего draft из published копирует ссылки, не оригиналы. Архивирование датасета сохраняет опубликованную историю. Не менять опубликованный состав, split, revision IDs, snapshot даже через косвенные операции.
- Item уникален по (version_id, asset_id), split train/val/test/unassigned. Ревизия относится к тому же asset и project через annotation_set. Никакого автоматического перехода на latest при публикации. Null означает unstarted/без выбранной ревизии, пустая сохранённая ревизия означает размеченный negative. Действующая принадлежность проверяется при добавлении/публикации; историческая версия остаётся читаемой после unlink/archive. Защитить оригинал и pinned revision от физического удаления.
- Предлагаемый split v1: целочисленные проценты 0..100, сумма 100; signed 64-bit seed; SHA256 от ASCII seed + ':' + canonical UUID, сортировка (digest, UUID), largest remainder для квот с tie-break train,val,test. Независимо от порядка входа, Python random, провайдера и GUI. Сохранить seed, ratios, algorithm. Ручное изменение split или состава инвалидирует provenance автоматического split; повторный split явно заменяет назначения. Без стратификации в MVP.
- Validate: блокировать чужие/повреждённые ссылки, дубликаты, unassigned при publish, пустую версию, несогласованный class snapshot, нарушение политики unstarted. Предупреждать о пустых split, отсутствии классов/объектов, неполной разметке. Политика allow_unannotated — явная, default false (предлагается). Validate read-only; publish повторяет проверку атомарно. Классы snapshot из pinned revisions, не текущего каталога; при конфликтующих исторических metadata одного UUID предложить пользователю разрешить конфликт выбором ревизий, не менять незаметно. Стабильная сортировка UUID для Stage 6 export.
- Статистика: count images по split и состоянию (unstarted/empty/annotated), image-label count и bbox count раздельно по class UUID, distinct images/class, суммарные original byte_size; без загрузки blobs. Published stats зависят только от pinned данных.
- SQL: транзакция, CAS expected_revision, согласованный порядок блокировок с catalog/asset/annotation; unique/FK constraints и audit в транзакции, SQLite writer serialization/PG row locks; гонки publish/edit/create/unlink/archive/delete, rollback injection.
- S3: shared writer_lock с остальными репозиториями, собственный journal intent/commit/recovery и RAM index, строгая проверка схемы и ссылок при startup, readiness fail-closed при dirty/corrupt. Не подключать SQL. Один writer process на prefix (существующее ограничение). Idempotent replay/operation UUID для неопределённого исхода; не выдавать published pointer до durable content. Проверить upgrade существующего bucket без dataset records.
- API §6.4: GET/POST /projects/{id}/datasets; GET/PATCH/DELETE /datasets/{id}; GET/POST /datasets/{id}/versions; GET /dataset-versions/{id}; PUT .../items (атомарная замена); POST .../split, .../validate, .../publish; GET .../stats. Экспорт не реализуется. Paginated lists, expected_revision на изменения, 201/Location, 204 archive, 404/409/422/503 structured error, auth/CORS как ранее. Повторное создание: operation_id либо документированный 409; publish retry возвращает ту же версию при совпадении operation_id. Лимит items/body определить по измерениям до REST, не бесконтрольная память.
- GUI: существующая страница «Датасеты и версии» в обоих клиентах, выбор проекта, список datasets/versions, draft editor с добавлением из галереи/пагинацией, выбором набора и конкретной ревизии, ручным split и auto split, validate report, подтверждением publish, read-only history, next draft, stats. Dirty guard, cancel, stale conflict и uncertain outcome reconcile. Не создавать отдельный backend/UI протокол.

## Пакеты
| Пакет | Результат | Gate |
|---|---|---|
| 5-A | Domain split/validation primitives, проектирование SQL/S3, API и matrix | Unit |
| 5-B | SQL CRUD/draft migration 0005, CAS, audit | SQLite + real PG17 |
| 5-C | S3 parity, journal/recovery и readiness | Fake + real SILO |
| 5-D | Draft items, revision selection и membership guards | 3 providers |
| 5-E | Manual/automatic split, provenance | Golden vectors + parity |
| 5-F | Validate, policy, snapshot, historical refs | Negative matrix |
| 5-G | Atomic publish, next draft, immutability, delete protection | Concurrency/faults |
| 5-H | Stats/query budget | Exact fixtures + load |
| 5-I/J | React/PySide6 embedded dataset page | Live 6 provider/client combinations |
| 5-K | Consolidated full Stage 0–5 regression, audit, acceptance | Clean SHA + logs + cleanup |

Рабочие решения (one draft, split v1, policy default, class conflict) уточнять по ТЗ и тестам, фиксировать изменение контракта до реализации. Не считать код PASS без запуска. Не проводить CI/CD или TARGET сейчас. Не повторять Stage 4 full после чисто документационных правок. Windows runner должен проверять dependencies, обязательные real-provider nodes и исключать skipped gate. Финальный audit включает stage5_test_matrix.md и точные SHA.

## 03.12.2026 — first SQL slice

Owner Windows log: 17/17 domain tests PASS in 0.08s (reported after aade4cf; exact execution SHA and clean tree not supplied). Stage 5-B packet: migration 0005, SQL CRUD/archive and empty draft, REST, tests. CODE / NOT RUN; S3 routes return 503 until 5-C. Dataset names reserved even after archive; active draft uniqueness enforced in SQL. New draft creation increments dataset revision; expected_revision mandatory. No publish, copying from published, item edits or stats yet. Dataset schema readiness requires 0005; annotation compatibility includes 0004 and 0005. No TARGET/CI/CD.

## 03.12.2026 — SQL catalog PASS / S3 catalog packet

Owner Windows clean SHA ceda2b353b6d3cf966ae7aad266009906ead3f87, scripts/test_stage5_sql.cmd: dependencies PASS, 38 local passed in 20.23s, exact PG17 test 1 passed in 7.97s, mandatory JUnit and disposable container stop PASS, final STAGE5 SQL CATALOG GATE PASS. Stage 5-B accepted in implemented CRUD/empty draft scope. No explicit numeric exit code supplied; final wrapper marker observed.

5-C design: one JSON aggregate per dataset (metadata + version headers), version UUID RAM lookup; intent before/after + immutable audit, one writer shared with catalog/assets/annotations. Startup checks all four journal domains before recovery; validate complete prospective index before replay; fail closed on uncertain write. Aggregate choice avoids separate mutable draft pointer at this stage; future publication may require bounded immutable version/item documents, not unlimited aggregate growth. Existing S3 schema marker remains unchanged. No SQL. CODE / NOT RUN. No actual physical TCP tests for datasets yet.

## Stage 5-C acceptance / 5-D items

Owner Windows SHA 2c77255f66a7fcf03a4a08c82348246a5d5f75a3 clean before execution: 38 local PASS in 31.26s, mandatory real SILO 1 PASS in 17.80s, cleanup and final STAGE5 S3 CATALOG GATE PASS. 5-C accepted in catalog/empty draft scope; physical TCP still open.

5-D: GET/PUT /dataset-versions/{id}/items; atomic whole-list replacement, version CAS and parent dataset revision increment, canonical UUID ordering, pagination with revision/ETag, explicit historical revision or null, manual split, max 10000 items and 4 MiB JSON (initial MVP limits; load verification later). SQL reuses existing dataset_items, no new migration. S3 backward compatible missing items = empty in 5-C documents; stores bounded draft list in aggregate, validates historical scope without requiring live membership on restart, current membership mandatory on replacement. Unlink does not delete draft references; revalidation is required before publish. No new published history or auto split yet. CODE / NOT RUN.

## 03.12.2026 — Stage 5-D acceptance / 5-E

Owner Windows clean SHA 624c2ddaad580ab0d0be0686d13ca64831ce546f, scripts/test_stage5_items.cmd: 39 local PASS in 24.20 s, mandatory PostgreSQL17 1 PASS in 8.38 s, mandatory SILO 1 PASS in 19.21 s; both cleanup and final STAGE5 ITEMS THREE PROVIDERS GATE PASS. Accepted implemented draft composition scope, not load boundary or publication.

5-E: additive 0006 nullable JSON split_provenance, old drafts retain null; atomic auto split uses existing SHA256 domain algorithm under same CAS/transaction/shared lock. Persist algorithm, ratios and canonical decimal seed string (accept integer or canonical decimal string at API to avoid JS precision loss). Manual replacement always clears provenance; rerun increments revision even when assignment unchanged. Empty drafts allowed; validation before publish later. S3 verifies provenance against assignments and journal before/after identity. CODE / NOT RUN.

## Stage 5-E acceptance / Stage 5-F preflight

Owner Windows clean SHA c9d36224cacbaffdd816263600be73705e551341: scripts/test_stage5_split.cmd, 62 local PASS in 7.72 s, 1 mandatory real PG17 PASS in 2.40 s, 1 real SILO PASS in 5.73 s; both disposable cleanup and STAGE5 SPLIT THREE PROVIDERS GATE PASS. Accepted implemented split scope, not physical TCP/load gates.

5-F: read-only POST validate with expected_revision and explicit allow_unannotated (false default); same SQL transaction/row locks and S3 shared writer as later publish. Structured blocking errors and warnings, counts by split/annotation state, candidate classes_snapshot sorted by UUID from pinned revisions (not catalog). Null pin distinct from saved negative; unassigned, empty version, invalid scope, inconsistent provenance, malformed class snapshots, conflicting historical metadata or duplicate historical code block. Empty splits, no classes/objects are warnings; null pins warning only with explicit opt-in. On invalid report candidate snapshot is empty. No write, audit, version increment or publication. Blob byte verification not included; pinned annotation documents read in full, SQL per revision queries and S3 per revision GET remain to measure/optimize before 5-K. Storage unreadability fails closed rather than treating as valid. CODE / NOT RUN.

## Stage 5-F acceptance — 2026-12-03

Owner-supplied Windows execution log, clean working tree, HEAD c20dd8bc61c1b475756273b9975d60798b09d681, scripts/test_stage5_validation.cmd: dependency checks PASS; 66 local tests passed in 8.76 s; mandatory real PostgreSQL 17 test passed in 2.92 s; mandatory real SILO/S3 test passed in 6.69 s; both disposable-container cleanup markers and STAGE5 VALIDATION THREE PROVIDERS GATE PASS observed. Total 68 passed, no skips reported. Stage 5-F accepted in implemented scope; earlier CODE / NOT RUN entries are historical. No claim of byte-level original verification, full load or physical TCP fault coverage. Stage 5-G publication and next draft cloning not implemented at this SHA. Next: implementation and mandatory publication acceptance. TARGET/CI/CD not run.

## Stage 5-G — publication implementation

CODE / NOT RUN. Additive SQL migration 0007 publication JSON preserves drafts; unexpected legacy published records refused. Publish repeats validation under the same transaction/shared writer lock, freezes pinned refs, split provenance, historical class snapshot, explicit policy and canonical metadata SHA256. Mandatory UUIDv4 operation_id scoped to version; exact retry returns original record even after archive; mismatch 409. Next draft copies latest published items and split provenance, no blobs or publication metadata; detached pins can be copied but require repair before publication. SQL CAS + audit; S3 journal transition validation and unchanged older entries. Physical deletion API absent (unlink/archive only); SQL FK protects references, Stage 6 GC must preserve pins. S3 before/after aggregate journal 32 MiB limit checked before write, 422 DATASET_HISTORY_LIMIT; independent immutable version documents and provider-neutral history capacity remain open scalability work. Digest covers metadata, not blob bytes or privileged out-of-band modifications. Real TCP faults, full resource/load and historical stats remain open.

## Stage 5-G acceptance / 5-H statistics — 2026-12-03

Owner Windows clean HEAD 8f2a95b810538ccd540b6c884677fbda1c2e871f, scripts/test_stage5_publication.cmd: 77 local passed in 10.79 s, mandatory PG17 1 passed in 4.00 s, real SILO 1 passed in 11.30 s. Both cleanup and STAGE5 PUBLICATION THREE PROVIDERS GATE PASS observed, no skips reported. 79/79 PASS in implemented scope. No claim of full TCP/load or historical capacity.

5-H CODE / NOT RUN: GET stats returns totals, all four split buckets, class UUID aggregates and per-split counts, original byte_size, null pin vs saved negative vs annotated. Distinct image/class counted once across labels and BBoxes. SQL grouped queries under version lock, no blob queries, bounded number of SELECTs; S3 stores compact per-revision class counts in existing validated RAM index, rebuilt from durable revision docs on startup, no object reads on stats path. Neither relies on current classes, latest revisions or membership, including detached draft items; validation remains separate. Historical published stats remain stable after unlink/archive/new draft. No new schema migration. S3 stats do not re-read or detect live out-of-band object tampering until index rebuild; publication/read integrity checks remain separate. Class counts use UUIDs, display names from historical snapshot for published versions; no silent selection of conflicting draft class names. Byte totals are logical original bytes, not physical storage usage. Exact integration fixture and query budget tests, 1000-item pure domain fixture; actual 1000-asset workload/resource timing remains R05/5-K. Next: React and PySide6.

## Stage 5-H acceptance and review — 2026-12-03

Owner Windows clean HEAD `dded3d89eae5c2a9f84cd73c46d83fdefda4274e`: `scripts/test_stage5_statistics.cmd` — dependency checks PASS, 80 local passed in 11.12 s, mandatory real PostgreSQL17 1 passed in 4.18 s, real SILO/S3 1 passed in 12.65 s, both disposable-container cleanup markers and STAGE5 STATISTICS THREE PROVIDERS GATE PASS. Total 82/82, no skips reported. D10 and initial R05 query-budget scope accepted on that SHA. This is not a 1000-asset provider load certification.

Static review follow-up `2ff1ee611ff663835cdc06e635f32db19d9ab744`: malformed/noncanonical persisted SQL item UUIDs and domain class UUIDs now mapped to structured 503 instead of uncaught ValueError/422; reject bool label count. Added three parametrized domain negative cases and one SQLite corruption/recovery test. CODE / NOT RUN; run the existing consolidated statistics gate once on new HEAD before advancing acceptance. No schema change, no blob reads. This does not certify detection of all out-of-band corruption (S3 RAM snapshot is not a live tamper detector; SQL metadata digest is not a blob digest). Full R05 actual load, physical TCP, migrations and remaining concurrency/history capacity still open for 5-K. Next: 5-I React, 5-J PySide6, then 5-K. See [handoff](stage5_handoff.md).

## Stage 5-H review retest acceptance — 2026-12-03

Owner-supplied Windows log, clean HEAD `0cda04da983ca8544fa190267751519353680677`, `scripts/test_stage5_statistics.cmd`: 84 local passed in 11.51 s (including four added negative cases), mandatory real PostgreSQL 17 1 passed in 4.01 s, mandatory real SILO/S3 1 passed in 12.69 s. Dependency checks PASS, migrations through 0007, both disposable cleanup markers and STAGE5 STATISTICS THREE PROVIDERS GATE PASS. 86/86 PASS, no failures or skips reported. Review fix accepted; earlier NOT RUN is superseded. No further isolated retest needed on unchanged code. Next 5-I React, 5-J PySide6, 5-K full acceptance. Residual load, fault, migration, history capacity and GUI matrix remain open; TARGET/CI/CD not run.
