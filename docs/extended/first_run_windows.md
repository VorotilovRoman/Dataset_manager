# Запуск из исходников на Windows

Для готовой программы используйте [Setup](../distribution.md). Для разработки нужны Git, Python 3.12 x64 и Node.js из [файла версий](../../frontend/.nvmrc) с npm. Команды ниже выполняются в PowerShell.

## Подготовка

```powershell
git clone https://github.com/VorotilovRoman/Dataset_manager.git
Set-Location Dataset_manager
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\setup_windows.ps1
```

Скрипт создаёт `.venv`, устанавливает зависимости клиентов и сервера, готовит Chromium для тестов и создаёт отсутствующий `.env`. Не переносите `.venv` с другого компьютера.

В корневом `.env` замените значение `API_TOKEN` собственным случайным токеном. Создать его можно командой `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"`. Не отправляйте токен и `.env` в Git или сообщения об ошибках.

## Запуск с SQLite

1. Из корня проекта выполните `.\scripts\switch_sqlite.cmd`. Скрипт выбирает профиль и запускает API. Откройте [проверку готовности](http://127.0.0.1:8000/api/v1/health/ready).
2. В другом терминале запустите `.\scripts\start_frontend.cmd`. Откройте адрес Vite, обычно [localhost:5173](http://localhost:5173). Для настольного клиента используйте `.\scripts\start_frontend_2.cmd`.
3. Введите токен из `.env`. Проверьте активный профиль в **Хранилище** и [создайте проект](../README.md).

Vite останавливается сочетанием Ctrl+C. Для сервера, запущенного переключателем профилей, выполните `.\scripts\stop_managed_backend.cmd`. Если порт занят, проверьте владельца командой `.\scripts\manage_services.cmd -Action status`. Автовыбор порта 8000–8010 относится к установленному приложению.

[Базы данных](database_setup.md) · [Тесты](testing_guide.md)
