# F.2.11–12 — резервное копирование и обновление установленного приложения

Экспериментальный режим: свежая установка с постоянным диспетчером, SQLite, текущая ревизия 0010_history_compat. Windows same-schema ZIP lifecycle diagnostic PASS на f79158bd (16.12.2026); подробное evidence pending, CD-04 и строгая приёмка открыты. Не использовать для рабочих данных до приёмки.

## Команды MINGW64

Из постоянного каталога приложения:

```bash
./backup.cmd
./update.cmd --archive "D:/Releases/Dataset_manager-vX.Y.Z.zip" --commit FULL_RELEASE_SHA
./start_both.cmd
```

Укажите реальный доверенный ZIP, его .sha256 sidecar и полный ожидаемый SHA коммита. Закройте клиенты и исключите другие писатели. Команды штатно останавливают управляемый backend, удерживают блокировки жизненного цикла и обслуживания, резервируют порт на время операции. Backend остаётся остановленным после операции. Прежние версии установщика с жёстко заданными путями CMD пока не поддерживают update.

backup создаёт state/backups/snapshot-<id>/idm.sqlite3, configuration.env и backup.json с хешами. SQLite backup API включает зафиксированные WAL-данные. Проверяются integrity_check, foreign_key_check и точная ревизия. Резервная копия содержит секреты и находится под ACL state; это не независимая внешняя копия на случай отказа диска. Хранить отдельную защищённую копию необходимо.

update разрешает только новую версию с идентичным инвентарём миграций, без смены схемы. Кандидат распаковывается в новый versions/<version>, получает собственный venv и зависимости (для обновления пока нужен интернет), проверяется на копии SQLite в trial-state без авто-миграций и без потребления очереди заданий. Затем атомарно заменяется installation.json. Стабильный dispatcher первоначальной версии сохраняется. Действующая база и .env не заменяются. При ошибке до публикации указателя активной остаётся прежняя версия, резервная копия и неудачный кандидат сохраняются для диагностики. Не удалять первоначальную версию: её runtime/dispatcher используются при следующих запусках.

После публикации ручной запуск и функциональная проверка обязательны. Автоматического rollback после использования новой версии нет, так как новая версия могла изменить данные. Реальные миграции, PG/S3 update, восстановление в действующую установку и деинсталляция — отдельные задачи. Нет утверждения о полной совместимости данных только на основании одинаковых миграций.

## Проверки

```bash
./.venv/Scripts/python.exe -m unittest discover -s scripts -p 'test_installed_upgrade_gate.py' -v
```

Нужны реальные Windows-тесты двух release ZIP и установленного runtime, отказов, перезагрузки и полноценного CRUD. GitHub Actions не включать.

## Проверенное извлечение резервной копии

```bash
./restore_copy.cmd --backup "D:/DatasetManager/state/backups/snapshot-ID" --restore-dir "D:/IDM Recovery"
```

Команда проверяет receipt, SHA-256 обоих файлов, отсутствие SQLite sidecars, целостность базы и FK; создаёт новый защищённый каталог и повторно проверяет копию. Она не переключает активную версию, не заменяет действующую БД и не запускает восстановленный экземпляр. Каталог содержит секреты; хранить под контролем доступа. Ручное восстановление рабочей установки ещё не автоматизировано.

### Проверка пути (CD-01)

Новые версии общего установщика требуют короткий локальный каталог: путь `install-dir/versions/<version>` не длиннее 110 UTF-16 units (запас для `.venv` и вложенных файлов PySide6); пути членов ZIP также проверяются. Например `D:/IDM`. Пробелы и кириллица поддерживаются, CMD-метасимволы и redirected paths отклоняются. Политика консервативна и не меняет настройки Windows. Старый установленный updater может не иметь этого guard; не применять прежние версии к длинным каталогам. При update нового кода проверка пути и подготовка кандидата выполняются до резервной копии, а backup остаётся обязательным до trial и переключения receipt.

### Клиентская комплектация при обновлении

Receipt client_mode=web/both фиксирует первоначальную комплектацию; отсутствие поля означает legacy both. Web-only update не устанавливает Qt, передаёт --web-only в trial smoke, отвергает кандидат без поддержки client_mode. Обычное обновление не добавляет и не удаляет клиентские компоненты; смена комплектации пока через новую установку/verified recovery. Same-schema SQLite ограничения сохраняются; offline update и миграции относятся к CD-04.

### Объединённый пакет CD-03 / CD-04 — installed canonical maintenance (CODE / NOT_RUN)

Режимы `storage-check`, `storage-export`, `storage-verify`, `storage-restore` подключены к стабильному installed manager, с остановкой только своего backend, командным/installed-backend/storage-maintenance locks и явным подтверждением отсутствия других writers. Экспорт защищённого пакета и проверка полного графа используют существующий canonical engine Stage6-H; restore только в отдельно выбранную пустую инициализированную SQLite/PG или пустой непересекающийся S3 prefix в существующем bucket, без смены активного профиля. Dry-run и exact-package resume; старые backup/update/restore-copy не изменены по назначению. Ошибки attachment классифицированы безопасными кодами, raw secrets не выводятся. SQLite same-schema update может использовать проверенный offline bundle, с явным trusted SHA-256 bundle-manifest и совпадением embedded ZIP/commit; pip --no-index, --find-links, --only-binary. Реальный offline two-release gate пока NOT_RUN; обновление изменённой схемы, rollback и update внешних providers не реализованы этим пакетом.

Windows gates расширены без новых верхнеуровневых стадий: реальный REST граф (изображение, 2 ревизии аннотации, pinned dataset version, YOLO job и артефакт), canonical check/export/verify, dry-run/restore/resume в отдельную SQLite для каждого из трёх источников, дополнительно native PG и S3 targets, отказ для непустого target, неизменность graph SHA, негативные локальные проверки credentials, недоступности и отсутствующей схемы на обоих providers. Доказательства `canonical_sqlite` и `canonical_checks` обязательны при новом `--require-canonical` (включает managed Setup/managed/expanded). 35 top-level stages, 17 portable groups. Новый Windows gate NOT_RUN. Полные raw logs и graph packages остаются локальными/защищёнными, не выкладывать в Git. Scope representative graph, не все CRUD/UI/import permutations. Least-privilege PG/SILO runtime accounts, custom CA/remote TLS real acceptance, partial provisioning recovery, changed-schema migration и строгая offline/Windows/release acceptance остаются открытыми. GitHub Actions/master/release без изменений. [Инструкция по эксплуатации](installed_canonical_maintenance.md).

### CD-03/04 — restricted PostgreSQL, explicit CA, offline update and guarded rollback (CODE / NOT_RUN)

Последняя принятая диагностическая сборка остаётся 69a29320660f683c0f7e8b9b593351bc548727a7 (35/35 и canonical 30/30). Новый пакет реализован, новый SHA ещё не испытан. Новые managed PostgreSQL создают отдельную runtime login idm_runtime после инициализации принадлежащего IDM контейнера; администратор остаётся в защищённом initialization-state, не в опубликованном profile.json. Runtime имеет CONNECT/USAGE, DML и sequence permissions без superuser/createdb/createrole/replication/bypassrls, CREATE в public и TEMP; schema_migrations доступна на чтение, но не на изменение/очистку. Существующие/удалённые провайдеры и прежние managed volumes не переопределяются. SILO restricted account и recovery незавершённого provisioning остаются открытыми.

Опциональное поле ca_file для JSON PG/S3: обычный абсолютный файл, до 16 MiB, только PG verify-full / S3 HTTPS. PG sslrootcert передаётся в DSN и installed attach, S3_CA_BUNDLE — в attach, основной boto3 client, maintenance и cutover; проверка TLS не отключается. CA хранит и обновляет владелец; приложение не копирует CA и не создаёт доверие автоматически. Тесты параметров и mock драйверов не являются проверкой настоящего удалённого TLS handshake, его негативных certificate/hostname сценариев или ротации CA.

SQLite rollback: только явно выбранный local verified snapshot в state/backups, ожидаемый full commit прежней сохранённой версии, --confirm-rollback, совпадающий migration inventory, хеши release files, идентичные конфигурация и SHA-256 автономного SQLite snapshot до/после trial на копии. Проверка ограничивает RAM, но требует дополнительного диска/времени на снимки; физическое изменение БД может консервативно запретить rollback даже при одинаковом логическом графе. Только атомарная смена receipt, не переписывает live DB и не удаляет версии/данные. После новых записей или несовпадения — отказ без потери данных. Не поддерживает смену схемы, PG/SILO update или automatic downgrade. После rollback повторный update в уже существующий candidate dir требует отдельного recovery workflow; автоматического удаления нет.

Новый опциональный runner flag --with-offline-upgrade требует свежий запуск, Setup runtime и explicit --previous-commit (совместимая предыдущая версия с offline-bundle flags, например 69a29320660f683c0f7e8b9b593351bc548727a7). Использует точный проверенный payload того же Setup build; реальный previous ZIP Web-only install, отказ неправильного bundle digest, wheelhouse update, отказ неподтверждённого rollback, receipt-only rollback, restart/uninstall. Дополнительно обычный ZIP gate записывает новый domain после обновления и проверяет отказ rollback без изменения receipt/данных. Verifier --require-offline-upgrade требует всё предыдущее canonical evidence + offline_upgrade, rollback_after_writes, privilege_checks. 35 верхнеуровневых этапов и 17 portable groups (расширено содержимое). Offline wheelhouse update не означает испытание при физически отключённой сети: network_isolation=NOT_RUN. Для этого нового пакета полные тесты и Windows acceptance NOT_RUN. Изолированный Linux эксперимент SQLite backup/DELETE/SHA-256 (16 MiB BLOB, DELETE/WAL, checkpoint, новые committed записи и собственный scratch cleanup) 7/7 assertions PASS, не полный тест репозитория; прямой git checkout блокируется DNS. Изменённая схема, external updates, SILO least privilege, реальные TLS/clean-offline и CD-05–08 остаются открыты. GitHub Actions/master/release не изменены.

Эксплуатационный шаблон для новой установки: `rollback.cmd --backup <ABSOLUTE_LOCAL_SNAPSHOT> --commit <FULL_PREVIOUS_SHA> --confirm-rollback`. Для установок с прежним stable launcher использовать его `installed_dispatch.py rollback ...` через постоянный anchor Python. Выбирать только проверенный pre-upgrade snapshot соответствующего коммита; не подменять .env, БД или receipt вручную. При отказе выполнить независимое recovery в новую установку/хранилище. До приёмки нового SHA применять только на disposable fixtures.

### 17.12.2026 — CD-03/04 security and offline upgrade diagnostic PASS

QA `CD03-CD04-SECURITY-20261217-113749-458`; source and runner `999d677ca33aeb175a0efb5d23929a07c9d2693a`; previous `69a29320660f683c0f7e8b9b593351bc548727a7`. Version preflight, fresh requested checks 35/35, 17 portable groups, canonical 30/30, offline_upgrade 5/5, managed-postgres-restricted-role PASS, rollback_after_writes PASS, components 2/2, provider 8/8, managed CLI 10/10, managed Setup 2/2; --require-offline-upgrade verifier PASS. ZIP SHA256 10ad3513e98e70bcc39027c4ff405f0ec697e90c0e28221e5dec640f48158fd5; previous ZIP a19ff0c1c01db656285655f0f3a280051d704d743387fa61f9a5db1ce21d9351; Setup f5eae2da3b035656bc011258a231a143e7c4b6aed4f8930db7f16bc8d822a2d0; bundle 7cae4630c2eb8fd495b84c6851193894c65b2f7bb16825c94278ec6d19847293; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; licenses b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95 (47 wheels). Canonical graph SHA256 SQLite c87096773c5f002526f4536eacc320da118ba0fd2e517540b5529eff1445ffed, PG 5868377865b051fdde924a29c3ed8576fac3b1e3f547fab3eadd486121996c52, SILO 32886647a4a1a7d5e96dff57521f7a534700c11a41fd4a6394fdbeab01a573c0. Node v24.19.0/npm 11.17.0 allow-newer-same-major. Raw per-test logs not independently audited. Full Windows acceptance, network isolation NOT_RUN; license review NOT_REVIEWED; publication_authorized false. Actual wheelhouse update and unchanged-schema receipt rollback accepted diagnostically, including post-write refusal. PG restricted login verified. CA wiring covered by regression, not remote TLS handshake. No PASS inheritance to a new SHA.
