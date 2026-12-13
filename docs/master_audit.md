# Аудит master по ТЗ 1.2 · 12.12.2026

**Владелец принял master. Stage 6.5 начат от `b2831bfa`.** На acc988eb прошли три повторных сценария. Ниже сохранены основания исходного аудита и внесены результаты [четырёх доработок](master_four_checks.md). [Протокол допуска](master_full_gate.md) · [измерения](architecture.md) · [ручная проверка](gui_acceptance.md) · [CI/CD](github_actions.md).

Использована [редакция 1.2](TZ_Image_Dataset_Manager_v1.0.md) из docs. Корневая редакция 1.0 архивная. Нумерация в разделе 5 имеет пропуски. Учтены все 31 FR, 10 NFR и 11 UC. Это аудит исходников, тестов и имеющихся протоколов. Повторной сертификации на новом SHA не проводилось.

**Р** — реализация найдена и есть профильные проверки в проекте. **Ч** — часть поведения или доказательств остаётся открытой. **О** — требуемое подтверждение отсутствует. Последний столбец задаёт конкретную проверку для приёмки. Обозначения не заменяют результат запуска.

## Функциональные требования

Пути к тестам ниже даны от [backend/tests/integration](../backend/tests/integration/), к API — от [backend/app/api/v1](../backend/app/api/v1/). По интерфейсам см. [React](../frontend/tests/e2e/) и [PySide6](../frontend_2/tests/).

| ID | Статус | Реализация и проверка | Что сверить |
|---|---|---|---|
| FR-001 | Р | catalog.py, test_catalog_api.py | CRUD, поиск, после логического удаления проект скрыт |
| FR-002 | Р | catalog.py, test_catalog_rest_parity.py | Одна область для разных форматов |
| FR-003 | Р | assets.py, test_asset_catalog_api.py | Два проекта, один оригинал, удаление одной связи |
| FR-004 | Р | catalog.py, test_catalog_api.py | Назначения image/object/both, цвет и архивирование без потери истории |
| FR-010 | Р | assets.py, test_asset_batch_api.py | JPEG/PNG/TIFF/WebP и ложное расширение в одной пачке |
| FR-011 | Р | assets_service.py в services, test_asset_api.py | SHA и байты до/после скачивания, размер, глубина, каналы |
| FR-012 | Р | test_asset_rest_parity.py, test_s3_asset_api.py | Повторный SHA не добавляет второй оригинал |
| FR-013 | Р | assets.py, test_asset_api.py | Для 16 бит нормализуется копия, SHA исходника неизменен |
| FR-014 | Р | assets.py, test_asset_catalog_api.py, test_annotation_api.py | Совместить проект, имя, MIME, дату, класс, состояние, сортировку и пагинацию |
| FR-015 | Р | assets.spec.ts, test_gallery_ui.py | Первый кадр, zoom/pan, характеристики, связи, скачивание |
| FR-016 | Р | assets.py, test_stage6_fg.py | Различить отсутствующий объект и объект без ссылки |
| FR-020 | Р | annotations.py, test_annotation_api.py | 0, 1 и несколько меток, повторное открытие |
| FR-021 | Р | annotations.spec.ts, test_annotation_geometry.py | Выделение, сдвиг, размер и удаление рамки в координатах оригинала |
| FR-022 | Р | test_annotation_api.py, test_annotation_s3.py | Два набора на одном снимке, независимые истории |
| FR-023 | Р | annotations.py, test_annotation_api.py | Два редактора, устаревшая база даёт 409, чужие изменения сохранены |
| FR-024 | Ч | annotations.spec.ts, test_annotation_ui.py | Вручную сверить толщину, подписи, отключение слоёв и цвета при разном DPI |
| FR-025 | Р | test_annotation_api.py, test_dataset_validation.py | Выход за границу отклонён, пустой набор отличим от повреждённого |
| FR-030 | Р | datasets.py, test_dataset_api.py | CRUD и изоляция проектов |
| FR-031 | Р | test_dataset_items.py | Замена состава, исключение, split и выбранная ревизия |
| FR-032 | Р | test_dataset_split.py | Повтор 70/20/10 с seed 42, неверная сумма, политика без разметки |
| FR-033 | Р | test_dataset_validation.py | Пересечения, битые ссылки, пустой split, различить ошибки и предупреждения |
| FR-034 | Р | test_dataset_publication.py | После правки классов и разметки прежний снимок версии неизменен |
| FR-035 | Р | test_dataset_publication.py, test_dataset_closeout.py | Правка клона не меняет исходную публикацию |
| FR-036 | Р | test_dataset_statistics.py, run_stage6_capacity.py | Сверить split, классы, разметку, рамки и байты с исходным списком |
| FR-040 | Ч | jobs.py, test_stage6_d4_e.py | Публикация и явный черновик, ZIP и предупреждения. Экспорт архивного проекта требует ручного решения |
| FR-041 | Р | [yolo_export.py](../backend/app/jobs/yolo_export.py), test_stage6_d4_e.py | Проверить стабильность индексов и нормализацию по оригиналу |
| FR-042 | Р | yolo_export.py, test_stage6_d4_e.py | Метки изображения остаются в manifest, классификация не становится детекцией |
| FR-043 | Р | yolo_export.py, test_export_conversion.py, stage6_yolo_export.py | Выбор skip/png/jpeg, SHA оригинала и копии, координаты, предупреждения. Ручная проверка выбора в обоих GUI остаётся в плане |
| FR-044 | Р | [inventory.py](../backend/app/storage/inventory.py), test_stage6_fg.py | Повреждение SHA, JSON, графа ссылок и публикации в одноразовой копии |
| FR-045 | Ч | test_stage6_h.py, test_stage6_h2.py, test_stage6_h22.py | Для переносимых данных сверить шесть направлений и три восстановления. Непрозрачный result_ref блокирует перенос |
| FR-046 | Р | jobs.py, test_stage6_jobs_api.py, test_stage6_job_blobs.py | История, ошибка, отмена, повтор, скачивание после рестарта |

## Нефункциональные требования

| ID | Статус | Основание | Что остаётся |
|---|---|---|---|
| NFR-01 | Р | test_asset_rest_parity.py, [Compose](../infra/compose.yml), [протокол](master_four_checks.md) | Штатно SILO. Отдельно проверен оригинальный MinIO на c950fcc, 5/5 включая REST. Проверка ограничена испытанными сценариями. AWS не аттестован |
| NFR-02 | Р | test_asset_api.py, test_dataset_publication.py, test_stage6_h.py | Сверить SHA и снимки после восстановления |
| NFR-03 | Р | test_stage6_executor.py, test_postgres_postcommit_tcp, H.2.2 | PostgreSQL 17.12, обрыв TCP после реального COMMIT, независимая сверка и повтор уже восстановленного пакета прошли. Повторить на целевом стенде |
| NFR-04 | О | [Замеры первой страницы](architecture.md) на рабочем ПК | 4 vCPU, 8 ГиБ, SSD, 1000 файлов по 1–10 МБ, 50 строк, p95 ≤ 2 с, отсутствие чтения оригиналов |
| NFR-05 | Ч | test_asset_batch_api.py, [параллельные загрузки](stage3_i_parallel_128.md) | На TARGET проверить лимит 128 МиБ, память при двух загрузках и ошибку внутри пакета |
| NFR-06 | Ч | main.py, upload_body_limit.py, test_dataset_final_security.py | Перепроверить авторизацию, MIME, размер, пути, приватность и очистку журналов на релизном SHA, включая историю Git |
| NFR-07 | Р | main.py, system.py, test_api.py | Сопоставить request_id с ошибкой, различить live и ready при недоступном хранилище |
| NFR-08 | Р | [Канонический перенос](migration.md), test_stage6_fg.py, test_stage6_h.py | Восстановить на пустой цели и сравнить UUID, SHA, ссылки, экспорт |
| NFR-09 | Р | Шесть маршрутизаторов v1 и тесты паритета | Сохранить OpenAPI релиза, сверить семантику ответов |
| NFR-10 | Ч | README, автосхема FastAPI, [установка](first_run_windows.md), [архитектура](architecture.md) | Проверить поставляемые инструкции, схему, комплект примеров и ограничения на чистой машине |

## Сценарии пользователя

| ID | Статус | Что реализовано и как проверить | Основание |
|---|---|---|---|
| UC-01 | Ч | Запуск трёх профилей, статус и схема. Вручную проверить сбой readiness без пересоздания данных | storage.spec.ts, test_api.py |
| UC-02 | Р | Проект и область, 10 файлов, ошибка одного и повтор SHA | catalog.spec.ts, test_asset_batch_api.py |
| UC-03 | Ч | Поиск и карточка. Сверить возврат с фильтрами в обеих программах | assets.spec.ts, test_gallery_ui.py |
| UC-04 | Р | Две метки и просмотр предыдущей ревизии | annotations.spec.ts, test_annotation_ui.py |
| UC-05 | Р | Правка нескольких BBox и конфликт двух сессий | test_annotation_api.py, test_annotation_geometry.py |
| UC-06 | Р | Повторить split и сравнить пары UUID → split | test_dataset_split.py, datasets.spec.ts |
| UC-07 | Ч | Проверка, публикация и экспорт. Сверить пустые txt, пропуски и архивные проекты | test_stage6_d4_e.py, jobs.spec.ts |
| UC-08 | Р | Удалить связь в первом проекте и открыть публикацию второго | test_asset_catalog_api.py, test_dataset_publication.py |
| UC-09 | Ч | SQL → SILO → SQL, сравнить граф, SHA и содержимое экспорта. Ограничения старых ссылок сохраняются | test_stage6_h.py, test_stage6_h22.py |
| UC-10 | Р | SQLite → PG17, проверить явное переключение и повторное открытие | test_stage6_h2.py, [протокол](stage6_h2_cutover.md) |
| UC-11 | Ч | Отмена, выявление сирот, повтор и восстановление. При недоступности новой цели автоматический откат запрещён | test_stage6_fg.py, test_stage6_h22.py |

## REST и критерии завершения

По разделам 6.1–6.4 извлечены пары «метод + путь». В декораторах шести маршрутизаторов найдены **51 из 51** после унификации имён параметров пути. [main.py](../backend/app/main.py) подключает их под /api/v1. Всего 64 пары, включая дополнительные маршруты истории, повторов, диагностики и каталога. Сверка путей не проверяет DTO, коды ошибок, авторизацию или эквивалентность данных.

| Область ТЗ | Решение по приёмке |
|---|---|
| §§ 2–4, 13.2.1–2 | Проверять автономность SQL и S3 при отключённом втором режиме. У SQL собственные бинарные данные, у S3 объекты и индекс. Распределённая запись за пределами MVP |
| §§ 5.6, 11, 13.2.3–6 | Автоматизация покрывает основные операции. Нужны визуальная проверка, повторный полный прогон master после слияния 6.5, TARGET и решение по открытым строкам |
| § 13.1 | Тема согласована. Для учебной сдачи подтвердить CRUD и коды ответов, ограничения PG17, два индекса на фактических запросах, отсутствие N+1, Alembic и повторный seed. Проверки в test_postgres_stage2_catalog.py, test_catalog_seed.py и [SQL budget](../backend/tests/contract/test_sql_catalog_query_budget.py). CI, CD, публичный доступ и LMS остаются открыты |
| §§ 13.2.7, 14 | Перед выпуском сверить исходники, DTO, OpenAPI, Compose, примеры конфигураций, миграции, руководство пользователя и отката, разрешённый демонстрационный набор и лицензию. Учебную сдачу закрыть раньше расширенного MVP |

[Порядок R1–R6](mvp_pre_release_plan.md) · [План Stage 6.5](stage6_5_implementation_plan.md). Статусы раздела 12 ТЗ R-01…R-07 относятся к рискам, R1…R6 в плане относятся к приёмке релиза.
