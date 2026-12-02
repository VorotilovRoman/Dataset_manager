# Image Dataset Manager

Локально развёртываемый менеджер датасетов изображений. FastAPI backend, основной React/TypeScript web-клиент и независимый Python/PySide6 desktop-клиент. Оба работают через один REST API.

**Состояние на 02.12.2026:** Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — все три заключительные группы испытаний PASS (full 3/3, audit 5/5, residual 3/3); рекомендован к приёмке в реализованном функциональном объёме на рабочем ПК, утверждение владельцем и merge ещё не выполнены.

[![GitHub Actions: master](https://github.com/VorotilovRoman/Dataset_manager/actions/workflows/stage1.yml/badge.svg?branch=master)](https://github.com/VorotilovRoman/Dataset_manager/actions/workflows/stage1.yml)

Бейдж — состояние workflow, не подтверждение текущей приёмки. Итоговый CI отложен ([Issue #3](https://github.com/VorotilovRoman/Dataset_manager/issues/3)).

## Что работает
- Domain/Project/Class CRUD, ETag/If-Match, поиск, пагинация, безопасный seed.
- JPEG/PNG/TIFF/WebP: одиночная и пакетная загрузка, byte-exact original, SHA-256, глобальная дедупликация, миниатюры, связи с проектами.
- React и PySide6: галерея, фильтры дат, полноразмерное представление первого кадра, zoom/pan, скачивание, привязка/отвязка, описание с ревизией и проверка целостности.
- Независимые SQL/S3 repositories, verified streams, S3 journal/recovery, диагностика и изолированные тесты.
- Аннотации: отдельная вкладка в обоих клиентах, multi-label, BBox, независимые наборы, неизменяемые ревизии, фильтры, конфликты и безопасное повторение операций. Все заключительные gates PASS; готово к утверждению владельцем.
- Датасеты, экспорт и каноническая миграция — последующие этапы.

## Хранилище и модель данных

| Профиль | Источник истины | Назначение |
|---|---|---|
| SQLite | SQL-файл, metadata/BLOB/preview | Разработка и тесты |
| PostgreSQL 17 | PostgreSQL, metadata/BYTEA | Эталон учебной демонстрации |
| SILO/S3 | Bucket, binary/JSON/journal | Автономный режим, без SQL |

- Domain → Project, Project → Class; Project ↔ Asset через project_assets.
- Глобальный SHA определяет оригинал; удаление связи не удаляет общий файл.
- SQL: NOT NULL, FK, UNIQUE, CHECK, транзакции, audit; миграции 0001 → 0002 → 0003 → 0004. S3: один writer на prefix, durable journal/replay, не distributed ACID.
- `ix_projects_domain_active_created` обслуживает список проектов по domain_id, активности и created_at; `ix_classes_project_active_code` — список классов проекта по code. Реальные PostgreSQL EXPLAIN и бюджет запросов проверены.
- Asset search: `0003_asset_search`, нормализованные поля поиска и индексы; исторические миграции неизменяемы.
- Annotation sets/revisions реализованы (Stage 4); dataset versions — Stage 5.
- Переключение профиля не переносит данные. Канонический перенос и backup/restore приложения — Stage 6.

## Быстрый запуск Windows

Из корня проекта, Python 3.12 и Node/npm. PG/S3 требуют Docker Desktop или доступное внешнее хранилище.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1
.\scripts\fix_portability.cmd
```

Задайте API_TOKEN в локальном .env, выберите .venv\Scripts\python.exe в PyCharm. Выберите один профиль:

```powershell
.\scripts\switch_sqlite.cmd
# или .\scripts\switch_postgres.cmd
# или .\scripts\switch_s3.cmd
.\scripts\start_frontend.cmd
# в отдельной консоли:
.\scripts\start_frontend_2.cmd
```

Backend http://127.0.0.1:8000, Swagger http://127.0.0.1:8000/docs, React http://127.0.0.1:5173, PySide6 — отдельное окно. Локальные PG 5433, S3 API 9000 / console 9001. [Установка](docs/first_run_windows.md), [БД](docs/database_setup.md), [переносимость](docs/portability.md).

## Проверки

```powershell
.\scripts\test_stage3_closeout.cmd --local
# Полная регрессия с Docker и одноразовыми хранилищами:
.\scripts\test_stage3_closeout.cmd --full
```

Последний Closeout: 416 backend passed / 22 skipped, Qt 51/51, stability 8/8, React 12/12 выполненных E2E, 9/9 групп, 1000 PNG и 2×128 МиБ на каждом провайдере. Нового запуска после merge не было; после документационных правок повторять без причины не нужно. [Приёмка](docs/acceptance.md), [команды](docs/testing_guide.md).

## Дальнейшая разработка

| Рубеж | Состояние |
|---|---|
| Stage 0–1.1 | ACCEPTED — проектирование, инфраструктура, миграции |
| Stage 2.0–2.7 | ACCEPTED, MERGED PR #2 — Domain/Project/Class, seed, оба GUI |
| Stage 2.8-A/B, E (тема) | CLOSED — среда, N+1, согласование темы |
| Stage 3 + Closeout | ACCEPTED на рабочем ПК, MERGED PR #4 |
| Stage 4 | PRELIMINARY — разметка и ревизии |
| Stage 5 | PLANNED — датасеты, split, версии и публикация |
| Stage 6 | PLANNED — YOLO, jobs, целостность, миграция, backup/restore |
| Stage 6.5 | REQUIRED / OPEN — TARGET, CI/CD, воспроизводимость, публичная поставка |
| Stage 7–8 | После MVP — дополнительные форматы, ML |

Тема согласована с преподавателем (подтверждение владельца 30.11.2026). Учебная сдача и расширенный MVP — разные рубежи. Публичный Git/LMS, CI/CD и точная воспроизводимость остаются обязательными.

## Структура и документация

| Каталог | Содержание |
|---|---|
| backend/ | FastAPI, domain/services, storage, imaging, Alembic |
| frontend/ | React / TypeScript / Vite |
| frontend_2/ | PySide6 / HTTP |
| infra/, config/ | Compose, профили |
| scripts/, .run/ | Установка, запуск, тесты, PyCharm |
| docs/ | [Навигация](docs/README.md) |

[ТЗ](docs/TZ_Image_Dataset_Manager_v1.0.md) · [Архитектура](docs/architecture.md) · [API](docs/api.md) · [Roadmap](docs/roadmap.md) · [Stage 4 предварительно](docs/stage4_preliminary_plan.md) · [Курс](docs/course_requirements.md) · [MVP pre-release](docs/mvp_pre_release_plan.md) · [История](docs/history.md).

## Безопасность

Не коммитить .env, config/storage-profiles.local.json, данные, .venv, node_modules, секреты и необезличенные журналы. Для удалённого API HTTPS. Разрушающие тесты только на одноразовых ресурсах; перед восстановлением бэкап. Git audit не гарантирует отсутствие всех секретов. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/README.md).

## Stage 4 (рабочая ветка stage4, ещё не принята)

Backend аннотаций и project-scoped фильтры прошли первичный паритет SQLite/PostgreSQL17/SILO. Встроенная вкладка «Аннотации» реализована в React/PySide6, испытания GUI пока не проведены. Проверка: `scripts/test_stage4_gui.cmd`. Полный Stage4 Closeout и PR ещё предстоят. Исторический статус master выше относится к принятому Stage 3. [План](docs/stage4_implementation_plan.md) · [Протокол](docs/stage4_acceptance.md).

Stage 4 update 02.12.2026: full development-host regression 3/3 and additional audit 5/5 PASS, 486 backend tests, 6/6 expanded GUI groups. Current evidence and remaining direct subcases: [Stage 4 final audit](docs/stage4_final_audit.md). Not merged or formally accepted yet.
