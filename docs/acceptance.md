# Этап 1 — критерии приёмки

| № | Проверка | Инструмент | Ожидаемый результат |
|---|---|---|---|
| 1 | SQL + SQLite | `STORAGE_MODE=sql` + SQLite; API | `provider=sqlite`, схема v1 |
| 2 | SQL + PostgreSQL | Docker profile `sql-postgres` | `provider=postgresql`, схема v1 |
| 3 | S3 + MinIO | Docker profile `s3-minio` | `mode=s3`, доступен bucket/schema marker |
| 4 | Независимость SQL | Docker profile `sql-sqlite`, `sql-postgres` без MinIO | `/health/ready=200` |
| 5 | Независимость S3 | Docker profile `s3-minio` без PG | `/health/ready=200` |
| 6 | Статус активного хранилища | GET `/api/v1/storage/status` | `mode`, `provider`, `schema_version`, counts |
| 7 | Метаданные и бинарный объект | POST `/api/v1/storage/self-test` | JSON/bytes читаются обратно, SHA совпадает, объект удалён |
| 8 | Нет локальной постоянной SQL-зависимости в S3 | Storage factory + server | S3 не открывает SQL и не создаёт локальную БД |
| 9 | Стартовый frontend | http://localhost:5173 | Обзор и диагностика, статусы доступны с API-токеном |
| 10 | Код и структура | PyCharm, pytest, build | запуск/тесты из одного корня |

## Доступная проверка в среде сборки

При изготовлении архива тестируются SQLite и имитация S3 SDK; Docker/MinIO/PostgreSQL и npm-сборка frontend требуют отдельного runtime и проверяются по данным инструкциям. **Не считать непроверенные профили автоматически принятыми.**

Ручная проверка после старта Docker:

```shell
curl -s http://127.0.0.1:8000/api/v1/health/live
curl -s http://127.0.0.1:8000/api/v1/health/ready
curl -s -H "Authorization: Bearer change-this-local-api-token" http://127.0.0.1:8000/api/v1/storage/status
curl -s -X POST -H "Authorization: Bearer change-this-local-api-token" http://127.0.0.1:8000/api/v1/storage/self-test
```

Проверять отключённость альтернативного хранилища, а не только успешность запросов. При `s3` данные должны сохраняться только внутри MinIO volume.
