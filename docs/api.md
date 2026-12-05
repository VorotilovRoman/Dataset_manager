# REST API v1 — реализованные маршруты

> **Актуально 04.12.2026:** Stage 0–5 ACCEPTED / MERGED на рабочем ПК. PR #6 merged, master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`; свежий full 14/14 на `d762679495908a8fab2b7e30a4d7fbfe5583df1e`. [Stage5 acceptance](stage5_acceptance.md). Stage6 — [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), CODE NOT STARTED. TARGET/CI/CD — Stage6.5 NOT RUN.

Base path /api/v1. Swagger /docs и OpenAPI /openapi.json работающего backend — точные DTO/параметры. Health публичный; storage/catalog/asset routes Bearer.

| Метод | Путь | Назначение |
|---|---|---|
| GET | /health/live, /health/ready | Жизнь и готовность |
| GET / POST | /storage/status ; /storage/self-test | Статус и диагностический roundtrip |
| GET / POST | /domains | Список/создание |
| GET / PATCH / DELETE | /domains/{id} | Просмотр/изменение/удаление свободного |
| GET / POST | /projects | Список/создание |
| GET / PATCH / DELETE | /projects/{id} | Просмотр/изменение/soft-delete |
| GET / POST | /projects/{id}/classes | Классы проекта |
| GET / PATCH / DELETE | /classes/{id} | Просмотр/изменение/архивирование |
| POST | /projects/{id}/assets | Multipart file, optional display_name |
| POST | /projects/{id}/assets/batch | Multipart files, per-file result |
| POST / DELETE | /projects/{id}/assets/{asset_id} | Attach/detach без удаления оригинала |
| GET | /assets, /projects/{id}/assets | Каталог |
| GET | /assets/{id} | Immutable image facts |
| GET | /assets/{id}/file | Byte-exact verified original |
| GET | /assets/{id}/thumbnail | WebP preview |

Списки items/total/limit/offset. Asset limit 1..100 default20, offset≥0, q, mime_type, created_from/to UTC, sort default -created_at; global project_id. Single upload 201 new link / 200 already linked, Location и X-Content-SHA256; asset, project_id, asset_created, link_created. Batch total/success/failed/items; created/linked/already_linked/error. Default limits: 128 МиБ файл, 512 МиБ batch, 20 файлов, 80M pixels, 32 frames, preview edge320. Статусы 200/201/204/401/404/409/412/413/415/422/428/503 по операциям. Для revisioned mutations ETag/If-Match, refresh при stale. Ошибка error.code/message/details и request_id. Не логировать токен.

## Stage 3 Closeout: additive Asset v1 contract

Все маршруты требуют Bearer token; существующие AssetRead, file, thumbnail и upload не меняют JSON-контракт.

| Метод | Путь | Результат |
|---|---|---|
| GET | /assets/{id}/display | PNG первого кадра в исходном пиксельном размере, временный verified stream, оригинал не изменён |
| GET | /assets/{id}/memberships | {items:[{project_id,project_name,display_name,added_at}]} активные проекты |
| GET | /assets/{id}/metadata | {asset_id,description,revision}, ETag "rev-N" |
| PATCH | /assets/{id} | {"description":"..."} или null, If-Match "rev-N"; 200 и новая ревизия, 428 при отсутствии условия, 412 stale, 422 неправильные поля/значения |
| GET | /assets/{id}/integrity | {ok,asset_id,sha256,memberships}, 503 при повреждении |
| GET | /admin/assets/integrity?limit=5&offset=0 | {items:[{asset_id,ok,code}],total,limit,offset,ok}, limit 1..10; только read-only active Assets |

Дата фильтров — UTC; created_from/created_to включительно. Принадлежности изменяются существующими POST/DELETE /projects/{id}/assets/{asset_id}; повтор attach идемпотентен. PATCH описания не меняет SHA, original_filename или исходные факты; без произвольных ключей. Readiness/status возвращают 503 при dirty S3. Для полной диагностики сирот и job-based scan см. Stage 6. См. [Closeout](stage3_closeout.md).

## Запланировано
Stage4 annotations и Stage5 datasets/versions реализованы. Stage6 job management routes HTTP gate ACCEPTED; YOLO export ACCEPTED; deep integrity/migrate/restore PLANNED; [проект контрактов](stage6_implementation_plan.md). Не считать будущие маршруты доступными. [ТЗ §6](TZ_Image_Dataset_Manager_v1.0.md).

## Stage 4 annotation API — initial backend parity PASS

Implemented and exercised on SQLite/PostgreSQL17/SILO at e8309a6: GET /projects/{id}/assets/{asset_id}/annotation-sets; POST /annotation-sets; GET /annotation-sets/{id}; GET /annotation-sets/{id}/revisions; GET /annotation-revisions/{id}; POST /annotation-sets/{id}/revisions. Full immutable snapshot with base_revision_id, optional operation_id, image_labels and bbox objects, class snapshots; 201 new / 200 replay, 409 conflict, 422 invalid. Project-scoped GET asset lists support class_id, annotation_state=unstarted|empty|annotated and opt-in include_annotation_summary=true. No new filters without project context; default response shape unchanged. See [contract](stage4_implementation_plan.md), [actual acceptance](stage4_acceptance.md). GUI code present, tests pending; Stage 4 not fully accepted.
## Stage 4 — аннотации (реализованы, регрессия PASS)

| Метод | Путь | Назначение |
|---|---|---|
| GET | /projects/{project_id}/assets/{asset_id}/annotation-sets | Наборы в контексте проекта, пагинация |
| POST | /annotation-sets | Создание именованного набора classification/detection/mixed |
| GET | /annotation-sets/{set_id} | Метаданные набора и latest |
| GET / POST | /annotation-sets/{set_id}/revisions | История / добавление полной ревизии |
| GET | /annotation-revisions/{revision_id} | Неизменяемый snapshot |

Bearer, закрытые DTO; обязательный base_revision_id (null для первой), optional operation_id для безопасного replay; 201 new/200 replay, 409 stale/conflicting operation, 422 invalid payload, 413 >4 MiB. Максимум 1000 image labels и 10000 bbox, координаты первого кадра в исходных пикселях. Фильтры Asset по project-scoped class_id/annotation_state и include_annotation_summary. Подробная семантика — [план Stage 4](stage4_implementation_plan.md), [испытания](stage4_acceptance.md).


## Stage 5-B SQL slice (CODE / NOT RUN)

Eight provider-neutral routes: GET/POST /projects/{id}/datasets; GET/PATCH/DELETE /datasets/{id}; GET/POST /datasets/{id}/versions; GET /dataset-versions/{id}. List pagination limit 1–100, offset; dataset list include_archived=false. Create dataset {name,description?}; PATCH {expected_revision,name?,description?}; DELETE ?expected_revision=N; POST versions {expected_revision:N} creates empty draft. GET/POST/PATCH resource returns ETag, creation Location. Dataset revision increments on metadata/archive and draft creation. Stale revision/duplicate normalized name/second draft/archive mutation -> 409. Archive reserves name and retains readable history. POST retry after success conflicts; reconcile with GET/list. S3 dataset routes return 503 until Stage 5-C. No items/split/publish/stats routes yet.

Stage 5-C: same eight catalog routes implemented for autonomous S3. On uncertain journal outcome returns 503 DATASET_WRITE_UNCERTAIN; restart/recover and reconcile via GET/list. No automatic retry of mutation. CODE / NOT RUN.

5-D (CODE / NOT RUN): GET /dataset-versions/{id}/items?limit=20&offset=0 returns {items,total,limit,offset,revision}, ETag for version revision. PUT same path {expected_revision,items:[{asset_id,annotation_revision_id:null|UUID,split:"train"|"val"|"test"|"unassigned"}]} atomically replaces full draft, returns version header and ETag. Max 10000 items/4 MiB request. Empty list clears draft. Every item must belong to current project, revision must belong to same image/project. No implicit latest revision. Duplicate assets 422, stale/archived/published 409; unlink retains existing refs, next replacement must remove detached item or relink. Parent dataset revision increases on success. Read pages with consistent revision; client must restart pagination if revision changes. No change to 0005.

5-E: POST /dataset-versions/{id}/split {expected_revision,train,val,test,seed}, integer percentages sum 100, signed 64-bit seed as JSON integer or canonical decimal string. Returns DatasetVersionRead with split_provenance={algorithm,train,val,test,seed} (seed always decimal string), ETag. All version headers include nullable split_provenance. Atomic update increments draft and dataset revision; repeated same seed reproduces assignments, not revision number. Manual PUT items clears provenance. Empty draft accepted; detached references rejected. CODE / NOT RUN.

5-F: POST /dataset-versions/{id}/validate {expected_revision,allow_unannotated:false} returns HTTP 200 report {version_id,revision,allow_unannotated,valid,total,split_counts,annotation_counts,issues,classes_snapshot} with ETag. Issues have code,severity,asset_id,class_id,split (nullable). Invalid business report valid=false, empty candidate snapshot; stale/archived draft 409, missing 404, invalid body 422, storage unavailable 503. No write or change of revision; later publish repeats validation atomically. Snapshot uses historical pinned class metadata only; saved empty revision is distinct from null. CODE / NOT RUN.

Stage 5-G (CODE / NOT RUN): POST /api/v1/dataset-versions/{id}/publish {expected_revision,allow_unannotated:false,operation_id:UUIDv4}; HTTP 200 ETag, state=published, revision increment, published_at, classes_snapshot and publication={operation_id,allow_unannotated,content_sha256}. Exact retry 200 same record, mismatched command 409, validation blockers 422 DATASET_VALIDATION_FAILED (details.codes). Published PUT items/split/validate rejected. POST /datasets/{id}/versions creates first empty draft or copies latest published items and split provenance to new draft. Archived history readable. S3 aggregate journal cap 422 DATASET_HISTORY_LIMIT. No original byte copying.

5-H CODE / NOT RUN: GET /api/v1/dataset-versions/{id}/stats returns {version_id,revision,state,totals,splits,classes}, ETag and Cache-Control:no-store. totals and each split (train,val,test,unassigned) contain images,unstarted,empty,annotated,image_labels,bboxes,original_bytes. classes sorted by class_id; each contains images (distinct),image_labels,bboxes and four split buckets of those counts. Pinned revisions only; null pin unstarted; saved empty negative. Detached pins still counted; use /validate to check current eligibility. Published history readable after archive. Logical sum of original sizes, no preview/blob loading. No mutation; 404 unknown version, 503 inconsistent historical refs/unavailable. Class UUID joins to published classes_snapshot; draft may have historical metadata conflicts.

## Stage 5-I — initial React implementation (2026-12-03)

CODE / NOT RUN. Embedded datasets workspace, project/catalog/archive, version selection and draft creation, paginated project asset selection, explicit historical pin/null, local composition and split changes, guarded save/cancel, revisioned reads with ETag and consistent item pagination, auto split with string seed, validation and explicit policy, confirmed publication with stable in-memory operation UUID and retry/reconcile, published read-only history, next draft, totals/split/class statistics. No backend or migration changes. Initial browser lifecycle test includes historical pin, dirty navigation, int64 seed, lost publish response and next draft. Run `scripts/test_stage5_react.cmd` (build plus isolated SQLite/PostgreSQL17/SILO; mandatory JUnit). `--local` build only. Remaining coverage: catalog edit/archive, pagination race, conflicting writes, explicit null and invalid report, detailed stats and full G01–G04, richer gallery preview/metadata and persisted uncertain operation across browser reload; not accepted. Stage 5-J/K remain open; TARGET/CI/CD deferred.

## Stage 5-I — initial gate PASS / extended React packet (2026-12-04)

Owner Windows log, clean SHA `543b4f49f17c05319cfcc539e5dc5c2901bef108`, `scripts/test_stage5_react.cmd`: dependencies PASS, TypeScript/Vite production build PASS (5.61 s), SQLite Chromium 1 PASS (test 7.3 s, total 9.7 s; temporary backend/Vite stopped), PostgreSQL17 Chromium 1 PASS (7.3/8.9 s), real SILO/S3 Chromium 1 PASS (6.0/7.7 s); final STAGE 5 REACT INITIAL 3/3 PROVIDER GROUPS PASS, no failures/skips reported. Selector fix accepted and initial lifecycle PASS: historical pin, dirty navigation, signed int64 upper boundary, publication after lost response reconciliation, immutable history and next draft. Not full G01–G04 acceptance.

Extended React packet CODE / NOT RUN: shared authenticated thumbnail (abort/object URL cleanup), gallery applied search separate from input and zero-count display, explicit null selection (no accidental clear), coherent dataset/version/item/stats reads and parent revision recheck before committing UI state, revision/ETag conflicts block writes until refresh, archive retains selected history, validation split counts. Same mandatory browser node now additionally exercises metadata update, 21-image actual gallery pagination, cancelled delayed read, explicit null and policy blocking/opt-in, class/BBox/byte statistics, real competing CAS write, real provider pagination race with page size forced to one by browser interception, local removal cancel and persisted exclusion without asset deletion, exact publish retry after dropped response, historical class rename, archive/history and project switch. `scripts/test_stage5_react.cmd` remains the consolidated entry point; no repeated isolated 5-H gate. No backend/migration/CI changes. Browser-reload persistence of pending publication UUID remains out of scope of this packet (only same-page retry, after reload inspect server state); real restart and all six GUI/provider combinations, remaining fault/load/security gates at 5-J/K. Stage 5-I extended gate and full Stage 5 remain NOT RUN / not accepted.

## Stage 5-I — extended React gate acceptance (2026-12-04)

Owner Windows clean SHA `b3251b39d742cb71d7419ca1cecc14615834ebd2`, `scripts/test_stage5_react.cmd`: dependencies and TypeScript/Vite build PASS (5.16 s); mandatory SQLite Chromium 1 PASS (20.0 s, total 24.0 s), PostgreSQL17 1 PASS (27.9/31.6 s), real SILO/S3 1 PASS (25.4/29.2 s); SQLite temporary file lock released on cleanup attempt 2, all three final provider markers and STAGE 5 REACT INITIAL 3/3 PROVIDER GROUPS PASS. No failures/skips reported. Extended lifecycle accepted in implemented scope; earlier FAIL superseded. G01–G03 React evidence and three G04 combinations covered by this node, not full six-client/provider matrix or real restart/fault/load coverage. Same-page publish replay/reconciliation only; browser reload requires inspecting durable server state. 5-I accepted in tested scope; next 5-J PySide6, then 5-K. No isolated React or 5-H rerun needed on unchanged code before final regression.

## Stage 5-J — initial native PySide6 implementation (2026-12-04)

CODE / NOT RUN. New embedded `DatasetPage` (MainWindow index 5), provider-neutral `frontend_2/app/api/datasets.py`, additive optional ETag check in existing HTTP client, bounded revision-consistent pagination and coherent parent/version/items/stats reads. Project/catalog/archive, paginated authenticated thumbnail gallery, local composition and explicit historical/null pin, manual/automatic split (int64 seed string), server validate and policy, confirmation, stable in-memory publish command and replay/GET reconciliation, immutable published/archived history, next draft, statistics using historical snapshot, dirty navigation/disconnect/close guards. Existing MainWindow workers deliver GUI-thread callbacks; cancellation is cooperative between requests and suppresses late result after in-flight urllib response/timeout, not physical socket interruption. New mandatory local unittest file (7 test methods including ETag, page revisions, cancel, serialization, tab/dirty guard, callback lifecycle, uncertain write) and isolated native lifecycle on SQLite/PG17/SILO via `scripts/test_stage5_qt.cmd`; runner checks provider-specific marker and cleanup. No backend/schema or Actions changes. Remaining: execute gate on clean Windows SHA, static/coverage follow-up, live mixed-revision and cancellation checks (currently local), explicit GET publish reconciliation, provider restart/full G04, pending UUID persistence across process exit (both clients require server inspection), then 5-K full regression. 5-I extended gate accepted on b3251b3; no isolated React/5-H retest required now.

## Stage 5-J — initial Windows acceptance / extended native gate (2026-12-04)

Owner-supplied log, clean HEAD `66082d804b40dcf980fb14c15f517e13a40331c1`, `scripts/test_stage5_qt.cmd`: dependency checks PASS; 7 mandatory local tests PASS in 4.366 s; real offscreen MainWindow E2E PASS on SQLite, PostgreSQL17 and SILO/S3, each provider-specific marker and final STAGE 5 QT INITIAL 3/3 PROVIDER GROUPS PASS. 10/10 (7 local + 3 provider scenarios), no failures/skips reported. Initial scope accepted; all six client/provider combinations now have live initial/extended evidence on their respective SHAs. Do not add overlapping scenario counts to backend test totals.

Extended Qt gate CODE / NOT RUN: same real provider child adds a held actual gallery HTTP response with cooperative cancellation and assertions of unchanged visible rows/search/metadata, real two-page mixed-revision race (force limit=1 at HTTP client boundary and commit competing PUT before second GET), fail-closed UI write guards and coherent reload, pre-send uncertain publication with GET-only unchanged-draft reconciliation and explicit abandonment, real committed publication with lost response and GET-only operation-id reconciliation plus navigation guard. Existing lifecycle assertions retained, no mocked provider data, no production or migration changes. These are client-boundary injections, not physical TCP interruption or provider restart. Execute `scripts/test_stage5_qt.cmd` once; expected final marker STAGE 5 QT EXTENDED 3/3 PROVIDER GROUPS PASS. Stage 5-J extended gate pending; Stage 5-K still open (restart, fault, load, migrations, full regression); no isolated React/5-H repeat required. TARGET/CI/CD deferred to 6.5.

## Stage 5-K — Capacity acceptance and final regression packet (2026-12-04)

Owner Windows log, clean SHA `9255d6435e18e26ba4565abbf6a68e9d9207111e`: `scripts/test_stage5_capacity.cmd` 4/4 groups PASS, SQLite/PG17/real SILO each 10,001 genuine PNG assets, 10,000 accepted and 10,001 rejected atomically, restart and 3 SHA samples/provider PASS; 2067 tracked text blobs audit PASS. No TARGET claim. 30,003 uploads; 21 published versions total. This is null-pin capacity with explicit allow_unannotated, not fully annotated 10k benchmark.

| Metric | SQLite | PG17 | SILO/S3 |
|---|---:|---:|---:|
| Replace 10k ms | 142.701 | 579.874 | 608.138 |
| Published versions | 2 | 2 | 17 |
| First publish ms | 154.3 | 250.5 | 932.4 |
| Last publish ms | 167.5 | 403.8 | 16404.9 |
| Backend peak working set bytes | 120332288 | 124137472 | 245325824 |
| Workload seconds before restart | 203.349 | 272.839 | 1046.883 |

S3: actual DATASET_HISTORY_LIMIT on next draft (v18) with aggregate 16,498,462 bytes, 17 intact published versions; no draft created, journal empty, audit unchanged, readiness and restart PASS. 32 MiB before/after journal cap is enforced safely, not unlimited history. Observed v17 publish 17.6x first. More/larger pinned data can reach limit earlier. Architectural limitation must be explicitly accepted by owner before Stage5 PR or addressed via version-separated documents and bounded intent in a separately tested change; no limit increase or unapproved redesign here. Document API 422 and remedy; do not represent 17 as a fixed universal maximum.

Final packet CODE / NOT RUN: `scripts/test_stage5_final.cmd` seven independent groups: focused local (>=89 mandatory unskipped), real PG17 and SILO nodes extended with auth missing/invalid across all dataset routes, strict/malformed payloads, pagination/unknown IDs, unchanged rejected state, no physical delete route and unlink retention; real SILO persistent digest and dataset identity corruption plus corrupted genuine pending publish intent, startup refusal, unchanged object snapshot, restoration, replay, exact audit and original; full existing Stage0–4 development-host final regression, both Stage5 GUI provider matrices with fresh browser document/MainWindow reopening archived published history, final Git audit/clean SHA. This GUI check is not process-persistent pending UUID storage or backend restart inside GUI; backend restart already verified by Closeout/Capacity. Actual future GC, canonical migration and TARGET/CI/CD remain later stages. Earlier physical TCP, 1000 load and 10k capacity evidence remain applicable because production code unchanged. No full acceptance until final logs and owner decision on S3 limitation; no PR yet.

## Решение владельца и обязательная полная переаттестация Stage 5 (04.12.2026)

Владелец согласовал перенос модернизации истории датасетов SILO/S3 на Stage 6. Текущий безопасный отказ DATASET_HISTORY_LIMIT (32 MiB journal, before/after, 17 версий по 10k null-pin items в измеренном сценарии, отказ на v18) сохраняется; это не универсальный предел версий и не разрешение увеличивать лимит. Stage 6 до канонической миграции SQL↔S3 и до MVP: разделить документы версий, обеспечить ограниченный по размеру журнал транзакций, миграцию существующих агрегатов с сохранением UUID/revision/operation_id, pins, split provenance, snapshots, digest, audit и оригинальных SHA; протестировать атомарность, восстановление, rollback/идемпотентность миграции, исторические ссылки и масштабирование за прежний предел. SQL и S3 остаются независимыми, REST v1 и оба GUI сохраняют контракт. Реализация Stage6 пока PLANNED / NOT RUN.

Владелец требует нового комплексного запуска ВСЕХ текущих Stage5 испытаний на одном чистом SHA после исправления seed. Ранее полученные результаты остаются историческими, не заменяют этот обязательный gate. Новый единственный вход: `scripts/test_stage5_full.cmd`, без аргументов, без smoke/resume/reuse. 14 обязательных групп:
1. Focused local gate >=105 unskipped tests, включая >=16 seed cases и mandatory published-dataset preservation, domain/SQL/fake S3/items/split/validate/publish/stats/migrations/rollback/security/body boundary.
2. Mandatory real PG17 Stage5 provider node.
3. Mandatory real SILO Stage5 provider node, corruption/recovery.
4. Real SILO publication TCP pre/post commit 8/8.
5–7. 1000 actual Assets on each provider, pinned annotations, statistics p95 <=2 s on observed host, validation/publication timings, resource counters, SQL EXPLAIN, restart, SHA all originals/history.
8–10. 10001 real Assets each, 10000 accepted, +1 rejected, full pagination, stats/publish/history/restart, real SILO 32 MiB journal refusal.
11. Existing Stage0–4 full development-host regression including full backend, Qt stability, all three real Compose seed profiles, previous GUI/large files/concurrency/fault/load suites.
12–13. Current React and PySide6 three-provider Stage5 E2E (all six combinations, reload/reopen history).
14. Git diff/history audit and clean unchanged SHA/branch.

Independent groups continue after group failure; preflight failure stops the run. Zero mandatory group failures and exactly 14 successes required. Each underlying runner retains its own exact checks, isolation and cleanup. Full backend's documented provider-gated skips and scoped Compose browser skips are not counted as individual passes; required real provider/client suites run separately. Original per-package scripts overlap and need not be repeated separately within this full run. Expected final markers: STAGE5 FULL GROUPS PASS=14 FAIL=0 EXPECTED=14 and STAGE5 FULL ATTESTATION TESTS PASS - OWNER LOG REVIEW REQUIRED. Record complete fresh log, SHA, actual metrics, skips and cleanup. Full runner CODE / NOT RUN; Stage5 overall acceptance and PR blocked until review of this run. No changes to product code or migrations; master unchanged, no Actions; TARGET and CI/CD remain Stage6.5 NOT RUN. GUI pending operation UUID persistence across client restart is not certified, unchanged from previous scope.

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.

## Stage6 status — 05.12.2026

D.3.2 ACCEPTED: owner console at clean SHA `9c97ee9846bc3eeeee4d1cbe7cb553b77c2e8e52`, all 6 groups PASS; SQLite/fake S3 2/2 (1.34s), PG17 1/1 (2.02s), SILO 1/1 (3.52s), four FIFO markers, audit 2447 blobs. Separate saved log/summary not independently inspected.

D.4 CODE / NOT RUN: authenticated GET /jobs, GET /jobs/{id}, POST cancel/retry with strict expected_revision and ETag, GET download with pre-header full verification, SHA/size headers and owned streaming spool. Public DTO excludes snapshot and key/request digests. Lifespan recovers after repository initialization, uses SQL blobs only on 0009 or S3 blobs on S3, starts worker only with trusted explicit handlers; unsupported oldest queued job stays queued and blocks FIFO until registration/cancellation. Readiness/status include executor; cooperative shutdown retains provider until worker stops. No generic public submit; E/F supply validated admission and real handlers. Existing 0008 and earlier maintenance mode has no job HTTP service (503). No SQL migrations or GUI changes. Gate scripts/test_stage6_d4.cmd: six groups, dependencies/Docker/local SQLite+fake S3/real PG17/real SILO/Git audit. Four shared HTTP scenarios cover auth, page/filter, CAS, queued cancel, interrupted running recovery/retry, persisted corruption refusal, readiness, FIFO unsupported handler and 134217729-byte verified HTTP artifact. TestClient buffers response, not RSS certification. Physical TCP job artifact/metadata failures, concurrent HTTP creation (E/F), full regression, TARGET/CI/CD remain open; D.4 is not yet ACCEPTED.

[Detailed D.4 scope](stage6_d4_jobs_api.md).

## Stage6-D.4 — HTTP gate ACCEPTED, physical TCP gate OPEN (05.12.2026)

Owner supplied 187-line console, clean SHA `f77b0d1bf884b730f8ca6166cae441c992c4452d`. All six groups PASS: dependencies, Docker, SQLite/fake S3 2/2 (3.70s), actual PostgreSQL 17 1/1 (7.54s), real disposable SILO 1/1 (7.90s), Git audit 2469 blobs. All four HTTP and LARGE HTTP markers present; each verified 134217729 bytes, SHA256 `1ff378cb50374465b64bc9335a05ac35d07a98e55458e27a91aa002d740fbbe9`. Both disposable provider shutdown gates passed. Expected negative HTTP 401/404/409/422/503 and restored artifact HTTP 200; liveness 200 during executor readiness 503. Final `STAGE6 D4 GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6` and `STAGE6 D4 GATE PASS - OWNER LOG REVIEW REQUIRED`. Supplied console reviewed; no unexpected failures. Separate saved log and summary.json not independently inspected.

D.4 HTTP/lifespan scope ACCEPTED; no repeat of this gate solely for documentation. Do not mark all D.4 or FR-046 accepted: physical TCP before/after durable job artifact/metadata commit faults remain OPEN (D.4 residual). Prior SDK/SQL fault tests and ASGI TestClient are not physical network acceptance. Next prepare one consolidated isolated residual fault gate with exact recovery, audit, artifact bytes, readiness and cleanup; do not repeat prior capacity tests. E/F public admission/real handlers and full regression remain open; no TARGET/CI/CD or master changes. No RSS certification or real export from this synthetic HTTP gate.

## D.4 residual + E — consolidated packet (05.12.2026)

D.4 HTTP remains ACCEPTED at f77b0d1; new physical completion/GET TCP cases and SQL completion rollback, actual pinned YOLO Detect ZIP export and authenticated admission are CODE / NOT RUN. One mandatory gate `scripts/test_stage6_d4_e.cmd` (six groups, local two exact nodes, actual PG17/SILO). [Implementation, policies, cases, limits and expected markers](stage6_d4_e_export.md). Physical S3 uses real provider TCP via loopback proxy + fresh ASGI lifespan, no process-kill claim. No repeat of previously accepted large artifact/capacity gates solely for this packet. F remains next after gate acceptance; G/H/I/J/K and TARGET/CI/CD Stage6.5 remain open. No schema or GUI changes.

Export API: `POST /api/v1/dataset-versions/{version_id}/exports`, Bearer + `Idempotency-Key`, JSON `{"expected_revision": 3, "allow_draft": false, "allow_unannotated": false}`. Returns 202 JobRead, Location /api/v1/jobs/{id}, ETag. Use existing GET jobs, cancel/retry and download; ZIP media type. Null pins allowed only explicitly and skipped; see linked policy. CODE / NOT RUN.

## D.4 residual + E — ACCEPTED in tested scope (05.12.2026)

Owner supplied 558-line console, clean SHA `bc7f6a5c352f0595467154bf181322320bc7f2a0`. All six groups PASS: dependencies, Docker, local SQLite/fake S3 2/2 (2.19s), actual PostgreSQL17 1/1 (3.54s), disposable real SILO 1/1 (34.66s), Git history audit 2503 text blobs. Five YOLO export markers (console lines 44,55,82,205,300) prove the shared pinned draft/published, concurrent replay, original SHA, independent BBox, negative/skip, deterministic ZIP and reopen assertions across SQLite/PG17/fake S3 v2/real SILO v1+v2. Four SQL completion rollback markers (49,54,87,92). All twelve distinct physical S3 completion phase/mode pairs PASS (321,342,363,384,405,424,443,462,481,500,519,543), plus GET cut (542). Five cases before durable completion intent require retry (attempt=2, 10 audit events each); seven recover completed without rerun (attempt=1, 5 audit events each). Every pending_after=0; six cases pending_before=1. GET refuses with 503 then restores 200. Expected readiness 503/live 200 and negative 401/409/422/503; no unexpected ERROR/WARNING/CRITICAL log levels, traceback or FAILED markers. Final 6/6 and owner-review gate markers at lines 555–556. Both disposable container stop gates passed. Total pytest duration 40.39s, excluding setup/audit. Last line is a second typed command with no subsequent output: acceptance concerns first completed run only. Separate saved log and summary.json not inspected.

D.4 residual and E functional gate ACCEPTED; all D subgates accepted within documented scope. No repeat of D4-E solely for documentation. Existing limitations remain: real S3 provider TCP through loopback proxy with synthetic completion handler, ASGI TestClient/fresh lifespan (not OS process kill), SQL statement faults rather than physical PG socket cuts, E supported original 8-bit single-frame PNG/JPEG and explicit skips, no YOLO training certification, no large export/resource certification, no archived-project export certification. Full regression and F–K, TARGET/CI/CD Stage6.5 still open; FR-046 deep integrity belongs to F. Next F/G consolidated where dependencies permit.

## Stage6 F + G — implementation packet (05.12.2026)

F/G CODE / NOT RUN. Common logical/physical inventory, read-only online report and offline check, canonical v1 backup/export/deep verify implemented; exact scope and unresolved adversarial/resource/maintenance limitations in [stage6_fg_inventory_backup.md](stage6_fg_inventory_backup.md). H restore/migration, I/J GUI, K regression and 6.5 TARGET/CI/CD remain open. One owner command `scripts/test_stage6_fg.cmd` (6 groups). REQUIRED FILES `stage6_fg.log` and `summary.json` from printed LOG DIRECTORY, on PASS or FAIL; no pasted console required with both. Prior A–E acceptance unchanged. No acceptance claim until gate reviewed.

F: POST /api/v1/admin/integrity-check (Bearer, Idempotency-Key, empty body, 202 JobRead), GET /api/v1/jobs/{id}/download (application/json), GET /api/v1/jobs/{id}/issues?limit=20&offset=0 (max 100, verified JSON report). Report status pass/fail/inconclusive; completed job alone is not integrity PASS. G offline CLI only.

F/G owner gate 05.12.2026: 4/6 FAIL at 561eb4b; fake S3 and real SILO v1/v2 (128MiB) passed, SQLite/PG failed on exact source SHA after incomplete SQL fixture restoration. Fix 694676c restores updated_at and verifies per-phase canonical files; runner 21d89a9 corrects log path. Status FIXED IN CODE / RETEST REQUIRED. See stage6_fg_inventory_backup.md for evidence and limitations. Rerun scripts/test_stage6_fg.cmd; send stage6_fg.log and summary.json.

## F/G — повторный gate PASS, приёмка проверенного объёма (05.12.2026)

Owner supplied console, full stage6_fg.log and summary.json. All three agree on tested SHA `276f70f1625267c361e845b2f83be2aa227678f2`, verified SHA identical, clean stage6. 6/6 groups PASS, all exit codes 0, no timeout or stream error. Dependencies 0.812s, Docker 0.235s, local SQLite/fake S3 38.547s (2 pytest nodes in 38.07s, JUnit verified), real PG17 40.547s (1 node in 36.69s), real SILO 41.360s (1 node in 39.49s covering v1/v2), Git audit 55.531s (2561 tracked text blobs); elapsed 177.346s. Five exact source restoration markers, five inventory/backup markers, five E regression markers. Three actual 128MiB backup markers (SQLite, PG17, SILO v2), identical size 134217728 and SHA-256 0b5b47e94672b85947083a5b5655c4fff5ec27074943d32b2d3ab6ec267b4609. No traceback, unexpected 5xx, warning, skip or symlink privilege-unavailable marker in supplied log. The previous SQL fixture failure is closed; exact restoration checks passed. Disposable PG and SILO stop messages present. Final GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6 and GATE PASS - OWNER LOG REVIEW REQUIRED; owner log review completed.

F/G functional gate ACCEPTED within implemented scope; not blanket acceptance of every F01–F03/G01–G03 or FR-044/045/046. F01/G01 tested golden graph and binary backup; F02 tested originals, S3 missing/orphan/pending journal/RAM mismatch; F03 tested real between-view drift; G02 tested paths, duplicate JSON, extra/missing entries, byte tamper and symlink fixture; G03 tested explicit offline-confirmation refusal, no overwrite, injected disk-space failure and interruption with exact source restoration. Residual OPEN: additional corrupt/unknown schema, JSON, refs, publication digest, SQL physical/index/constraint and S3 locator/index fault cases; scan restart/cancellation and bounded-limit tests; actual writer conflict/exclusion (operator confirmation is not an enforced distributed lock), OS kill/recovery and measured resources. H import/restore/6 directions/cutover unimplemented. Next consolidate residual adversarial tests with H preparation where possible, retaining independent evidence and fail-closed target isolation; do not rerun accepted F/G solely for docs. E load/conversion residuals and K full regression remain open as previously documented. Stage6.5 TARGET/CI/CD remains NOT RUN. No production/migration or master changes in this acceptance update.
