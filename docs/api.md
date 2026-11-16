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
