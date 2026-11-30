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
4. В диалоге оставьте адрес `http://127.0.0.1:8000`, введите `API_TOKEN` либо нажмите «Взять токен из .env». После подключения доступны вкладки «Хранилище» и **«Каталог»**. В «Каталоге» находятся Domain, Project и Class, серверный поиск, фильтры, пагинация по 20 записей, создание/редактирование, подтверждение удаления или архивирования.

**Не требуется** Node.js, npm, React, Vite или браузер. Рабочая `.env` не изменяется; пароль не записывается в файлы клиента.

## Stage 3-G — PySide6 Asset gallery (code ready, Windows NOT RUN)

A new independent Галерея tab handles global/project Asset lists, filtering, pages, WebP previews, viewer with zoom/pan/middle reset, selected upload and SHA-verified streaming original downloads; no direct SQL/S3 or React. All remote I/O is delegated to the existing MainWindow QThread API controller. The new module frontend_2/app/api/assets.py streams multipart bodies and original downloads without buffering entire images; TIFF is displayed as WebP but downloaded unchanged.

Run scripts/test_stage3_qt.cmd for 4 local HTTP tests + 4 Qt offscreen tests followed by the full desktop regression and smoke. **This new code has not been tested on Windows**; use a separately started backend when manually exploring gallery.

## Тестирование

```powershell
.\scripts\test_frontend_2.cmd
```

Команда запускает проверки HTTP-клиента, включая CRUD/If-Match и ошибки 409/412, на временном локальном HTTP-сервере, GUI-тесты форм и навигации, диагностику и smoke-тест Qt. SQL и Docker не нужны. На Linux GUI-тесты требуют Qt/EGL; без этих библиотек они пропускаются в основном CI и выполняются в отдельном GUI-профиле.

**Windows-приёмка этапа 2.6: ACCEPTED 22.11.2026.** Команда для повторной проверки (реальные временные SQLite/PostgreSQL/S3, React + Qt CRUD, ETag и seed):

```powershell
.\\scripts\\test_stage2_catalog.cmd
```

При запуске из корня проекта `Dataset_manager`, Docker Desktop должен работать, а `.venv`, Node.js и Playwright Chromium — быть установлены. После окончания теста временные Compose volumes автоматически удаляются. При успешном полном прогоне выводится `STAGE 2.6 FULL DESKTOP CATALOG MATRIX PASSED`. Вы можете проверить один профиль: `scripts\\test_stage2_catalog.cmd --profile sqlite` (без отметки полного PASS).

Изолированная полная Docker-проверка: `scripts\\test_stage2_seed.cmd` — при включённом seed запускает также `scripts/verify_desktop_catalog.py` и живой GUI CRUD для каждого профиля SQLite, PostgreSQL и S3/SILO. Этот **пишущий** E2E разрешён только на одноразовых Compose volumes; запуск вне матрицы блокируется через `IDM_E2E_DESKTOP_CATALOG`.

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
      catalog_page.py      # таблица и формы Domain/Project/Class
      theme.py
    main.py              # QApplication
  tests/                 # HTTP, конфигурация, GUI
  requirements.txt
  run.py                 # Прямой запуск в PyCharm
```

Подробнее: [`../docs/frontend_2.md`](../docs/frontend_2.md).


**Протокол приёмки (22.11.2026):** 20/20 тестов клиента/Qt, backend 105 passed / 8 skipped, 9/9 React Playwright, 3/3 реальных SQLite/PostgreSQL 17/S3-SILO Docker-профиля и живого Qt CRUD, включая конфликты 409/412, safe seed, рестарт и очистку. [GitHub Actions — 4/4 SUCCESS](https://github.com/VorotilovRoman/Dataset_manager/actions/runs/45031980072). `master` не менялся; общий этап 2 ожидает приёмки 2.7.
