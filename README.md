# Image Dataset Manager

[Тестирование на новом ПК](docs/test_pc.md) · PowerShell 5.1, поиск Git и Python, переносимая проверка и полный прогон Windows.

> Stage 6.5 вошёл в master через PR #8. В ветке `stage6.5-distribution` продолжается подготовка Windows-кандидата. [Состав MVP, установка, ограничения и оставшиеся проверки](docs/mvp_candidate.md).

Локально развёртываемый менеджер датасетов изображений. FastAPI backend, основной React/TypeScript web-клиент и независимый Python/PySide6 desktop-клиент. Оба работают через один REST API.

**GitHub Actions приостановлены с 13.12.2026.** Запуск разрешается только по отдельному решению владельца перед MVP. [Порядок паузы и описание CI/CD](docs/github_actions.md) · [Установка из ZIP](docs/distribution.md) · [Актуальный план CD-01–CD-08 / Stage 6.5-F.2](docs/stage6_5_distribution_plan.md). Локальная проверка Ruff — `python scripts/ci_checks.py lint`.

[Версии зависимостей, конвертация в PNG/JPEG, PostgreSQL и отдельный тест MinIO](docs/master_four_checks.md)

## Что работает
- Domain/Project/Class CRUD, ETag/If-Match, поиск, пагинация, безопасный seed.
- JPEG/PNG/TIFF/WebP: одиночная и пакетная загрузка, byte-exact original, SHA-256, глобальная дедупликация, миниатюры, связи с проектами.
- React и PySide6: галерея, фильтры дат, полноразмерное представление первого кадра, zoom/pan, скачивание, привязка/отвязка, описание с ревизией и проверка целостности.
- Независимые SQL/S3 repositories, verified streams, S3 journal/recovery, диагностика и изолированные тесты.
- Аннотации: отдельная вкладка в обоих клиентах, multi-label, BBox, независимые наборы, неизменяемые ревизии, фильтры, конфликты и безопасное повторение операций. Stage4 ACCEPTED / MERGED.
- Датасеты: CRUD, pinned revisions, split, validate, immutable publish, stats, оба GUI — Stage5 ACCEPTED.
- Экспорт YOLO Detect, история заданий, отмена и повтор, проверка целостности, автономный [перенос и восстановление](docs/migration.md).

## Хранилище и модель данных

| Профиль | Источник истины | Назначение |
|---|---|---|
| SQLite | SQL-файл, metadata/BLOB/preview | Разработка и тесты |
| PostgreSQL 17 | PostgreSQL, metadata/BYTEA | Эталон учебной демонстрации |
| SILO/S3 | Bucket, binary/JSON/journal | Автономный режим, без SQL |

- Domain → Project, Project → Class; Project ↔ Asset через project_assets.
- Глобальный SHA определяет оригинал; удаление связи не удаляет общий файл.
- SQL: NOT NULL, FK, UNIQUE, CHECK, транзакции, audit; миграции 0001 → … → 0010_history_compat. S3: один writer на prefix, durable journal/replay, не distributed ACID.
- `ix_projects_domain_active_created` обслуживает список проектов по domain_id, активности и created_at; `ix_classes_project_active_code` — список классов проекта по code. Реальные PostgreSQL EXPLAIN и бюджет запросов проверены.
- Asset search: `0003_asset_search`, нормализованные поля поиска и индексы; исторические миграции неизменяемы.
- Annotation sets/revisions реализованы (Stage 4); dataset versions реализованы (Stage 5).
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

**Обязательное правило:** перед каждым тестированием и в начале каждой инструкции с тестовыми консольными командами проверять ожидаемую версию, полный Git SHA, ветку и чистоту checkout; для ZIP/Setup.exe — также идентичность и SHA-256 артефакта. При несовпадении тесты не запускать. [Обязательный preflight (PowerShell / Git Bash)](docs/testing_guide.md#обязательная-проверка-версии-перед-тестированием).

**Чистая установка и три профиля в ветке stage6.5** (Windows, Docker Desktop)

```powershell
.\scripts\test_stage65_install.cmd
```

**Повторная полная проверка master после слияния Stage 6.5**

```powershell
.\scripts\test_master_full.cmd
```

Две независимые чистые установки, 9 внешних групп и полный Stage0–6 gate 71/71. [Инструкция и критерии](docs/master_full_gate.md). Последний полный запуск дал 8/9 и 68/71. Отдельный повтор трёх сценариев прошёл успешно.

```powershell
.\scripts\test_stage3_closeout.cmd --local
# Полная регрессия с Docker и одноразовыми хранилищами:
.\scripts\test_stage3_closeout.cmd --full
```

Последний полный Stage5 gate: 14/14 на d762679, 105/105 focused, backend 571 PASS / 26 SKIP, TCP 8/8, 33 003 Asset в нагрузке/ёмкости, оба GUI × 3 провайдера. [Приёмка](docs/stage5_acceptance.md).

## Дальнейшая разработка

| Рубеж | Состояние |
|---|---|
| Stage 0–1.1 | ACCEPTED — проектирование, инфраструктура, миграции |
| Stage 2.0–2.7 | ACCEPTED, MERGED PR #2 — Domain/Project/Class, seed, оба GUI |
| Stage 2.8-A/B, E (тема) | CLOSED — среда, N+1, согласование темы |
| Stage 3 + Closeout | ACCEPTED на рабочем ПК, MERGED PR #4 |
| Stage 4 | ACCEPTED / MERGED PR #5 |
| Stage 5 | ACCEPTED / MERGED PR #6, full 14/14 |
| Stage 6 | MERGED (PR #7), automated PASS 71/71; residual review remains |
| Stage 6.5 | 6.5-B прошёл 11/11, ручная проверка на master после слияния, TARGET после MVP, внедрены CI и сборка ZIP — [план](docs/stage6_5_implementation_plan.md) |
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

[ТЗ](docs/TZ_Image_Dataset_Manager_v1.0.md) · [Архитектура](docs/architecture.md) · [API](docs/api.md) · [Roadmap](docs/roadmap.md) · [Stage 5 приёмка](docs/stage5_acceptance.md) · [Stage 6 план](docs/stage6_implementation_plan.md) · [Курс](docs/course_requirements.md) · [MVP pre-release](docs/mvp_pre_release_plan.md) · [История](docs/history.md).

## Безопасность

Не коммитить .env, config/storage-profiles.local.json, данные, .venv, node_modules, секреты и необезличенные журналы. Для удалённого API HTTPS. Разрушающие тесты только на одноразовых ресурсах; перед восстановлением бэкап. Git audit не гарантирует отсутствие всех секретов. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/README.md).

## Stage 6

[План](docs/stage6_implementation_plan.md) · [Матрица](docs/stage6_test_matrix.md) · [Handoff](docs/stage6_handoff.md). [Протокол 71/71](docs/stage6_k_final_gate.md) · [Проверка интерфейсов](docs/gui_acceptance.md) · [План CI/CD](docs/github_actions.md).
