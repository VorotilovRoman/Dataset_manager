# Протокол проверки реализации этапа 1

Проверено в среде сборки, без запущенных Docker/PostgreSQL/MinIO сервисов. **Результат backend-тестов: 11 passed.**

| Проверка | Результат |
|---|---|
| Python-код: синтаксис/импорты | PASS (`compileall`, pytest imports) |
| SQL-схема SQLite: Alembic bootstrap, повторный запуск | PASS |
| SQL probe: JSON + binary + cleanup | PASS |
| API: `live`, `ready`, `status`, `self-test`, API-token, request_id | PASS |
| S3: имитация S3 API, schema.json, запись и чтение, cleanup | PASS (fake S3, не MinIO) |
| S3: запуск без SQL-доступа / отсутствуют локальные файлы | PASS (fake S3) |
| SQL DDL на PostgreSQL | PASS (компиляция DDL, без live PostgreSQL) |
| Docker Compose | YAML parsed; не запускалось |
| Frontend TS / TSX | Syntax parsed (TypeScript transpileModule), без npm-зависимостей |
| Реальная Vite/npm сборка | НЕ ПРОВЕРЕНА (npm registry не ответил в среде сборки) |
| Live PostgreSQL / Live MinIO | НЕ ПРОВЕРЕНЫ (Docker недоступен в среде сборки) |

Итоговая приёмка по ТЗ требует запуска **трёх реальных профилей** и smoke test в каждом. Не считать имитацию S3 равнозначной проверке MinIO.

Для команд и шагов см. [acceptance.md](acceptance.md).
