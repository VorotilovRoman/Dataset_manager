# Frontend 2 — PySide6

Отдельное **настольное** приложение на Python/PySide6. Реализует API v1 независимо от React и от SQL/S3-адаптеров. Не содержит локальной БД и не запускает собственный сервер.

## Запуск из корня проекта в PyCharm (Windows)

1. Backend уже должен работать (например, `scripts\switch_sqlite.cmd`, `scripts\switch_postgres.cmd` или `scripts\switch_s3.cmd`).
2. Один раз установите PySide6 в существующую `.venv`:

   ```powershell
   .\scripts\setup_frontend_2.cmd
   ```

3. Запустите настольное окно независимо от React:

   ```powershell
   .\scripts\start_frontend_2.cmd
   ```

   Альтернативы: `python -m frontend_2`, `python frontend_2/run.py` или конфигурация PyCharm **Frontend 2 (PySide6)** в `.run/`.
4. В диалоге оставьте адрес `http://127.0.0.1:8000`, введите `API_TOKEN` либо нажмите «Взять токен из .env». После подключения откройте вкладку «Хранилище» и запустите проверку.

**Не требуется** Node.js, npm, React, Vite или браузер. Рабочая `.env` не изменяется; пароль не записывается в файлы клиента.

## Тестирование

```powershell
.\scripts\test_frontend_2.cmd
```

Команда запускает проверки HTTP-клиента на временном тестовом сервере, GUI-тест PySide6 (включая кнопку POST) и smoke-тест создания окна без отображения диалога. SQL, Docker и реальный backend для этих тестов не нужны.

Для проверки с настоящим backend: запустите его переключателем, откройте PySide6, подключитесь и выполните диагностику. Можно одновременно открыть React; переключение хранилища делает сервер, оба клиента видят провайдера после обновления состояния.

## Архитектура

```text
frontend_2/
  app/
    api/client.py        # HTTP-запросы, timeout, авторизация (без Qt)
    config.py            # API URL, явная локальная загрузка .env
    ui/
      main_window.py     # Навигация, сессия, фоновые запросы
      connection_dialog.py
      overview_page.py
      storage_page.py
      theme.py
    main.py              # QApplication
  tests/                 # HTTP, конфигурация, GUI
  requirements.txt
  run.py                 # Прямой запуск в PyCharm
```

Подробнее: [`../docs/frontend_2.md`](../docs/frontend_2.md).
