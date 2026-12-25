# Демонстрационные данные

Используйте отдельную тестовую базу. Проверьте выбранный профиль в корневом `.env` и остановите процессы записи. Для S3 обязательно остановите сервер приложения.

Из корня проекта в PowerShell сначала посмотрите план заполнения. Вторая команда записывает данные в PostgreSQL.

```powershell
.\scripts\seed.cmd --namespace stage2-demo --projects 10 --dry-run
.\scripts\seed.cmd --namespace stage2-demo --projects 10 --apply --confirm-provider postgresql
```

Для SQLite замените `postgresql` на `sqlite`, для S3 — на `s3-compatible`. После запуска откройте **Каталог** и проверьте созданные проекты. Если провайдер отличается от ожидаемого, до записи проверьте [настройки подключения](database_setup.md).
