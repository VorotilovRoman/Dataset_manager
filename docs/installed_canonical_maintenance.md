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

Доверенный распакованный Setup payload из build_windows_setup.py (`<QA>/setup-build/payload` после успешной очистки или `work_directory/payload` при отдельной сборке) должен быть доступен локально, содержать release ZIP, runtime и wheels. Проверить источник и заранее известный bundle_manifest_sha256 из build-report.json. Команда для версии с поддержкой этих параметров:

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

### CD-03/04 — restricted PostgreSQL, explicit CA, offline update and guarded rollback (CODE / NOT_RUN)

Последняя принятая диагностическая сборка остаётся 69a29320660f683c0f7e8b9b593351bc548727a7 (35/35 и canonical 30/30). Новый пакет реализован, новый SHA ещё не испытан. Новые managed PostgreSQL создают отдельную runtime login idm_runtime после инициализации принадлежащего IDM контейнера; администратор остаётся в защищённом initialization-state, не в опубликованном profile.json. Runtime имеет CONNECT/USAGE, DML и sequence permissions без superuser/createdb/createrole/replication/bypassrls, CREATE в public и TEMP; schema_migrations доступна на чтение, но не на изменение/очистку. Существующие/удалённые провайдеры и прежние managed volumes не переопределяются. SILO restricted account и recovery незавершённого provisioning остаются открытыми.

Опциональное поле ca_file для JSON PG/S3: обычный абсолютный файл, до 16 MiB, только PG verify-full / S3 HTTPS. PG sslrootcert передаётся в DSN и installed attach, S3_CA_BUNDLE — в attach, основной boto3 client, maintenance и cutover; проверка TLS не отключается. CA хранит и обновляет владелец; приложение не копирует CA и не создаёт доверие автоматически. Тесты параметров и mock драйверов не являются проверкой настоящего удалённого TLS handshake, его негативных certificate/hostname сценариев или ротации CA.

SQLite rollback: только явно выбранный local verified snapshot в state/backups, ожидаемый full commit прежней сохранённой версии, --confirm-rollback, совпадающий migration inventory, хеши release files, идентичные конфигурация и SHA-256 автономного SQLite snapshot до/после trial на копии. Проверка ограничивает RAM, но требует дополнительного диска/времени на снимки; физическое изменение БД может консервативно запретить rollback даже при одинаковом логическом графе. Только атомарная смена receipt, не переписывает live DB и не удаляет версии/данные. После новых записей или несовпадения — отказ без потери данных. Не поддерживает смену схемы, PG/SILO update или automatic downgrade. После rollback повторный update в уже существующий candidate dir требует отдельного recovery workflow; автоматического удаления нет.

Новый опциональный runner flag --with-offline-upgrade требует свежий запуск, Setup runtime и explicit --previous-commit (совместимая предыдущая версия с offline-bundle flags, например 69a29320660f683c0f7e8b9b593351bc548727a7). Использует точный проверенный payload того же Setup build; реальный previous ZIP Web-only install, отказ неправильного bundle digest, wheelhouse update, отказ неподтверждённого rollback, receipt-only rollback, restart/uninstall. Дополнительно обычный ZIP gate записывает новый domain после обновления и проверяет отказ rollback без изменения receipt/данных. Verifier --require-offline-upgrade требует всё предыдущее canonical evidence + offline_upgrade, rollback_after_writes, privilege_checks. 35 верхнеуровневых этапов и 17 portable groups (расширено содержимое). Offline wheelhouse update не означает испытание при физически отключённой сети: network_isolation=NOT_RUN. Для этого нового пакета полные тесты и Windows acceptance NOT_RUN. Изолированный Linux эксперимент SQLite backup/DELETE/SHA-256 (16 MiB BLOB, DELETE/WAL, checkpoint, новые committed записи и собственный scratch cleanup) 7/7 assertions PASS, не полный тест репозитория; прямой git checkout блокируется DNS. Изменённая схема, external updates, SILO least privilege, реальные TLS/clean-offline и CD-05–08 остаются открыты. GitHub Actions/master/release не изменены.
