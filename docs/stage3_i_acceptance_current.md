# Stage 3-I — актуальная приёмка и незакрытые критерии

Дата: 01.12.2026. PASS привязан к конкретному испытанному Git SHA;
более поздний код не считается принятым без нового Windows-журнала.

## Подтверждённые Windows-проверки

| Этап | SHA | Фактический результат |
| --- | --- | --- |
| **I-2l PySide6 real TCP Cancel** | `7c29c2d415c70ef96843139d6e4033524396a090` | TypeScript PASS; GUI E2E **6/6** (React + PySide6 × SQLite/PG17/SILO); **390 passed / 22 skipped**, exit 0. Три строки `[STAGE3-I QT TCP]`: реальный GET body stall, Qt Cancel, целый destination, 0 временных .part, освобождение QThread, повторное скачивание оригинала byte-exact |
| **I-2k React SHA verification** | `f00341b90296f512c83c3835c9dc925202dadd0b` | TypeScript PASS; GUI 6/6 E2E; неверные SHA/размер отвергаются, затем оригинальный файл успешно скачивается; backend 389/22, exit 0 |
| **I-2h S3 journal / PG17 race** | `ba564574600aefabf1a7b2c1c9695c2d66b2d85c` | Реальные физические S3 TCP fault 128 МиБ, link/audit/intent-delete/new Asset журнал, восстановление без дублей; PG17 SHA/link/unlink 8 клиентов; backend 385/22 |
| **I-2i target-host preflight** | `f7c823fe9ba82fe50dfd33bfd9415c990bed3aa2` | 4/4 hardware unit PASS; 24 logical CPUs, 136763199488 байт RAM, SSD; hardware preflight корректно FAIL-CLOSED, целевые 4 CPU / 8 ГиБ / SSD **NOT ATTESTED** |

Лог I-2l: `stage3_i_qt_real_tcp_cancel.log`. Сообщение PowerShell
`NativeCommandError` при объединении `stderr` стандартного `unittest`
не являлось ошибкой: тесты завершились `OK`, exit code 0.

## I-2m — Windows acceptance PASS (01.12.2026)

**SHA `01de8f51c21839f448d844b823a4f5e2d3148399`, Windows 11, exit code 0.**
React SQLite (отдельный прогон) **1/1 Playwright PASS**, Chrome Fetch/CDP: **27 686** байт получено до реального `Network.loadingFailed`; затем байт-в-байт корректный повторный GET. На полной GUI-матрице повторно PASS **6/6**: PySide6 SQLite/PostgreSQL17/SILO реальный Qt TCP Cancel + SHA recovery 3/3, React Chromium SQLite/PostgreSQL17/SILO реальный Fetch/CDP TCP Cancel 3/3. Реальные тела, зафиксированные CDP/браузером: SQLite Fetch **26 186** (CDP 27 686); PG17 Fetch **26 186** (CDP 26 186); SILO Fetch **27 686** (CDP 29 186) байт. Все три Chrome сессии зарегистрировали `Network.loadingFailed`, отсутствие раннего `loadingFinished` и восстановление оригинала после Cancel. TypeScript PASS, Docker Linux Engine PASS, React safety 5/5, runner 10/10, Qt unit 10/10, PySide6 local 48/48; backend **391 passed / 22 skipped in 22.18 s**, exit 0.

**I-2m CLOSED** на испытанном Windows-хосте. Два предыдущих I-2m FAIL на `480aae5` (старый UI search filter) и `fed91bc` (недостаточная CDP-телеметрия) сохранены в истории и заменены подтверждённым PASS только для SHA `01de8f5`. Сообщение PowerShell `NativeCommandError` в начале вывода unittest — stderr процесса, не отказ; окончательный exit 0.

**Remaining Stage 3:** реальный network in-flight POST Cancel из React UI с reconciliation результата и целевая ресурсная аттестация 4 vCPU / 8 ГиБ / SSD (с ресурсными метриками всей системы); финальная приёмка после последних изменений. `master` не трогать; GitHub Actions не запускать.

## Архив I-2m — вторая Windows-проверка FAIL (в дальнейшем исправлено)

**Windows SHA `fed91bc85f0f6001ccf615fcc2fd2e92b1ae66a2`:** 01.12.2026, TypeScript PASS, PySide6/Qt GUI E2E **3/3 PASS**, Qt TCP cancel+recovery PASS на SQLite, PG17 и S3, Qt unit **10/10**, React safety unit **5/5** и runner unit **10/10**. Новый React E2E на **SQLite** дошёл до CDP-проверки физического GET, однако завершился **FAIL** через 30 секунд: `Live Chromium download did not receive partial TCP body`, `assets.spec.ts:349`. Итого **exit 1**; React PostgreSQL/S3 и полная backend-регрессия **не выполнялись**. Это не свидетельствует ни о правильной отмене HTTP, ни о дефекте самого backend: CDP `Network.dataReceived` не обеспечил требуемое измерение. Последний успешный полный backend-прогон остаётся **390 passed / 22 skipped** на `7c29c2d415c70ef96843139d6e4033524396a090`.

**Следующий код — WINDOWS NOT RUN:** добавлено независимое наблюдение **реальных полученных браузером Fetch-байтов** посредством `Response.clone().body.getReader()`, при сохранении неизменного оригинального Response для React SHA verifier, без `page.route` и фальшивого ответа. Для доказательства физической отмены по-прежнему строго требуются CDP request ID и `Network.loadingFailed`, отсутствие `loadingFinished`, частичное полученное тело и последующее байт-в-байт успешное скачивание. Если данные не поступят, ошибка теперь содержит `trackedRequest`, `cdpBytes`, `appFetch.requests/headers/bytes/readErrors` и UI error (без credentials). Усилен регрессионный unit guard. **Ожидается** 6/6 GUI E2E и backend **391 passed, 22 skipped** — это прогноз, не измерено. Принятый I-2l Qt TCP и S3 journal не переоткрываются. NFR target 4 vCPU / 8 ГиБ / SSD всё ещё OPEN.

## I-2m — Windows FAIL, corrected scenario not yet verified

**I-2m Windows FAIL 01.12.2026, SHA `480aae59b1689442c7566f4c433dab6aaafb26cf`:** TypeScript PASS, Qt 3/3 PASS, 10 Qt runner units PASS, 5 React provider units PASS; React SQLite Playwright FAILED at `assets.spec.ts:259` because prior search `q=ui-image-*.png` remained applied and hid `real-tcp-cancel-*.png`. React PostgreSQL/SILO and backend regression were NOT RUN; exit code 1. Trailing PowerShell text `STAGE 3-I REACT TCP VERIFICATION PASSED` is NOT evidence of PASS: it was manually printed after `throw`. **Correction committed, Windows NOT RUN**: clear React filename search before second upload; check provider has 2 Assets and gallery shows 2 tiles; protect precondition with existing unit test. 6/6 GUI E2E, 391/22 backend, exit 0 remain forecasts, not measurements. Target NFR 4 CPU/8 GiB/SSD OPEN.

### Исправление перед повторной приёмкой

E2E сбрасывает активный поисковый фильтр `q` до загрузки второго PNG, проверяет HTTP-метаданные и ровно 2 Asset в проекте, затем ожидает 2 React-плитки. Так сбой сохранения данных отделяется от сбоя фильтра/рендеринга. Проверка CDP `Network.dataReceived`, пользовательской кнопки `Отменить скачивание`, `Network.loadingFailed` и повторного SHA-сверенного скачивания по-прежнему обязательна. Положительные результаты для физического GET в React не заявлять до Windows-лога.

## Ранее запланированный сценарий I-2m (исправленный; Windows NOT RUN)

`frontend/tests/e2e/assets.spec.ts` теперь проверяет *физическую* сетевую
отмену скачивания через React UI. Тест создаёт детерминированный действительный
несжимаемый PNG около 0,75 МиБ и загружает его в изолированный backend.
После загрузки для просмотра включается Chromium CDP
`Network.emulateNetworkConditions`: реальное ограничение GET до
32 КиБ/с, без `page.route` или подмены ответа. CDP подтверждает
`Network.dataReceived` ≥16 КиБ и отсутствие `loadingFinished`, а
после нажатия **«Отменить скачивание»** требует
`Network.loadingFailed` до истечения 10 с.
После снятия ограничения новый GET к настоящему backend должен завершиться
байт-в-байт корректным PNG; React SHA-256 verifier остаётся активным.
Все три провайдера тестируются тем же Playwright spec.
Добавлен 1 unit guard на наличие физического CDP-сценария.
Разделены **реальный сетевой тест** и старые UI-моки `page.route`,
которые остаются для проверки AbortController wiring.

**Ни Windows Chromium, ни 391/22 пока не запускались** на новом коде.
Проверить `scripts/test_stage3_i_gui_matrix.cmd`. Ожидается
5 React-provider safety unit (вместо 4), GUI 6/6, backend
**391 passed / 22 skipped** (прогноз), exit 0. В логе должны быть три
строки `[STAGE3-I REACT TCP]` с `physical browser Cancel and
byte-exact recovery PASS`, каждая от отдельного провайдера.

## Открытые задачи

1. **P0:** I-2m Windows E2E на SQLite/PG17/SILO, SHA и CDP transport-fault;
   зафиксировать exit code, точный SHA и cleanup.
2. **P0 — NFR-05:** испытать полные parallel 2×128 МиБ на отдельном
   4 vCPU/8 ГиБ/SSD хосте с пиками всей системы (uvicorn, Docker, provider,
   DB, OS, disk I/O), без ложного PASS на текущем 24-CPU хосте.
3. **P1:** при необходимости подтвердить физическую отмену **upload** в
   React UI в середине request body, а также серверную post-commit
   reconciliation. Сейчас для React физический сценарий покрывает GET,
   а исходный route mock — только клиентскую логику POST.
4. **P1:** итоговая комплексная приёмка Stage 3 с накопленными
   SHA-протоколами и закрытием только подтверждённых пунктов.

Полностью принятые S3 journal, PostgreSQL SHA race, Qt TCP Cancel,
React SHA и шесть GUI E2E не возвращать в backlog. Ветку `stage3`
не сливать в `master` до финального acceptance. GitHub Actions отключены.
