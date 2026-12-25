# GitHub Actions

[Процесс Dataset Manager CI](https://github.com/VorotilovRoman/Dataset_manager/actions/workflows/stage1.yml) **временно отключён**. До включения новые коммиты проверяйте [локально](testing_guide.md).

В [конфигурации](https://github.com/VorotilovRoman/Dataset_manager/blob/master/.github/workflows/stage1.yml) предусмотрены проверки кода, миграций, клиентов и сборок при push и pull request. Для проверки конкретной версии сравните SHA запуска с SHA коммита и откройте задание `required`.

При успешных `required` и `package` для push в `master` задание `deliver` сохраняет ZIP, SHA-256 и описание сборки. Они доступны на странице запуска в **Artifacts → Dataset_manager-master-…**. Официальный релиз требует отдельного ручного запуска и прав на публикацию.
