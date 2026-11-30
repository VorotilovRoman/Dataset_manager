# Stage 3-I — отмена и тайм-ауты бинарных HTTP-передач

**Актуально на 01.12.2026.** Ветка `stage3`; исторический Windows PASS React+PySide6 для SQLite/PostgreSQL17/SILO относится к коду до нового среза. **Новый код: реализован, Windows NOT RUN.** Подтверждение не переносить автоматически на новый SHA. `master` не изменять; GitHub Actions отключены.

## Архитектура и сделанный код

- **PySide6:** `frontend_2/app/api/transfer.py` — потокобезопасный `TransferControl`, отмена активного `HTTPConnection` посредством `socket.shutdown/close`, локальный срок передачи 300 с, коды `TRANSFER_CANCELLED` и `TRANSFER_TIMEOUT`. `assets.py` проверяет отмену при chunk upload/download, сохранение оригинала выполняется во временный sibling `.idm-asset-*.part` с SHA-256/размером и атомарной заменой целевого файла только при полном успехе.
- **PySide6 UI:** `GalleryPage` — отмена активной передачи, защита от поздних callback по identity контроллера, отмена при disconnect/close; `ImageDialog` — отмена скачивания **внутри модального окна**, статус и повторная доступность кнопки.
- **React:** `uploadAssets(..., signal)` и `assetBinary(..., signal)` используют `AbortController`, отдельные отмена POST и GET original в интерфейсе, срок 300 с; Viewer отменяет GET при размонтировании.
- **Критически важно:** отмена клиента прерывает *его* HTTP, но **не гарантирует откат уже подтверждённого POST на сервере**. UI не должен обещать rollback и не повторяет POST автоматически: при отмене/тайм-ауте сверить каталог и дедупликацию.
- **Тесты в коде:** `frontend_2/tests/test_assets_api.py` содержит delayed loopback GET/POST, explicit cancel и socket timeout, отсутствие partial download и сохранность существующего файла. `test_gallery_ui.py` проверяет late callback и модальную кнопку; `frontend/tests/e2e/assets.spec.ts` проверяет UI AbortController с управляемыми перехваченными запросами. **Перехват Playwright не доказывает реальный TCP fault/откат сервера.**

## Статусы

| Направление | Подтверждённое свидетельство | Сейчас |
|---|---|---|
| Предыдущая функциональная Qt gallery E2E на SQLite, PostgreSQL17, SILO | Windows 30.11.2026; финальный трёхпровайдерный PASS на старом коде | HISTORICAL ACCEPTED |
| Предыдущая React gallery E2E на 3 хранилищах | Windows 30.11.2026; реальный Chromium / REST | HISTORICAL ACCEPTED |
| Новый PySide6 socket cancellation/timeout | Код + новые delayed HTTP и Qt тесты | CODE, WINDOWS NOT RUN |
| Новый React POST/GET abort + UI | Код + расширенный Playwright сценарий | CODE, WINDOWS NOT RUN |
| Backend regression | Ранее 310 passed / 22 skipped, до изменений GUI | HISTORICAL PASS |
| Full Stage 3-I и реальные midstream network faults | Нет полного журнала | OPEN |

## Первый обязательный Windows gate — P0

Зафиксировать `git rev-parse HEAD`, чистый `git status --short`, версии Python/Node, результаты и безопасную очистку. Прогноз после добавления четырёх HTTP и одного Qt теста: **9 local HTTP + 5 Qt gallery = 34 desktop PySide6** (вместо 29); **это не измеренный PASS**. React `assets.spec.ts` по-прежнему один тест, но с новыми действиями Cancel.

```powershell
git switch stage3
git pull --ff-only origin stage3
git status --short
git rev-parse HEAD

.\.venv\Scripts\python.exe -m pytest frontend_2\tests\test_assets_api.py frontend_2\tests\test_gallery_ui.py -v
if ($LASTEXITCODE -ne 0) { throw "Cancellation unit/Qt tests FAIL" }

.\scripts\test_stage3_qt.cmd
if ($LASTEXITCODE -ne 0) { throw "PySide6 regression FAIL" }

docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0) { throw "Docker Engine unavailable" }

.\scripts\test_stage3_qt_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw "Qt three-provider E2E FAIL" }

.\scripts\test_stage3_react_three_providers.cmd
if ($LASTEXITCODE -ne 0) { throw "React three-provider E2E FAIL" }

.\scripts\test_backend.cmd
if ($LASTEXITCODE -ne 0) { throw "Backend regression FAIL" }
```

Отчёт: **ACTUAL PASS/FAIL/SKIP**, SHA, duration и конкретный отказ; при FAIL добавить регрессионный тест и исправление до повторной приёмки. Тесты работают только с одноразовыми SQLite/PG17/SILO/loopback, не стирать реальные Docker volume, DB или S3 bucket.

## Дальнейшая работа / открытые acceptance gates

| Приоритет | Работа | DoD | Статус |
|---|---|---|---|
| P0 | Реальный midstream TCP fault/cancel GET и POST | Изолированный streaming proxy + backend; часть реального 128 МиБ body, прерывание, завершение workers, cleanup `.part`, прежний destination не повреждён | OPEN |
| P0 | Серверная семантика cancel перед/после commit | Нет видимого неполного Asset; после уже совершившегося commit повторный GET видит ровно 1 запись/link, правильный SHA; без автоматического retry POST | OPEN |
| P0 | HTTP deadline/timeout и восстановление соединения | stalled/partial body, различение cancel/timeout/error; React и Qt не зависают, повторная передача после recovery возможна | PARTIAL CODE / LIVE OPEN |
| P1 | SILO/S3 сеть/intent/recovery | PUT/GET disruption, restart/replay, S3 key audit, rollback/fail-closed, single writer | OPEN |
| P1 | PostgreSQL17 SQL concurrency/security | parallel dedup/link, rollback/conflict, auth, statement budget | OPEN |
| P1 | Параллельные 128 МиБ + ресурсные метрики | SQLite/PG17/SILO: concurrent GET/POST, SHA, +1B 413 no phantom, RSS/CPU/temp disk/fd/latency, 4 vCPU/8 GiB/SSD | OPEN |
| P0 final | Consolidated Stage 3-I Windows | FR/NFR parity, 1000 Asset, p95, React/Qt ×3, cleanup, full logs and SHA | OPEN |

## Правила синхронизации документации

После каждого прогона обновлять `README.md`, `docs/acceptance.md`, `docs/stage3_implementation_plan.md`, `docs/roadmap.md`, `docs/testing_guide.md`, `docs/frontend_2.md`, `frontend_2/README.md`, `docs/api.md`, `docs/architecture.md`, `docs/course_requirements.md` и этот план. Исторические записи обозначать соответствующим SHA. Закрытые Stage 2.8-A/B, отдельные CI/CD/public/LMS требования не путать со Stage 3; GitHub Actions не запускать.
