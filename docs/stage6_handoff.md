# Stage 6 — передача работ

База master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`, PR #6 merged. Stage0–5 accepted на рабочем ПК; [Stage5 full 14/14](stage5_acceptance.md). Stage6 только планирование, код и тесты NOT STARTED/NOT RUN. SQL head 0007_dataset_publication.

[План 6-A–6-K](stage6_implementation_plan.md) · [Матрица](stage6_test_matrix.md) · [ТЗ](TZ_Image_Dataset_Manager_v1.0.md). Начать 6-A (контракты, ADR, логирование), затем обязательная модернизация S3 6-B/C до canonical migration. Jobs/export/integrity 6-D–F; backup/restore/migration 6-G/H; React/Qt 6-I/J; full gate 6-K. Не менять master/0001–0007, не запускать Actions/TARGET; TARGET/CI/CD 6.5. SQL/S3 автономны; общий REST v1. Stage5 pending publication UUID persistence uncertified. Работать только disposable test stores, сохранять фактические логи и SHA, не обозначать NOT RUN как PASS. Никаких исторических результатов вместо fresh final gate.

## Stage6-A — implementation packet (04.12.2026)

[Audit/ADR and baseline gate](stage6_a_architecture_decisions.md). Added shared synthetic six-image golden graph, explicit mandatory real provider modes, durable stdout/stderr log + atomic JSON summary, exact JUnit nodes, dependency/branch/SHA/cleanup checks. Run `scripts/test_stage6_a.cmd` on clean stage6. Expected 6/6 groups (9 local nodes incl. 7 runner tests, real PG and SILO). CODE / NOT RUN; 6-A acceptance pending owner log, 6-B–K PLANNED. No production/migration changes. TARGET/CI/CD Stage6.5.

## Stage6-A — приёмка 04.12.2026

Владелец предоставил полный консольный вывод (241 строка) `test_stage6_a.cmd`, SHA `8fc1511c4a34941a548c6df20a035ca95586c4e3`, clean stage6. Все 6/6 групп PASS: dependencies, Docker Linux READY, 9/9 mandatory local (7 runner + SQLite/fake S3) 4.01s, real PG17 golden 1/1 2.19s, real SILO golden 1/1 2.28s, Git audit 2153 tracked blobs. Both disposable provider stop gates PASS. Six originals per provider and historical graph restored after restart. Intentional timeout/fail/blocked in runner unit tests and HTTP 422 invalid image are expected. Final STAGE6 A GROUPS PASS=6 FAIL_OR_BLOCKED=0 EXPECTED=6 and STAGE6 A GATE PASS - OWNER LOG REVIEW REQUIRED. Log path printed under TEMP; actual saved log/summary.json not supplied independently, so no independent byte verification of those files. A01/A02 accepted in implemented scope on observed host; ≥20 real release examples and full canonical graph remain later. No additional A rerun required before B. Next 6-B. TARGET/CI/CD 6.5 NOT RUN.
