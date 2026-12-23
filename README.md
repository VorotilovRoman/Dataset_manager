# Image Dataset Manager

[![CI и поставка master](https://github.com/VorotilovRoman/Dataset_manager/actions/workflows/stage1.yml/badge.svg?branch=master&event=push)](https://github.com/VorotilovRoman/Dataset_manager/actions/workflows/stage1.yml)

Приложение для разметки изображений и подготовки датасетов YOLO. Веб-клиент и настольная программа работают с общими проектами, классами и версиями разметки.

**Этапы 0–6.5 выполнены.** Владелец принял MVP. Публичный выпуск не выполнен.

[Установка](docs/distribution.md) · [Первый проект](docs/README.md) · [Резервные копии](docs/backup.md) · [План разработки](docs/roadmap.md)

## Для разработчиков

[Сборка Setup.exe](docs/distribution.md#сборка-установщика) · [Запуск из исходников](docs/extended/first_run_windows.md) · [Тестирование master](docs/extended/testing_guide.md) · [Расширенная документация](docs/extended/README.md)

[Соответствие требованиям курса](docs/course_requirements.md) · [GitHub Actions](docs/extended/github_actions.md). При каждом push и pull request CI устанавливает зависимости, запускает Ruff, миграции на пустой PostgreSQL 17, тесты и проверку установки из ZIP. После успешных проверок push в `master`, включая слияние PR, задание `deliver` публикует проверенный ZIP и SHA-256 на 30 дней в **Actions → запуск → Artifacts → Dataset_manager-master-…**.

## Хранилище и модель данных

- Домен содержит проекты, проект объединяет классы и изображения. Одно изображение может входить в несколько проектов.
- Версия датасета фиксирует состав выборки и ссылки на ревизии разметки.
- Для сдачи выбрана PostgreSQL 17. Транзакции позволяют записывать связанные метаданные и содержимое изображений вместе.
- Внешние ключи защищают связи, NOT NULL, UNIQUE и CHECK ограничивают значения. Приложение проверяет правила разметки и версии при изменении данных.
- Для учебной работы SQLite используйте только при локальной разработке и тестировании.
- Дополнительный [S3/SILO](docs/extended/storage.md) хранит большие файлы как объекты. Приложение проверяет ссылки на неизменяемые данные. Общей транзакции нет, поэтому нужны журнал операций и один писатель на префикс.
- Индекс `ix_projects_domain_active_created` поддерживает выборку неудалённых проектов домена по дате и ID.
- Индекс `ix_classes_project_active_code` поддерживает выборку активных классов проекта по коду.

<details>
<summary>Остальные индексы и назначение запросов</summary>

| Индекс | Что ищем или проверяем |
|---|---|
| `ix_domains_parent_name` | Дочерние домены по имени |
| `ix_assets_created_at`, `ix_assets_filename_search` | Снимки по дате добавления или имени файла |
| `ix_project_assets_display_search` | Снимки по имени внутри проекта |
| `ix_annotation_sets_project_asset`, `ix_annotation_revisions_set_no` | Наборы снимка в проекте и ревизии набора по номеру |
| `ux_annotation_operation`, `ux_annotation_object_key` | Повтор операции в наборе и дубликат ключа объекта в ревизии |
| `ix_annotation_label_class`, `ix_annotation_object_class` | Ревизии с меткой или объектом заданного класса |
| `ix_datasets_project`, `ux_dataset_project_name_search` | Список датасетов проекта и занятость имени |
| `ix_dataset_versions_dataset_no`, `ux_dataset_one_draft` | Версия по номеру и единственный черновик датасета |
| `ix_dataset_items_version_split`, `ix_dataset_items_asset` | Состав части выборки и вхождения снимка в версии |
| `ix_jobs_state_created`, `ux_jobs_kind_key` | Задания по состоянию и дате, повтор задания по типу и ключу |

</details>

## Развёртывание учебной БД

Из корня проекта в активированном окружении с установленными зависимостями задайте `STORAGE_MODE=sql`, `API_TOKEN` (от 12 символов) и `DATABASE_URL` для [пустой PostgreSQL](docs/extended/database_setup.md) с драйвером `postgresql+psycopg`. Примените все миграции одной командой.

```sh
python -m alembic -c backend/alembic.ini upgrade head
```

В Windows на тестовой базе проверьте план [демонстрационного заполнения](docs/extended/seed.md) первой командой и примените его второй.

```cmd
scripts\seed.cmd --namespace stage2-demo --projects 10 --dry-run
scripts\seed.cmd --namespace stage2-demo --projects 10 --apply --confirm-provider postgresql
```

Для проверки backend в Windows запустите `scripts\test_backend.cmd`. Для смены хранилища используйте [перенос данных](docs/extended/migration.md).
