## Stage 3-I — Windows acceptance отмены/тайм-аутов и обеих GUI-матриц (30.11.2026, `f859ac94d31d624b14dadeaa67e8f7dae74797d8`)

**Фактический источник:** Windows-журнал `Вставленный текст(20261130-224004).txt`; `git status --short` пуст, `git pull --ff-only origin stage3` без изменений, точный `git rev-parse HEAD` указан выше; Python 3.12.10, pytest 9.2.0, AnyIO 4.16.0 и httpx2 2.16.2.

| Испытание | Фактический результат |
|---|---|
| Новые HTTP отмена/timeout + Qt UI (`pytest test_assets_api.py test_gallery_ui.py`) | **14/14 PASS, 6.51 с** |
| Локальные PySide6 HTTP | **9/9 PASS, 4.954 с** |
| PySide6 Qt gallery/UI | **5/5 PASS, 0.354 с** |
| Весь PySide6 suite | **34/34 PASS, 12.900 с**; повтор в полном Qt script **34/34 PASS, 13.348 с** |
| Qt runner guards | **9/9 PASS, 0.39 с** |
| Нативный Qt MainWindow E2E на изолированных SQLite, PostgreSQL17 и SILO/S3 | **3/3 PASS**, точный маркер `STAGE 3-I PYSIDE6 THREE-PROVIDER LIVE GALLERY E2E PASSED` |
| React runner safety | **4/4 PASS** и **10/10 PASS** |
| Chromium `assets.spec.ts`, SQLite/PG17/SILO-S3 | **1/1 PASS для каждого провайдера**, финальный `STAGE 3-I REACT THREE-PROVIDER ISOLATED BROWSER E2E PASSED` |
| Backend full regression | **310 passed / 22 skipped, 55.77 с** |

**Решение:** локальная клиентская отмена/тайм-ауты и повторная функциональная 3-provider GUI-регрессия на проверенном SHA — **ACCEPTED по имеющейся матрице**. В SQLite Chromium тесте возник временный Windows file lock, подтверждён успешный cleanup со второй попытки; ложного PASS при persistent lock нет.

**Что НЕ принято:** browser controlled-route отмена и PySide6 delayed-loopback доказывают client abort, но **не доказывают** серверную согласованность при реальном обрыве 128 MiB multipart POST, намеренном TCP RST в середине реального GET/PUT, отсутствие невидимых orphan stage objects на SILO и пределы времени/RSS/CPU в 4vCPU/8GiB. Следующие P0 — одноразовый реальный SQLite backend + TCP interruption до/после commit и SHA/reconciliation, затем PG17/SILO с proxy faults. P1 — S3 recovery/intent, SQL races/security и parallel 128 MiB на целевом железе. **Полный Stage 3-I остаётся OPEN.** GitHub Actions выключены по решению владельца, `master` не изменялся.

---

# Stage 3-I — отмена и тайм-ауты бинарных HTTP-передач

**Актуально на 01.12.2026.** Ветка `stage3`; исторический Windows PASS React+PySide6 для SQLite/PostgreSQL17/SILO относится к коду до нового среза. **Новый код подтверждён Windows-логом на SHA `f859ac9`: local + both 3-provider GUI E2E PASS.** Подтверждение не переносить автоматически на новый SHA. `master` не изменять; GitHub Actions отключены.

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
| Новый PySide6 socket cancellation/timeout | Windows 14/14 focused, 34/34 desktop, Qt three-provider 3/3 | **ACCEPTED для локального client abort и функциональной GUI-регрессии** |
| Новый React POST/GET abort + UI | Chromium 1/1 на каждом из SQLite/PG17/SILO (route-stall + gallery) | **ACCEPTED для контролируемого client abort и функциональной GUI-регрессии** |
| Backend regression | 310 passed / 22 skipped на `f859ac9` | **PASS** |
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
