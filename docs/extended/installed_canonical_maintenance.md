# Проверка и восстановление установленного хранилища

Для обычной резервной копии SQLite используйте [backup.cmd](../backup.md). Для переноса между хранилищами завершите задания, остановите приложение и все другие процессы записи. Только после этого передавайте `--offline-confirmed`.

## Создать и проверить копию

В PowerShell из папки программы укажите новый выходной каталог вне папок установки и данных. Родительский каталог должен существовать. Ограничьте доступ к копии.

```powershell
.\storage_check.cmd --offline-confirmed
.\storage_export.cmd --output D:\IDM-exports\snapshot-001 --offline-confirmed
.\storage_verify.cmd --backup D:\IDM-exports\snapshot-001\package
```

При ошибке любого шага остановитесь. Сохраните исходное хранилище до сверки восстановления.

## Восстановить в отдельную цель

Подготовьте отдельную пустую БД SQLite с текущей схемой. Файл должен существовать. Сначала выполните пробную проверку, затем восстановление.

```powershell
.\storage_restore.cmd --backup D:\IDM-exports\snapshot-001\package --target-sqlite D:\IDM-recovery\data\idm.sqlite3 --offline-confirmed --dry-run
.\storage_restore.cmd --backup D:\IDM-exports\snapshot-001\package --target-sqlite D:\IDM-recovery\data\idm.sqlite3 --offline-confirmed
```

Для PostgreSQL и S3 замените `--target-sqlite` и путь к файлу на `--target-profile` с путём к защищённому JSON-профилю. Для PostgreSQL 17 нужна другая пустая база с подготовленной схемой, для S3 — существующий бакет и пустой префикс без схемы. Удалённые подключения требуют TLS с проверкой сертификата.

Параметр `--resume` применим только к тому же пакету при подтверждённом совпадении данных или записи о прерванном восстановлении S3. Не удаляйте объекты вручную. Восстановление не переключает активное хранилище. Сначала [сверьте данные](migration.md).
