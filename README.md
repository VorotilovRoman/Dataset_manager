# Image Dataset Manager

Приложение для разметки изображений и подготовки датасетов YOLO. Веб-клиент и настольная программа работают с общими проектами, классами и версиями разметки.

**Этапы 0–6.5 выполнены.** Владелец принял MVP. Публичный выпуск не выполнен.

[Установка](docs/distribution.md) · [Первый проект](docs/README.md) · [Резервные копии](docs/backup.md) · [План разработки](docs/roadmap.md)

## Для разработчиков

[Сборка Setup.exe](docs/distribution.md#сборка-установщика) · [Запуск из исходников](docs/extended/first_run_windows.md) · [Тестирование master](docs/extended/testing_guide.md) · [Расширенная документация](docs/extended/README.md)

Для демонстрации используйте [seed](docs/extended/seed.md) на тестовом профиле. Из корня проекта выполните `scripts\seed.cmd --namespace stage2-demo --projects 10 --dry-run`. Для проверки backend служит `scripts\test_backend.cmd`. [GitHub Actions](docs/extended/github_actions.md) и автоматическая публикация отключены.

## Хранилище и модель данных

- Домен содержит проекты, проект объединяет классы и изображения. Изображение можно связать с несколькими проектами.
- Публикация фиксирует состав датасета и ревизии разметки.
- SQLite и PostgreSQL 17 хранят оригиналы и превью в БД. Схема управляется Alembic.
- Индекс `ix_projects_domain_active_created` ускоряет выборку проектов домена по активности и дате.
- Индекс `ix_classes_project_active_code` ускоряет выборку классов проекта по коду.
- Для S3/SILO нужен один писатель на префикс. При смене хранилища выполните [перенос данных](docs/extended/migration.md).
