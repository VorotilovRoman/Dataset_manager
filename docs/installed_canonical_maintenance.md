# Installed canonical maintenance — CD-03 / CD-04

Экспериментальная возможность, статус CODE / NOT_RUN для текущего source. Не применять к рабочим данным до приёмки. Прежние SQLite backup.cmd / restore_copy.cmd / update.cmd сохраняют смысл. Канонический экспорт — независимый от физического формата логический пакет Stage6-H (история аннотаций, датасеты, задания, бинарные оригиналы/preview/артефакты), не физический dump PostgreSQL и не полная копия S3 bucket. Не включает конфигурацию с credentials. Может содержать чувствительные пользовательские данные: хранить в защищённом каталоге и не отправлять в Git.

## Проверка и экспорт

В корне новой установленной программы, обычные эксплуатационные команды CMD/PowerShell (не тестовый протокол):

```powershell
.\storage_check.cmd --offline-confirmed
.\storage_export.cmd --output D:\IDM-exports\snapshot-001 --offline-confirmed
.\storage_verify.cmd --backup D:\IDM-exports\snapshot-001\package
```

Выходной каталог должен быть новым, вне installation root и state; его родитель существует. ACL защищаются перед записью. Export публикует package только после глубоких проверок и двух согласованных read views. Verify не останавливает сервер. Check/export/restore исключают конкурирующие локальные команды, останавливают принадлежащий установке backend и требуют явного подтверждения исключения **всех** других writers, включая удалённых. Это не distributed lease. Не запускать обычные клиенты до завершения операции. Состояние после ошибки сохраняется, автоматического старта нет.

## Восстановление в отдельную цель

Для SQLite сначала создайте новую пустую БД текущей схемы отдельной установкой или административным инструментом. Остановите её и все внешние writers. Пример (новая пустая БД, не действующая БД контроллера):

```powershell
.\storage_restore.cmd --backup D:\IDM-exports\snapshot-001\package --target-sqlite D:\IDM-recovery\data\idm.sqlite3 --offline-confirmed --dry-run
.\storage_restore.cmd --backup D:\IDM-exports\snapshot-001\package --target-sqlite D:\IDM-recovery\data\idm.sqlite3 --offline-confirmed
```

Для PG — отдельная пустая инициализированная PostgreSQL 17 database, приватный JSON формата installed_profiles. Для S3 — существующий bucket с совершенно пустым непересекающимся prefix, **без** предварительного создания schema в этом prefix. Использовать вместо --target-sqlite параметр --target-profile с путём к приватному JSON. TLS policy прежняя: PG verify-full удалённо, S3 HTTPS удалённо; loopback допустим без TLS. Не редактировать рабочий профиль, не восстанавливать поверх исходного хранилища. Консервативная distinct проверка отказывает одинаковым PG database names даже на разных hosts, одинаковым SQLite файлам и перекрывающимся S3 prefixes в одном bucket. Алиасы, внешние писатели и внешние административные операции требуют отдельного контроля владельца.

Dry-run проверяет пакет и допустимость цели, не выполняет restore. --resume разрешён только для точно совпадающего уже восстановленного графа или exact-package S3 intent; без --resume непустая цель отвергается. При ошибке SQL transaction откатывается, S3 сохраняет intent для явного resume; не удалять чужие объекты. Результат activated=false: переключения активной программы нет. Для использования восстановленного PG/SILO — отдельная установка с проверенным target profile и exclusive-writer confirmation. Для SQLite — отдельный заранее инициализированный target. Источник-контроллер должен быть действующим installed receipt; для восстановления после потери исходной системы используйте свежую SQLite установку как контроллер и независимую цель. Установки, обновлённые с legacy stable launcher, могут не иметь новых .cmd wrappers; запускать новый action через существующий installed_dispatch.py (anchor receipt launcher_version) с его Python; не редактировать старые launchers вручную.

## Offline update (только unchanged-schema SQLite)

Доверенный распакованный Setup payload из build_windows_setup.py (work_directory/payload) должен быть доступен локально, содержать release ZIP, runtime и wheels. Проверить источник и заранее известный bundle_manifest_sha256 из build-report.json. Команда для версии с поддержкой этих параметров:

```powershell
.\update.cmd --archive D:\IDM-bundle\release\Dataset_manager-candidate-EXAMPLE.zip --commit <FULL_SHA> --offline-bundle D:\IDM-bundle --offline-bundle-sha256 <TRUSTED_BUNDLE_MANIFEST_SHA256>
```

Это шаблон эксплуатационной команды, значения берутся из фактического доверенного release evidence. Перед тестами — обязательный version preflight из testing_guide.md. Проверяется точное соответствие manifest SHA, всех payload файлов, embedded ZIP и commit; wheelhouse используется с --no-index и --only-binary. Используется прежний постоянный Python, новый candidate venv и проверка на копии SQLite. Активная БД и токен не заменяются. Новый receipt публикуется только после trial. Смена схемы, downgrade, automatic rollback после writes, обновление PostgreSQL/SILO приложений и полноценная clean-network-off приёмка не входят в этот инкремент.

## Диагностика

ATTACH FAIL: коды PG_AUTH_REJECTED, PG_PERMISSION_DENIED, PG_SCHEMA_INCOMPATIBLE, PG_VERSION_INCOMPATIBLE, PG_CONNECTION_OR_TLS_FAILED, PG_QUERY_TIMEOUT; S3_AUTH_REJECTED, S3_PERMISSION_OR_AUTH_REJECTED, S3_BUCKET_OR_SCHEMA_MISSING, S3_CONNECTION_FAILED, S3_TLS_FAILED, S3_TIMEOUT, S3_SCHEMA_OR_RESTORE_PENDING. Когда драйвер не сообщает SQLSTATE, нельзя надёжно различить сеть, TLS и credentials; код намеренно обобщён. Не включать raw DSN, Docker inspect, profile/.env и credentials в отчёт.

## Приёмка

Новый обязательный verifier --require-canonical требует representative installed REST graph и canonical recovery по SQLite/PG/SILO. Это не независимая аттестация и не full Windows acceptance. Реальное тестирование текущего пакета ещё NOT_RUN. Не переносить предыдущие PASS на новый SHA.

Дополнительная проверка: restore в активный исходный SQLite/PG/S3 должен быть отклонён. Локальный Linux check выделенных command/path/evidence helpers — 23/23 PASS до добавления нового alias-сценария; это не приёмка полных модулей или Windows.

### 17.12.2026 — CD-03/04 canonical Windows diagnostic/evidence PASS

QA `CD03-CD04-20261217-020438-082`; source/runner `69a29320660f683c0f7e8b9b593351bc548727a7`; previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Clean version preflight PASS; fresh 35/35 stages, 17 portable groups, no failed/blocked top-level stages. Verifier --require-canonical PASS; component 2/2, providers 8/8, managed CLI 10/10, managed Setup 2/2, canonical SQLite 6/6, PG17 12/12, SILO 12/12. Each representative graph contains 2 annotation revisions, 17 audit records, image original/preview, dataset/version/item and job snapshot/artifact. Graph SHA-256 SQLite 6701fbe7f4bf24c7bd6120183c9758cd20f632cdb18ea9fb553da783a4f44832; PG 2981a4103876163dc6238a39254cddf1c7237aaebd285d2e1d5534dc6fc0d2e3; SILO c0716ec2e02454c8ebb286531a6a1c579f5348042a27dc08724f7cc64b333033. ZIP a19ff0c1c01db656285655f0f3a280051d704d743387fa61f9a5db1ce21d9351; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup cfa64cf6d7cf4f36b4eb96afcf831cf2d59b85fd10ffab67d235a6c8cf978fbd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 5a1d1c6ace2dc90763069d4b2022feb7492b4248c31151f11caeae08e82534a1; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95, 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope local evidence consistency only; raw inner logs/warnings not independently inspected. Strict Windows acceptance NOT_RUN, license review NOT_REVIEWED, publication_authorized false. Canonical installed operations and negative local attachment checks PASS at this exact SHA; real offline update, changed-schema migration, rollback, external provider update, limited accounts and remote TLS remain open. No PASS inheritance to later SHA.
