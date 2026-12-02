> **02.12.2026 — Stage 3 Closeout ACCEPTED (development host), 9/9 PASS** на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`. Backend 416 passed/22 skipped, PySide6 51/51, Qt stability 8/8, React 12/12 выполненных E2E, live gallery обоих GUI на всех трёх хранилищах, seed 3/3, 1000 PNG и 2×128 МиБ на каждом, Git audit 1512 blobs PASS. Функциональный объём Stage 3 принят в испытанных границах; TARGET/CI/CD — обязательный Stage 6.5, NOT RUN. [Протокол и ограничения](../docs/stage3_closeout.md). Следующий функциональный этап — Stage 4. Исторические записи ниже сохраняются для трассировки SHA.

## Stage 3-I — реальный S3-store TCP и PostgreSQL SHA race (01.12.2026)

**Принятый Windows SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** 12/12 SQLite contracts, 17/17 S3 fake faults, 5/5 real PG17, 6/6 real SILO, 2 × 128 МиБ parallel на каждом из трёх storage с SHA/dedup/cleanup, **344 passed / 22 skipped** backend; backend uvicorn peaks SQLite/PG/SILO **729,46 / 651,16 / 426,47 МиБ** (на хосте с 24 CPU, **не** 4 vCPU/8GiB/SSD).

**Новый CODE / WINDOWS NOT RUN:** `scripts/test_stage3_i_store_tcp_and_sql_race.cmd --full` — обрывы **backend→S3 PUT** и **S3→backend GET** на теле 128MiB, 503/fail-closed/restart/orphan/SHA; PG17 8 настоящих concurrent contenders на одном SHA, 1 Asset и корректные links/audits, негативная auth/SQL search, `EXPLAIN (ANALYZE, BUFFERS)` и индексы. **19** новых unit-tests, backend ориентир **363/22** (не проверено Windows). Нет автоматического merge и Actions. Сохраняющиеся ниже старые `NOT RUN` — история прежних SHA. [План](../docs/stage3_i_s3_tcp_pg_race.md).

---

## Stage 3-I — результаты Windows parallel 128 МиБ приняты (01.12.2026)

**Точный проверенный SHA `bac3fe1736976480801b06a3eba51502286c0d08`:** `test_stage3_i_integrity_parallel.cmd --full` PASS. SQLite contracts **12/12**, S3 fake faults **17/17**, PG17 real **5/5**, SILO real **6/6**, unit параллельной передачи **7/7**, на каждом из 3 storage одновременно отправлены и загружены **два разных файла по 128 МиБ** (SHA, 2 Asset/link, dedup, cleanup), backend **344 passed / 22 skipped**. Исторический пик RAM uvicorn SQLite/PG17/SILO **729,46 / 651,16 / 426,47 МиБ**, времена циклов **2,836 / 21,956 / 9,336 с**; target 4vCPU/8GiB/SSD **НЕ аттестован**.

**Незакрыто:** physical TCP abort между uvicorn и S3 во время 128MiB PUT/GET, journal/replay/orphan validation; PG17 dedup concurrency, SQL negative security и EXPLAIN; после них target 4vCPU/8GiB/SSD gate. Старые `CODE/WINDOWS NOT RUN` ниже относятся к прежним SHA и сохранены как история. [План](../docs/stage3_i_parallel_128.md). `master`/Actions не менять.

---

## Stage3-I — текущая Windows-приёмка PySide6 (01.12.2026)

Windows SHA `518db73`: HTTP 23/23, Qt gallery 5/5, full PySide6 48/48, live GUI E2E SQLite/PG17/SILO 3/3 PASS. Прежний GET cancel FAIL устранён в проверенном полном прогоне. Следующий большой `scripts/test_stage3_i_integrity_parallel.cmd --full` проверяет PG rollback, SILO fault/replay, **2 одновременных отдельных 128MiB POST/GET** на трёх провайдерах без повторения принятых GUI; новый тест **NOT RUN**. Целевой 4vCPU/8GiB/SSD ещё OPEN. [План](../docs/stage3_i_parallel_128.md).

## Stage 3-I — независимая отмена GET/POST на Windows (01.12.2026)

Windows SHA `9e240db`: быстрые HTTP **14 PASS / 1 FAIL** — cancel HTTP/1.0 GET не разбудил поток; остальные E2E не начинались. Исправление: short `select()` до HTTP headers/body, отдельный тайм-аут сетевого простоя и total deadline, `Connection: close`, защита от polling закрытого socket после `Content-Length`; SHA/atomic save не изменены. Добавлены 8 HTTP тестов (всего **23 ожидаемых**, **48 PySide6 всего**). **WINDOWS NOT RUN**. Для проверки один `scripts/test_stage3_i_extended_matrix.cmd --full` (либо `--local` без Docker). [План](../docs/stage3_i_batch_plan.md).

## Stage 3-I — HTTP original GET: подтверждённый SQLite FAIL (30.11.2026)

На Windows SHA `91139c2`: Docker PASS, 11/11 TCP guard, первые 3 SQLite POST/dedup проверки PASS, **cancelled original GET FAIL**. `--local` воспроизвёл сбой с 6/6 guards, остальные тесты не выполнялись. Новый код применяет `read1(CHUNK)` и событие начала body read для точной отмены; проверяет SHA и отмену на оригинале больше 2 МиБ. **WINDOWS NOT RUN на исправленном коде.** Один большой прогон: `scripts/test_stage3_i_extended_matrix.cmd --full`; локальная диагностика `--local`. [План](../docs/stage3_i_batch_plan.md).

## Stage 3-I — два режима после Docker preflight BLOCKED (01.12.2026)

На `4835689` `scripts/test_stage3_i_extended_matrix.cmd --full` остановился до запуска тестов. Новый `scripts/stage3_docker_preflight.py` выполняет отдельную проверку Docker Linux Engine, а `scripts/test_stage3_i_extended_matrix.cmd --local` запускает реальный SQLite TCP + PySide6 local + React Chromium SQLite + backend без Docker. Полный `--full` не подменяется автоматически; PG17/SILO всё ещё нужны для приёмки. **Новый код WINDOWS NOT RUN**; ожидаемые 38 PySide6 tests не подтверждены. Ранее обнаруженный PG17 cancelled GET FAIL `014c8b7` остаётся OPEN. [Актуальный план](../docs/stage3_i_batch_plan.md).

## Stage 3-I — исправление отмены HTTP/1.0 и общий E2E (01.12.2026)

На `014c8b7` SQLite TCP PASS, PostgreSQL cancelled GET FAIL (две POST проверки PG17 PASS), SILO NOT RUN; backend 319/22 PASS. В `frontend_2/app/api/transfer.py` дополнен `track_socket()` для HTTP/1.0 detached response sockets; `assets.py` удерживает сокет до окончания GET/POST, ввёл deadline на blocked recv. Дописаны 4 дополнительных delayed HTTP tests, включая slow-drip. **Не проверено Windows после изменения**; ориентир 38 PySide6 tests. Для общего полноценного прогона используйте `scripts/test_stage3_i_extended_matrix.cmd`, опционально `--full` для 128MiB boundary. [Крупный план/DoD](../docs/stage3_i_batch_plan.md).

## Stage 3-I: после принятого SQLite TCP теста (01.12.2026)

Windows SHA `1d44ae3`: PySide6 клиентская отмена 14 focused и 34 full tests (предыдущий журнал), реальный SQLite TCP обрыв/потерянный POST/GET cleanup PASS (4/4 safety), backend 314/22. Введён новый изолированный `scripts/test_stage3_tcp_abort_three_providers.cmd` для аналогичных проверок PostgreSQL17 и SILO/S3; код и 5 guard-тестов опубликованы, **пока Windows NOT RUN**. После PASS продолжить S3 recovery / SQL concurrency / NFR 128 МиБ. [Основной план](../docs/stage3_transfer_cancellation.md), [протокол](../docs/acceptance.md). При клиентской отмене сервер мог завершить POST; сверять каталог, не заявлять rollback.

## Stage 3-I — подтверждённая отмена и следующий TCP gate

Windows SHA `f859ac9`: локальные HTTP/Qt отмена/timeout **14/14 PASS**, полный PySide6 **34/34 PASS**, повторный живой E2E на SQLite, PostgreSQL17, SILO/S3 **3/3 PASS**. Для нового реального backend fault test реализован `scripts/test_stage3_tcp_abort_sqlite.cmd`: незаконченный POST, подтверждённый commit с потерянным ответом, проверка идемпотентного повтора, отменённый оригинальный GET и `.part` cleanup. Этот новый сценарий **пока NOT RUN на Windows**, существующие PASS на SHA `f859ac9` не распространять автоматически. [План и критерии](../docs/stage3_transfer_cancellation.md). Серверный commit после отмены клиента по-прежнему возможен — проверять список каталога перед повтором.

## Stage 3-I — передача с отменой (новый код, Windows NOT RUN)

Для upload доступна кнопка «Отменить передачу» в Галерее, для original GET — «Отменить скачивание» непосредственно в модальном окне просмотра. При отмене `TransferControl` закрывает HTTP socket, удаляет неполный sibling `.part`, сохраняет прежний целевой файл; timeout и ручная отмена различаются. **Сервер мог успеть сохранить POST**, поэтому сверяйте список галереи перед повтором. Добавлены локальные delayed HTTP/Qt тесты; оценочные 34 desktop tests пока не выполнены. Выполнить `scripts/test_stage3_qt.cmd`, затем `scripts/test_stage3_qt_three_providers.cmd` и React/Backend матрицу. [Нормативный план и команды](../docs/stage3_transfer_cancellation.md). Исторический трипровайдерный PASS за 30.11 не является приёмкой нового кода.

# Frontend 2 — PySide6

## Актуальный статус Stage 3-I (Windows, 30.11.2026)

**Новый Windows-журнал `Вставленный текст(20261130-220640).txt` (30.11.2026):** `git pull --ff-only origin stage3` — Already up to date; Docker Linux Engine — `docker info --format '{{.OSType}}'` → `linux`. Самостоятельные реальные PySide6 MainWindow/QThread E2E на **PostgreSQL 17** и **SILO/S3** — оба **PASS**, с точными маркерами `STAGE 3-I PYSIDE6 POSTGRESQL17 ISOLATED LIVE GALLERY E2E PASSED` и `STAGE 3-I PYSIDE6 REAL SILO/S3 ISOLATED LIVE GALLERY E2E PASSED`. Объединённый `scripts/test_stage3_qt_three_providers.cmd` дополнительно прошёл: runner safety **9/9 PASS (0.40 s)**, local PySide6 HTTP **5/5 PASS (2.891 s)**, Qt offscreen gallery **4/4 PASS (0.344 s)**, полный `frontend_2` **29/29 PASS (10.827 s)**, после чего **SQLite, PostgreSQL17, SILO/S3 — каждый отдельный live GUI E2E PASS**. Получен финальный точный маркер `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED` и команда завершилась с кодом `0`. Тестовый сценарий включает реальную загрузку PNG, WebP preview, zoom/reset, скачивание оригинала и проверку SHA, поиск/MIME, дедупликацию, batch partial error, HTTP 401/connection refused с восстановлением, межпроектные ссылки и сброс устаревших Qt callbacks. Тестовые одноразовые хранилища и backend завершились с успешной проверкой cleanup, иначе runner не напечатал бы PASS-маркеры.

**Решение:** **Stage 3-G / Stage 3-I PySide6 gallery native E2E — ACCEPTED (Windows, 3 providers) для испытанного сценария.** Ранее принятый React Chromium Asset Gallery E2E на SQLite/PG17/SILO также остаётся PASS. **Полный Stage 3-I проекта — OPEN:** тест подавления устаревших Qt callback не является физическим прерыванием HTTP-загрузки/скачивания; ещё требуются реальные TCP outages и отмены, расширенная S3 fault injection/recovery, конкурентные SQL операции и безопасность, одновременные 128 MiB GET/POST, ограничения 4 vCPU/8 GiB/SSD, затем сводная итоговая матрица. `master` не изменялся; GitHub Actions по решению владельца не запускать. **Граница SHA:** в новом журнале нет `git rev-parse HEAD`; перед испытанием актуальный `origin/stage3` был `d047b19`, предыдущий журнал подтверждал `fd469dd`. Для трассировки точной версии следует записывать `git rev-parse HEAD` при следующем прогоне. Backend 310 passed / 22 skipped — результат **предыдущего Windows-журнала**, в новом журнале backend regression отдельно не запускалась; не приписывать новый прогон всему backend.


## Исторический Stage 3-I Windows-прогон: SQLite PASS, Docker временно недоступен (30.11.2026)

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
