# Frontend 2 — PySide6

## Актуальный Stage 3-I Windows-прогон (30.11.2026)

PySide6 HTTP **5/5**, offscreen Qt gallery **4/4**, весь desktop **29/29**, backend **310 passed / 22 skipped**, и реальный native SQLite MainWindow/QThread E2E **PASS дважды** на `fd469dd`. Исправление пустого MIME-фильтра подтверждено. На PostgreSQL тест остановился **перед запуском E2E**: Docker Engine недоступен; SILO/S3 не запускался. **Трёхпровайдерная приёмка ещё не закрыта.** Запустите Docker Desktop (Linux Engine), затем отдельные `--provider postgres` и `--provider s3`, после чего `scripts/test_stage3_qt_three_providers.cmd`. Полные команды — в [testing guide](../docs/testing_guide.md); результаты — в [acceptance](../docs/acceptance.md).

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
4. В диалоге оставьте адрес `http://127.0.0.1:8000`, введите `API_TOKEN` либо нажмите «Взять токен из .env». После подключения доступны вкладки «Хранилище», «Каталог» и **«Галерея»**. «Каталог» содержит Domain/Project/Class, серверный поиск, фильтры, пагинацию, создание и редактирование; «Галерея» — изображения, превью, фильтры, загрузку и скачивание оригиналов.

**Не требуется** Node.js, npm, React, Vite или браузер. Рабочая `.env` не изменяется; пароль не записывается в файлы клиента.

## Stage 3-G / 3-I — PySide6 Asset gallery (Windows unit PASS, live E2E OPEN)

A new independent Галерея tab handles global/project Asset lists, filtering, pages, WebP previews, viewer with zoom/pan/middle reset, selected upload and SHA-verified streaming original downloads; no direct SQL/S3 or React. All remote I/O is delegated to the existing MainWindow QThread API controller. The new module frontend_2/app/api/assets.py streams multipart bodies and original downloads without buffering entire images; TIFF is displayed as WebP but downloaded unchanged.

На Windows (30.11.2026, SHA `bfc13b6`) локально подтверждены Asset HTTP **4/4**, Qt gallery **4/4**, полный desktop **28/28**; live SQLite MainWindow E2E завершился HTTP 422 из-за пустого `mime_type=`. Исправления опубликованы в `stage3` (`4c938d0`, `7560b4b`, `2f109b7`), но **повторный Windows-прогон ещё не подтверждён**. Новые ожидаемые значения — desktop 29/29 и backend 310 passed / 22 skipped — не считать PASS. Сначала выполните `scripts/test_stage3_qt.cmd` и `python scripts/run_stage3_qt_provider_e2e.py --provider sqlite`; только после SQLite PASS запускайте `scripts/test_stage3_qt_three_providers.cmd` (реальные одноразовые SQLite/PG17/SILO), затем `scripts/test_backend.cmd`. Ожидаемый окончательный маркер: `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED`. Подробные команды и критерии — в [`../docs/testing_guide.md`](../docs/testing_guide.md) и [`../docs/acceptance.md`](../docs/acceptance.md).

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
