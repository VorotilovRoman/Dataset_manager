# Stage 3-I — актуальная приёмка и незакрытые критерии

Статус на 01.12.2026. Подтверждённые результаты всегда привязаны к
испытанному SHA; их нельзя переносить на непроверенный новый коммит.

## Фактически подтверждено на Windows

| Направление | SHA | Принятые результаты |
| --- | --- | --- |
| **I-2k — React SHA + GUI** | `f00341b90296f512c83c3835c9dc925202dadd0b` | TypeScript PASS, React/Chromium 3/3 E2E, PySide6 3/3 E2E на SQLite/PG17/SILO; ошибочный SHA и размер блокируют скачивание, корректный оригинал снова скачивается; **389 passed / 22 skipped**, exit 0 |
| **I-2j — общая GUI-матрица** | `1999231448ba17b8c516ef1f0de4c379d9af765d` | Шесть настоящих GUI E2E, дедупликация, ссылки на проекты, навигация, неверный токен; 389/22, exit 0 |
| **S3 journal и PG17** | `ba564574600aefabf1a7b2c1c9695c2d66b2d85c` | Реальные S3 обрывы 128 МиБ, link/audit/intent-delete/new-Asset replay, SHA; PostgreSQL 8-client SHA/link/unlink; 385/22 |
| **I-2i — target host preflight** | `f7c823fe9ba82fe50dfd33bfd9415c990bed3aa2` | 4/4 unit PASS, 24 CPU / 136763199488 байт RAM / SSD, корректный FAIL-CLOSED; целевой workload НЕ ЗАПУЩЕН |

GUI I-2k лог: `stage3_i_react_sha_integrity.log`; итоговое завершение 0.
`NativeCommandError` в PowerShell при `2>&1` вызван stderr стандартных
`unittest`; их результат `OK`, продуктовая проверка не провалена.

## Новый код — I-2l, WINDOWS NOT RUN

В существующий `scripts/run_stage3_qt_gui_case.py` добавлен реальный
TCP-сценарий на всех трёх хранилищах: Qt-кнопка скачивания запускает GET
через изолированный локальный relay настоящего backend. Relay передаёт
первые байты оригинала и блокирует дальнейший HTTP body. Тест дожидается
фактического чтения тела в `TransferControl`, нажимает пользовательскую
кнопку `galleryCancelTransfer` и проверяет остановку QThread, сохранность
исходного destination, отсутствие `.idm-asset-*.part`. После снятия сбоя
та же кнопка снова скачивает точные байты оригинала. Сценарий добавлен в
три реальные провайдерные Qt E2E; один unit guard предотвращает удаление
этой проверки.

**Новый код не запускался на Windows:** прогноз — 10 Qt runner unit
(ранее 9), backend **390 passed / 22 skipped**, UI E2E 6/6. Нужен
фактический журнал `test_stage3_i_gui_matrix.cmd` с тремя строками
`[STAGE3-I QT TCP]` и exit 0.

## Только незавершённые задачи

1. **P0 — I-2l Windows-приёмка:** Qt реальная UI отмена и восстановление
   на SQLite/PG17/SILO; повторный React GUI regression и backend.
2. **P0 — NFR-05:** 4 логических CPU / 8 GiB / SSD на отдельном хосте,
   две одновременные загрузки по 128 МиБ, *все* процессы и provider
   memory/CPU/I/O peaks; текущий 24-CPU компьютер целевым не является.
3. **P1 — React physical in-flight network cancel:** имеющийся браузерный
   `page.route` проверяет AbortController, но не действительный обрыв
   TCP при передаче; `test_stage3_tcp_abort_three_providers.cmd`
   проверяет реальный транспорт вне React UI.
4. **P1 — финальная приёмка:** повторить регрессии после последних
   изменений, проверить cleanup и оформить результаты и ограничения.

Завершённые S3 journal, SQL race, React SHA и шесть GUI E2E не добавлять
обратно в план. GitHub Actions выключены; `master` не трогать.
