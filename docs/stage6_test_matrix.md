# Stage 6 — матрица испытаний

**PLANNED / NOT RUN**. [План](stage6_implementation_plan.md), [ТЗ](TZ_Image_Dataset_Manager_v1.0.md). SQL=SQLite+реальный PostgreSQL17; S3=реальный SILO, fake дополнительно. Все mandatory nodes, evidence, SHA и cleanup фиксируются по мере реализации; проектные критерии отмечены.

| ID | Пакет/требование | Проверка | Критерий |
|---|---|---|---|
| A01 | A/NFR07 | log stdout/stderr, exit/failure/same SHA | durable redacted log, no false PASS |
| A02 | A/NFR01 | golden graph/corpus | 3 providers, hashes/snapshots |
| B01 | B/NFR02/09 | v2 create/edit/split/publish/clone/archive | Stage5 semantics, old published immutable |
| B02 | B/NFR03 | 10k bounded intent | proposed <=64KiB, independent of history |
| B03 | B/NFR03 | physical pre/post stage/intent/locator/head/audit/delete TCP | no partial success, exact recovery/audit |
| B04 | B/NFR02 | missing/corrupt payload/locator/intent/duplicate | fail closed, no mutation |
| B05 | B/NFR02 | edit/publish/clone/unlink/archive races | CAS one winner |
| C01 | C/NFR08 | real v1 near-cap→v2 | all IDs/revisions/pins/digests/audit/statistics |
| C02 | C/NFR03 | interruption/checkpoints/activation/retry | no loss, exact replay |
| C03 | C/NFR06 | unknown/mixed layout, corruption/collision | no activation/deletion |
| C04 | C/NFR04 | ≥32×10k proposed, 1000 annotated | beyond old cap, bounded writes, p95 stats ≤2s |
| D01 | D/FR046 | SQL schema clean/populated, seed | additive upgrade, preserve data |
| D02 | D/FR046 | jobs lifecycle all 3 | durable status/result/error |
| D03 | D/NFR03 | duplicate idempotency/race | same job or 409 |
| D04 | D/NFR03 | restart/cancel/retry/faults | no false completed, no stuck running |
| D05 | D/NFR05/06 | 128MiB+ artifact, corruption/auth | verified SHA/length, safe streaming |
| E01 | E/FR040 | published/draft snapshot CAS | exact pins, no mutation |
| E02 | E/FR041 | mapping/history/geometry | deterministic, reconstruct within rounding |
| E03 | E/FR042 | multilabel/empty/null | no false negative |
| E04 | E/FR043 | TIFF 16-bit/multi/EXIF skip/convert | explicit warning, source unchanged |
| E05 | E/NFR06 | filenames/ZIP/YAML injection/limits | safe archive and schema |
| E06 | E/NFR03 | corrupt source/disk/crash/cancel | no partial result |
| E07 | E/NFR05 | 1000 assets and >=128MiB all 3 | independent parse CRC/SHA, resources |
| F01 | F/FR044 | full inventory/graph all 3 | all refs/digests/bytes |
| F02 | F/FR044 | actual corrupt/missing/orphan | issue codes, no writes |
| F03 | F/NFR07 | drift/restart/limits | consistent or inconclusive |
| G01 | G/FR045/NFR08 | backup each source | complete manifest/graph/SHA |
| G02 | G/NFR06 | malformed JSON/duplicate/path/symlink/version | refusal before import |
| G03 | G/NFR03 | interrupted backup/disk/writer | incomplete rejected, unchanged source |
| H01 | H/FR045 | SQLite→PG17 | graph/SHA/API equal |
| H02 | H/FR045 | PG17→SQLite | same |
| H03 | H/FR045 | SQLite→SILO | same |
| H04 | H/FR045 | SILO→SQLite | same |
| H05 | H/FR045 | PG17→SILO | same |
| H06 | H/FR045 | SILO→PG17 | same |
| H07 | H/NFR08 | round trips, fresh restore each | history/audit/artifacts retained |
| H08 | H/NFR06 | nonempty/same target/collision/bad package | safe refusal |
| H09 | H/NFR03 | TCP/rollback/resume/repeat | no partial active target or duplicates |
| H10 | H/UC09–10 | isolated cutover/restart/failure | only verified target, rollback before writes |
| I01–03 | I/FR040–046 | React 3 providers | export/download/diagnosis/reopen/errors |
| J01–03 | J/FR040–046 | Qt 3 providers | equivalent native GUI |
| K01 | K/NFR01–09 | full fresh Stage0–6 | all mandatory groups, same SHA |
| K02 | K/NFR06/07 | Git/docs/security/contract | clean SHA, exact evidence |

Layers: domain/unit, local SQL/fake S3, REST parity, real PG/SILO, physical faults, native Qt/Chromium, workload. Preserve legacy v1 fixture for upgrade; adapt final Stage5 capacity and faults to v2. Resource process peaks ≠ provider snapshots ≠ TARGET. Explicit named skips; mandatory real cases cannot skip. Proposed test_stage6_a.cmd … test_stage6_j.cmd and test_stage6_full.cmd (not present). Automatic logs outside repository. All new gates NOT RUN.

## Stage6-A — implementation packet (04.12.2026)

[Audit/ADR and baseline gate](stage6_a_architecture_decisions.md). Added shared synthetic six-image golden graph, explicit mandatory real provider modes, durable stdout/stderr log + atomic JSON summary, exact JUnit nodes, dependency/branch/SHA/cleanup checks. Run `scripts/test_stage6_a.cmd` on clean stage6. Expected 6/6 groups (9 local nodes incl. 7 runner tests, real PG and SILO). CODE / NOT RUN; 6-A acceptance pending owner log, 6-B–K PLANNED. No production/migration changes. TARGET/CI/CD Stage6.5.

## Stage6-A — приёмка 04.12.2026

Владелец предоставил полный консольный вывод (241 строка) `test_stage6_a.cmd`, SHA `8fc1511c4a34941a548c6df20a035ca95586c4e3`, clean stage6. Все 6/6 групп PASS: dependencies, Docker Linux READY, 9/9 mandatory local (7 runner + SQLite/fake S3) 4.01s, real PG17 golden 1/1 2.19s, real SILO golden 1/1 2.28s, Git audit 2153 tracked blobs. Both disposable provider stop gates PASS. Six originals per provider and historical graph restored after restart. Intentional timeout/fail/blocked in runner unit tests and HTTP 422 invalid image are expected. Final STAGE6 A GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6 and STAGE6 A GATE PASS - OWNER LOG REVIEW REQUIRED. Log path printed under TEMP; actual saved log/summary.json not supplied independently, so no independent byte verification of those files. A01/A02 accepted in implemented scope on observed host; ≥20 real release examples and full canonical graph remain later. No additional A rerun required before B. Next 6-B. TARGET/CI/CD 6.5 NOT RUN.
