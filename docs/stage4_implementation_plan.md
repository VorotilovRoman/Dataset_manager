# Stage 4 — технический план реализации разметки и ревизий

**Редакция 1.1, 02.12.2026. Статус: реализация SQL/S3 и обоих GUI, все заключительные gates PASS; готов к утверждению владельцем.** Рабочая ветка stage4. Базовый master 893cbeee023b6d2180de7bdd2ddd4da929e6c3b6 (код принятого Stage 3, документационная ревизия после PR #4). Этот документ конкретизирует, но не изменяет нормативные требования [ТЗ 1.2](TZ_Image_Dataset_Manager_v1.0.md). Новые численные лимиты, политика исторических классов и дополнительные API-поля ниже — предлагаемые проектные решения, подлежащие проверке при 4-A; это не уже реализованный контракт. [Матрица приёмки Stage 4](stage4_test_matrix.md). TARGET и CI/CD остаются обязательными на [Stage 6.5](mvp_pre_release_plan.md). Master и stage3 не изменять в ходе Stage 4.

## 1. Результаты изучения принятого кода (исторический baseline до Stage 4)

| Файл / компонент | Фактическое состояние | Необходимое изменение |
|---|---|---|
| backend/migrations/versions/0001_initial_schema.py | annotation_sets, annotation_revisions, image_labels, object_annotations; FK, unique set/name и revision_no, positive bbox CHECK, 2 индекса истории/набора | Не менять 0001–0003; additive 0004 |
| backend/app/storage/sql/models.py | Те же 4 таблицы; latest_revision_id без FK; object_annotations.id глобальный PK | Ввести logical object key отдельно от PK строки; class snapshot и operation id |
| backend/app/storage/contracts/repositories.py | AnnotationRepository только get_revision(id) -> dict/None | Полный типизированный порт |
| backend/app/domain/catalog.py, api/v1/schemas/catalog.py | ClassKind image/object/both, revision, is_active, code/name/color; PATCH может менять kind, archive без удаления | Совместимость исторических ревизий и атомарная проверка актуальных классов |
| backend/app/storage/sql/asset_repository.py | list_assets 2/3 metadata queries; unlink физически удаляет только project_assets; общий verified stream | Project-scoped filters, сохранение истории и синхронизация с unlink |
| backend/app/storage/s3/catalog_repository.py, asset_repository.py | Общий RLock, recovery intents и dirty flags; unlink помечает link inactive | Общий coordination/recovery gate, annotation records/indexes |
| backend/app/main.py, api/v1/system.py | Lifespan создаёт catalog/assets, readiness/status проверяют assets; аннотации не подключены | Dependency wiring и annotation readiness |
| backend/app/api/upload_body_limit.py | ASGI body limiter только multipart uploads | Отдельный bounded JSON gate для mutations, без изменения upload semantics |
| backend/app/cli.py | Seed whitelist SQL revisions 0002/0003 | Добавить ровно 0004 после проверки совместимости; dry-run не мигрирует |
| frontend/src/features/annotations/.gitkeep | Заготовка | Самостоятельный editor module, не раздувать AssetsPanel |
| frontend_2/app/ui/gallery_page.py | ZoomView, ImageDialog, async gallery | Самостоятельный AnnotationPage/Canvas, reuse image display and HTTP utilities |
| scripts/test_stage3_closeout.cmd / test_stage3_final.cmd | 9 независимых групп, clean Git, Docker preflight | Сохранить старый gate, добавить новый единый Stage 4 runner |

SQLBackend.status уже считает строки таблиц аннотаций; это не означает, что бизнес-функции реализованы. SCHEMA_VERSION=1 в storage status — версия общего формата, не Alembic head; не повышать её автоматически только из-за 0004. Реальные revision/format compatibility проверять явно.

## 2. Цели, границы и трассировка

| Требование | Deliverable |
|---|---|
| FR-020 / UC-04 | Ноль/одна/несколько уникальных image labels, сохранение и чтение истории |
| FR-021 / UC-05 | Создание, выбор, перемещение, resize, удаление bbox; класс и точные координаты |
| FR-022 | Несколько именованных независимых наборов в одном project/asset |
| FR-023 | Полная неизменяемая ревизия, base_revision_id, 409 stale, no lost updates |
| FR-024 | Видимость рамок/подписей, цвета классов, постоянная удобочитаемость при zoom |
| FR-025 | Конечная геометрия в original pixel bounds; empty vs invalid |
| FR-014 (остаток) | Фильтры по классу и состоянию актуальной разметки в обоих GUI |
| NFR-01/02/03/06/07/09/10 | SQL/S3 parity, atomic persistence, recovery, limits/auth/errors, docs |

UC-04/05 выполняются одинаково в React и PySide6. Stage 5: dataset composition, pinned revision, split, publication; Stage 6: exports/jobs/full integrity/backup/migration. Не реализовывать Segment/Polygon/OBB, multilayer/multiframe annotation, auto-label/ML, distributed S3 writers, collaborative live editing, arbitrary attributes, annotation import/export и новые роли. Первый кадр исходного изображения, не raw 16-bit measurement. Существующий 128MiB upload и verified original/download не ухудшать.

## 3. Предметная модель и семантика

### 3.1 Связи
Project ↔ Asset через project_assets. Пара (project_id,asset_id) имеет N AnnotationSet. Set имеет N immutable AnnotationRevision, latest_revision_id nullable. Revision имеет 0..N image labels и bbox. Каждая ревизия хранит полный snapshot, а не diff. DatasetItem (Stage 5) должен ссылаться на конкретный revision_id, не на latest. Не создавать dataset API сейчас.

Set: id UUIDv4 server-generated; project_id, asset_id immutable; name NFKC+strip, 1..200 символов, no control characters; case-sensitive uniqueness after normalization within project/asset (согласуется с существующим UNIQUE, проверить parity collations); task_kind = classification | detection | mixed; immutable name/kind в Stage 4; created_at/updated_at UTC. Дополнительный read-only derived state (unstarted/empty/annotated) не хранится как независимый источник истины. Никакого DELETE/PATCH Set в этом этапе: создание нового набора не уничтожает старый. Rename/archive/delete — отдельное последующее решение при необходимости; это не требование FR-022.

Revision: id UUIDv4 server-generated; set_id, revision_no=1..N; parent_revision_id=null только у первой; created_at UTC; status=saved; class_snapshot (см. 3.3); operation_id nullable; full payload. При save без изменений UI не отправляет запрос; явный корректный новый save может создать ревизию даже при идентичном содержимом. Отмена draft ничего не пишет. История сортируется revision_no DESC, стабильная и без изменяемых полей. Нельзя update/delete revision или переустанавливать latest на старую; «восстановить» старую разметку — копировать её содержимое в новый draft с current base, затем новый save. Исторические revision_no непрерывны после успешного commit.

### 3.2 Геометрия, классы и ограничения
Координаты absolute float64 pixels первого кадра оригинала шириной W и высотой H; начало в левом верхнем углу, x вправо, y вниз. Прямоугольник half-open [x,x+w) × [y,y+h), 0 <= x, 0 <= y, w>0, h>0, x+w<=W, y+h<=H. Граница W/H допустима только как край, не как начало положительного bbox. Проверять исходные числа до преобразования; исключать bool, strings, null, NaN, +/-Inf; никаких silent clipping/normalization на сервере. UI может clamp drag к границе до отправки; не исправлять некорректный импорт (импорт вне объёма). Политика точности: координаты хранятся как float, UI показывает до 3 знаков, round-trip не округляет скрыто; при редактировании вводимых значений валидация теми же правилами. Нельзя брать размеры thumbnail или browser CSS pixels; original dimensions берутся из Asset. Не применять EXIF transpose, rotation или resize к координатам. Для multi-frame TIFF аннотируется только frame_index=0 (явная подсказка в UI, фактическое поле не нужно в Stage 4).

image_labels: уникальный class_id в пределах ревизии. object_annotations API id — логический UUID объекта, созданный UI при рисовании; стабилен при редактировании и копировании draft/history в этом наборе. Уникальность в пределах revision, не глобальная уникальность между ревизиями; независимые наборы не разделяют смысл объекта. SQL row PK генерируется заново для каждой строки; logical object_key хранится отдельно. Не использовать логический UUID как глобальный SQL PK. Сортировать canonical labels по class_id, objects по object id (UI layering порядок локальный, не семантика). Bbox может перекрываться с другим. class_id обязателен; duplicate ids/classes → 422. Kind=bbox только; geometry закрытый DTO без неизвестных полей. attributes в существующей SQL схеме остаётся {} и не является доступным произвольным JSON.

| task_kind | image_labels | objects |
|---|---|---|
| classification | да | только пустой список |
| detection | только пустой список | да |
| mixed | да | да |

Class.kind image/both допустим для image labels; object/both для bbox. Классы того же проекта, активные на момент commit. Пустые списки допустимы: это осознанно сохранённая пустая разметка, не повреждение и не отсутствие первой ревизии.

Предлагаемые лимиты Stage 4 (не новые нормативные NFR): JSON body 4 MiB включая UTF-8, 1000 labels, 10000 objects/revision, name 200, page limit 1..100 default20, offset>=0. Пределы validate на уровне DTO/domain и ASGI actual bytes before parse (включая chunked/без Content-Length, +1 byte, disconnect cleanup, 413). Проверить максимальный валидный payload, oversized и malicious nested/unknown fields. Если измерения покажут несоответствие лимитов, изменить обоснованно до приёмки; не занижать скрыто. Файл original не загружается при обычном save/read metadata.

### 3.3 Исторические классы и жизненный цикл
Исторический snapshot revision включает только использованные классы: id, code, name, color_hex, kind, class_revision на момент commit; набор строк уникален и детерминирован. Исторический viewer отображает snapshot, а не текущие цвета/имена. Классификация для фильтров — UUID class_id; rename не ломает фильтр, archive не уничтожает историю. В новом save все ссылки должны быть активными и совместимыми с kind на момент атомарной записи. Если класс archived/изменил kind, draft сохраняет содержимое локально и подсвечивает проблемы; пользователь удаляет/переназначает несовместимые ссылки. Историческое чтение остаётся доступным даже при архивированном классе. Это выбранная политика, исключающая создание новой ревизии с невалидным текущим классом; не переписывать старые ревизии.

Unlink не каскадирует аннотации и не удаляет оригинал; сохраняется прежний FR-003. Для активного проекта при отвязанном Asset существующие sets/history доступны read-only по ID и при запросе пары с сохранённой историей, но create/save запрещены (409 ASSET_NOT_LINKED). Reattach восстанавливает доступ к редактированию тех же sets. Если нет link и нет истории, list sets → 404. Gallery по проекту показывает только active links. Soft-delete проекта: API аннотаций 404 (как текущий каталог классов), данные и pinned revision сохранены физически для Stage 5/migration; не каскадировать. Unlink/archive/soft-delete/patch class должны линеаризоваться с save. Ревизия, совершённая до unlink, сохраняется; после unlink save отвергается. Не вводить глобальную ссылочную привязку к project_assets, которая запретит unlink.

### 3.4 Конкурентность и идемпотентность
POST ревизии требует явное поле base_revision_id (null для первой). Отсутствие/неверный тип → 422, не 428 (не HTTP If-Match); stale/cross-set base → 409 REVISION_CONFLICT с latest_revision_id/latest_revision_no, без мутации. ETag/If-Match 412 у существующего каталога/metadata не менять.
Предлагается optional operation_id UUIDv4 для safe replay (оба клиента генерируют при нажатии Save и сохраняют до выяснения результата). При повторе уже совершённого operation_id в том же set с теми же base + canonical labels/objects возвращать исходную ревизию HTTP 200, не писать новый audit и не изменять latest, даже если история продвинулась. Отличающийся payload с тем же operation_id → 409 OPERATION_ID_CONFLICT. Новая операция 201. Проверка replay до stale, но после проверки существования/доступа проекта; после unlink допускается только read-only replay уже совершённой операции, не новая запись. Canonical equality по нормализованным структурам, а не сырым JSON строкам. Полностью потерянный ответ/503: не генерировать новый operation_id автоматически, показать uncertain, прочитать актуальную историю и/или повторить тот же запрос только по явному действию; не затирать draft. Без operation_id blind retry запрещён. Применимость механизма к create set: name unique, UI при неопределённом исходе перечитывает list; не вводить отдельный idempotency key для create.

## 4. REST API v1 — предлагаемый контракт

Все маршруты Bearer, JSON, существующий error envelope/request_id, extra=forbid. Нормативные маршруты сохраняются. Следующие endpoint реализованы на ветке stage4; исходное проектное описание сохранено, сверять текущий контракт с OpenAPI и docs/api.md. Публичные read DTO не раскрывают SQL PK отдельных object rows, S3 keys или journal internals.

| Метод и путь (prefix /api/v1) | Запрос | Успех |
|---|---|---|
| GET /projects/{project_id}/assets/{asset_id}/annotation-sets | limit/offset | 200 Page<AnnotationSetRead> |
| POST /annotation-sets | project_id, asset_id, name, task_kind | 201, Location |
| GET /annotation-sets/{set_id} | — | 200 AnnotationSetRead |
| GET /annotation-sets/{set_id}/revisions | limit/offset | 200 Page<RevisionSummary> |
| GET /annotation-revisions/{revision_id} | — | 200 RevisionRead |
| POST /annotation-sets/{set_id}/revisions | base_revision_id, optional operation_id, image_labels[], objects[] | 201/200 replay, Location |

AnnotationSetRead: id/project_id/asset_id/name/task_kind/latest_revision_id/latest_revision_no (null if none)/created_at/updated_at/state/is_editable. RevisionSummary: id,set_id,revision_no,parent_revision_id,created_at,status,image_label_count,object_count,operation_id (nullable). RevisionRead: summary + image_labels[{class_id}], objects[{id,class_id,kind,geometry:{x,y,width,height}}], classes_snapshot[{id,code,name,color_hex,kind,class_revision}]. API returns UUID strings, ISO UTC, no internal row IDs. Derived counts and state calculated from committed snapshot. Empty sets can be read without loading image or history.

Example create:
```json
{"project_id":"a0000000-0000-4000-8000-000000000001","asset_id":"a0000000-0000-4000-8000-000000000002","name":"Дефекты","task_kind":"mixed"}
```

Example first save:
```json
{
  "base_revision_id": null,
  "operation_id": "a0000000-0000-4000-8000-000000000003",
  "image_labels": [{"class_id":"a0000000-0000-4000-8000-000000000004"}],
  "objects": [{
    "id":"a0000000-0000-4000-8000-000000000005",
    "class_id":"a0000000-0000-4000-8000-000000000004",
    "kind":"bbox",
    "geometry":{"x":10.0,"y":20.0,"width":70.0,"height":45.0}
  }]
}
```

Second save sends full snapshot with base=current UUID. Explicit empty: both arrays [], base required. RevisionRead includes classes_snapshot generated by server, never trusted client input. Pagination default20, stable order set created_at DESC,id ASC; revision_no DESC, id ASC. Counts queried in batch, no N+1. Future API compatibility: existing /assets/{id} metadata PATCH stays unchanged.

| HTTP | Stable error code (proposed) | Meaning |
|---|---|---|
| 401 | HTTP_401 | invalid/missing token |
| 404 | ANNOTATION_SET_NOT_FOUND / ANNOTATION_REVISION_NOT_FOUND / PROJECT_NOT_FOUND / ASSET_NOT_FOUND | unknown/soft-deleted inaccessible resource |
| 409 | ANNOTATION_SET_NAME_CONFLICT / REVISION_CONFLICT / OPERATION_ID_CONFLICT / ASSET_NOT_LINKED | conflicts, no mutation |
| 422 | VALIDATION_ERROR / INVALID_ANNOTATION_GEOMETRY / INVALID_ANNOTATION_CLASS / INVALID_TASK_KIND / DUPLICATE_ANNOTATION / INVALID_ANNOTATION_FILTER | DTO/business validation |
| 413 | REQUEST_TOO_LARGE | body limit before parse |
| 503 | ANNOTATION_RECOVERY_REQUIRED / ANNOTATION_WRITE_UNCERTAIN / ANNOTATION_STORAGE_UNAVAILABLE | fail-closed or unknown commit |
| 500 | INTERNAL_ERROR | unexpected, generic public message, safe log |

Choose one domain error type AnnotationError(status,code,message,details), shared exception handler. Do not leak token, storage internals or full annotation payload in logs. Validate auth and CORS preflight for new paths. Existing error codes in old API not changed.

### 4.1 Gallery filters
Add optional class_id (UUID, single class MVP) and annotation_state=unstarted|empty|annotated to existing GET /assets and GET /projects/{project_id}/assets, and optional include_annotation_summary=true for project gallery badges. Without new params retain existing Stage 3 response shape, pagination/sort, default query budget. Explicit project scope required for annotation filters/summary; global /assets without project_id + any annotation filter → 422, no cross-project leakage. In global UI disable controls until a project selected. Project route uses path project; global route uses query project_id. Unknown or foreign-project class → 422; archived class of same project valid for filtering historical latest refs.

State across current sets of that project/asset:
- unstarted: no saved revision in any set (including no sets).
- empty: at least one saved revision, every latest saved revision has zero labels and objects.
- annotated: at least one latest saved revision has >=1 label or bbox.
No query of previous revisions for current filtering. Class filter matches ANY image label or object with class_id in ANY latest revision. AND with annotation_state and all existing filters, not OR. Repeated set matches count Asset once (EXISTS, not multiplying joins). If include_annotation_summary=true return optional per-list-item annotation_summary {state,set_count,saved_set_count}, omitted by default for strict existing DTO compatibility; not added to immutable AssetRead. Page count uses exact same predicates. Sorting stable tie-break id, no BLOB/preview load. No promise of snapshot across separate pages under concurrent edits. UI reset offset on filters change, cancel stale GET, refresh after revision/link action.

## 5. SQL design (SQLite / PostgreSQL 17)

### 5.1 Additive 0004_annotation_revisions (proposed)
Reuse 4 existing tables. Add annotation_revisions.classes_snapshot JSON, annotation_revisions.operation_id String(36) nullable, object_annotations.object_key String(36), unique(set_id,operation_id) for non-null via ordinary nullable unique index (multiple NULL allowed), unique(revision_id,object_key). Keep parent_revision_id and row PK. Required invariants non-null object_key and classes_snapshot for all new records, verified before accepting writes. Implement with portable additive columns/backfill/constraints; consider SQLite batch migration FK impact on dataset_items → revisions, don't disable FK silently. If old annotation tables contain rows, preflight counts and validate; Stage 0–3 API did not write them, but manual/populated data cannot be assumed empty. Conservative gate: reject unsupported legacy annotation rows with actionable error before migration mutation; preserve DB unchanged, define separate reviewed backfill rather than fabricate historical class snapshots. If fixture proves valid legacy data format, write explicit backfill plan/tests first. No destructive cleanup/automatic downgrade. Do not add FK from set to latest revision blindly (circular table dependency); enforce same-set latest/parent relation transactionally, check integrity/readiness for dangling pointer. Keep existing DB FKs/uniques/checks. Add indexes for reverse lookup (class_id,revision_id) on labels/objects if justified by EXPLAIN, (revision_id) object lookups covered by unique; reuse set pair and revision_no indexes, avoid duplicates. Upgrade 0003 populated catalog/Asset to 0004 with bytes/SHA/metadata/links/seed preserved; clean SQLite/PG head, downgrade only disposable test DB where explicitly supported. Validate actual migration head in annotation readiness; AUTO_MIGRATE=false old head must fail closed for Stage 4, no silent write. CLI seed allow 0004 only after schema compatibility test; dry-run no migration/no writes.

### 5.2 Atomic operations
Do not compose independent repo calls across transactions for write validation. SQLAnnotationRepository uses one connection/transaction per create/save, domain validation receives rows fetched in that same transaction. PostgreSQL: lock project row (active), existing project_assets row, set row, referenced class rows sorted by UUID, consistent ordering project → link → set → classes. For create, lock project/link before name uniqueness check. Existing DELETE project, unlink and class PATCH/archive acquire the corresponding row update locks; audit their actual ordering and adapt only if necessary to avoid deadlocks; verify with real interleavings. SQLite: begin write transaction with BEGIN IMMEDIATE before reading state (bounded busy timeout, classify busy/storage failure as 503 rather than stale unless actual mismatch), preserve PRAGMA foreign_keys=ON, commit/rollback exactly once. Do not acquire DB lock during HTTP/image decode; parse/shape validation before transaction, relational validation inside.

Save transaction:
1. Load set, active project, membership, class rows, original dimensions; lock/read actual committed values.
2. Check optional replay (same payload) and base; no writes on invalid.
3. Validate task/geometry/class scope/activity, create snapshot; allocate revision id and revision_no=current+1.
4. INSERT revision, labels, objects (fresh row PK, stable object_key); batch inserts.
5. CAS UPDATE annotation_sets WHERE id AND latest_revision_id matches base (IS NULL for first), updated_at; require rowcount=1.
6. INSERT audit event in same transaction, commit; no visibility of partial revision.
7. Return persisted DTO after commit. Translate expected unique/stale conflicts carefully, do not turn arbitrary IntegrityError into 409. Bounded lock/deadlock/serialization errors return 503/reconcile or documented safe retry only if transaction known rolled back. Rollback all rows + audit on any failure. Create set analogous with audit + unique name.

SQL read history reconstructs full DTO in <=4 statements (revision+set/access, labels, objects, optional lookup) independent of number of objects; no original data. Set list/summary count and page use aggregates/subqueries. Proposed regression budgets: unfiltered Stage3 <=existing 2/3 statements; filtered project gallery <=5 including class validation, optional summary; set list <=4; revision list <=4; revision detail <=4. Count using SQLAlchemy before_cursor_execute scoped listener, separate from migration/fixture queries; document exact final counts and EXPLAIN on PG. Measure 1/20/100 page sizes, 1000 catalog with annotation distribution, no per-item SELECT.

## 6. SILO/S3 design

No SQL dependency. Keep existing prefix and data layout. Records proposed per normative TZ: records/annotation_sets/<uuid>.json, records/annotation_revisions/<uuid>.json; revisions include full canonical payload and class snapshot; system/annotations/transactions/<uuid>.json durable intent; audit follows existing records/audit schema/key. Versioned docs with UUIDs, UTC and schema_version consistent with existing format; no bucket/path from user input. Catalog/Asset/Annotation share one writer lock per process/prefix, never separate lock for annotation. Factor explicit coordination boundary if necessary, without spreading new direct accesses to private dicts/locks. Existing Catalog/Asset dirty flags and startup replay need cross-component extension: one global uncertain gate stops all affected catalog/asset/annotation mutations and inconsistent reads until replay; readiness/status 503, liveness remains alive. Catalog and Asset already coordinate some dirty states; verify all directions (catalog failure → annotation, asset failure → annotation, annotation failure → catalog/asset). Prevent multiple simultaneous pending intents across domains. Startup under same lock: catalog replay/load, asset replay/load, annotation replay/load; validate impossible combinations of pending intents fail closed before writes. If a single valid intent exists, recover deterministically. Check restart from Stage3 bucket without annotation keys, no migration destructive writes.

Write algorithm (create/save):
- lock, ensure all relevant components ready; validate project/link/class/base, operation replay; build before/after set, immutable revision, audit, operation identity and canonical payload; no mutation yet.
- durable PUT intent, with complete deterministic IDs/payload; write immutable revision (if exists, compare canonical content; never overwrite differing bytes), then set latest pointer (before/after compare, reject external divergence), then deterministic audit, DELETE intent, publish coherent in-memory indexes.
- if any result uncertain including lost response from PUT/DELETE, mark shared recovery gate, 503, don't serve speculative state and don't auto-repeat mutation.
- replay validates intent schema/kind/id/key bounds, relationships, allowed before/after, next revision, payload/hash and audit identity; complete exactly once. If intent deletion succeeded but response lost, rebuild committed indexes on restart. Unreferenced revision only if corruption/outside supported write, fail closed and report (no automatic deletion). Bad JSON/missing/different revision, conflicting operation IDs or invalid latest/parent → fail closed, no arbitrary repair.
- create set writes no revision, uses analogous before=null/after intent. No duplicate audit on restart. No BLOB copied/deleted by annotation writes.

Indexes rebuilt from bucket after replay: sets_by_pair, set_ids_by_name, revisions_by_set/number, latest_by_set, operation_by_set_id, current class memberships and state per project/asset. Index only summaries needed for reads/filtering (avoid retaining all geometry across historical revisions if unnecessary); GET detail fetches exact revision JSON and validates. Startup can scan documents, one-time; gallery requests no LIST or per-Asset GET, no reading original bytes. Track RAM/startup/GET counts with Fake S3 and real SILO load. Define corruption diagnostics for referential/chain violations, bounded by chosen load; full orphan inventory and repair remain Stage 6. Test uncertain PUT/GET/audit/delete physical TCP and deterministic replay, not only simulated SDK exceptions. No distributed multi-writer guarantee.

## 7. Application architecture and module map

| Layer | Proposed files / change |
|---|---|
| Domain | backend/app/domain/annotations.py (typed records, geometry, snapshot, errors, policy) |
| Ports | backend/app/storage/contracts/repositories.py (AnnotationRepository, query/DTO contracts) |
| Services | backend/app/services/annotations_service.py (orchestration without provider introspection) |
| SQL | backend/app/storage/sql/annotation_repository.py, models.py, migration 0004_annotation_revisions.py; minimal existing catalog/asset changes for locks/filter |
| S3 | backend/app/storage/s3/annotation_repository.py, shared coordination helper if needed, minimal catalog/asset changes |
| REST | backend/app/api/v1/annotations.py, schemas/annotations.py; existing asset list params additive; bounded JSON middleware |
| Composition | backend/app/main.py, api/v1/system.py, settings, seed CLI compatibility |
| React | frontend/src/features/annotations/ (Editor, Canvas, history, draft reducer, coordinate math); shared/types/annotations.ts and shared/api/annotations.ts; gallery integration |
| PySide6 | frontend_2/app/api/annotations.py; frontend_2/app/ui/annotations/ (page, canvas, draft model, controls); reuse ApiClient/QThread and gallery integration |
| Tests | backend/tests/{unit,contract,integration,support}, frontend/tests/e2e, frontend_2/tests, scripts/ (see matrix) |

Proposed port methods typed: list_sets(project_id,asset_id,query); get_set(set_id); create_set(command); list_revisions(set_id,query); get_revision(revision_id); append_revision(set_id,command); check_ready(). Reuse CatalogPage or provider-neutral generic Page, no FastAPI/SQLAlchemy/boto3 imports in domain/ports. No public mutable repository dictionaries. Asset filters may use provider-specific join/index within adapter, not N+1 calls to service. Service centralizes pure validation but repository validates current relations within atomic transaction/lock. Composition creates repositories once per lifespan; no connection at import time. Existing storage status/self-test schema and binary endpoints unchanged except readiness checks.

## 8. UI/UX (both independent clients)

Entry: a permanent embedded «Аннотации» tab in both existing frontends, not a modal dialog, separate window or app. The tab has its own project selector, paginated/filterable asset list, set/history selector and editor canvas. Gallery tile/card «Разметить» navigates to this tab with the selected project/asset; if no project, explicitly select a membership, never guess. Direct tab navigation works independently of Gallery. Existing viewer/download/membership/description remain independently usable. Editor: left sets/history and class list, central original-resolution image+overlay, right image labels/object list and coordinate fields, toolbar select/draw/pan/zoom/fit, visibility toggles, save/cancel, current revision/read-only/draft indicator. Layout adapt to window size, list scroll; no giant combined AssetsPanel or MainWindow. User may switch classification/detection/mixed set at creation; unsupported controls disabled. Select current latest vs historical read-only; "На основе этой ревизии" builds new draft against actual latest, with historical content, explicit confirmation.

### 8.1 Geometry/UI interaction
Use one transform viewport = translation + scale * original pixels; fit scale min(viewW/W,viewH/H); inverse pointer p=(screen - offset)/scale. Zoom anchored under pointer; pan does not modify saved coords. React SVG overlay viewBox 0 0 W H over same image transform (or equivalent tested canvas); CSS display and original ratio consistent, devicePixelRatio accounted if canvas. Qt QGraphicsScene coordinates equal original pixels, pixmap first frame, mapToScene for pointer. Do not draw on original raster or store view coordinates. Fit/reset and arbitrary window resize don't change bbox. Drag normalize min/max endpoints then clamp within original; ignore zero/small click-only rect, no hard minimum original pixel beyond positive size. Selected handle resize, move bounded, manual x/y/w/h field edits, class change, Del deletes selected object, Esc cancels current gesture; pan mode/middle drag and wheel zoom, not accidentally draw. Keyboard shortcuts disabled while typing. Stroke width/handles/label font remain readable in screen pixels, adaptive overlay visibility; historical snapshot color vs current class list. Test reverse drag, fractional coords, boundary, zoom/pan/rescale, DPR and mouse mapping. Only use verified /display, confirm dimensions match Asset; on unavailable/corrupt display disable geometry editing, don't draw on thumbnail fallback.

### 8.2 Draft state and recovery
One draft per currently opened set/base; immutable loaded snapshot, local editable copy, dirty/validation status, saving lock, error/uncertain state; Save disabled while pending, no concurrent duplicate UI sends. Explicit save and cancel; unsaved warning on set/revision/project/image change, close/disconnect. No autosave and no local persistent drafts in MVP. On 409 keep local draft, show server latest vs base; user can reload/discard or explicitly copy draft into new current base after review; never silently overwrite/rebase. On 503/network loss retain operation_id and draft, re-read latest/history and reconcile; explicit retry same operation only. Read responses guarded by session/selection and abort stale requests; mutations never retried silently after timeout. History read-only. Archived/invalid references marked, replacement/removal before new save. Refresh gallery summary after successful save. Token/disconnect should cancel GET and close or disable editor while preserving explicit unsaved decision. No stale callback into destroyed Qt widgets; queued main-thread slots and cleanup, native exit code required.

### 8.3 Specific implementations
React: types, API wrapper using existing shared client, cancellable GET AbortController, local reducer for draft, pure geometry functions, independent feature component, CSS consistent with gallery. Build TypeScript strict, existing E2E unchanged. Add accessible labels/buttons and keyboard navigation; deterministic browser E2E draws real bbox via pointer interactions and asserts persisted coordinates through REST.
PySide6: pure Python draft/geometry model testable without window; QGraphicsView/QGraphicsItem overlays, one persistent pixmap item, Qt signals for selection and edits, existing MainWindow request/QThread lifecycle or reusable controller; no blocking network on GUI thread, close and deleteLater safely. Real GUI E2E QTest pointer/keys and embedded annotation-page buttons, not substitute direct API mutations. Use explicit ownership and deferred deletion tests (Qt native stability regression).

## 9. Пакеты разработки и порядок

| Пакет | Реализация | Gate / deliverable |
|---|---|---|
| 4-A | Закрепить DTO/errors, pure geometry/class/task/normalization, миграционный preflight, operation replay policy; подготовить shared fixtures | unit contract, schema design review, без заглушек API |
| 4-B | 0004 + SQL repo, transactions, locks, audit, seed compatibility, query filters | SQLite and real PG migration/CRUD/race/rollback/query budget |
| 4-C | S3 repo + shared recovery coordinator, durable intents, index/state/filters | fake and real SILO parity, restart, physical TCP recovery |
| 4-D | REST routes/schemas/service wiring/readiness/JSON limit and filter API | shared REST suite on all 3, auth/CORS/negative/limits |
| 4-E | React editor+gallery, pure transforms, live E2E | build, browser real 3 profiles, conflict and draft |
| 4-F | PySide6 editor+gallery, worker lifecycle, Qt unit and live E2E | stability, 3 real profiles |
| 4-G | Full regression, performance, integrity, architecture and docs, Closeout/PR | single full runner, logs/SHA/cleanup, no target certification |

To avoid many tiny iterations, combine 4-A/B/D local SQL into first substantial packet (domain, migration, SQL, initial REST), then 4-C/complete parity, then 4-E/F as coordinated GUI package, then 4-G. Do not advertise partial route as complete provider parity. Each packet: tests committed before/with code, docs updated to factual SHA, Windows gates may run in one batch. Code-only vs observed PASS explicit. Final implementation depends on results, not arbitrary test-count forecast. No commit to master until PR acceptance. Do not start Stage 5.

## 10. Acceptance and change control

[Detailed test matrix](stage4_test_matrix.md). Proposed single entry scripts/test_stage4_final.cmd --full (not created yet), full prior Stage3 Closeout + new mandatory gates, isolated tests with cleanup, report actual child exit codes. Existing 9 groups retained, no duplicate standalone full runner after combined success. Fast targeted --local/--profile diagnostics planned. New release resource limits are not asserted: development host p95 and CPU/RSS recorded; NFR-04/05 target remains 6.5.

DoD: FR/UC traceable and all three stores and both real GUIs; migration clean/upgrade + seed; immutable revision history and class snapshots; races and S3 physical failures recovery; geometry/filter parity and bounded queries; body limits/auth/readiness; previous Stage0–3 regression; Git audit and diff; documented known residual risks. No expected negative status counted as failed test; no skipped counted as passed; required provider skip means incomplete. Preserve source SHA, full log, structured JSON metrics where feasible, exit codes, environment, cleanup; do not publish secrets. TARGET and CI/CD not included in Stage 4 acceptance; release obligations unchanged.

## 11. Decisions for owner verification (before coding)

Proposed defaults, not normative changes:
- task_kind classification/detection/mixed; immutable set name/kind, no destructive set deletion; names NFKC case-sensitive.
- Save full snapshot with server revision id, client logical object UUID, optional operation_id for reconciliation; class snapshot per revision.
- Archived/incompatible classes read historically; any new revision must remove/reassign invalid refs. Unlink preserves read-only history, reattach allows editing; soft-deleted project inaccessible via API.
- Empty saved revision distinct from unstarted, current filters scoped to project, class_id matches latest any set only. Single class filter MVP; multi-label editing unrestricted within limits.
- First frame original coordinate grid; no EXIF transpose; float64; no silent clipping server.
- 4 MiB JSON, 1000 labels, 10000 objects, pages max100 provisional guardrails; SQL query budgets and load fixture are engineering gates, not amendments to FR/NFR.
- Migration preflight rejects unsupported manually populated annotation history rather than invent snapshots. 0004 implementation and compatibility to be verified in 4-A/B.

All decisions can be reviewed before implementation; if changed update this plan and shared tests simultaneously. No code or tests executed as part of writing this plan. Read-only source inspection confirms baseline only.

## UI clarification — owner approved 02.12.2026

React AnnotationsPanel and PySide6 AnnotationPage are permanent application tabs «Аннотации»; no AnnotationDialog or separate editor window. Keep internal canvas, class selector, history, object properties and geometry as small modules. Independent project/image navigation within tab, Gallery «Разметить» shortcut selects project/asset, dirty-state guard on tab/project/image/set/revision navigation and disconnect. E2E must test direct tab entry, gallery shortcut, paging and dirty guard. Backend first; UI package later.

## Пакет 1 — текущая реализация

3583043 и последующий тестовый коммит: pure annotation domain, additive 0004, SQL append/CAS и history, snapshot, replay, шесть REST routes, bounded JSON, readiness для SQL, seed compatibility. Тесты добавлены в discovery и существующий PG runner. Фильтры галереи, S3 и GUI пока не реализованы; нет заявления о паритете или приёмке. Численные budgets, interleaving unlink/archive/delete, physical faults и полный набор 63 сценариев ещё предстоит подтвердить. API использует типизированный repository dependency (отдельный pass-through service пока не введён); domain validation общая, relational checks в транзакции. Встроенная вкладка «Аннотации» обязательна в GUI пакете. Диагностика: scripts/test_stage4_sql.cmd [--local].

## 02.12.2026 — первый Windows-прогон SQL slice

Tested SHA e6180c45083e35879e68486a2225b498c604dc45. User-provided console log: local dependencies PASS; 42 passed in 5.72s; real isolated PostgreSQL17 migration 0001→0004 PASS, five Stage3 Asset cases passed in 2.74s, 10 deselected, container cleanup PASS, wrapper exit 0. **Stage4 PostgreSQL annotation test NOT RUN**: legacy runner default -k postgres_stage3 excluded the mandatory Stage4 node. Previous wrapper success marker is insufficient. Local worktree had staged deletion .run/Frontend.run.xml and untracked .run/Frontend (Vite).run.xml; no source-code changes were reported, but not a clean-tree acceptance.

Correction: explicit --stage4-annotations selects the required pytest node and requires a passing, non-skipped JUnit result. The SQL wrapper now requires both legacy PG and annotation gates; --postgres-only runs only the missing real PG scenario. Mock runner tests cover exact selection and reject skipped/missing/wrong/failure/error/malformed reports. Tests of this correction NOT RUN yet. No application code changed. Stage4 SQL partial evidence only; S3, filters, GUI, cross-operation races and query-budget gates remain open. TARGET/CI/CD Stage6.5.

## 02.12.2026 — mandatory real PostgreSQL gate PASS

Tested de4e5ee943d0e7d9d1e1abc7098879a075385e10, user Windows console: fix_portability PASS, dependencies PASS, exact PostgreSQL17 annotation parity/concurrent save collected 1, 1 passed in 1.57s, migration 0001→0004, JUnit gate accepted, disposable container stopped, exit 0. Combined with earlier local 42 and PG Asset 5 on e6180c4, initial SQL slice validated; cross-operation races, query budgets, and runner unit additions remain open. Worktree cleanliness not shown after portability repair. No TARGET/CI/CD.

4-C implementation started: S3 immutable JSON, durable annotation journal, shared catalog writer lock/recovery and RAM summaries, startup chain checks, exact REST parity and fake fault injection tests. CODE / NOT RUN. Physical TCP, corruption matrix, filter integration and GUI remain open.

## 4-C / 4-D — code update, NOT RUN

S3 journal/history and shared lock/recovery in 6964825; project-scoped current annotation filters, opt-in summary, SQLite/PG correlated EXISTS and S3 RAM summary integration, shared filter tests on three providers, exact real SILO annotation node with JUnit skip rejection, test_stage4_backend.cmd [--local]. Default Asset list omits annotation_summary; class matches latest only. New gate runs focused tests and both mandatory real-provider nodes, not full Stage3. New code and test runners NOT RUN. Remaining: physical TCP annotation journal faults, cross-domain concurrent unlink/archive/delete and corruption validation, query-budget/EXPLAIN and representative load, both embedded GUI and final regression. No claim of complete 4-C/4-D acceptance. S3 summary indexes store class IDs/digests per revision, not full historical geometry. TARGET/CI/CD unchanged.

## 02.12.2026 — backend parity slice PASS

Tested SHA e8309a66edc73cefade6f92f329ad3e75858dc40; user Windows log: 60 local passed in 5.84s; exact real PostgreSQL17 annotation parity/concurrency/filter node 1 passed in 1.82s, 0001→0004; exact disposable SILO annotation parity/concurrency/filter/restart node 1 passed in 2.10s; both JUnit gates and container cleanup PASS; wrapper exit 0. Negative 401/409/422 expected. Fake S3 pre/post phase faults covered by local suite, not physical TCP faults. Worktree reports staged .run/Frontend.run.xml deletion and untracked same path; not clean-tree acceptance. Restore index/worktree or review local config before final. Initial backend parity validated, not complete Stage4. TARGET/CI/CD remain 6.5.

4-E React initial embedded annotation workspace, independent navigation, SVG geometry, draft/history and operation replay implemented in code. Build/live GUI tests pending. 4-F remains open until its code commit.

4-F initial embedded PySide6 AnnotationPage/Canvas and HTTP wrapper added. Uses MainWindow queued worker/session lifecycle; project/image selection, label/object operations, history and explicit conflict retry. Revision detail response cap is opt-in 32 MiB, legacy API cap unchanged. CODE / NOT RUN; native lifecycle and live tests required.

UI static review corrections: Qt bounds handling, shared native scene ownership, tab dirty navigation, refresh summaries/classes after save; React suppress invalid geometry overlay and require verified display. Native widget and geometry tests committed; Windows execution pending.

## 4-E / 4-F initial GUI implementation — CODE / NOT RUN

React and PySide6 permanent Annotations tab, Gallery shortcut (requires explicit selected project), first-frame display, labels and bbox pointer/numeric editing, set/history selection, dirty guard, save/conflict/explicit same-operation retry. Added native geometry/ownership/navigation tests and isolated Playwright/Qt E2E on three providers via scripts/test_stage4_gui.cmd [--local]. Existing runner default selections preserved; new --annotations modes check mandatory Playwright JUnit or native child evidence and exit. Actual Windows build, native and E2E NOT RUN. Initial E2E does not cover all 13 G categories; resize handle, uncertain write through GUI, historical rebase, archived reference refresh, filtering in Gallery itself, and native stability full gates still require Closeout. Backend PASS remains on e8309a6. No CI/CD or TARGET.

Current first GUI gate: scripts/test_stage4_gui.cmd. Existing Stage3 runner imports preserved with lazy Stage4-only report checker; no old test selection changed. UI package not yet tested. Further functional gates remain as listed in §10 and matrix.

## 02.12.2026 — initial GUI gate PASS

Clean worktree at 06cdc3041114c9be5af28c22bc3ab302eebb3587. User Windows log: dependency PASS; TypeScript/Vite v6.4.6 build PASS (1590 modules, 1.02s); mandatory-result gate 5/5 in 0.04s; native geometry/ownership/navigation 5/5 in 0.075s. Real Chromium SQLite/PostgreSQL17/SILO: one mandatory case each, 1.7/1.8/1.8s (2.2s each including runner), JUnit accepted. Real native Qt SQLite/PostgreSQL17/SILO: 3/3 mandatory child markers, exit confirmed. GUI INITIAL 6/6 PASS, wrapper exit 0. SQLite temporary lock released on cleanup retry 2/12; Qt offscreen propagateSizeHints warning nonfatal. No TARGET/CI/CD. This is initial GUI acceptance only, not full Stage4.

Closeout packet: project-scoped class/state filters and summary directly in both galleries, clear on project scope change, refresh on return from annotation tab; both real E2E cases now assert gallery filtering. CODE / NOT RUN for new changes. Earlier GUI evidence remains at exact SHA above.

## Closeout packet 2 — CODE / NOT RUN

Shared cross-operation replay, independent-set and unlink/archive/kind/project-delete races on all three providers, historical restore; SQL actual 100-image fixture, 1/20/100 filtered page budget 3/4 SELECT and actual EXPLAIN on SQLite/PG; 4MiB/+1 JSON with declared and streamed bodies plus ASGI disconnect; fake corruption startup refusal; isolated physical backend→SILO TCP cuts at five annotation journal phases (PUT body prefix or DELETE pre-dispatch), audit exactly once and same operation retry, original SHA and fail-closed gates. Physical after-commit lost responses still not covered by this proxy (fake before/after faults previously PASS). scripts/test_stage4_closeout.cmd combines focused backend, six GUI groups, physical TCP, full Qt stability independently; not final Stage0–4 acceptance. All newly committed checks NOT RUN. Annotated 1000-Asset workload, remaining GUI scenarios, physical post-commit response losses, comprehensive security and final regression/audit remain open.

Closeout followup: explicit read-only reconciliation of uncertain save by operation_id, parent and canonical labels/objects in both GUIs; no implicit retry or automatic overwrite. React E2E sends real POST and discards response via Playwright; Qt E2E sends real HTTP then raises synthetic transport error at client boundary. Both confirm via history and restore historical content as a new revision. These are client-level lost-response tests, not physical post-commit S3 cuts. Gallery stale class-request guard corrected. Physical runner uses a bounded HTTP helper that preserves expected 503 status rather than success-only Stage3 request. CODE / NOT RUN.

## 02.12.2026 — focused Closeout PASS (observed Windows)

Tested clean SHA 1e5394983d4f845308b468eb8c3d49fde4038edb. User log: 70 local tests in 11.10s, real PostgreSQL17 1 passed in 7.73s (0001→0004, EXPLAIN, 3/4 SELECT limits 1/20/100), real SILO 1 passed in 3.34s (shared races/replay/filter/restart); both disposables stopped. React build PASS 1.03s, gate checks 5/5, local Qt 5/5, Chromium SQLite/PG/S3 3/3, Qt native live SQLite/PG/S3 3/3. Physical pre-commit S3 phases intent/revision/pointer/audit/delete PASS, four cuts each, pending before restart 0/1/1/1/1, all zero afterward, retry 201/200/200/200/200, cleanup true. Qt full stability 23/23 processes, 20×7+3×56=308 executions; exit 0. Outer 4/4 PASS, exit 0. Offscreen size-hint warning nonfatal; SQLite cleanup retry successful. No TARGET/CI/CD. Not final acceptance.

Next packet CODE / NOT RUN: annotated workload extends existing disposable 1000 genuine PNG fixture; seven project list/filter scenarios, exact IDs/counts/summaries, 5+30 samples, 100 historical revisions plus 10000-object append/read, CPU/RSS inherited from existing runners. Physical proxy additionally forwards interim 1xx and drops final successful PUT/DELETE response, five new post-commit cases. Prior defaults remain unchanged. Maximum label storage workload and remaining GUI/security matrix need explicit review; no final attestation inferred.

Consolidated runner: scripts/test_stage4_final.cmd --full. Group 1 focused Closeout (now 10 physical cuts); group 2 existing nine-group Stage0–3 regression with opt-in annotation augmentation of the three existing 1000-image loads (no duplicate upload corpus); group 3 clean Git and history audit. Additional actual TCP unit tests verify successful provider response loss, interim 100 and non-2xx passthrough. Domain limits 1000 labels/10000 objects and SQLite route authorization/immutability/negative schemas added. New code NOT RUN; final regression gate is not itself a claim that every matrix row is complete. Remaining verification: maximum labels persisted on each provider, UI resize/pan/invalid-display/archive and full migration/security scenario coverage, final architecture audit; review evidence before acceptance. TARGET and CI/CD remain 6.5.

Load clarification: the full annotated gate now persists and reads back 1000 distinct labels and 10000 bbox objects together, on each provider, after creating 1000 real project classes. Diagnostic smoke uses 20 historical revisions and a smaller 2-label/100-object payload, explicitly not full. Both verify exact payload and previous revision immutability. CODE / NOT RUN.

## 02.12.2026 — first consolidated Stage 0–4 regression FAILED (test contracts)

Observed Windows run on clean f2fa2c1c4dd82be8180f9637d54dd1b70d4936ed, Python 3.12.10, 24 logical CPUs / 127.37 GiB RAM, SSD TEMP. Final exit 1, outer 2/3, baseline 3/9 (groups 02, 06, 09 pass; 01, 03, 04, 05, 07, 08 fail). Do not mark Stage 4 accepted. Focused Closeout 4/4 passed: 72 local tests in 12.16s; PG17 parity 1 passed in 7.92s, SQL 3/4 SELECT budget; SILO parity 1 passed in 3.68s; React build 1.10s, both GUI provider matrices 6/6, Qt stability 23/23 processes (308 executions). Physical S3 pre/post-commit faults 10/10, four cuts per phase (40 total), journal empty after every restart, one revision/audit and preserved original SHA, cleanup true. Intent pre-commit retry HTTP 201; other nine HTTP 200. Git audit 1748 text blobs PASS. SQLite annotated load FULL PASS: 1000 PNGs; 333 unstarted / 333 empty / 334 annotated; exact pages and two sampled original SHA checks; 101 revisions; 1000 labels + 10000 objects persisted and read back; 100 historical append/read 1.945s, maximum payload append/read 0.549s; base catalogue p95 14.028ms; seven annotated p95 values 17.239 / 16.864 / 19.261 / 18.518 / 19.680 / 19.477 / 19.073ms (unfiltered/unstarted/empty/annotated/class_0/class_1/combined), all below 2000ms. Backend peak working set 136.67 MiB, CPU 37.891s, load wall 103.067s, SQLite 1024.41 MiB. PG and S3 full loads blocked before actual workload by failing wrapper unit tests; no performance claim.

Seven unique failures: two provider wrapper static tests failed because the expected full command omitted the explicit %ANNOTATION_LOAD% suffix; five legacy MemoryS3 journal tests failed in fixture construction due to missing public catalog.writer_lock. Full backend reported 478 passed / 24 skipped / 7 failed in repeated runs. Correction: synchronize the wrapper assertion with the exact opt-in flag contract, exercise annotation argument parsing, and provide the same RLock through the public fixture attribute, asserting identity. No runtime code, migration, workload threshold, or journal assertions changed. Correction NOT RUN; rerun the two focused unit modules before consolidated final regression. Existing physical evidence remains attached to the tested SHA. TARGET and CI/CD still deferred to Stage 6.5; final architecture/requirements and remaining GUI coverage review open.

## 02.12.2026 — latest observed regression

Stage 0–4 final gate 3/3 PASS, baseline 9/9, focused 4/4, exit 0 at 9f197886c27978d183734f764fd90eb94ffcb6d7. Full backend 485 passed/24 skipped, both GUI matrices 6/6, physical annotation TCP 10/10, annotated 1000-Asset loads 3/3 including maximum 1000 labels + 10000 objects. [Detailed evidence](stage4_acceptance.md). This supersedes older NOT RUN/FAILED entries as current regression status, not as proof of every individual matrix row. [Remaining audit](stage4_final_audit.md); TARGET/CI/CD Stage6.5.

## 02.12.2026 — additional coverage gate PASS

Owner-provided Windows log (1105 logical lines), clean SHA `20754e2d70ca5d996f27a32e3e39d7c90f9f58e0`, command `scripts/test_stage4_audit.cmd`. Final GROUPS PASS=5 FAIL=0 EXPECTED=5, explicit exit 0. Group 1: local 73 passed (10.30s), real PG17 mandatory node 1 passed (8.82s), real SILO node 1 passed (4.04s), isolated containers stopped. PG populated 0003→0004 / legacy refusal marker PASS; same catalog/assets/blobs/previews/memberships/audit snapshot, unchanged original bytes, old head ready503, new head ready200. JPEG EXIF and multi-frame TIFF original-grid display/edge bbox/original bytes shared checks passed, including explicit PG and S3 markers; all six annotation routes auth missing/invalid, immutable routes 405, CORS 200/400 and malformed JSON 422 without new revision. PG EXPLAIN and fixed 3/4 SELECT at limits 1/20/100 PASS. Group 2: React build 1.12s, gate 5 passed in 0.03s, local Qt 6 passed in 0.069s, Chromium SQLite/PG/S3 3/3 (5.1/5.5/5.4s), native Qt SQLite/PG/S3 3/3. Extended cases: real pointer move/resize, reclassification, delete, multi-label, classification/detection sets, toggle labels/boxes, pan/fit invariance, same operation retry, archived object removal; invalid display browser and local Qt late callback. Group 3: full backend 486 passed / 24 skipped in 39.97s. Group 4: Qt stability 23/23 processes, 20×7 + 3×57 = 311 executions, all exit0. Group 5: Git audit 1783 tracked text blobs PASS, clean diff/tree gate PASS. SQLite temporary file lock resolved on attempt2, offscreen propagateSizeHints warning nonfatal.

GitHub comparison `9f19788..20754e2`: 3 commits, 19 changed files, none under backend/app, backend/migrations, frontend/src, frontend_2/app. Earlier full 3/3 regression and 9/9 baseline with 3 full annotated workloads and 10 physical faults remain valid evidence for unchanged runtime. No additional 1000-image workload or physical fault run was performed in this coverage gate. No TARGET or CI/CD claim.

## Closeout — ready for owner acceptance

Full 3/3, audit 5/5, residual 3/3 PASS. No pending mandatory execution packet recommended; exact boundaries and unverified combinations documented in [final audit](stage4_final_audit.md). No production changes after full run; no merge or Stage 5 start.
