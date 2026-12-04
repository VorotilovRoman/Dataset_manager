# Stage 6 — технический план реализации (04.12.2026)

**PLANNED / NOT RUN**. База master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab` (PR #6 merged, [Stage5 acceptance](stage5_acceptance.md), fresh 14/14). Норматив: [ТЗ](TZ_Image_Dataset_Manager_v1.0.md) §§2–4, 5.5, 6–7, FR-040–046, UC-07–11, NFR-01–09. Ниже проектные решения, не реализованный API. Численные инженерные критерии сверх ТЗ предлагаются для утверждения при реализации; требования ТЗ не ослабляются.

## 1. Цели и границы

Завершить функциональный MVP: модернизация S3 истории, воспроизводимый YOLO Detect ZIP, durable jobs, deep integrity, полный канонический перенос и пробный restore. SQL (SQLite/PG17) и SILO/S3 автономны; один REST v1, React основной, PySide6 независимый HTTP-клиент. Не вводить гибридный backend, распределённый S3 writer, обязательные Redis/Celery, ML/Polygon/OBB, новые роли. TARGET 4vCPU/8GiB/SSD, CI/CD, reproducibility/public delivery — Stage6.5. Actions только по разрешению владельца.

| Пакет | Результат | Зависимость | Статус |
|---|---|---|---|
| 6-A | Аудит, ADR, corpus, runner/logging | Stage5 | PLANNED |
| 6-B | S3 version-separated layout + bounded journal | A | PLANNED |
| 6-C | Upgrade legacy S3, fault/restart/scale | B | PLANNED |
| 6-D | Durable JobRepository/runner/artifact | C | PLANNED |
| 6-E | Snapshot + YOLO Detect export | D | PLANNED |
| 6-F | Deep integrity/inventory/report | C,D | PLANNED |
| 6-G | Canonical format + offline backup | C,F | PLANNED |
| 6-H | Import/restore/migrate, 6 directions | G | PLANNED |
| 6-I | React export/jobs/diagnostics | D–H | PLANNED |
| 6-J | Native PySide6 equivalent | D–H | PLANNED |
| 6-K | Full fresh gate, audit, PR | A–J | PLANNED |

После каждого пакета: review, код+тесты, Windows gate владельца, актуализация docs и evidence. Зависимые пакеты не принимать до обязательного gate. Работать только stage6; PR после полного свежего gate, merge по разрешению.

## 2. 6-A — аудит и инструменты

Исходные точки: storage/contracts/repositories.py (JobRepository уже объявлен), storage/sql/models.py (jobs уже есть: kind/state/progress/result_ref/error_code/time), migration chain 0001–0007, factory/lifespan/readiness, CLI (status/self-test/seed, storage subcommands нет), shared S3 writer_lock/journal, dataset publication digest, annotation snapshots, verified original streams, error middleware и навигация GUI. ADR layout/jobs/snapshot/canonical, versioned schemas и golden fixtures. Не переписывать проверенный функционал без причины.

Runner: .cmd на пакет, .venv, disposable DB/schema/bucket/prefix/ports/token, preflight, explicit mandatory node IDs/JUnit, таймауты, cleanup, nonzero при missing/skip/failure, same clean SHA/branch. Автоматический полный stdout+stderr и exit code, SHA, UTC, env, redacted JSON metrics в отдельный каталог вне Git (TEMP). Сохранять и ошибки, не логировать secrets. Full runner продолжает независимые группы, блокирует зависимые, не выдаёт пропуск за PASS. Golden graph: два проекта с общим Asset, rename/archive classes, historical revision vs latest, empty vs null, draft/published/archived, seed extremes, multilabel/BBox, PNG/JPEG/WebP/TIFF 8/16-bit/multiframe/EXIF, Unicode and duplicate filenames, corrupt cases. ≥20 diverse real examples к релизу, synthetic отдельно. Baseline не повторять изолированно без изменения; full fresh gate обязателен 6-K.

## 3. 6-B — S3 история и ограниченный journal

Текущее S3DatasetRepository хранит один records/datasets/<uuid>.json aggregate с versions; MAX_DOCUMENT=32 MiB, journal system/datasets/transactions before+after. При 10k null pins: 17 published, v18 DATASET_HISTORY_LIMIT, без потери. Это не фиксированный лимит версий. Перенос согласован владельцем. Не увеличивать cap как решение.

Проект layout v2 (точные ключи утвердить ADR):
| Ключ от prefix | Ответственность |
|---|---|
| system/datasets/layout.json | schema/layout epoch, active generation |
| datasets-v2/<generation>/heads/<dataset_uuid>.json | компактный record, revision, count/latest/draft pointers |
| datasets-v2/<generation>/versions/<version_uuid>/<document_uuid>.json | immutable payload, items, provenance, snapshots, publication |
| datasets-v2/<generation>/version-heads/<dataset_uuid>/<padded_no>.json | compact locator: ID/rev/state/key/hash |
| system/datasets/transactions-v2/<operation_uuid>.json | bounded intent, touched keys, expected old/new hash/rev, audit UUID |
| records/audit/<uuid>.json | existing exact replay audit |

Parent без массива всей истории; pagination/index по compact locators, bounded payload cache, stats без original BLOB. Draft update пишет новый immutable payload, locator + parent; published payload никогда не перезаписывается. Domain UUID != internal document UUID. Сохраняются REST v1, ETag rev-N, CAS, single draft, monotonic version numbers, order, IDs/time, archived semantics, historical pins/class snapshot, seed/provenance, operation_id и publication digest. Physical canonical bytes/hash отдельно от domain digest. Proposed journal <=64 KiB независимо от глубины истории, per-payload cap сохраняется, не переносить проблему на растущий parent. Hot mutation не читает/пишет всю историю.

Протокол под shared single writer lock: validate/CAS, создать immutable staged payload и проверить hash/length; записать durable bounded intent со ссылками, before/after compact metadata и stable audit ID; применить locator/head, audit, проверить touched keys, удалить intent, только тогда RAM index/успех. После ambiguous result на любой durable фазе — dirty/readiness 503; startup recovery до открытия API. До intent — невидимый orphan; после intent — exact roll forward. Mixed old/new только доказуемые переходы, unknown hash/conflict — fail closed. Не изменять исторический published; не удалять старые payload без verified reachability. Auto GC вне scope. Проверить actual SILO conditional/ETag support; process lock не distributed ACID. Gate: real SILO parity, physical TCP before/after staging/intent/locator/head/audit/delete, post-success response loss, exactly once audit/operation, replay and corruption, edit/publish/clone/archive/unlink races; SQL unaffected.

## 4. 6-C — upgrade legacy S3

Offline/exclusive maintenance: запрет всех писателей включая CLI и второй процесс, replay v1 pending intents, source integrity/backup exact keys/length/hash. Dry-run no writes, report count/bytes/temp space. Copy per dataset in bounded stream into new generation; compare normalized graph, stats, digests, IDs, revision/UTC, operation_id, provenance, historical classes/pins, archived metadata; originals/previews/annotations unchanged. Durable marker/checkpoint with source and staged hashes; exact resume, conflict refusal. Activate one layout pointer only after full validation; restart/index rebuild, verify actual marker if response lost. Preserve old aggregate read-only; rollback pointer only before any new v2 writes and after validation; after writes require reverse compatible transfer, never silent fallback. Mixed/unknown layout refuse. No automatic deletion. CLI upgrade/dry-run/resume/verify exact naming ADR.

Gate: genuine Stage5 v1 corpus (17×10k near cap plus historical annotated pins and pending intents), interrupted copy/verify/activation/restart/retry, corrupt old/new/marker, disk failure, no SQL; all semantic fingerprints and SHA intact. Proposed ≥32 published 10k versions, <=64KiB journal, no linear full-history write amplification (instrument read/write bytes/keys, v1/v17/v32 durations), p95 stats <=2s for 1000 actual annotated Assets on work PC. Report startup/memory/metrics; 10k null-pin capacity ≠ fully annotated workload. Fresh v2 and repeated upgrade.

## 5. 6-D — durable jobs and artifacts (FR-046)

JobRepository port/adapters SQL and S3. Extend existing jobs table additive 0008+ only when needed; no edits 0001–0007. Check legacy rows before DDL, preserve existing data, index state/created_at, unique idempotency scope/key. Proposed job: UUID/kind/state/revision, request hash/key, immutable input snapshot ref, done/total/phase, UTC, safe structured error, artifact ref/bytes/SHA, attempt/cancel_requested. TZ queued/running/completed/failed; optional cancelled documented additive. Monotonic CAS transitions. One bounded worker per backend, durable queue, cooperative cancel, process restart: resume from verified checkpoint or mark retryable failed; never stuck running. Same key/request → same job, mismatch 409; explicit retry. No secrets/absolute paths. Artifact persistent in active provider SQL BLOB/chunks or private S3, local spool temporary only. Verified size/SHA before 200 download, safe Content-Disposition, close on disconnect. Complete only after durable validated output; exactly-once audit, rollback/intent recovery. Retention owner-controlled, no automatic deletion until policy agreed. Do not hold shared lock during heavy encode/stream.

Proposed REST v1: POST /dataset-versions/{id}/exports → 202 job_id + Location; GET /jobs (pagination/filter), GET /jobs/{id}, GET /jobs/{id}/download; POST /jobs/{id}/cancel, /retry if supported; POST /admin/integrity-jobs → 202. Existing /admin/assets/integrity unchanged. Auth all routes, Idempotency-Key creation, 404/409/422/413/503 structured errors. Offline migration not unguarded write API. DTO/status in api.md after implementation. Gate all 3: lifecycle, concurrent duplicate/mismatch, before/after artifact/commit failure, cancel/restart, 128MiB+ artifact verified, corrupt download refusal, auth/cleanup; SQL populated upgrade and S3 no SQL.

## 6. 6-E — YOLO Detect ZIP (FR-040–043)

Freeze exact selected revision and pins at job acceptance, not latest. Published immutable, draft explicit opt-in + expected_revision and CAS snapshot capture; later changes do not alter job, no mutation/publication. Reuse Stage5 validation: invalid refs/unassigned/empty/conflicting classes blocked; allow_unannotated explicit. Distinguish null unstarted vs explicitly empty negative. Deterministic class mapping sorted canonical historical UUID, detection class eligibility documented (bbox-capable proposed; full class snapshot in manifest); no live name lookup or silent drop. BBox row class_index, (x+w/2)/original_width, (y+h/2)/original_height, w/width, h/height. Finite/in bounds; deterministic precision/dot/LF; invalid reject not silent clamp. First frame/orientation consistent with Stage4 original pixel coordinates; no silent resize/rotate. Filename UUID+actual MIME extension, POSIX safe paths, no collisions.

ZIP: images/{train,val,test}/<asset_uuid>.<ext>; labels/{split}/<asset_uuid>.txt; data.yaml, manifest.json, warnings.json. Manifest records dataset/version/project, revision/state/input digest, historical class mapping/full snapshot, each asset/pin/split/original SHA size dimensions MIME, output path/SHA/size, multilabel IDs, policy, skipped reason, frame/conversion metadata/counts. Multi-label not YOLO Classification. data.yaml relative paths, train/val/test/names, safe escaping. Empty negative empty txt; null policy explicit (default omit from labeled training or warn on explicit inclusion; not a silent negative). Unsupported formats skip+report or convert selected PNG/JPEG; 16-bit/multiframe TIFF conversion first-frame/bit-depth policy explicit, no original mutation; verify original SHA and output dimensions; never export preview as original. Deterministic member ordering/ZIP metadata if claiming byte identity; otherwise canonical content comparison and documented timestamps. ZIP64, resource caps member count/total/per-image/temp bytes, stream spool bounded memory, CRC+SHA before commit, cleanup partial. Independent parser golden validation and bbox reconstruction; no training requirement.

Gate all 3: historical class rename, draft race, semantic equivalence, empty/null/multilabel, split, filenames, TIFF 16-bit/multiframe/EXIF, conversion/skip, corruption/limits/cancel/crash/replay, 1000 actual assets and >=128MiB result, memory/temp/timing. No new arbitrary wall-time SLA.

## 7. 6-F — deep integrity/inventory (FR-044/046)

Read-only job/CLI, snapshot consistency; online revision drift → explicit inconclusive/retry, no false global PASS. Full logical graph + physical inventory (SQL tables/S3 paginated keys): domains/projects/classes, asset exact original SHA/length/preview, memberships including historical, annotation sets/revs/latest pointers/snapshots, dataset heads/locators/pins/split/digests, jobs/artifacts/audit, schema, pending journals/staging. Validate IDs/UTC/types/revisions/duplicates/refs incl archived, SQL FK + domain rules, RAM index vs durable. Reachable missing/corrupt=error, orphan=warning not deletion, pending/unknown schema blocking. Stable code/severity/entity context, counts/bytes/source fingerprint, bounded paginated issue results; no secrets. No repair/GC by default. Recovery from verified backup or explicit maintenance. Gate corrupt/missing originals/JSON/refs/digest/index/intent, orphan, scan restart/drift/limits, all providers, no write and exact issue codes.

## 8. 6-G — canonical backup format (FR-045, NFR-08)

Not YOLO ZIP. Versioned neutral directory: manifest.json; records/<entity_type>/<uuid-or-composite>.json; blobs/sha256/<prefix>/<sha256>; previews/<asset_uuid>/thumb.webp; artifacts/<job_uuid>/<sha256>. Manifest format/schema, snapshot UUID/time, source logical version, counts, file path/type/size/SHA, canonical graph hash excluding provider-specific refs/export time, required features, complete marker. Deterministic UTF-8 canonical JSON, UUID/UTC/null, reject duplicate keys/IDs, path traversal/absolute/symlink/unknown/unexpected entries. All user records including archived/deleted/unlinked assets, historical revisions/pins/snapshots/split/publication, audit, terminal jobs+retained artifacts; preserve original/preview/artifact bytes. Exclude credentials, probes, transient workers, raw journals/indexes; resolve pending jobs/intents before snapshot with explicit drain/cancel policy. Normalize provider-specific result refs. Full graph and bytes validated before complete; stream, atomic temp→final and complete marker, disk preflight, no overwrite existing backup. Incomplete not importable. Source offline/exclusive (backend stopped or proven maintenance guard, all writers excluded), SQL consistent transaction/S3 maintenance lock; source hash unchanged, no huge RAM dump. Backup permissions/access guidance. CLI per TZ idm storage export --output /..., verify --deep, exact Python entrypoint documented upon implementation. Gate all 3 source backups, 128MiB, full graph, malformed paths/JSON, interruption/disk full/writer conflict, source unchanged.

## 9. 6-H — import/restore/migrate (FR-045, UC09–11)

Preflight distinct source/target profiles, complete package verification offline, refuse nonempty target unless isolated new schema/prefix. Import dependency order domains→projects/classes→assets/blobs/previews→memberships→annotation sets/revs→datasets/versions/items→jobs/artifacts→audit. Preserve UUID/time/revision/digests; never normal CRUD generating new IDs/audit, rebuild derived indexes. SQL staged DB/schema+transactions, S3 staging prefix + bounded records + ready marker. Checkpoints/package hash/idempotent exact retry, reject collisions. Deep verify counts, semantic per-record graph, every original/preview/artifact SHA, API spot-check and export semantic equivalence. New audit operational record explicitly accounted in compare. Source stays unchanged and authoritative until explicit switch; no auto-select failed target/no deletion. Config backup atomic switch only after verified ready, restart/smoke; rollback before new writes, later reverse transfer/reconciliation. Backup/restore via same canonical mechanism. Six directed pairs SQLite↔PG17, SQLite↔SILO, PG17↔SILO; round trips SQL→S3→SQL, SQLite→PG→SQLite; restore to fresh each provider. Explicit CLI profiles/confirm/dry-run; no arbitrary UI credentials. Faults real SQL rollback/S3 TCP, corrupt package, space failure, nonempty target, same identity, duplicate retry, restart/cutover. No production-destructive tests.

## 10. 6-I/J — React and PySide6

Embedded «Экспорт и задания» / «Настройки хранения/Диагностика». Select dataset/version, default published, draft explicit revision warning, policies, stable idempotency key, progress/status/errors/warnings, manual refresh/cancel/retry, paginated job history, authenticated download verify SHA/size/temp+atomic rename/overwrite guard. Class mapping, manifest summary, counts. Deep integrity job and filtered issue detail. Offline migration/backup privileged CLI runbook, no button that only changes .env and claims transfer. Active provider/readiness. React AbortController/generation guards; Qt QThread queued callbacks/cooperative cancel; no blocking or duplicated domain logic. Backend/session changes, stale CAS, uncertain POST/GET reconciliation, restart reopens jobs. No token persistence in pending state. Gate each real 3 providers export pinned history/progress/download/ZIP/diagnosis/failure/cancel/retry/reopen/auth. Pending Stage5 publication UUID across process restart remains uncertified unless separately closed; 6-A ADR decides before coding.

## 11. 6-K — final fresh gate

One test_stage6_full.cmd on clean SHA after fixes, automatic full log. All Stage6 gates and full Stage0–5 regression, including Stage5 1000/10k and physical faults adapted to v2 (old cap refusal required only v1 fixture upgrade; no obsolete assertion on new layout). All real providers, six migration directions, three restores, six GUI combinations, SQL clean/populated/seed compatibility, API compatibility, security, resource counters, cleanup, git diff/history audit, same SHA, named skip reasons and mandatory real node execution. No historical PASS substitution. [Matrix](stage6_test_matrix.md). Review actual owner logs before ACCEPTED/PR. Docs-only closeout after tested SHA allowed with exact diff. TARGET/CI/CD Stage6.5 NOT RUN.

## 12. Открытые решения для ADR

Exact v2 keys/conditional-write support, max job/artifact/backup/temp/retention, TIFF conversion and null policy, cancel/retry state, maintenance exclusivity and checkpoints, Stage5 pending publish UUID persistence. Proposed 32 versions and 64KiB journal require confirmation via evidence, not silent weakening. Real AWS S3 beyond tested SILO not certified. No breaking changes to REST or 0001–0007. No time estimates; progress by accepted packets.

## Stage6-A — implementation packet (04.12.2026)

[Audit/ADR and baseline gate](stage6_a_architecture_decisions.md). Added shared synthetic six-image golden graph, explicit mandatory real provider modes, durable stdout/stderr log + atomic JSON summary, exact JUnit nodes, dependency/branch/SHA/cleanup checks. Run `scripts/test_stage6_a.cmd` on clean stage6. Expected 6/6 groups (9 local nodes incl. 7 runner tests, real PG and SILO). CODE / NOT RUN; 6-A acceptance pending owner log, 6-B–K PLANNED. No production/migration changes. TARGET/CI/CD Stage6.5.
