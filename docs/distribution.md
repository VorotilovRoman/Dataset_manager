# Установка на Windows x64

## Готовый Setup.exe

1. Скачайте [Setup.exe из Git LFS](https://github.com/VorotilovRoman/Dataset_manager/raw/refs/heads/master/installers/windows/Setup.exe) и откройте [контрольную сумму](https://github.com/VorotilovRoman/Dataset_manager/blob/master/installers/windows/Setup.exe.sha256). Версия исходников указана в [source.json](https://github.com/VorotilovRoman/Dataset_manager/blob/master/installers/windows/source.json). Для последних изменений соберите установщик из `master`.
2. В папке загрузок выполните в PowerShell `Get-FileHash .\Setup.exe -Algorithm SHA256`. Сравните хеш с опубликованным. При несовпадении не запускайте файл. Хеш проверяет целостность файла, цифровая подпись издателя у тестовой сборки отсутствует.
3. Запустите Setup от обычного пользователя. Выберите язык, оба клиента и **SQLite**. При первой установке оставьте поле восстановления пустым. Python и зависимости уже включены, для SQLite интернет и Docker не нужны.
4. Откройте **Image Dataset Manager** в меню «Пуск». По умолчанию программа находится в `%LOCALAPPDATA%\DatasetManager`, данные — в подпапке `state`.

[Как разметить снимки](README.md) · [Обновление и удаление](extended/upgrade_and_rollback.md) · [Резервные копии](backup.md)

## Установка из ZIP

Используйте собранный архив приложения с контрольной суммой. Кнопка GitHub **Download ZIP** выдаёт исходники. Для установки из дистрибутива нужны Python 3.12 x64 и интернет. Сохраните исходный архив, распакуйте его отдельно и из распакованной папки выполните в Git Bash, заменив пути на свои

```bash
bash install.sh --archive "D:/Downloads/Dataset_manager-vX.Y.Z.zip" --install-dir "D:/IDM"
```

## Сборка установщика

Нужны Windows x64, Git, Python 3.12 x64 с командой `py`, [Inno Setup 6.3+](https://jrsoftware.org/isdl.php) и интернет. Из чистой копии проекта в Git Bash выполните

```bash
git switch master && git pull --ff-only origin master && py -3.12 scripts/package_windows.py
```

Скрипт подберёт Node.js и Python Runtime и выведет путь к EXE в `%LOCALAPPDATA%\IDM-Builds\<сборка>\setup\dist`. Сборка остаётся локальной. Для обновления установщика в репозитории сопровождающий с правами записи и настроенным Git LFS может добавить `--push` к команде сборки.

[Запуск из исходников](extended/first_run_windows.md) · [Другие хранилища](extended/storage.md)
