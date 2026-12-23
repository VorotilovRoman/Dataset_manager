# REST API v1

Базовый путь — `/api/v1`. Схемы запросов и ответов доступны на работающем сервере в `/docs` и `/openapi.json`. Для защищённых операций передавайте `Authorization: Bearer <токен>`. Не записывайте токен в журнал.

## Состояние сервиса

| Метод | Путь |
|---|---|
| GET | `/health/live` |
| GET | `/health/ready` |
| GET | `/storage/status` |
| POST | `/storage/self-test` |

## Каталог

| Метод | Путь |
|---|---|
| GET, POST | `/domains` |
| GET, PATCH, DELETE | `/domains/{domain_id}` |
| GET, POST | `/projects` |
| GET, PATCH, DELETE | `/projects/{project_id}` |
| GET, POST | `/projects/{project_id}/classes` |
| GET, PATCH, DELETE | `/classes/{class_id}` |

## Изображения

| Метод | Путь |
|---|---|
| POST, GET | `/projects/{project_id}/assets` |
| POST | `/projects/{project_id}/assets/batch` |
| GET | `/assets` |
| POST, DELETE | `/projects/{project_id}/assets/{asset_id}` |
| GET, PATCH | `/assets/{asset_id}` |
| GET | `/assets/{asset_id}/file` |
| GET | `/assets/{asset_id}/metadata` |
| GET | `/admin/assets/integrity` |
| GET | `/assets/{asset_id}/memberships?limit=100&offset=0` |
| GET | `/assets/{asset_id}/integrity` |
| GET | `/assets/{asset_id}/display` |
| GET | `/assets/{asset_id}/thumbnail` |

## Разметка

| Метод | Путь |
|---|---|
| GET | `/projects/{project_id}/assets/{asset_id}/annotation-sets` |
| POST | `/annotation-sets` |
| GET | `/annotation-sets/{set_id}` |
| GET, POST | `/annotation-sets/{set_id}/revisions` |
| GET | `/annotation-revisions/{revision_id}` |

## Датасеты

| Метод | Путь |
|---|---|
| GET, POST | `/projects/{project_id}/datasets` |
| GET, PATCH, DELETE | `/datasets/{dataset_id}` |
| GET, POST | `/datasets/{dataset_id}/versions` |
| GET | `/dataset-versions/{version_id}` |
| GET, PUT | `/dataset-versions/{version_id}/items` |
| POST | `/dataset-versions/{version_id}/split` |
| POST | `/dataset-versions/{version_id}/validate` |
| POST | `/dataset-versions/{version_id}/publish` |
| GET | `/dataset-versions/{version_id}/stats` |
| POST | `/dataset-versions/{version_id}/exports` |
| POST | `/admin/integrity-check` |

## Проверка целостности и задания

| Метод | Путь |
|---|---|
| GET | `/jobs` |
| GET | `/jobs/{job_id}` |
| POST | `/jobs/{job_id}/cancel` |
| POST | `/jobs/{job_id}/retry` |
| GET | `/jobs/{job_id}/issues` |
| GET | `/jobs/{job_id}/export-summary` |
| GET | `/jobs/{job_id}/download` |

## Работа с данными

- Для постраничной выборки используйте `limit` и `offset`. Даты фильтруются в UTC.
- Путь `/file` возвращает оригинал, `/display` — первый кадр для просмотра, `/thumbnail` — превью. Проверяйте ревизию через ETag перед изменением описания.
- При экспорте YOLO поле `unsupported_format` задаёт обработку несовместимых изображений. Значение `skip` используется по умолчанию. Варианты `png` и `jpeg` конвертируют копии. Для изменённого запроса используйте новый `Idempotency-Key`.
- Состояние экспорта проверяйте по идентификатору задания. После завершения доступны сводка и скачивание результата. Для восстановления каталога используйте [резервную копию](migration.md).
