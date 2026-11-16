# Этап 1 и дополнения 1.1–1.2 — критерии приёмки

## Этап 1. Работа трёх хранилищ

| № | Сценарий | Ожидаемый результат | Источник доказательства |
|---|---|---|---|
| 1 | SQLite | `mode=sql`, `provider=sqlite`, схема v1 | `/storage/status`, self-test |
| 2 | PostgreSQL | `mode=sql`, `provider=postgresql`, схема v1 | `/storage/status`, self-test |
| 3 | S3/SILO | `mode=s3`, `provider=s3-compatible`, схема v1 | `/storage/status`, self-test |
| 4 | SQL без S3 | `/health/ready=200`, `S3`-клиент не создаётся | SQL-контракт и live-профиль |
| 5 | S3 без SQL | `/health/ready=200`, SQL-движок не создаётся | S3-контракт и live-профиль |
| 6 | Данные | JSON, бинарные данные, SHA-256 и удаление тестовых записей | `/storage/self-test` |
| 7 | Миграции | SQL-схема создаётся и не повреждается повторным запуском | Alembic, SQL tests |
| 8 | Авторизация | `/storage/status` без токена отвечает 401 | HTTP smoke и pytest |

Пользовательскими проверками на Windows/PyCharm подтверждалась работоспособность SQLite, SILO и PostgreSQL при старом ручном переключении. После добавления скриптов 1.1 требуется **повторный live-прогон** через новые команды; автоматические тесты с подменой S3-клиента не заменяют реальные Docker-тесты.

## Дополнение 1.1. Управляемое переключение и сквозные тесты

| № | Проверка | Действие | Условие PASS |
|---|---|---|---|
| A1 | Выбор SQLite | `scripts\switch_sqlite.cmd` | `.env` выбирает SQLite, backend действительно возвращает `sqlite`, self-test успешно завершается |
| A2 | Выбор PostgreSQL | `scripts\switch_postgres.cmd` | Контейнер `idm-postgres` готов на порту Windows 5433, backend возвращает `postgresql`, self-test успешен |
| A3 | Выбор S3 | `scripts\switch_s3.cmd` | Контейнер `idm-minio` готов, backend возвращает `s3-compatible`, self-test успешен |
| A4 | Без ручной настройки при повторном переключении | Последовательно A1 → A2 → A3 → A1 | Профили остаются сохранёнными, старые данные не удалены |
| A5 | Безопасность настроек | Сравнить токен, CORS и логирование до/после | `API_TOKEN` и не относящиеся к storage настройки `.env` не меняются |
| A6 | Неуправляемый backend | Порт 8000 занят процессом, запущенным из PyCharm | Переключатель останавливается **до** изменения `.env` |
| A7 | Python suite и HTTP | `scripts\test_storage.cmd -SkipBrowser` при остановленном Vite | PASS pytest, автоматический запуск Vite, real backend health/status/self-test и frontend HTTP; браузер SKIPPED |
| A8 | React UI + real backend | `scripts\test_storage.cmd` с установленным Chromium | Playwright заполнил токен, нажал кнопку, `POST /self-test` реально прошёл с HTTP 200 и SHA-256; провайдер совпал |
| A9 | Расхождение режима | Изменить `.env` без перезапуска backend, запустить smoke | Тест выдаёт ошибку `provider mismatch` вместо ложного PASS |
| A10 | Ошибка PostgreSQL/S3 | Выключить активный контейнер, не давая скрипту его запустить (`-NoDocker`) | Старт и live-test завершаются ошибкой; успешный статус не заявляется |
| A11 | Сохранность данных | Проверить старый SQLite файл, Docker volumes | От переключения не удаляются `.sqlite3`, volumes, bucket и пользовательские записи |

### Дополнение 1.2 — автоматическое управление frontend

| № | Проверка | Действие | Условие PASS |
|---|---|---|---|
| A12 | Автозапуск Vite | Остановить frontend, убедиться, что порт 5173 свободен; `scripts\test_storage.cmd` | Vite запускается тестом, HTTP и Playwright PASS, временный процесс завершён после теста |
| A13 | Существующий Vite | Заранее запустить `scripts\start_frontend.cmd`; повторить тест | E2E PASS, существующий frontend продолжает работать |
| A14 | Занят чужим сервисом | Запустить другое приложение на 5173 и вызвать тест | Чёткое сообщение об ошибке, ни один чужой процесс не завершён |
| A15 | Нет npm-зависимостей | В отдельной тестовой копии убрать `frontend/node_modules/vite` | Ошибка с инструкцией `npm install`, без ложного PASS |
| A16 | Очистка после ошибки | Прервать Playwright или вызвать контролируемую ошибку после автозапуска Vite | Сценарий завершается неуспешно, только его временный Vite остановлен |
| A17 | Ускоренная проверка | Остановить Vite, запустить `scripts\test_storage.cmd -SkipBrowser` | Pytest + реальный HTTP API и Vite PASS, Playwright явно SKIPPED |

Для полного E2E на компьютере должен быть установлен Playwright Chromium, но **предварительно запускать frontend больше не нужно**. Неисполненный браузерный тест **не считается PASS**. Переключатели запускают backend; Vite автоматически запускает именно тест. Описание: [storage_switching.md](storage_switching.md).

## Процедура для приёмки на Windows

1. Остановить backend, запущенный вручную из PyCharm; frontend можно не запускать, тест сам обеспечит Vite.
2. Проверить `config/storage-profiles.local.json` (первый раз) и запустить `scripts\switch_sqlite.cmd`.
3. Убедиться, что получен `Selected sqlite` и `Backend ready`, открыть UI, выполнить `scripts\test_storage.cmd`.
4. Повторить с `scripts\switch_postgres.cmd`, затем `scripts\switch_s3.cmd`.
5. Повторно включить SQLite для проверки возврата к исходной базе.
6. Приложить вывод `pytest`, `verify_stack.py` и Playwright без секретов, а также `docker ps` и список таблиц PostgreSQL. Отдельно повторить тест с уже работающим frontend, подтвердив, что он сохранился после теста.

**Примечание:** средство переноса существующих датасетов между хранилищами не входит в этап 1.1 и не должно имитироваться переключателем. Проверяются только автономная конфигурация и целостность хранилищ.

### Дополнение 1.2.1 — корректный HTTP Accept для HTML

| № | Проверка | Действие | Условие PASS |
|---|---|---|---|
| A18 | Vite отдаёт HTML только по браузерному Accept | Запустить `scripts\test_storage.cmd` без уже работающего frontend | `[Frontend] Ready`, `frontend_http=passed`, без ложного `Port 5173 does not serve...` |
| A19 | Тип содержимого HTTP-запросов | Регрессионный unit-тест `test_frontend_verify_requests_html_instead_of_json` | Для `/` frontend запрашивается `Accept: text/html`, для API — `Accept: application/json` |

После исправления общий локальный набор составляет **23 Python-теста**. Этот результат не заменяет реального прогона Playwright на Windows.
