# Установка на Windows

Для первого запуска выберите **SQLite**. Отдельный сервер и Docker для неё не нужны.

## Через Setup.exe

1. Проверьте источник файла и сравните SHA-256 с полученной от поставщика суммой. У принятой тестовой сборки нет цифровой подписи. Если Windows запрещает запуск, сохраните сообщение об ошибке.
2. Запустите установщик от обычного пользователя. Выберите новую короткую папку, например `D:\IDM`. Для данных можно указать отдельную новую папку.
3. Выберите Web или Web + Desktop. Для новой SQLite оставьте поля профиля и восстановления пустыми.
4. После установки откройте `start.cmd` в папке программы.

Setup включает Python и зависимости. Для установки с SQLite интернет не требуется.

## Из ZIP

Нужны Python 3.12 x64 и интернет. Проверьте архив и файл контрольной суммы, сохраните ZIP и распакуйте его отдельно. В Git Bash из распакованной папки выполните команду, подставив свои пути.

```bash
bash install.sh --archive "D:/Downloads/Dataset_manager-vX.Y.Z.zip" --install-dir "D:/IDM"
```

[Первый запуск](README.md) · [Подключение PostgreSQL или S3](extended/installation_mingw64.md#подключение-существующего-postgresql-или-s3silo) · [Установка из исходников](extended/first_run_windows.md)

## Сборка установщика

Для Windows x64 нужны Git с Git LFS, Python 3.12 x64 с командой `py`, [Inno Setup 6.3+](https://jrsoftware.org/isdl.php) и интернет. Из корня чистой рабочей копии в **Git Bash** выполните команду для сборки и отправки в `master`.

```bash
git switch master && git pull --ff-only origin master && py -3.12 scripts/package_windows.py --push
```

Для локальной сборки уберите `--push`. Скрипт выведет путь к EXE в `%LOCALAPPDATA%\IDM-Builds\<сборка>\setup\dist`. С ключом `--push` он также сохранит в Git `installers/windows/Setup.exe`, SHA-256, список лицензий и сведения об исходном коммите.

[Как работает сборка и как получить EXE из Git](extended/installation_setup_windows.md#автоматическая-сборка)
