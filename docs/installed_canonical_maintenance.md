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
