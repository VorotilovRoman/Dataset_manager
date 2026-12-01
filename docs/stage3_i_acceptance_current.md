# Stage 3-I — текущая приёмка и только открытые проверки

Дата актуализации: 01.12.2026. Git SHA каждого PASS фиксирует **именно испытанный
код**. Новые коммиты не получают статус PASS автоматически.

## Принято на Windows

| Пакет | Испытанный SHA | Подтверждённый результат |
| --- | --- | --- |
| **I-2m — реальная отмена React GET** | `01de8f51c21839f448d844b823a4f5e2d3148399` | **6/6 GUI E2E PASS** (React/Chromium + PySide6 × SQLite/PG17/SILO); TypeScript PASS, backend **391 passed / 22 skipped**, exit 0. Для каждого React провайдера CDP `Network.loadingFailed` после настоящих байтов HTTP-ответа, исходный файл повторно скачан byte-exact. React SQLite Fetch/CDP 26 186/27 686 байт; PG17 26 186/26 186; SILO 27 686/29 186 |
| **I-2l — реальная отмена PySide6 GET** | `7c29c2d415c70ef96843139d6e4033524396a090` | Qt TCP body stall, пользовательская кнопка Cancel, сохранённый destination, без `.part`, QThread завершён, повторный SHA/byte-exact GET на всех трёх хранилищах; 390/22 |
| **I-2k — React проверка оригинала** | `f00341b90296f512c83c3835c9dc925202dadd0b` | Ошибки SHA-256 и размера блокируют выдачу скачивания; восстановление через реальный backend; 6/6 E2E; 389/22 |
| **I-2h — S3 journal, PG17 concurrency** | `ba564574600aefabf1a7b2c1c9695c2d66b2d85c` | S3 PUT/GET 128 МиБ, физические отказы journal/link/audit/intent-delete/new Asset с replay без дублей, SHA; PostgreSQL 17 SHA/dedup/link/unlink race, 8 клиентов; 385/22 |
| **I-2i — Windows hardware preflight** | `f7c823fe9ba82fe50dfd33bfd9415c990bed3aa2` | 4/4 unit PASS, текущий Windows-хост — 24 logical CPU, 136763199488 байт RAM и SSD. Корректный FAIL-CLOSED для цели 4 CPU/8 GiB/SSD. Нагрузочная аттестация целевого профиля НЕ выполнялась |

Windows-журналы I-2m: `stage3_i_react_fetch_telemetry.log`,
`stage3_i_react_tcp_full_matrix.log`. Предыдущие два FAIL I-2m
(`480aae5` — сохранённый поисковый фильтр; `fed91bc` — недостаточная
CDP-телеметрия) исправлены и перепроверены: подтверждение относится
только к `01de8f5`. Начальное PowerShell `NativeCommandError` для
`unittest` — вывод stderr при `2>&1`; тесты закончились `OK`, exit 0.

## Новый I-2n — Windows NOT RUN

`frontend/tests/e2e/assets.spec.ts` расширен **живым POST upload Cancel**
на SQLite/PG17/SILO. Используется новый детерминированный PNG с другим SHA,
FormData через настоящий браузерный `fetch` и Vite proxy, без
`page.route`/подмены тела. Chromium CDP ограничивает исходящий
трафик до 16 КиБ/с и требует наблюдения `Network.requestWillBeSent`
и `Network.requestWillBeSentExtraInfo` для нужного POST до нажатия
«Отменить загрузку». После нажатия требуется `Network.loadingFailed`,
без `loadingFinished` и `responseReceived`. Затем тест дважды
сверяет каталог: `AbortController` **не гарантирует откат**;
если новая связь всё же создана, метаданные SHA-256 и размер обязаны
совпадать с исходным PNG, без дубликатов. Новый unit guard защищает
проверку от перехода на `page.route`.

**Граница доказательства:** CDP подтверждает реальный POST-запрос,
HTTP-заголовки и сетевой Abort. Сколько байтов POST *получил backend*,
CDP в этом сценарии не измеряет. Строгая доказательная аттестация
физического обрыва *в середине принятых backend байтов* требует отдельного
upstream ingress-телеметрирования. Не обозначать такой пункт PASS по
одним только CDP-событиям.

**I-2n НЕ запускался на Windows.** Ожидаемый backend ориентир:
**392 passed / 22 skipped** (прогноз, новый unit +1).
Ожидается 6/6 GUI E2E; по одному
`[STAGE3-I REACT POST TCP]` на каждый провайдер, включая reconciliation
и итоговый exit 0. Тесты запускаются в disposable SQLite/PG17/SILO,
не в пользовательских хранилищах.

## Только открытые задачи

1. **P0 — I-2n Windows PASS или диагностика FAIL:** новый браузерный
   POST Cancel/reconciliation на SQLite, PG17 и SILO; регрессия Qt/React
   и backend, отсутствие некорректных committed Asset.
2. **P0 — NFR-05 target hardware:** фактические **4 vCPU / 8 GiB / SSD**
   с 2×128 МиБ и пиками CPU/RAM/I/O **всей системы**, включая provider
   и Docker; текущий хост с 24 CPU не соответствует аппаратному профилю.
3. **P1 — дополнительная server-side POST partial-byte telemetry:**
   независимое доказательство количества фактически принятых байтов
   до отмены HTTP, с проверкой cleanup/orphan при неполной передаче.
4. **P1 — итоговая приёмка:** консолидировать полный Stage 3 acceptance
   после последних изменений, включая Stage 1/2 regression, cleanup,
   ограничения NFR и точные SHA коммитов.

Закрытые S3 journal, PG17 race, React/PySide6 GET Cancel, React SHA и
шесть GUI E2E не возвращать в backlog. Изменять только `stage3`:
`master` не трогать, GitHub Actions отключены.
