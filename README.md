# Image Dataset Manager

Приложение для разметки изображений и подготовки обучающих выборок **YOLO Detect**. В браузере и настольном клиенте PySide6 можно работать с одними и теми же проектами, сохранять ревизии разметки и экспортировать версии датасетов.

[Установка на Windows](docs/distribution.md) · [Первый датасет](docs/README.md) · [Резервные копии](docs/backup.md) · [План разработки](docs/roadmap.md)

## Быстрый старт

1. Выберите [готовый установщик](docs/distribution.md) или [запуск из исходников](docs/extended/first_run_windows.md). Для работы на одном ПК достаточно SQLite.
2. В каталоге создайте проект и классы объектов. Загрузите снимки в галерею и откройте их серией в разделе **Аннотации**.
3. Сохраните рамки, добавьте снимки в датасет и закрепите ревизии разметки. Разделите выборку на Train, Val и Test, проверьте и опубликуйте версию.
4. В разделе **Экспорт и задания** создайте экспорт и скачайте ZIP.

Репозиторий публичный. Актуальный код находится в `master`. Готовый Setup в Git LFS может отставать от исходников. Его версию указывает [source.json](https://github.com/VorotilovRoman/Dataset_manager/blob/master/installers/windows/source.json). Официального релиза пока нет.

## Для разработчиков

[Запуск на Windows](docs/extended/first_run_windows.md) · [Сборка Setup.exe](docs/distribution.md#сборка-установщика) · [Архитектура](docs/extended/architecture.md) · [REST API](docs/extended/api.md) · [Тесты](docs/extended/testing_guide.md)

[![CI master](https://github.com/VorotilovRoman/Dataset_manager/actions/workflows/stage1.yml/badge.svg?branch=master&event=push)](https://github.com/VorotilovRoman/Dataset_manager/actions/workflows/stage1.yml)
[GitHub Actions](docs/extended/github_actions.md) проверяет каждый push и pull request. После успешной проверки push в `master` ZIP доступен в артефактах запуска.

## Хранилище и модель данных

Домен объединяет проекты. У проекта есть классы и изображения. Один снимок может входить в несколько проектов. Версия датасета фиксирует состав выборки и ревизии разметки.

Для учебного проекта выбрана PostgreSQL 17. Транзакции связывают запись метаданных и файлов, внешние ключи защищают ссылки, а ограничения `NOT NULL`, `UNIQUE` и `CHECK` проверяют значения. Индекс `ix_projects_domain_active_created` ускоряет вывод активных проектов домена по дате, `ix_classes_project_active_code` — поиск активных классов проекта по коду.

Для локальной работы подходит SQLite. В [режиме S3](docs/extended/storage.md) объекты и метаданные хранятся в одном префиксе, в который может писать только один экземпляр приложения.

## Развёртывание учебной БД

В [подготовленном окружении](docs/extended/first_run_windows.md) задайте `STORAGE_MODE=sql`, собственный `API_TOKEN` и `DATABASE_URL` для [пустой PostgreSQL](docs/extended/database_setup.md) с драйвером `postgresql+psycopg`. Из корня проекта с активированной `.venv` выполните

```sh
python -m alembic -c backend/alembic.ini upgrade head
```

[Демонстрационные данные](docs/extended/seed.md) · [Соответствие требованиям курса](docs/course_requirements.md) · [Все руководства](docs/extended/README.md)
