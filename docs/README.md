# Документация Image Dataset Manager

**Актуально 04.12.2026:** Stage 0–5 ACCEPTED / MERGED на рабочем ПК. PR #6 merged, master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`; свежий full 14/14 на `d762679495908a8fab2b7e30a4d7fbfe5583df1e`. [Stage5 acceptance](stage5_acceptance.md). Stage6 — [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), CODE NOT STARTED. TARGET/CI/CD — Stage6.5 NOT RUN.

| Раздел | Документы |
|---|---|
| Нормативы | [ТЗ 1.2](TZ_Image_Dataset_Manager_v1.0.md), [курс](course_requirements.md), [лекции](lecture_alignment.md) |
| Архитектура | [Компоненты](architecture.md), [хранилища](storage.md), [API](api.md), [PySide6](frontend_2.md) |
| Эксплуатация | [Первый запуск](first_run_windows.md), [БД](database_setup.md), [переключение](storage_switching.md), [preflight](startup_preflight.md), [сервисы](local_services.md), [переносимость](portability.md), [seed](seed.md) |
| Тестирование | [Руководство](testing_guide.md), [приёмка](acceptance.md), [верификация](verification_report.md), [Closeout](stage3_closeout.md), [аудит](stage3_final_audit.md), [3-I](stage3_i_acceptance_current.md) |
| Завершённые этапы | [Stage 1](stage1_status.md), [Stage 2](stage2_implementation_plan.md), [Stage 3](stage3_implementation_plan.md), [packages](stage3_i_batch_plan.md), [parallel](stage3_i_parallel_128.md), [S3/PG race](stage3_i_s3_tcp_pg_race.md), [отмена](stage3_transfer_cancellation.md) |
| Планы | [Stage6 план](stage6_implementation_plan.md), [Stage6 матрица](stage6_test_matrix.md), [Stage6 handoff](stage6_handoff.md), [Roadmap](roadmap.md), [Stage 4 технический план](stage4_implementation_plan.md), [матрица](stage4_test_matrix.md), [предварительная история](stage4_preliminary_plan.md), [Stage 6 migration](migration.md), [Stage 6.5](mvp_pre_release_plan.md), [TARGET](stage3_i_host_resources.md), [CI/CD](github_actions.md) |
| Архив | [Все прежние документы](history.md), [README](../README.md), [ТЗ 1.0](../TZ_Image_Dataset_Manager_v1.0.md) |

Требования — ТЗ; статус — roadmap/acceptance; точный API — OpenAPI; история — immutable Git snapshot. Не копировать протоколы в README и планы. Обновлять документы по затронутым функциям и проверенному SHA.

Stage4 и Stage5 приняты: [Stage4](stage4_acceptance.md), [Stage5](stage5_acceptance.md). [Stage6 план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md).

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.

## Stage6-A — implementation packet (04.12.2026)

[Audit/ADR and baseline gate](stage6_a_architecture_decisions.md). Added shared synthetic six-image golden graph, explicit mandatory real provider modes, durable stdout/stderr log + atomic JSON summary, exact JUnit nodes, dependency/branch/SHA/cleanup checks. Run `scripts/test_stage6_a.cmd` on clean stage6. Expected 6/6 groups (9 local nodes incl. 7 runner tests, real PG and SILO). CODE / NOT RUN; 6-A acceptance pending owner log, 6-B–K PLANNED. No production/migration changes. TARGET/CI/CD Stage6.5.
