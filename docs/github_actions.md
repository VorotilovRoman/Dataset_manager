# CI/CD — обязательная предрелизная проверка

> **Актуально 02.12.2026:** Stage 0–3 приняты на рабочем ПК, Closeout 9/9 на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026 (`f35746ed4efc965c013a22035f121eb29989d331`). TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. [Прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/github_actions.md).

GitHub Actions на финальной версии Stage 3 не подтверждён как PASS. Не включать и не запускать сейчас. Исторический workflow `.github/workflows/stage1.yml` имел 4/4 Success на Stage 1.1 и отдельных Stage 2 коммитах; это не доказательство текущего CI. [Issue #3](https://github.com/VorotilovRoman/Dataset_manager/issues/3).

## Возобновление в Stage 6.5
1. Согласовать включение с владельцем; проверить workflow, permissions, runners и события push/PR.
2. Чистая среда, фиксированные зависимости, pip check, Ruff, чистая PostgreSQL17 migration/seed, тесты, React build и обязательные provider/GUI gates.
3. Actions → workflow → run релизного SHA; проверить все обязательные jobs, пропуски, сохранить лог и ссылку. Отказ до старта jobs отличать от ошибки приложения.
4. CD только после зелёного CI: версионированный артефакт или деплой, миграции при установке/деплое, protected secrets/least privilege, фактическая проверка релиза.
5. Не заявлять выполнение критериев оценки 9/10 до CI, 10/10 до CD и внешней учебной сдачи.

[Предрелизный план](mvp_pre_release_plan.md) · [Курс](course_requirements.md). Прежняя редакция содержит исторические команды просмотра и диагностики workflow.
