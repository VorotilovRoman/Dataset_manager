# Stage 6 — передача работ

База master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`, PR #6 merged. Stage0–5 accepted на рабочем ПК; [Stage5 full 14/14](stage5_acceptance.md). Stage6 только планирование, код и тесты NOT STARTED/NOT RUN. SQL head 0007_dataset_publication.

[План 6-A–6-K](stage6_implementation_plan.md) · [Матрица](stage6_test_matrix.md) · [ТЗ](TZ_Image_Dataset_Manager_v1.0.md). Начать 6-A (контракты, ADR, логирование), затем обязательная модернизация S3 6-B/C до canonical migration. Jobs/export/integrity 6-D–F; backup/restore/migration 6-G/H; React/Qt 6-I/J; full gate 6-K. Не менять master/0001–0007, не запускать Actions/TARGET; TARGET/CI/CD 6.5. SQL/S3 автономны; общий REST v1. Stage5 pending publication UUID persistence uncertified. Работать только disposable test stores, сохранять фактические логи и SHA, не обозначать NOT RUN как PASS. Никаких исторических результатов вместо fresh final gate.

## Stage6-A — implementation packet (04.12.2026)

[Audit/ADR and baseline gate](stage6_a_architecture_decisions.md). Added shared synthetic six-image golden graph, explicit mandatory real provider modes, durable stdout/stderr log + atomic JSON summary, exact JUnit nodes, dependency/branch/SHA/cleanup checks. Run `scripts/test_stage6_a.cmd` on clean stage6. Expected 6/6 groups (9 local nodes incl. 7 runner tests, real PG and SILO). CODE / NOT RUN; 6-A acceptance pending owner log, 6-B–K PLANNED. No production/migration changes. TARGET/CI/CD Stage6.5.
