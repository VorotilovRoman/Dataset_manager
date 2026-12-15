# Автономный Setup.exe — Windows x64 (экспериментальный кандидат)

Stage 6.5-F.2.10. Установщик основан на Inno Setup и общем ядре scripts/install_windows.py. Реальная компиляция и чистая Windows-приёмка пока NOT RUN. Не публиковать как стабильную версию.

## Что входит в поставку

- Проверенный release ZIP с React dist, backend и PySide6.
- Переносимый CPython 3.12 x64 (python-build-standalone, install_only, динамическая Windows-сборка).
- Wheelhouse с закреплёнными Python-зависимостями; pip работает с --no-index.
- Манифест SHA-256 всех файлов payload, отдельная сумма готового EXE, инвентаризация лицензий runtime и wheel.
- Графический выбор нового постоянного каталога, опциональный JSON существующего PG17/S3, подтверждение исключительного доступа, ярлыки.

Python размещается в versions/<версия>/python, venv создаётся от этого постоянного интерпретатора. Конфигурация и данные находятся в state. TEMP содержит только установочные ресурсы. SQLite не требует сети; подключение существующего удалённого сервера требует доступа к нему.

## Сборка на Windows через MINGW64

Потребуются: Python 3.12 x64, Node.js и npm для сборки React, Git, Inno Setup 6.3+ (ISCC.exe), интернет для подготовки wheelhouse, свободное место для staging, распаковки и EXE.

1. Получить доверенный новый ZIP из этой ветки по [инструкции сборки](installation_mingw64.md). Рядом должен быть .zip.sha256. Не использовать исторический ZIP из CI до F.2.10.
2. Скачать совместимый CPython 3.12 x86_64-pc-windows-msvc install_only.tar.gz из [python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases). Проверить издателя и контрольную сумму независимым доверенным способом. Не использовать обычный embeddable ZIP: нужен рабочий venv. Указать точный SHA-256, а не произвольное значение.
3. Установить Inno Setup с [официального сайта](https://jrsoftware.org/isdl.php). Из корня checkout выполнить, заменив пути:

```bash
SHA="$(git rev-parse HEAD)"
./.venv/Scripts/python.exe scripts/build_windows_setup.py \
  --archive "D:/Releases/Dataset_manager-candidate-${SHA:0:12}.zip" \
  --runtime "D:/Releases/cpython-3.12-windows-install_only.tar.gz" \
  --runtime-sha256 "EXPECTED_RUNTIME_SHA256" \
  --commit "$SHA" \
  --iscc "C:/Program Files (x86)/Inno Setup 6/ISCC.exe" \
  --out "D:/Releases/idm-setup-build"
```

Каталог --out не должен существовать. Сборщик проверяет ZIP и runtime, загружает только binary wheels, проверяет офлайн-разрешение зависимостей в новом venv, формирует лицензионную ведомость и payload, затем вызывает ISCC. При ошибке итоговый EXE не считается принятым. Артефакты ожидаются в dist внутри --out: DatasetManager-<версия>-Setup.exe, .exe.sha256, license-inventory.json. Лицензионная ведомость не заменяет ревизию прав распространения. Для публичной поставки нужна отдельная проверка лицензий и подпись EXE; SHA-256 не удостоверяет издателя.

## Установка

Проверить источник Setup.exe и SHA-256. Запустить EXE от обычного пользователя, выбрать новый каталог (по умолчанию LOCALAPPDATA/DatasetManager). Для новой SQLite оставить поле JSON пустым. Для существующих PostgreSQL/S3 указать приватный JSON по инструкции MINGW64 и подтвердить отсутствие других писателей. Пароли в аргументы не передаются. Setup должен вернуть ошибку при неуспехе общего ядра. При частичной установке каталог сохраняется для диагностики; существующие каталоги не перезаписываются.

Для автоматизированной приёмки из Git Bash:

```bash
./DatasetManager-candidate-EXAMPLE-Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /IDMDIR="D:/IDM Acceptance" /IDMSHORTCUTS=0
```

Пример имени EXE заменить реальным. В текущей версии мастер устанавливает оба клиента; выбор отдельных компонентов и отдельного data-dir пока отсутствует. Встроенные страницы мастера могут быть на русском, пользовательские страницы пока на английском. Регистрация удаления теперь выполняется общим ядром через HKCU, а не встроенным Inno uninstaller. См. [безопасное удаление и повторную установку](uninstall_and_reinstall.md). Запуск — start.cmd, start_both.cmd, start_desktop.cmd. Остановка — stop.cmd.

## Приёмка

1. Скомпилировать EXE и проверить итоговый код возврата.
2. Проверить чистую Windows 10/11 x64 без системного Python, Git, Node.js, с отключённым интернетом (SQLite). Убедиться в создании permanent python и .venv и удалении временных ресурсов Setup.
3. После выхода из Setup и перезагрузки запустить React/PySide6, проверить авторизацию, импорт, чтение, разметку и экспорт, сохранность SQLite.
4. Проверить повторную установку, пробелы/кириллицу в пути, испорченный ZIP и wheel, отсутствие места, отказ ACL, ошибки профилей, остановку и ярлыки.
5. Проверить отдельные PostgreSQL 17 и SILO. Миграции существующей схемы, создание нового внешнего хранилища и обновление пока не входят в этот кандидат.

До приёмки статус F.2.10 — CODE / NOT RUN (Windows). GitHub Actions оставлены отключёнными.

Для новых установок с dispatcher см. [резервное копирование и обновление SQLite](upgrade_and_rollback.md). Это ограниченный same-schema сетевой update; Setup.exe обновление существующей установки не выполняет.
