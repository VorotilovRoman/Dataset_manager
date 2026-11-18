# API — реализовано на этапе 1

**Base path:** `/api/v1` · JSON · Swagger UI `/docs` · `Authorization: Bearer <API_TOKEN>` на `/storage/*`.

| Method | Path | Auth | Назначение |
|---|---|---|---|
| GET | `/health/live` | Нет | Проверка жизни процесса |
| GET | `/health/ready` | Нет | Проверка состояния активного хранилища |
| GET | `/storage/status` | Bearer | Режим, провайдер, версия схемы, счётчики |
| POST | `/storage/self-test` | Bearer | JSON + binary roundtrip + SHA и очистка |

Ответ состояния:

```json
{
  "mode": "sql",
  "provider": "sqlite",
  "state": "ready",
  "schema_version": 1,
  "records_count": 0,
  "blobs_count": 0,
  "details": {"binary_location": "sql_largebinary", "engine": "sqlite"}
}
```

Запрос с ошибкой:

```json
{"error": {"code": "HTTP_401", "message": "Invalid or missing API token", "details": {}}, "request_id": "..."}
```

## План

Объекты `projects`, `domains`, `assets`, `annotations`, `datasets`, `jobs` и экспорт будут подключаться на этапах 2–6 в соответствии с ТЗ v1.0. Существующие URL не изменяются.

## Требования курса и проектируемый CRUD (НЕ реализовано на 18.11.2026)

Инфраструктурный `POST /storage/self-test` не считается предметным CRUD. Для итоговой работы обязательны работающие маршруты проектов (они уже есть в [ТЗ](TZ_Image_Dataset_Manager_v1.0.md), но отсутствуют в `backend/app/api/v1/system.py`):

| Method | Путь | Семантика | Успех / ошибки |
|---|---|---|---|
| GET | `/projects?limit=20&offset=0` | Пагинация `{items,total,limit,offset}` | 200 / 422 |
| POST | `/projects` | Создать проект | 201 / 409 / 422 |
| GET | `/projects/{id}` | Просмотр | 200 / 404 |
| PATCH | `/projects/{id}` | Изменить поля | 200 / 404 / 409 / 422 |
| DELETE | `/projects/{id}` | Логическое удаление | 204 / 404 |
| POST | `/projects/{id}/assets` | Загрузить изображение | реализация этапа 3 |
| GET | `/assets` | Поиск, фильтрация и пагинация | реализация этапа 3 |

Ресурс — существительное, действие — HTTP-метод; 201 для создания, 204 для удаления без тела, 404 для неизвестной сущности, 409 для конфликта, 422 для недопустимых параметров. Для медленных заданий — 202 с `job_id`; API строго версионируется `/api/v1`. Подробный план: [roadmap.md](roadmap.md), критерии: [course_requirements.md](course_requirements.md).

Клиентам React/PySide6 запрещено обращаться к БД напрямую; сеть должна обрабатывать таймауты/статусы/JSON. Пример `notify-gateway` из лекции иллюстрирует разделение на модули, но не является архитектурой, которую нужно копировать в FastAPI.
