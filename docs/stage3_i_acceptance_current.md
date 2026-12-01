# Stage 3-I — актуальная матрица приёмки и незакрытые критерии

Дата проверки: 01.12.2026. Исторические этапные отчёты сохраняются в прежних
файлах; актуальные статусы приведены только здесь. Все результаты привязаны
к конкретному Git SHA, а не автоматически переносятся на более поздние коммиты.

## Фактически принято (Windows-хост)

| Подсистема | Проверка и объём | SHA | Статус |
| --- | --- | --- | --- |
| Backend | Полная регрессия: **389 passed, 22 skipped** | `1999231448ba17b8c516ef1f0de4c379d9af765d` | PASS |
| PySide6 | Реальный MainWindow/gallery по SQLite, PostgreSQL17, SILO/S3; 3 E2E; unit 9, локальные GUI/HTTP 23+5+48 | `1999231448ba17b8c516ef1f0de4c379d9af765d` | PASS |
| React/Chromium | Настоящий браузер через Vite proxy: SQLite, PostgreSQL17, SILO/S3; 3 E2E по 1 Playwright-тесту, 4+10 unit guards | `1999231448ba17b8c516ef1f0de4c379d9af765d` | PASS |
| S3 Asset durable journal | Физические TCP PUT/GET 128 МиБ, link/audit/intent-delete/new-Asset metadata, restart/replay, SHA и отсутствие дубликатов | `ba564574600aefabf1a7b2c1c9695c2d66b2d85c` | PASS |
| PostgreSQL17 | 8 конкурирующих клиентов, SHA дедупликация, link/unlink/relink, точные SQL/audit-счётчики | `ba564574600aefabf1a7b2c1c9695c2d66b2d85c` | PASS |
| Ресурсный host preflight | 4 unit PASS, SSD определён; проверенный хост 24 logical CPU и 136763199488 байт RAM (около 127,37 GiB) | `f7c823fe9ba82fe50dfd33bfd9415c990bed3aa2` | Correct FAIL-CLOSED for target |

Лог GUI: `stage3_i_gui_six_provider_matrix.log` на `1999231`.
Общий скрипт: `scripts/test_stage3_i_gui_matrix.cmd`; exit code 0.
`NativeCommandError` в PowerShell возник при `2>&1` stderr стандартного
`unittest`, но тесты и итоговый CMD завершились успешно.

GUI PASS означает **проверенный цикл галереи**, а не полный набор всех будущих
операций dataset management. В Playwright контролируемая отмена браузерных
запросов использует `page.route`; не приравнивать её к реальному сетевому
обрыву между клиентом и backend.

## Новый код — ожидает Windows-приёмку

**I-2k:** React перед выдачей Blob как оригинального скачивания проверяет
точный `byte_size` и локально вычисленный WebCrypto SHA-256 с учётом
`AbortSignal` после digest. Браузерный E2E отвергает подменённые ответы
HTTP 200 с тем же размером / неправильным SHA и с неправильным размером,
после чего вновь скачивает реальные исходные байты с изолированного backend.
Негативные ответы — намеренная тестовая подмена, не доказательство порчи
самого PostgreSQL/S3; положительные E2E используют реальные провайдеры.
Ожидается прежняя backend-регрессия **389 passed / 22 skipped**, но новая
фронтенд-проверка пока не проводилась.

Проверка в Windows:
```powershell
.\scripts\test_stage3_i_gui_matrix.cmd
```
Нужны 6/6 E2E, 389/22 и exit 0. Никаких PASSED-меток для I-2k до лога.

## Только незавершённые задачи

1. **P0 — I-2k Windows acceptance:** выполнить новый GUI-gate с
   SHA/размер/восстановление на SQLite/PG17/SILO, сохранить лог и commit SHA.
2. **P0 — целевой NFR-05:** выделенный хост 4 логических CPU / 8 GiB / SSD
   (или отдельная явно документированная эквивалентная конфигурация)
   плюс нагрузка 2×128 МиБ и метрики *всей системы*, а не только uvicorn;
   `test_stage3_i_target_profile.cmd --full` на текущем 24-CPU хосте
   намеренно блокируется, не считать это провалом приложения.
3. **P1 — реальные GUI transport faults:** повторить отмену/обрыв в
   пользовательских React/PySide6 потоках на живом backend, включая
   временные файлы, повторное подключение и проверку SHA; отдельно от
   существующих проверок `scripts/test_stage3_tcp_abort_three_providers.cmd`.
4. **P1 — финальная консолидированная приёмка:** после новых изменений
   пройти соответствующие регрессионные/GUI/NFR-suites и зафиксировать
   окончательные версии, cleanup, измерения и явные исключения.

Завершённые проверки SHA/link/unlink, многопозиционного S3 journal и
шести GUI-прогонов **не являются открытыми задачами**. Ветку `stage3`
не сливать в `master` до итоговой приёмки. GitHub Actions отключены.
