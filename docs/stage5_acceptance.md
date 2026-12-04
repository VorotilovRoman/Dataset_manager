# Stage 5 — итоговая приёмка (04.12.2026)

**ACCEPTED в реализованном объёме на рабочем ПК.** Полная свежая аттестация 14/14 PASS, без зачёта прежних запусков. PR #6 MERGED 04.12.2026 по явному поручению владельца. Merge SHA ff7da5f2f502f1cabcdd3855cec827dd3a0400ab; дерево master идентично stage5 (951ed793571de19964151a36c88b22b5b4faa50f). После merge тесты не повторялись. TARGET и CI/CD не аттестованы.

## Первичный протокол

- Владелец предоставил полный `stage5_full.log` (UTF-16 LE BOM, 3 042 698 bytes, 7824 строки при splitlines); SHA-256 исходных байтов `c5d467578b111c31b178fe52b864144a218b9d4b8c0e5a754b73684fafbd2bbb`. Сырой журнал остаётся у владельца (содержит локальные пути и идентификаторы тестовых объектов); здесь зафиксированы результаты и номера строк.
- Команда `scripts/test_stage5_full.cmd`. Проверенный SHA `d762679495908a8fab2b7e30a4d7fbfe5583df1e` (строки 1 и 7821); branch/clean-worktree/diff/HEAD guards пройдены. Аудит 2105 tracked text blobs, no known secret patterns/private files. Все шесть load/capacity JSON reports и TCP report имеют тот же SHA.
- Windows 11, Python 3.12.10, pytest 9.2.0, anyio 4.16.0, httpx2 2.16.2, Docker Linux READY; 24 logical CPU, RAM 136763199488 bytes, TEMP SSD. Это observed host, не 4vCPU/8GiB TARGET.
- `STAGE5 FULL GROUPS PASS=14 FAIL=0 EXPECTED=14`; `STAGE5 FULL ATTESTATION TESTS PASS - OWNER LOG REVIEW REQUIRED` (7822–7824).

## 14 обязательных групп

| № | Испытание | Результат | Строки |
|---:|---|---|---|
| 1 | Local domain/SQL/fake S3, seed/security/migrations | 105/105 incl. seed 16/16, 19.72 s | 6–12 |
| 2 | Real PostgreSQL17 Stage5 | 1/1, 5.92 s | 13–63 |
| 3 | Real SILO Stage5 incl. corruption recovery | 1/1, 16.71 s | 64–1098 |
| 4 | Real SILO TCP publication faults | 8/8, cleanup true | 1099–1118 |
| 5 | SQLite 1000 Asset | PASS | 1119–1135 |
| 6 | PostgreSQL17 1000 Asset | PASS | 1136–1152 |
| 7 | SILO 1000 Asset | PASS | 1153–1168 |
| 8 | SQLite capacity 10000/10001 | PASS | 1169–1215 |
| 9 | PostgreSQL17 capacity 10000/10001 | PASS | 1216–1262 |
| 10 | SILO capacity and 32 MiB journal refusal | PASS | 1263–1325 |
| 11 | Stage0–4 full regression | PASS, Stage4 3/3, Stage3 9/9 | 1326–7722 |
| 12 | React build and three-provider E2E/reload | 3/3 | 7723–7779 |
| 13 | PySide6 local and three-provider E2E/new MainWindow | 7/7 + 3/3 | 7780–7818 |
| 14 | Git and same SHA | PASS | 7819–7824 |

## Stage 5 — real load, 1000 Asset/provider

1000 unique 64x48 PNG, 334 unstarted, 333 empty, 333 annotated (333 image labels, 333 bboxes), 159672 original bytes/provider. 30 timed samples and 5 warmups per read; 3 actual publications/provider, all 9 histories and 3000 SHA-256 originals verified after restart. Stats p95 limit 2000 ms satisfied. Validate/publish timings reported separately (no separate SLA).

| Metric | SQLite | PostgreSQL17 | SILO/S3 |
|---|---:|---:|---:|
| Draft stats p95 ms | 27.411 | 49.393 | 24.933 |
| Published stats p95 ms | 47.809 | 65.088 | 31.933 |
| Validate p95 ms | 283.643 | 1600.190 | 1180.332 |
| Publish ms (3 operations) | 333.754 / 257.560 / 263.966 | 1550.863 / 1539.408 / 1499.722 | 3395.675 / 3496.047 / 3580.781 |
| Backend peak working set bytes | 103153664 | 109842432 | 103292928 |
| CPU seconds | 22.15625 | 36.859375 | 53.703125 |
| Workload wall seconds | 60.543 | 129.991 | 178.092 |
| SELECT count / EXPLAIN plans | 5 / 5 | 5 / 5 | n/a |

SQL budget <=6 satisfied. Provider Docker metrics are snapshots, not peaks.

## Capacity

| Metric | SQLite | PostgreSQL17 | SILO/S3 |
|---|---:|---:|---:|
| Actual assets | 10001 | 10001 | 10001 |
| Accepted items | 10000 | 10000 | 10000 |
| Rejected 10001 atomically | PASS | PASS | PASS |
| Replace ms | 156.561 | 559.741 | 576.356 |
| Published versions | 2 | 2 | 17 |
| First publish ms | 144.1 | 237.4 | 920.4 |
| Last publish ms | 169.7 | 249.4 | 12130.4 |
| Peak backend working set bytes | 119283712 | 123961344 | 246411264 |
| CPU seconds | 56.53125 | 54.625 | 313.21875 |
| Workload wall seconds | 212.957 | 270.026 | 1032.386 |
| Restart, sampled original SHA | 3/3 | 3/3 | 3/3 |

33003 actual Asset uploads in Stage5 load + capacity, 30 published versions across these six isolated workloads. Capacity uses null pins with explicit allow_unannotated; not a fully annotated 10k performance benchmark. SILO aggregate 16498462 bytes (15.73 MiB), journal before/after cap 32 MiB, actual refusal on next draft v18; no draft created, unchanged history, audit and journal; restart PASS. Publication v17 ~13.2x v1. Owner approved version-separated history + bounded journal and migration in Stage6 before canonical SQL↔S3 migration/MVP; do not increase cap as a substitute.

## Recovery, regression and limitations

- TCP 8/8, four cuts/case (32 cuts), intent/record/audit/delete and post-success-response counterparts, pending_after=0, retry HTTP 200 each, cleanup true. SQL rollback after actual version UPDATE, dataset UPDATE, audit INSERT; populated 0006→0007 and refusal of legacy published rows; 4 MiB JSON exact/+1; concurrent writes and pinned history; real S3 corrupted aggregate/intent refusal and restoration. Negative HTTP 401/409/413/422/503 are intentional scenarios; provider suites PASS.
- Full backend 571 PASS / 26 SKIP (repeated by overlapping regression gates; do not add counts). Test source confirms 16 PG catalog/asset/etc parametrized nodes, 8 real S3 nodes, and 1 dedicated clean PG migration node are environment-gated in generic pytest. Log uses quiet mode, does not identify each skipped node; do not claim exact reasons for all 26. Separate mandatory Stage5 PG/SILO gates and real provider regression passed. CI-only clean-PG migration check and full CI reproducibility remain Stage6.5. Scoped Compose browser skips are covered by dedicated GUI gates, not counted as passes.
- Stage4 closeout 4/4, Stage3 final 9/9, Stage4 final 3/3, seed 3/3 isolated Compose profiles; 64 local Qt, stability 23/23, catalog Playwright 9/9, 128 MiB boundary and parallel SHA checks all providers, actual TCP, PG 8-client race. Stage3/4 NFR04 catalogue and annotations load gates PASS. Stage5 React three providers, PySide6 7 local + three providers; archive/history reopened after reload/new MainWindow. Pending operation UUID across actual client process restart remains not certified.
- PowerShell NativeCommandError on Alembic INFO stderr (24–29), PG test passed subsequently. Temporary SQLite file locks released at cleanup attempt 2 (three occurrences); Compose containers/volumes removed for all three providers, developer containers untouched. No failing group or unresolved cleanup failure reported. Full log preserved via Tee-Object; automatic durable logging should be implemented in Stage6 tooling, not retroactively change tested runner.
- TARGET/CI/CD remain Stage6.5 NOT RUN. No product or test modifications after the tested SHA as part of this documentation closeout; only Markdown. No further full rerun required for this docs-only change. Raw log not committed.
