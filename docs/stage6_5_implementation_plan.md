# Stage 6.5 — план подготовки MVP к выпуску (12.12.2026)

## Исходное состояние
- Stage 0–5 приняты и слиты. Stage 6: fresh 71/71 на `eed70872a174a575e8af75ebb5474a557940591b`, 11.12.2026, 5:54:14, без ошибок обязательных групп. [Протокол K](stage6_k_final_gate.md).
- PR #7 MERGED (squash) 12.12.2026 01:59 МСК; база работ master `9d250b50187a88b37e3ad8edef4d18537f26d1e4`, PR head `4f28734ed9f53219897b5fc1da8738eb0ae70f99`. Шесть последних коммитов stage6 — только документация. Не считать squash SHA отдельно испытанным.
- Владелец принял master. Ветка `stage6.5` создана от [b2831bfa](https://github.com/VorotilovRoman/Dataset_manager/commit/b2831bfa6d9b798be392a026616102b5b0ceed31). Следующая полная приёмка запланирована на master после слияния. Нормативные FR/NFR/UC сохранены.

## 6.5-A. Сверка исходной версии

Между деревьями `eed70872` и `9d250b50` изменились шесть Markdown-файлов. [От слияния до начала 6.5](https://github.com/VorotilovRoman/Dataset_manager/compare/9d250b50...b2831bfa) изменились 57 путей, включая 18 Markdown-файлов. Изменения затрагивают экспорт, обе реализации GUI, зависимости, Docker, тесты и запуск проверок. Результат 71/71 относится к `eed70872`. [История проверки master](master_full_gate.md) сохранена.

[Аудит](master_audit.md) охватывает 31 FR, 10 NFR и 11 UC. [Проверки master](master_four_checks.md) описывают конвертацию, TCP, MinIO и зависимости. В исходной версии закреплено 58 версий Python, включая uvloop для Linux. В npm lock есть 125 записей пакетов с integrity. Базовые образы и внешние сервисы в Compose используют SHA-256. Проверки состава выполняются до установки.

## 6.5-B. Проверка установки

На Windows нужны Python 3.12, Git с полной историей, Node.js и npm, Docker Desktop с Linux Engine, доступ к реестрам и свободное место в TEMP. Запускать без параллельных тестов. При локальных изменениях сценарий сам создаёт временный чистый клон из локального Git. Для неполной истории он получает полный клон из origin. В обоих случаях проверяется совпадение SHA с исходным HEAD. При расхождении запуск прерывается. Рабочие файлы не удаляются, локальные правки не входят в проверку.

```powershell
git switch stage6.5
git pull --ff-only origin stage6.5
.\scripts\test_stage65_install.cmd
```

Сценарий проверяет ветку, совпадение SHA с origin и наличие принятого предка. Обязательны 11 групп.

1. Предварительные проверки инструментов, сценариев запуска и зависимостей.
2. Два независимых клона с отдельными кэшами. На каждый приходятся три группы — клонирование, установка, проверка версий и GUI. Проверяются pip check, npm ls, сборка React, запуск Chromium и Qt.
3. Сравнение двух снимков Python и установленных пакетов.
4. Три отдельных проекта Compose для SQLite, PostgreSQL и S3/SILO. Каждый включает сборку с `--no-cache --pull`, API, Playwright, PySide6, seed dry-run/apply/repeat и удаление своих контейнеров и томов. Для PostgreSQL выполняется запрос к серверу с проверкой версии 17 и единственной записи `0010_history_compat` в schema_migrations.

Для приёмки B нужны 11/11, одинаковые sha и verified_sha, код 0 и три подтверждения CLEAN INSTALL PASS. В каталоге `%TEMP%\idm-stage65-install-*` сохраняются `stage65_install.log` и `summary.json`. При прерывании доступен `progress.json`. После сбоя могут остаться временные клоны. Данные разработчика не нужны. Полный сценарий 71 группы в эту команду не входит.

Локально на Linux прошли 17 проверок сценариев и зависимостей, 32 профильных теста, 3 теста PostgreSQL 17 с миграциями до 0010, включая TCP-разрыв после COMMIT, а также pip check и сборка React. Первый запуск Windows на 4e01be95 остановился до первой группы с RuntimeError. Причина в старом журнале не различима. Исправлены подготовка исходников и диагностика.

### Повторный запуск Windows и Docker · 13.12.2026

**6.5-B прошёл 11/11** на [c07e80d6](https://github.com/VorotilovRoman/Dataset_manager/commit/c07e80d667cb4227ce7d86c6cb05d92bee1d7320). Проверен присланный вывод от запуска команды до итогового INSTALL GATE PASS. Рабочая копия содержала локальные изменения, история была полной. Сценарий использовал изолированный коммит. Итоговый PASS формируется после повторной проверки SHA. Отдельный summary.json и код возврата оболочки в сообщении отсутствуют.

| Проверка | Наблюдаемый результат |
|---|---|
| Подготовка | 5 + 12 тестов, Node.js 24.15.0, npm 11.12.1, Docker Compose 5.7.0, Linux Engine готов |
| Два клона | Обе установки, проверка зависимостей, сборка React, Chromium 159.0.8154.6 и Qt прошли. Состав Python совпал |
| SQLite, PostgreSQL 17, S3/SILO | В каждом профиле подтверждены чистая сборка, API, React, PySide6, seed, повторный запуск и удаление временных контейнеров и томов |
| PostgreSQL | В реальном профиле подтверждена версия 17 и миграция 0010_history_compat |
| S3/SILO | Объект и каталог сохранились при замене контейнера API |

Playwright выполнил по три проверки из семи на профиль — каталог, пагинация с поиском и диагностика хранилища. В каждом профиле пропущены assets, annotations, datasets и jobs. Их тесты требуют `IDM_E2E_STAGE3_ISOLATED=1`. Эти 12 пропусков не засчитаны как успешные проверки. Метка PARTIAL относится к запуску отдельного профиля с `--skip-unit`. Полная регрессия запланирована после слияния.

## 6.5-E/F. Проверки и сборка · 13.12.2026

GitHub Actions уже работал. [Первый запуск на 9a59e8a5](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/49029875551) остановился на 276 замечаниях Ruff. [После разделения задач](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/49106103186) обнаружена устаревшая проверка числа таблиц PostgreSQL. Теперь сверяются все имена по модели и наличие catalog_history. Производственные миграции не менялись.

[Обычный запуск e66b7388](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/49106586255) прошёл. Автономный backend дал 634 PASS и 57 SKIP, отдельная PostgreSQL 17 дала 32 PASS и 3 SKIP, PySide6 дал 64 PASS. Две упаковки по 599 файлов совпали побайтно. Чистый Linux-агент проверил ZIP и выполнил 22 теста. Часть тестов повторяется в разных заданиях. Пропущенные проверки не входят в число успешных.

[Расширенный запуск 5c766f59](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/49106847625) включает три Compose-профиля и оригинальный MinIO. В каждом профиле прошли чистая сборка, API, каталог обоих клиентов, seed и очистка. Playwright выполнил 3 из 7 сценариев на профиль, остальные 4 требуют расширенной изолированной регрессии. Результат всех заданий фиксируется в required на странице запуска. [Условия запуска](github_actions.md) и [инструкция установки](distribution.md) описывают отличия временной сборки от выпуска. Защита master и одобрение окружения production настраиваются отдельно. Публикация первой версии отложена до приёмки.

### Пауза GitHub Actions и строгий Ruff · 13.12.2026

До паузы успешно завершились [расширенная проверка](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/49106847625) и [последний обычный CI](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/49107319297). Эти результаты относятся к предыдущим коммитам. По решению владельца запуски в master и stage6.5 остановлены через расширение .disabled до явного разрешения перед MVP. [Границы паузы](github_actions.md).

Исправлены все 276 замечаний в 69 файлах. Удалён ruff_baseline.json. Команда `python scripts/ci_checks.py lint` выполняет строгий Ruff с тем же набором правил и каталогов. Миграции и интерфейсы API не менялись. На Linux локально прошли Ruff 0, backend 634 PASS / 57 SKIP, PostgreSQL 17 32 PASS / 3 SKIP, Qt offscreen 64/64 и проверки сценариев 22/22. Пропуски проверены по JUnit. Полный Windows-сценарий и Docker при этих правках не запускались.

## Порядок работ
| Пакет | Задачи | Gate / доказательства | Статус |
|---|---|---|---|
| 6.5-A / R5 | Сверка состава master с проверенной веткой, аудит зависимостей и открытых требований, фиксация baseline; создать отдельную рабочую ветку stage6.5 перед изменениями кода | Git diff/tree, журнал требований, clean SHA; без повторного шестичасового теста только для документации | Сверка завершена |
| 6.5-B / R2 | Воспроизводимая чистая установка Windows и Docker: pinned Python, Node lock, pip check, PostgreSQL17 migrations до 0010, seed dry-run/apply/repeat, React build, Qt запуск; проверка всех трёх профилей | скрипт установки и clean-host gate; версии, exit codes, логи; не использовать рабочие БД | PASS 11/11 · c07e80d6 |
| 6.5-C / R5 | Ручная визуальная приёмка React и PySide6: импорт, просмотр 8/16-bit, BBox, публикация, export, job errors/cancel/retry, диагностика, архивные проекты; не менее 20 разнообразных реальных примеров, разрешённых к использованию | чек-лист по шести GUI/provider комбинациям, SHA оригиналов, результаты и дефекты | На master после слияния |
| 6.5-D / R1 | TARGET 4 vCPU, 8 GiB RAM, SSD, эффективные Docker лимиты, изолированные профили SQLite/PG17/SILO | `scripts/test_stage3_i_resources_target.cmd --full` на подходящем хосте; 6/6 фактических workloads, 2x128 MiB и 1000 изображений/provider, p95 первой страницы <=2s, SHA, память, cleanup; дополнительно реальный корпус 1–10 MB и отсутствие чтения исходных BLOB при каталоге | После MVP, замеры ещё не выполнены |
| 6.5-E / R3 | CI для PR/push: зависимости, Ruff, backend, SQLite/PG17, S3, frontend build/typecheck, подходящие GUI gates; обязательные JUnit nodes и причины skips | Проверки на реальном SHA и отчёты Actions | Проверено до паузы. Возобновление только по разрешению владельца |
| 6.5-F / R4/R6 | CD и поставка: версия MVP, воспроизводимый артефакт, checksums, инструкции установки/миграции/резервного копирования, release notes, проверка секретов и истории, публичная поставка | green CI, publish artifact/deploy, fresh install smoke, owner review; публикация по разрешению | Сборка и установка ZIP прошли. Публикация не запускалась |
| 6.5-G / R5 | Финальная регрессия на master после слияния stage6.5 через test_master_full.cmd, 9/9 и 71/71, свежий full Stage0–6 gate при релизном SHA, ручная проверка GUI и результаты CI/CD; проверка diff/cleanup, документирование рисков | 71/71 full gate, проверки MVP R2–R6 | NOT RUN |

Ручная проверка C и полная функциональная регрессия G проходят на master после слияния. TARGET (D / R1) перенесён на период после MVP по решению владельца от 13.12.2026. Выпуск F зависит от результатов CI и решения владельца.

## Оставшиеся ограничения Stage 6
- FR-043 реализовано в master. Доступны пропуск и конвертация в PNG/JPEG. Проверить визуально и на представительном корпусе.
- PostgreSQL 17.12 прошёл обрывы до и после COMMIT. Проверить на Windows/Docker в H.2.2.
- Исторический непрозрачный result_ref и недоступный target rollback — fail closed; не обещать восстановление без проверяемых данных.
- Ручная визуальная приёмка и архивный экспорт не сертифицированы; C закрывает эти проверки либо фиксирует согласованное ограничение.
- Распределённый S3 multi-writer исключён из MVP. Не изменять модель безопасности.
- Результаты TARGET будут рассмотрены после MVP. GitHub Actions остаются на паузе до разрешения владельца.

## Дальнейшая приёмка

Подготовить PR stage6.5 → master. После слияния выполнить ручную проверку React и PySide6 по [чек-листу](gui_acceptance.md) и [полную приёмку master](master_full_gate.md) на Windows. До выпуска MVP закрыть оставшиеся проверки [R2–R6](mvp_pre_release_plan.md) либо согласовать ограничения. GitHub Actions возобновляются только с разрешения владельца. Для TARGET после MVP потребуется стенд 4 vCPU / 8 ГиБ / SSD.

## Stage 6.5-F.2 — постоянная установка

[Актуальный рабочий план CD-01–CD-08](stage6_5_distribution_plan.md). Ветка `stage6.5-distribution`. 17.12.2026: 35/35 diagnostic + managed Setup evidence PASS на `26a64bc5a877f308da2dd2dfe2ebf3f65dce171f`; CD-03/04 canonical maintenance, safe diagnostics, offline same-schema update — CODE / NOT_RUN. Full Windows acceptance NOT_RUN. Публикация, merge и GitHub Actions не разрешены.

### Сверка локальных доказательств — 16.12.2026

16.12.2026 — evidence verifier --require-expanded PASS, QA 20261216-032100-662037. Source and runner `f79158bda6641e6f5940ef83aa9cc1308a70d30f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`; 35 fresh stages, components both/web PASS, both postgres/s3 initialized/installed-attach/catalog-restart/uninstall-preserves-provider PASS. ZIP SHA-256 9da3b764cc431aa54cf88fad71841ff10be80c0e9dd4daa0c236c0ff9944db8a; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup.exe 81854695dfcd73dffb582db4fbdff1007e092a0529b7b80c32e91ee48707eebd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest cb64c19ec8f6bc855537e9f13f23a07b1d6b24c6e0fa9628384d25c8fc704bce; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope: local evidence consistency only; licenses NOT_REVIEWED, full Windows acceptance NOT_RUN, publication_authorized false. Raw per-test logs not independently inspected. No PASS transfer to a later SHA.

### CD-03.3a — Windows diagnostic and managed evidence PASS

17.12.2026 (QA started 16.12.2026): CD03-20261216-233416-770, source and runner `e096d3e3369d8b19f909958b55acdc9d26707077`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Version preflight PASS, 35/35 fresh requested stages PASS, including portable regression (16 groups), all-script-gates, Ruff, ZIP/Setup and installed providers. Evidence verifier --require-expanded --require-managed PASS. Components both/web 2/2, existing provider checks 8/8, managed checks 10/10 (provisioned, installed-attach, container-restart-preserves-data, uninstall-preserves-provider, disposable-cleanup for both PG17 and SILO). ZIP SHA-256 21f5ae29bd1779844090c77936cc6ad752341f5b21911e7becb9212648654374; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup aa0e438d94216f45a2cb621e439a7dfc5251f9f121b45c8bfacbb59773a01f2e; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 5521dc36091b817e0668e7e466f7eb94504def6e0403de0cc7c8d4a2ff347d5c; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope local evidence consistency only; raw internal logs not independently inspected; full Windows acceptance NOT_RUN, licenses NOT_REVIEWED, publication_authorized false. CD-03.3a Windows diagnostic/evidence PASS for this exact source; do not inherit PASS on later SHA. CD-03.3b wizard integration, restricted accounts, remote TLS, full graph and other strict gates remain open.

### CD-03.3b — Windows diagnostic and managed Setup evidence PASS

17.12.2026: QA CD03B-20261217-004302-271; source and runner `26a64bc5a877f308da2dd2dfe2ebf3f65dce171f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Clean version preflight PASS, 35/35 fresh requested stages PASS, portable 16 groups, all-script and Ruff PASS. Local evidence verifier --require-expanded --require-managed --require-managed-setup PASS; components 2/2, ordinary providers 8/8, managed CLI 10/10 and actual managed Setup PG17/SILO 2/2 PASS. ZIP SHA-256 8581d89483a731672f6dc8b9003ef97ee0a09f81b19619305e5a9ebe178bcdd0; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup f0e2ce3072c7d220e017f95738d789c9ed6eda7a9bcc2a2fae46119026fbd21c; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 71a4e7da95d69d79ee0b5d720deb76bc34ac3ae17ac55cec7ff5d65990a8a5c2; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95, 47 wheels. Node v24.19.0/npm 11.17.0 diagnostic policy allow-newer-same-major. Local evidence consistency only, raw per-test warnings/skips not audited, licenses NOT_REVIEWED, strict Windows acceptance NOT_RUN, publication_authorized false. CD-03.3a/b diagnostic/evidence PASS for this exact SHA. Do not transfer PASS to later code. Development cadence: consolidate remaining CD-03 security/diagnostic/graph and related CD-04 canonical maintenance/offline update, run one fresh consolidated gate after the package, not after each commit. Remote TLS, least-privilege accounts, changed-schema and strict clean-machine gates remain open.

### Объединённый пакет CD-03 / CD-04 — installed canonical maintenance (CODE / NOT_RUN)

Режимы `storage-check`, `storage-export`, `storage-verify`, `storage-restore` подключены к стабильному installed manager, с остановкой только своего backend, командным/installed-backend/storage-maintenance locks и явным подтверждением отсутствия других writers. Экспорт защищённого пакета и проверка полного графа используют существующий canonical engine Stage6-H; restore только в отдельно выбранную пустую инициализированную SQLite/PG или пустой непересекающийся S3 prefix в существующем bucket, без смены активного профиля. Dry-run и exact-package resume; старые backup/update/restore-copy не изменены по назначению. Ошибки attachment классифицированы безопасными кодами, raw secrets не выводятся. SQLite same-schema update может использовать проверенный offline bundle, с явным trusted SHA-256 bundle-manifest и совпадением embedded ZIP/commit; pip --no-index, --find-links, --only-binary. Реальный offline two-release gate пока NOT_RUN; обновление изменённой схемы, rollback и update внешних providers не реализованы этим пакетом.

Windows gates расширены без новых верхнеуровневых стадий: реальный REST граф (изображение, 2 ревизии аннотации, pinned dataset version, YOLO job и артефакт), canonical check/export/verify, dry-run/restore/resume в отдельную SQLite для каждого из трёх источников, дополнительно native PG и S3 targets, отказ для непустого target, неизменность graph SHA, негативные локальные проверки credentials, недоступности и отсутствующей схемы на обоих providers. Доказательства `canonical_sqlite` и `canonical_checks` обязательны при новом `--require-canonical` (включает managed Setup/managed/expanded). 35 top-level stages, 17 portable groups. Новый Windows gate NOT_RUN. Полные raw logs и graph packages остаются локальными/защищёнными, не выкладывать в Git. Scope representative graph, не все CRUD/UI/import permutations. Least-privilege PG/SILO runtime accounts, custom CA/remote TLS real acceptance, partial provisioning recovery, changed-schema migration и строгая offline/Windows/release acceptance остаются открытыми. GitHub Actions/master/release без изменений. [Инструкция по эксплуатации](installed_canonical_maintenance.md).

### 17.12.2026 — CD-03/04 canonical Windows diagnostic/evidence PASS

QA `CD03-CD04-20261217-020438-082`; source/runner `69a29320660f683c0f7e8b9b593351bc548727a7`; previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Clean version preflight PASS; fresh 35/35 stages, 17 portable groups, no failed/blocked top-level stages. Verifier --require-canonical PASS; component 2/2, providers 8/8, managed CLI 10/10, managed Setup 2/2, canonical SQLite 6/6, PG17 12/12, SILO 12/12. Each representative graph contains 2 annotation revisions, 17 audit records, image original/preview, dataset/version/item and job snapshot/artifact. Graph SHA-256 SQLite 6701fbe7f4bf24c7bd6120183c9758cd20f632cdb18ea9fb553da783a4f44832; PG 2981a4103876163dc6238a39254cddf1c7237aaebd285d2e1d5534dc6fc0d2e3; SILO c0716ec2e02454c8ebb286531a6a1c579f5348042a27dc08724f7cc64b333033. ZIP a19ff0c1c01db656285655f0f3a280051d704d743387fa61f9a5db1ce21d9351; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup cfa64cf6d7cf4f36b4eb96afcf831cf2d59b85fd10ffab67d235a6c8cf978fbd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 5a1d1c6ace2dc90763069d4b2022feb7492b4248c31151f11caeae08e82534a1; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95, 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope local evidence consistency only; raw inner logs/warnings not independently inspected. Strict Windows acceptance NOT_RUN, license review NOT_REVIEWED, publication_authorized false. Canonical installed operations and negative local attachment checks PASS at this exact SHA; real offline update, changed-schema migration, rollback, external provider update, limited accounts and remote TLS remain open. No PASS inheritance to later SHA.

### CD-03/04 — restricted PostgreSQL, explicit CA, offline update and guarded rollback (CODE / NOT_RUN)

Последняя принятая диагностическая сборка остаётся 69a29320660f683c0f7e8b9b593351bc548727a7 (35/35 и canonical 30/30). Новый пакет реализован, новый SHA ещё не испытан. Новые managed PostgreSQL создают отдельную runtime login idm_runtime после инициализации принадлежащего IDM контейнера; администратор остаётся в защищённом initialization-state, не в опубликованном profile.json. Runtime имеет CONNECT/USAGE, DML и sequence permissions без superuser/createdb/createrole/replication/bypassrls, CREATE в public и TEMP; schema_migrations доступна на чтение, но не на изменение/очистку. Существующие/удалённые провайдеры и прежние managed volumes не переопределяются. SILO restricted account и recovery незавершённого provisioning остаются открытыми.

Опциональное поле ca_file для JSON PG/S3: обычный абсолютный файл, до 16 MiB, только PG verify-full / S3 HTTPS. PG sslrootcert передаётся в DSN и installed attach, S3_CA_BUNDLE — в attach, основной boto3 client, maintenance и cutover; проверка TLS не отключается. CA хранит и обновляет владелец; приложение не копирует CA и не создаёт доверие автоматически. Тесты параметров и mock драйверов не являются проверкой настоящего удалённого TLS handshake, его негативных certificate/hostname сценариев или ротации CA.

SQLite rollback: только явно выбранный local verified snapshot в state/backups, ожидаемый full commit прежней сохранённой версии, --confirm-rollback, совпадающий migration inventory, хеши release files, идентичные конфигурация и SHA-256 автономного SQLite snapshot до/после trial на копии. Проверка ограничивает RAM, но требует дополнительного диска/времени на снимки; физическое изменение БД может консервативно запретить rollback даже при одинаковом логическом графе. Только атомарная смена receipt, не переписывает live DB и не удаляет версии/данные. После новых записей или несовпадения — отказ без потери данных. Не поддерживает смену схемы, PG/SILO update или automatic downgrade. После rollback повторный update в уже существующий candidate dir требует отдельного recovery workflow; автоматического удаления нет.

Новый опциональный runner flag --with-offline-upgrade требует свежий запуск, Setup runtime и explicit --previous-commit (совместимая предыдущая версия с offline-bundle flags, например 69a29320660f683c0f7e8b9b593351bc548727a7). Использует точный проверенный payload того же Setup build; реальный previous ZIP Web-only install, отказ неправильного bundle digest, wheelhouse update, отказ неподтверждённого rollback, receipt-only rollback, restart/uninstall. Дополнительно обычный ZIP gate записывает новый domain после обновления и проверяет отказ rollback без изменения receipt/данных. Verifier --require-offline-upgrade требует всё предыдущее canonical evidence + offline_upgrade, rollback_after_writes, privilege_checks. 35 верхнеуровневых этапов и 17 portable groups (расширено содержимое). Offline wheelhouse update не означает испытание при физически отключённой сети: network_isolation=NOT_RUN. Для этого нового пакета полные тесты и Windows acceptance NOT_RUN. Изолированный Linux эксперимент SQLite backup/DELETE/SHA-256 (16 MiB BLOB, DELETE/WAL, checkpoint, новые committed записи и собственный scratch cleanup) 7/7 assertions PASS, не полный тест репозитория; прямой git checkout блокируется DNS. Изменённая схема, external updates, SILO least privilege, реальные TLS/clean-offline и CD-05–08 остаются открыты. GitHub Actions/master/release не изменены.
