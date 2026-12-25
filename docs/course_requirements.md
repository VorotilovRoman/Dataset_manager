# Соответствие требованиям итогового проекта

[Публичный репозиторий](https://github.com/VorotilovRoman/Dataset_manager) · [Краткий план](roadmap.md) · [Проверки](extended/testing_guide.md)

| Требование | Статус | Где проверить |
|---|---|---|
| Согласованная тема | Выполнено | Менеджер датасетов изображений |
| Веб-приложение на Python | Выполнено | [FastAPI](../backend/app/main.py) и [React](../frontend/src) |
| Постоянная БД, сохранность после перезапуска и атомарность изменений | Выполнено | [Интеграционные тесты PostgreSQL](../backend/tests/integration/test_postgres_stage2_catalog.py) |
| Связи, обязательные поля, уникальность и ограничения | Выполнено | [Модели SQLAlchemy](../backend/app/storage/sql/models.py) |
| Модель данных, обоснование БД и индексов | Выполнено | [Описание и два примера индексов](../README.md#хранилище-и-модель-данных) |
| История миграций и развёртывание пустой БД | Выполнено | [Alembic](../backend/migrations/versions) и [команда запуска](../README.md#развёртывание-учебной-бд) |
| Пагинация и контроль числа запросов | Выполнено | [Проверки списков](../backend/tests/support/page_budget.py) и [галереи](../backend/tests/contract/test_sql_asset_query_budget.py) |
| Демонстрационные данные | Выполнено | [Заполнение БД](extended/seed.md) |
| REST, CRUD, JSON и HTTP-статусы | Выполнено | [API](extended/api.md) и [тесты каталога](../backend/tests/integration/test_catalog_api.py) |
| Модули, версии зависимостей, конфигурация | Выполнено | [Архитектура](extended/architecture.md), [версии](../backend/constraints.txt), [шаблон окружения](../.env.example) |
| Автоматизированные тесты | Выполнено | [Контрактные](../backend/tests/contract) и [интеграционные](../backend/tests/integration) |
| Исключение локальных данных и секретов | Настроено | [Правила Git](../.gitignore), [проверка истории](../scripts/audit_git_history.py) |
| Описание запуска и бейдж CI | Выполнено | [README](../README.md#для-разработчиков) |
| CI для push и PR, поставка ZIP из master | Отключено | [Сценарий и условия запуска](extended/github_actions.md) |
| Секреты CI/CD | Настроено | [Workflow](https://github.com/VorotilovRoman/Dataset_manager/blob/master/.github/workflows/stage1.yml) использует временные реквизиты для тестов и токен GitHub с ограниченными правами |
| Публичный доступ к коду | Выполнено | [Ветка master](https://github.com/VorotilovRoman/Dataset_manager/tree/master) |
| Отправка ссылки в LMS | Нет подтверждения | Статус сдачи доступен в личном кабинете курса |
