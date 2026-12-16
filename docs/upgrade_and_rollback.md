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
