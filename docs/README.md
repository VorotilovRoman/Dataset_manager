# Документация Image Dataset Manager

> **12.12.2026.** Владелец принял [master](master_full_gate.md). [Stage 6.5](stage6_5_implementation_plan.md) начат в ветке `stage6.5` от `b2831bfa`. Полную приёмку повторим после слияния. [Аудит ТЗ](master_audit.md).

| Раздел | Документы |
|---|---|
| Приёмка master | [Протокол](master_full_gate.md), [матрица требований](master_audit.md), [проверка интерфейсов](gui_acceptance.md), [CI/CD](github_actions.md), [установка ZIP](distribution.md) |
| Нормативы | [ТЗ 1.2](TZ_Image_Dataset_Manager_v1.0.md), [курс](course_requirements.md), [лекции](lecture_alignment.md) |
| Архитектура | [Компоненты](architecture.md), [хранилища](storage.md), [API](api.md), [PySide6](frontend_2.md) |
| Эксплуатация | [Первый запуск](first_run_windows.md), [БД](database_setup.md), [переключение](storage_switching.md), [preflight](startup_preflight.md), [сервисы](local_services.md), [переносимость](portability.md), [seed](seed.md) |
| Тестирование | [Руководство](testing_guide.md), [приёмка](acceptance.md), [верификация](verification_report.md), [Closeout](stage3_closeout.md), [аудит](stage3_final_audit.md), [3-I](stage3_i_acceptance_current.md) |
| Завершённые этапы | [Stage 1](stage1_status.md), [Stage 2](stage2_implementation_plan.md), [Stage 3](stage3_implementation_plan.md), [packages](stage3_i_batch_plan.md), [parallel](stage3_i_parallel_128.md), [S3/PG race](stage3_i_s3_tcp_pg_race.md), [отмена](stage3_transfer_cancellation.md) |
| Планы | [Stage6 план](stage6_implementation_plan.md), [Stage6 матрица](stage6_test_matrix.md), [Stage6 handoff](stage6_handoff.md), [Roadmap](roadmap.md), [Stage 4 технический план](stage4_implementation_plan.md), [матрица](stage4_test_matrix.md), [предварительная история](stage4_preliminary_plan.md), [Stage 6 migration](migration.md), [Stage 6.5](mvp_pre_release_plan.md), [Рабочий план CD-01–CD-08](stage6_5_distribution_plan.md), [Матрица CD](distribution_test_matrix.md), [Приёмка точного кандидата](release_candidate_acceptance.md), [TARGET](stage3_i_host_resources.md), [CI/CD](github_actions.md) |
| Архив | [Все прежние документы](history.md), [README](../README.md), [ТЗ 1.0](../TZ_Image_Dataset_Manager_v1.0.md) |

**Перед любым тестированием — [обязательная проверка версии сборки](testing_guide.md#обязательная-проверка-версии-перед-тестированием).** Все новые консольные инструкции должны начинаться с этой проверки.

Требования — ТЗ; статус — roadmap/acceptance; точный API — OpenAPI; история — immutable Git snapshot. Не копировать протоколы в README и планы. Обновлять документы по затронутым функциям и проверенному SHA.

Stage4 и Stage5 приняты: [Stage4](stage4_acceptance.md), [Stage5](stage5_acceptance.md). [Stage6 план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md).




[Stage 6-A](stage6_a_architecture_decisions.md) · [Stage 6-K](stage6_k_final_gate.md) · [План 6.5](stage6_5_implementation_plan.md)

[CD-03.3 — постоянные локальные PostgreSQL/SILO (экспериментальный CLI)](managed_local_providers.md).

### Объединённый пакет CD-03 / CD-04 — installed canonical maintenance (CODE / NOT_RUN)

Режимы `storage-check`, `storage-export`, `storage-verify`, `storage-restore` подключены к стабильному installed manager, с остановкой только своего backend, командным/installed-backend/storage-maintenance locks и явным подтверждением отсутствия других writers. Экспорт защищённого пакета и проверка полного графа используют существующий canonical engine Stage6-H; restore только в отдельно выбранную пустую инициализированную SQLite/PG или пустой непересекающийся S3 prefix в существующем bucket, без смены активного профиля. Dry-run и exact-package resume; старые backup/update/restore-copy не изменены по назначению. Ошибки attachment классифицированы безопасными кодами, raw secrets не выводятся. SQLite same-schema update может использовать проверенный offline bundle, с явным trusted SHA-256 bundle-manifest и совпадением embedded ZIP/commit; pip --no-index, --find-links, --only-binary. Реальный offline two-release gate пока NOT_RUN; обновление изменённой схемы, rollback и update внешних providers не реализованы этим пакетом.

Windows gates расширены без новых верхнеуровневых стадий: реальный REST граф (изображение, 2 ревизии аннотации, pinned dataset version, YOLO job и артефакт), canonical check/export/verify, dry-run/restore/resume в отдельную SQLite для каждого из трёх источников, дополнительно native PG и S3 targets, отказ для непустого target, неизменность graph SHA, негативные локальные проверки credentials, недоступности и отсутствующей схемы на обоих providers. Доказательства `canonical_sqlite` и `canonical_checks` обязательны при новом `--require-canonical` (включает managed Setup/managed/expanded). 35 top-level stages, 17 portable groups. Новый Windows gate NOT_RUN. Полные raw logs и graph packages остаются локальными/защищёнными, не выкладывать в Git. Scope representative graph, не все CRUD/UI/import permutations. Least-privilege PG/SILO runtime accounts, custom CA/remote TLS real acceptance, partial provisioning recovery, changed-schema migration и строгая offline/Windows/release acceptance остаются открытыми. GitHub Actions/master/release без изменений. [Инструкция по эксплуатации](installed_canonical_maintenance.md).
