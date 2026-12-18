# Stage 6.5-F.2 — постоянная установка Windows

База: master 463c79dae70b0abf1258477fbb0815cc3b79d46d. Ветка stage6.5-distribution.
GitHub Actions остаются отключёнными; результаты прежних испытаний не переносятся на новые SHA.

## Актуальный рабочий план CD — 18.12.2026

**Статус: IN PROGRESS.** CD-03/04/05/06 recovery + private DACL — diagnostic/evidence PASS на `ca9084dcc82eafbaa654830702248344a5e2fe0e`. CD-02/06/07 exact candidate handoff и протокол независимой приёмки — CODE, новый SHA Windows NOT_RUN. Real remote TLS, SILO role, changed-schema/external update, остальные CD-05 и строгая приёмка открыты.

### 1. Исходная точка

| Показатель | Результат |
|---|---|
| Испытанный исходный код | `ca9084dcc82eafbaa654830702248344a5e2fe0e` |
| Предыдущая версия для обновления | `999d677ca33aeb175a0efb5d23929a07c9d2693a` (evidence PASS) |
| Runner | `ca9084dcc82eafbaa654830702248344a5e2fe0e` (evidence PASS) |
| Локальная Windows QA | 35/35 PASS; 0 FAIL/BLOCKED |
| Node | Диагностический режим; strict historical gate открыт |
| Setup.exe | Build + lifecycle + local artifact evidence PASS |
| Full Windows acceptance | NOT_RUN |
| Публикация и merge | Не разрешены |

Последняя проверенная сборка: QA `CD03-CD05-DACL-NORMALIZED-20261217-170138-480`, 35/35, targeted 45/45, canonical 30/30, offline 5/5, recovery 2/2, DACL 3/3, rollback-after-writes и restricted PG PASS; [подробная запись ниже](#17122026--cd-03040506-dacl-and-recovery-diagnostic-and-evidence-pass).

### 2. Состояние исходных этапов F.2

| Этап | Реализовано / испытано | Остаток |
|---|---|---|
| F.2.1 | DEV/TEST/PROD разделены | Финальная проверка границ окружений |
| F.2.2 | Постоянный state вне версии кода | Выбор отдельного каталога данных, безопасные пути |
| F.2.3 | Production React через FastAPI — PASS | Финальный артефакт |
| F.2.4–5 | Network ZIP, CMD и MINGW64 — PASS | Preflight путей, журнал установки |
| F.2.6 | Bundled runtime / offline wheelhouse — код | Фактическая автономная установка |
| F.2.7 | Backend lifecycle и клиентский smoke — PASS | Reboot, ярлыки, автозапуск, ротация |
| F.2.8 | SQLite, local attach и managed CLI PG17/SILO — diagnostic PASS | Managed Setup/ZIP и representative graph PASS; remote TLS и limited accounts открыты |
| F.2.9 | Одноразовая авторизация и DACL state/backup/recovery — diagnostic PASS | Аудит журналов, ownership и опасные remote profiles |
| F.2.10 | Inno Setup, wizard, build/lifecycle — diagnostic PASS | Сверка EXE, чистая offline Windows, лицензии и подпись |
| F.2.11 | Две версии SQLite, неизменная схема — PASS | Новые миграции, rollback, offline update, PG/SILO |
| F.2.12 | SQLite backup/uninstall/recovery с domain fixture — PASS | Полный граф, отказоустойчивость, внешние хранилища |
| F.2.13 | Portable 17 групп и локальный runner 35/35 PASS на 69a2932 | Новый managed Setup gate и расширение W01–W09 |
| F.2.14 | Отключённые workflow и контракты — код/профильные тесты | Проверка workflow, exact-artifact release gate, публикация по разрешению |
| F.2.15 | Документация и аудит продолжаются | Сверка доказательств, полные инструкции |
| F.2.16 | NOT_RUN | Заключительная приёмка, merge и регрессия master |

### 3. Порядок оставшихся работ

P0 — первоочередные блокеры автономной поставки; P1 — следующие обязательные пакеты до закрытия согласованного объёма CD. Нумерация CD-01–CD-08 задаёт порядок реализации, не заменяя исходные F.2 и W01–W09. Все пакеты ниже открыты; ранее пройденные подфункции являются базой, а не требуют переписывания.

| ID | Приоритет | Пакет | Зависимости | Статус |
|---|---|---|---|---|
| CD-01 | P0 | Toolchain и постоянные пути | — | WINDOWS SMOKE PASS / STRICT GATE OPEN |
| CD-02 | P0 | Интерфейс и автономный Setup.exe | CD-01 | EXPANDED SMOKE + EVIDENCE PASS / OFFLINE OPEN |
| CD-03 | P0 | Настройка SQLite / PostgreSQL 17 / SILO | CD-01, CD-02 | CD-03.3a/b DIAGNOSTIC/EVIDENCE PASS / GRAPH + LOCAL DIAGNOSTICS PASS / RESTRICTED PG PASS / PUBLICATION RECOVERY PASS / REMOTE TLS + SILO ROLE + EARLY RECOVERY OPEN |
| CD-04 | P1 | Обновление, миграции и восстановление | CD-01, CD-03 | CANONICAL PASS / OFFLINE WHEELHOUSE + ROLLBACK PASS / MIGRATION + EXTERNAL UPDATE OPEN |
| CD-05 | P1 | Жизненный цикл и безопасность Windows | CD-01, CD-02 | PRIVATE DACL AUDIT PASS / REMAINING OPEN |
| CD-06 | P1 | Расширенный автоматический gate | CD-01–05 | RECOVERY/EVIDENCE PASS / CANDIDATE CHECK CODE / STRICT OPEN |
| CD-07 | P1 | Выпуск и публикация точных артефактов | CD-06 | EXACT HANDOFF CODE / RELEASE GATE OPEN |
| CD-08 | P1 | Финальная приёмка и документация | CD-06, CD-07 | TODO |

#### CD-01 — Toolchain и постоянные пути (F.2.2, F.2.4–6)

- [x] Закрепить Node.js 24.19.0, согласованную с успешной диагностикой 15.12.2026; CI использует .nvmrc. Добавлен отдельный --previous-node-dir для строгой сборки исторического 24.15.0. Lock и Dockerfile не менялись. CODE; строгий двухверсионный Windows gate ещё NOT_RUN.
- [x] Добавлен ранний preflight длины и допустимости путей в установку и update: консервативный бюджет UTF-16, отказ до распаковки/state, понятная рекомендация короткого пути. CODE; три локальные проверки выделенных функций путей/журнала PASS; полные installer/update gates и реальный Windows прогон нового SHA ещё NOT_RUN.
- [x] Реализован выбор отдельного state root (--data-dir / Setup IDMDATA), format-2 receipt и marker владельца, совместимость format 1, запуск, backup/update, атомарная деактивация. CODE; standalone state gate 6/6 PASS (Linux), фактический Windows gate остаётся открытым.
- [x] Добавлен install-report.json с атомарными записями этапов, статусами, временем, типом ошибки и кодом subprocess без сырых исключений/секретов. Диагностика path preflight доступна в CLI/Setup/update. CODE; проверки pending.
- Gate: строгая сборка на согласованном toolchain, тесты коротких/длинных путей, новая установка с отдельно выбранным data-dir; сохранение пользовательских данных при отказе. W01, W02, W05, W06.

#### CD-02 — Интерфейс и автономный Setup.exe (F.2.6, F.2.10)

- [x] Реализован wizard выбора каталогов, Web-only или Web+Qt, SQLite/PG17/SILO и ярлыков; backend/Web обязательны. Windows Setup lifecycle PASS на f79158bd; отдельная visual/offline приёмка NOT_RUN.
- [x] Собран реальный EXE через Inno Setup из проверенного ZIP, CPython 3.12.16 x64 и полного wheelhouse: setup-build PASS (bf056c36, 16.12.2026).
- [ ] Проверить состав payload, хеши, лицензии, отсутствие рабочих данных и секретов.
- [ ] Испытать именно полученный EXE на чистой Windows 10/11 x64 без системных Python/Node/Git и сети: установка, запуск, сохранение состояния, удаление, recovery.
- Gate: W01–W03, W07–W08; Setup.exe, SHA-256, инвентарь компонентов, лог независимой установки. Подпись EXE — отдельный договор выпуска в CD-07.

#### CD-03 — Хранилища (F.2.8–9)

- [x] Сохранить простой SQLite как профиль по умолчанию; diagnostic PASS на e096d3e.
- [ ] Реализовать и принять настройку новых локальных PostgreSQL 17 и SILO: opt-in CLI с выделенными именованными томами, loopback и ownership — Windows diagnostic/evidence PASS на e096d3e; Setup/ZIP wizard integration PASS на 26a64bc, restricted PostgreSQL и recovery публикации PASS на ca9084d; SILO runtime account и ранние прерывания provisioning открыты.
- [ ] Проверить подключение установленного приложения к подготовленным локальным и удалённым PG17/SILO: disposable installed-provider gate (локальные PG17/SILO) PASS на f79158bd; remote TLS и полный CRUD/import/export ещё открыты.
- [x] Негативные локальные проверки credentials, недоступности и отсутствующей схемы PASS на 69a2932; опасные remote TLS profiles — дальнейший gate. Не создавать и не удалять чужие ресурсы.
- Gate: W04 — реальные installed API/GUI и representative CRUD/import/export на всех трёх профилях, доказательства сохранности внешнего state при отказе/удалении. Compose PASS не заменяет этот gate.

#### CD-04 — Обновление и восстановление (F.2.11–12)

- [ ] Расширить успешно испытанный same-schema SQLite update: проверяемая миграция на копии с новой схемой, сохранение резервной копии, безопасное переключение и отказ без изменения live state.
- [x] Offline same-schema SQLite update из exact wheelhouse; реальный two-version gate PASS на 999d677; clean network-off acceptance открыта.
- [ ] Определить и реализовать backup/update/recovery для PG17/SILO; отделить обновление приложения от изменения данных провайдера.
- [ ] Проверить прерывание update/commit receipt, занятые файлы при удалении, повтор после отказа, восстановление полного image/annotation/dataset graph.
- [x] Реализован receipt-only SQLite rollback с проверкой неизменности, PASS на 999d677; не обещать автоматический откат после записей новой версии без проверки совместимости.
- Gate: W06–W08 — реальные две версии, успешные и аварийные сценарии, инварианты хешей/графа, сохранность исходного state. Если отдельная функция отложена, требуется явно согласованное ограничение MVP, а не фиктивный PASS.

#### CD-05 — Жизненный цикл и безопасность (F.2.7, F.2.9, F.2.12)

- [ ] Проверить reboot и повторный запуск Web/Qt/both, отсутствие второго backend и вмешательства в чужие процессы.
- [ ] Добавить согласованную настройку автозапуска и ротацию журналов.
- [x] DACL отдельного state, backup и verified recovered state, targeted security gate PASS на ca9084d.
- [ ] Проверить реальные ярлыки и ownership, HKCU и отсутствие секретов в логах (ручные сценарии остаются открыты).
- [ ] Проверить удаление через Windows Apps и CMD, busy-file retry; пользовательский state сохраняется по умолчанию.
- Gate: W03, W05, W07 — реальный Windows-прогон и чек-лист ручной проверки; корректное поведение при конфликте.

#### CD-06 — Расширение автоматических проверок (F.2.13–15)

- [ ] Дополнить локальный runner проверками CD-01–05 и обязательными machine-readable доказательствами W01–W09.
- [ ] Проверить новые стадии на изолированных Windows/PG/SILO ресурсах, без рабочих данных; проверять реальные ошибки, тайм-ауты, отказ и безопасную очистку.
- [ ] Сверить существующие JSON/JUnit и SHA артефактов; PASS переносить через resume только в пределах прежнего tested SHA.
- [ ] На согласованном финальном SHA выполнить свежую полную регрессию, Ruff, portable, сборку ZIP/EXE, провайдерные и installed проверки; ручные сценарии фиксировать отдельно.
- Gate: все обязательные сценарии выполнены либо ограничение явно одобрено владельцем; ноль необъяснённых FAIL/BLOCKED/skips. Отчёты и логи привязаны к SHA и хешам артефактов.

#### CD-07 — Release pipeline (F.2.14–15)

- [ ] Согласовать версии и выпуск: ZIP, Setup.exe, SHA-256, manifest, license inventory, Release Notes.
- [ ] Статически проверить отключённые workflow (включая actionlint), обязательность gates и точную передачу артефакта; исключить повторную сборку после испытаний.
- [ ] Подготовить подпись установщика и проверку подписи по согласованной политике; не публиковать неподтверждённый EXE.
- [x] CODE: fail-closed exact candidate handoff, independent manifest digest, шаблон и проверка полноты независимого W01–W09 review. [Протокол](release_candidate_acceptance.md).
- [ ] Реальный release gate с отдельным подтверждением владельца, trusted signing policy и передачей именно испытанных артефактов. Сохранить запрет публикации до разрешения.
- Gate: контролируемый dry-run контракта, отказ при неполном/неуспешном evidence, точное совпадение предназначенных к публикации ZIP/EXE с испытанными. GitHub Actions не активировать без отдельного разрешения.

#### CD-08 — Заключительная приёмка (F.2.15–16, 6.5-G)

- [ ] Согласовать остаточные ограничения MVP; TARGET и distributed S3 multi-writer остаются вне текущего пакета.
- [ ] Актуализировать инструкции установки, обслуживания, обновления, восстановления и troubleshooting, итоговую матрицу и протокол приёмки.
- [ ] Представить результаты владельцу, получить разрешение на merge stage6.5-distribution → master; не выполнять merge автоматически.
- [ ] После слияния выполнить предусмотренную общим планом финальную регрессию master и ручную GUI-приёмку. Возобновление CI/CD и публикация — только после отдельного разрешения владельца.
- Gate: подписанный владельцем объём приёмки, подтверждённый финальный SHA, обязательные тесты и release evidence; статус CD меняется на ACCEPTED только после выполнения условий.

### 4. Правила ведения работ

**Версия перед тестированием (обязательно с 16.12.2026).** Любой handoff с командами тестирования начинается с ожидаемого полного SHA и проверки фактической ветки/HEAD/чистоты checkout; для релизного артефакта проверяются version, source SHA и SHA-256. При несовпадении запуск запрещён. Resume сохраняет source SHA старого прогона; новый runner SHA фиксируется отдельно. PASS не переносится на новый SHA. [Единая инструкция PowerShell/MINGW64](testing_guide.md#обязательная-проверка-версии-перед-тестированием). Разработка и приёмка по крупным связанным пакетам, а не по каждому мелкому коммиту.

Каждый пакет: отдельные коммиты, код + тесты + документация, результат с точным SHA. Не изменять проверенные ZIP задним числом, не очищать пользовательские данные, не ослаблять gates ради PASS. После каждого пакета фиксировать CODE/NOT_RUN, PASS, FAIL или BLOCKED и конкретные оставшиеся проверки. В итоговом отчёте различать автоматизированные, ручные и не запрошенные проверки. Следующий полный runner — после объединённого функционального пакета, на согласованном новом SHA, с --with-offline-upgrade и --require-recovery; для предыдущей версии использовать совместимый ca9084d. Для строгого кандидата exact Node. Диагностический handoff исторического ca9084d возможен из сохранённых QA файлов без новой сборки.

Связанные документы: [общий план 6.5](stage6_5_implementation_plan.md), [матрица W01–W09](distribution_test_matrix.md), [локальный runner](distribution_local_acceptance.md), [Setup.exe](installation_setup_windows.md), [update/rollback](upgrade_and_rollback.md), [uninstall/reinstall](uninstall_and_reinstall.md), [CI/CD](github_actions.md).

---

## История реализации и испытаний

Следующие разделы сохранены как хронологические записи; исторические NOT RUN и незавершённые задачи отражают состояние на дату соответствующего пакета. Текущий статус и порядок работ определяются разделом выше.

## Реализовано в коде, Windows NOT RUN

- 9f9d9bf: стабильный IDM_STATE_ROOT для конфигурации, обслуживания, блокировок и cutover.
- 82aac807: production launcher без Vite/reload, React dist на FastAPI :8000, существующий API сохранён.
- 0344a340: чистая установка проверенного ZIP в постоянный каталог, Python 3.12 x64 и интернет как предпосылки, отдельный .venv, уникальный токен, новая SQLite, smoke, CMD/MINGW64.
- Добавлены профильные тесты конфигурации, статических файлов и установщика. Офлайн тесты с mock не заменяют реальную установку.

## Следующие пакеты

| Пакет | Задача | Gate |
|---|---|---|
| F.2.1–3 | DEV/TEST/PROD, пути, React dist | Код; реальные миграции и параллельные блокировки проверить |
| F.2.4–6 | Установщик, оболочки, runtime | Чистый SQLite ZIP; bootstrap Python, offline wheels, журнал и отдельный каталог данных ещё нужны |
| F.2.7 | Диспетчер жизненного цикла | Один backend, readiness, Web/Qt/both, безопасная остановка, ярлыки, перезагрузка |
| F.2.8–9 | Локальные и внешние PG17/S3, безопасность | Контроль идентичности, явное одобрение миграций, ACL, безопасная локальная авторизация |
| F.2.10 | Setup.exe | Код Inno Setup, offline payload и wheelhouse; Windows build/acceptance NOT RUN |
| F.2.11–12 | Update, backup, uninstall | Две версии, проверка копии, сохранение пользовательских данных, fail-closed rollback |
| F.2.13–14 | Полный distribution gate, CI/CD | Чистая Windows, reboot, fault injection, 3 провайдера, неизменные артефакты |
| F.2.15–16 | Документация и заключительная приёмка | Полная регрессия master после согласования |

Не использовать ранний кандидат для рабочих данных. Обновление, удаление, автоматическая настройка внешних хранилищ и Setup.exe пока не реализованы. Исторический ZIP без новых скриптов не является этим дистрибутивом.

TARGET — после MVP; S3 multi-writer вне MVP; никакого неподтверждённого rollback. Временные каталоги автоматической приёмки сохраняются.


## Профильные проверки (Linux, Python 3.13.5)

На fc532c454638a7ca818454d69ebd212b724164db выполнены две группы:

- pytest: test_production_web.py, test_distribution_state_root.py — 5 PASS, 0 FAIL.
- unittest: test_windows_install_gate.py — 5 PASS, 0 FAIL. Проверка платформы и запуск venv/pip/installed_smoke заменены mock; реальны проверка ZIP, распаковка, структура каталогов и отказ перезаписывать данные.

Все 8 используемых Python-файлов сверены побайтно по Git blob SHA с указанным коммитом. Среда Linux: FastAPI 0.128.2, Starlette 0.50.0, pydantic-settings 2.14.1; не утверждается соответствие всей pinned-среде Windows. Предупреждение Python 3.13: PurePath.is_reserved() устаревает; Windows runtime проекта пока закреплён на 3.12. Полный checkout недоступен из-за DNS github.com. Ruff, сборка нового ZIP, реальный backend с SQLite, Qt, запуск на Windows и полная регрессия NOT RUN. GitHub Actions не запущены.

## F.2.7 — менеджер жизненного цикла (CODE; Windows NOT RUN)

- 4ffcc5aa: backend lifecycle lock, отдельная блокировка команд, уникальная идентичность экземпляра, readiness с X-IDM-Instance, штатная остановка через сигнал-файл экземпляра, отдельные журналы. Нет завершения произвольных PID; порты проверяются до запуска.
- Второй пакет: исключена гонка захвата lock во время старта, остановка в процессе не считается готовностью, добавлен gate test_installed_lifecycle_gate.py. Запуск Web/Qt/both/backend, status и stop через установленные CMD. Запущенные окна клиентов не закрываются автоматически.
- Незавершённое: ярлыки, автозапуск, Windows ACL, ротация журналов, полная проверка на Windows после перезагрузки, автоматическая авторизация. Изоляция секретов в логах требует отдельного аудита.

### Проверки F.2.7

На 6edb4eb9927189aa5ed7d33957dfed6498640bb2 — 7/7 PASS (Linux, Python 3.13.5, Uvicorn 0.48.0, FastAPI 0.128.2). Четыре файла сверены по Git blob SHA. Реальные локальные сокеты, OS locks, запуск и штатная остановка двух последовательных экземпляров Uvicorn с тестовым FastAPI (без рабочей БД), проверка чужого nonce и порта. Полный backend, Windows и Windows COM не проверены. GitHub Actions не запускались.

Добавлена явная команда shortcuts.cmd для создания ярлыков текущего пользователя. Не переписывает чужие ярлыки; реальная Windows-проверка обязательна. Автозапуск и ротация логов остаются задачами F.2.7.

### Повторная проверка после ярлыков

На 495f42ffc656107345181e28f8546a40f29c2532 выполнено `python -m unittest discover -s scripts -p 'test_installed_*gate.py' -v`: 9 PASS, 0 FAIL, 3.536 s (Linux). Все шесть использованных файлов совпали по Git blob SHA: idm_lifecycle.py, managed_server.py, installed_manager.py, installed_shortcuts.py и два gate-теста. Семь lifecycle-тестов повторно прошли, два теста shortcut проверяют отказ при отсутствующем launcher и передачу пути отдельно от команды; subprocess Windows подменён mock. Это не доказательство создания или запуска .lnk на Windows. В этой сессии не повторялись ранее пройденные 10 тестов установщика/конфигурации/React, не выполнялись обновлённый test_windows_install_gate.py, реальный ZIP, полный Ruff или backend regression. Следующие задачи: реальная Windows-приёмка F.2.7, безопасная настройка профилей PG/S3 и локальная авторизация; далее update/backup/uninstall. Actions остаются отключены.

## F.2.8–9 — подключение существующих хранилищ и локальная авторизация

- ca167cd5: профили JSON PostgreSQL 17 и S3/SILO, проверка существующей схемы без запуска lifespan и без записей; запрет автоинициализации. Подключение к локальному уже запущенному серверу или удалённому TLS endpoint. Требуется подтверждение исключительного доступа; нормальный запуск может восстанавливать журналы. Новый PostgreSQL/S3 и Docker provisioning остаются незавершёнными.
- 5d5e9174: одноразовый билет 60 секунд, привязка к экземпляру, только loopback/точный Origin/Host, без API-токена в URL, хранение только хеша билета в защищённой папке, React и PySide6 обмен. Установка ограничивает ACL нового state до записи секретов. Билет браузера кратковременно присутствует во fragment, Qt получает его через окружение; это не долгосрочный API_TOKEN. Доступ пользователя к своей машине остаётся границей доверия.
- Добавлены offline gate-проверки профилей и обмена; ещё нужны реальные PG17/SILO, Windows ACL/Qt, browser build/E2E, аудит логов и обработка обновления. GitHub Actions не запускаются.

### Проверки F.2.8–9 (Linux, Python 3.13.5)

На 1f7a139bf976ec8f873553f01948a4c3173a780b выполнен локальный `python -m unittest discover -s scripts -p test_installed_security_gate.py -v`: **10 PASS, 0 FAIL**, 0.090 s. Четыре файла (installed_profiles.py, idm_launch_ticket.py, app/local_launch.py, test_installed_security_gate.py) сверены по Git blob SHA; вспомогательный idm_lifecycle.py воспроизведён локально из опубликованного текста, но его blob SHA не совпал, поэтому это частичная проверка, не полный checkout. Испытаны JSON и TLS-ограничения профилей, корректное декодирование DSN и dotenv, реальная файловая атомарность погашения, конкурентные запросы, истечение срока, привязка к экземпляру, отклонение чужих Host/Origin/peer и некорректных тел ASGI. Провайдерные проверки подключения, ACL, браузерная сборка/E2E, PySide6, обновлённые тесты установщика, полная регрессия и Ruff NOT RUN. PostgreSQL и S3 не подключались, рабочие данные не затрагивались. GitHub Actions не запускались.

## F.2.10 — Setup.exe

- a0d1332b: сборщик автономного payload, проверка SHA-256 переносимого CPython и ZIP, копирование base interpreter в постоянную версию до venv; offline pip с --no-index. Общий установочный core для CMD/MINGW64 и Setup.
- 9392f9f3: Inno Setup с выбором каталога, JSON профиля, подтверждением исключительного доступа и опциональными ярлыками. Общий core запускается на Preparing to Install, ошибка не считается успешной установкой. Инвентаризация лицензий, checksum EXE, 7 offline payload-тестов.
- На 9392f9f32526e38f1b2d9aabbc2171478837fbde выполнено `python -m unittest discover -s scripts -p test_setup_bundle_gate.py -v`: 7 PASS, 0 FAIL (Linux Python 3.13.5, 0.023 s). Три новых файла setup_bundle.py, build_windows_setup.py, test_setup_bundle_gate.py побайтно совпали по Git blob SHA; audit_git_history.py также совпал. Импортировались прежние локальные версии install_windows.py и release_idm.py (не совпадают с текущими); их функции сборки/установки не вызывались тестом. Испытана фактическая проверка хешей, имитация payload, безопасная распаковка tar и отказ при повреждении. Предупреждение PurePath.is_reserved() на Python 3.13 остаётся. Ни Windows, ни компиляция Inno, ни реальные wheel/CPython, ни полный backend не проверены.
- Добавлены два теста offline-ветки install_windows.py; результаты отдельно. Сборка и инструкции: [installation_setup_windows.md](installation_setup_windows.md).
- Не реализованы отдельный выбор компонентов и data-dir, регистрация в Windows/безопасное удаление, подпись EXE, создание новых PostgreSQL/SILO. Готовый Setup.exe ещё не выпущен.

### Повторная проверка F.2.10

На 5252040e2facd2aa15af4fdaed98c52cfffbc54a выполнены обе группы `test_setup_bundle_gate.py` и `test_windows_install_gate.py` одним локальным unittest-прогоном: **14 PASS, 0 FAIL**, 0.051 s, Linux Python 3.13.5. Все девять задействованных Python-файлов совпали с Git blob SHA: setup_bundle.py, build_windows_setup.py, test_setup_bundle_gate.py, install_windows.py, release_idm.py, audit_git_history.py, installed_profiles.py, installed_permissions.py, test_windows_install_gate.py. Два новых теста проверили копирование fixture runtime в постоянную версию, формирование venv от этого пути, параметры --no-index/--only-binary, receipt runtime=bundled и отказ неполного payload до создания каталога. Вызовы проверки Windows и venv/pip/smoke подменены mock; архивы, файловые операции и POSIX ACL mode реальны. Это не запуск Windows runtime, не компиляция Inno Setup и не подтверждение офлайн установки на ПК. Предупреждения PurePath.is_reserved() относятся к Python 3.13; полный Ruff, GUI, реальные зависимости и полный checkout NOT RUN. GitHub Actions не запускались.

## F.2.11–12 — первый пакет backup/update

- a0f05f07: стабильный dispatcher, backup.cmd и update.cmd. SQLite backup API, проверка целостности и FK, сохранение копии конфигурации, проверка кандидата на копии базы, атомарный указатель installation.json. Изменение файлов миграций запрещено, рабочая база не заменяется. Старые установки без dispatcher не обновляются этим механизмом.
- Добавлены 8 регрессионных тестов SQLite, отказов и публикации указателя. См. [upgrade_and_rollback.md](upgrade_and_rollback.md). Windows NOT RUN. Обновление требует сети для зависимостей; автоматический rollback, новая схема, удаление и внешние провайдеры остаются незавершёнными.

### Первые испытания update/backup

На 35a52d3374594df6bd54260cee7ce34e9aa00d9d: 8/8 PASS, 0 FAIL, 0.089 s (Linux Python 3.13.5). Все 10 задействованных Python-файлов сверены по Git blob SHA. Реальные SQLite WAL snapshot, проверка хешей, отказ неверной ревизии и cutover, инвентарь миграций, сохранение active receipt при отказах, атомарное переключение и неизменность live DB. Подготовка candidate и вызов startup заменены mock. Реальное обновление Windows не выполнено.

Добавлены standalone SQLite snapshot (journal_mode=DELETE), проверка резервной копии и restore_copy.cmd — извлечение в новый каталог без замены live DB. Усилена проверка .env. Отдельный gate расширен до 12 сценариев; фактические результаты следующего прогона фиксируются отдельно.

### Повторные испытания backup/recovery/update

На c9cf43ae018d4bf34d37982ab7b0f6bdb86e8a52 выполнено `python -m unittest discover -s scripts -p test_installed_upgrade_gate.py -v`: 12 PASS, 0 FAIL, 0.131 s (Linux Python 3.13.5). Все 10 файлов, задействованных в тесте, совпали по Git blob SHA: installed_maintenance.py, installed_sqlite_backup.py, installed_dispatch.py, test_installed_upgrade_gate.py, install_windows.py, release_idm.py, installed_profiles.py, installed_permissions.py, audit_git_history.py, idm_lifecycle.py. Проверены фактические SQLite snapshot с WAL, самостоятельный snapshot без sidecars, резервная копия и её проверенное извлечение, повреждение и неоднозначная конфигурация, неизменность live DB/.env и старого receipt при отказах. Подготовка candidate, вызов venv/pip/ASGI smoke в тесте обновления имитированы. Не выполнялись Windows, реальный переход между двумя release, миграции, полный backend, повторный тест изменённого установщика, Ruff и полный checkout. Не выполнены деинсталляция, восстановление непосредственно в действующую установку, PG/S3 upgrade и автоматический rollback после использования новой версии. GitHub Actions не запускались.

## F.2.12 — деинсталляция и повторная установка

- ae3462a9: атомарная деактивация, внешний Windows cleanup версии после завершения Python, регистрация HKCU и сохранение state. Удаление кода не удаляет внешнее хранилище. Старые launchers и неизвестные root-файлы остаются, удаление данных не предлагается.
- ebec56f4: восстановление проверенной SQLite-копии в новый каталог через --recover-from (CMD/MINGW64/Setup), новый API_TOKEN, запрет замены существующего state, проверка активной версии при managed backend startup.
- Добавлен gate из 6 сценариев деактивации и 2 сценариев recovery installer, усилены проверки cleanup/registry, создана [инструкция](uninstall_and_reinstall.md). Реальная Windows/COM/HKCU/PowerShell очистка и полная повторная установка NOT RUN. Регистрация экспериментальная и не должна быть основанием считать Windows-приёмку завершённой.

### Деактивация: локальная проверка

6/6 PASS, Linux Python 3.13.5, 0.010 s. Проверены атомарное отключение dispatcher и сохранение state/неизвестных root-файлов, занятые lifecycle/maintenance lock, занятый реальный сокет, чужая identity, существующий marker, отказ os.replace (mock). Четыре задействованных файла совпали по Git blob SHA: installed_uninstall.py, test_installed_uninstall_gate.py, installed_dispatch.py, idm_lifecycle.py. Тесты Windows cleanup и registry не выполнены; два новых installer recovery сценария добавлены, но пока NOT RUN.

## F.2.13 — общий portable distribution runner

Добавлены scripts/run_distribution_full.py, test_distribution_full.sh/.cmd и test_distribution_runner_gate.py. Отдельные группы с timeout, logs и summary.json, повтор только неуспешных по идентичному чистому checkout/interpreter. Реальная Windows acceptance всегда отдельно NOT_RUN: runner не запускает GitHub Actions, ISCC, внешние провайдеры или полный backend regression. Это первый объединённый runner, а не окончательная полная приёмка. Сам runner и весь набор ещё не пройдены на актуальном HEAD.

### Повторная проверка F.2.12–13

На 9f5057a9009152a325d20c0132c08aa8af0830ff подтверждены Git blob SHA всех 14 Python-файлов, задействованных в трёх локальных группах. Linux Python 3.13.5:

- test_installed_uninstall_gate.py: 6 PASS / 0 FAIL (0.010 s).
- test_windows_install_gate.py: 9 PASS / 0 FAIL (0.070 s), в том числе два новых сценария recovery: копирование реальной SQLite с неизменным SHA, новый токен, повреждённый backup отклоняется до создания root. Проверка Windows и вызовы venv/pip/smoke имитированы; HKCU registration в Linux не выполняется.
- test_distribution_runner_gate.py: 5 PASS / 0 FAIL (2.908 s). Реальные subprocess, тайм-аут, лог, отказ пустого unittest discovery (Python 3.13 exit 5 и смоделированный legacy exit 0), повтор только неуспешных и отчёт. Сам полный runner использован с mock группами; полный portable run NOT RUN. Сначала тест пустого discovery ошибочно ожидал код 0 в Python 3.13; исправлен в 9f5057a9 и повторно пройден.

Итого 20/20 профильных тестов текущего пакета; не путать с полным регрессионным прогоном. Реальные Windows cleanup, HKCU, ISCC, полный reinstall/CRUD и перезагрузка NOT RUN. Полный Ruff и CI/CD интеграция ещё не завершены. Actions не запускались. Повторная установка только в новый каталог из verified backup; старый state не удаляется. При update код пытается обновить DisplayVersion в HKCU (Windows NOT RUN).

## F.2.14 — интеграция CI/CD (CODE; Actions NOT RUN)

- 470d8aaa: расширение отключённого stage1.yml.disabled, opt-in Windows build/install, обязательность запрошенных jobs, полный состав Windows ZIP в REQUIRED, запрет публикации до F.2.16.
- 8fccdac3: сценарий установки точного EXE на disposable Windows, проверка permanent runtime, HTTP, backup, uninstall/recovery и сохранение данных; portable gate контроля артефакта и workflow.
- Дополнены проверка сохранённого домена, корректная запись GITHUB_OUTPUT PowerShell UTF-8, выполнение настоящего required Python блока в тестах, portable runner теперь 10 групп. См. github_actions.md и distribution_test_matrix.md. Полная Windows приёмка, безопасная публикация точного EXE и запуск workflow остаются NOT RUN.

### Проверка F.2.14

На 09bc1050c9667c373ea26a365596041fb2b4b270: `python -m unittest discover -s scripts -p test_distribution_ci_gate.py -v` — 4 PASS, 0 FAIL (Linux Python 3.13.5, 27.014 s). 37 комбинаций реально выполнили извлечённый Python блок required из workflow: обычный/расширенный/Windows CI, failed/missing/unexpected jobs, отказ неожиданного skip. Проверены EXE fixture checksum/sidecar и статический контракт передачи артефакта/блокировка release. PyYAML BaseLoader разобрал весь stage1.yml.disabled, граф 11 jobs ацикличен, все needs существуют. Все пять используемых файлов совпали с Git blob SHA (stage1.yml.disabled, test_distribution_ci_gate.py, test_windows_distribution.py, installed_dispatch.py, installed_sqlite_backup.py). Проверка дерева: 39 обязательных путей ZIP, 4 генерируются при сборке, отсутствующих tracked paths нет. Это не actionlint, не выполнение PowerShell, не сборка ZIP или EXE, не Windows smoke и не полный runner. Полный checkout заблокирован DNS, Ruff не установлен в локальной среде. Actions и публикация не запускались. Следующий пакет F.2.15: общий аудит исходников, согласование документации с фактическим состоянием, подготовка точной Windows-приёмки и устранение найденных дефектов.

## Локальная автоматизированная приёмка изменений

- 008e6594: scripts/test_distribution_local.sh/.cmd, изолированные worktree текущего и предыдущего коммитов, новая venv, Ruff и регрессия, два ZIP, реальный SQLite lifecycle/update/recovery.
- 58dfef13: production Chromium ticket/replay и Qt offscreen, реальная регистрация HKCU, опциональные Compose и Setup.exe. Новый runner не изменяет рабочую базу и не запускает Actions.
- Добавлены тесты самого runner, обязательная проверка JUnit и изоляция HKCU в fixture unit-тестах. Portable runner теперь 11 групп. Инструкция: [distribution_local_acceptance.md](distribution_local_acceptance.md). Реальные Windows/Node/ISCC/Docker проверки ещё NOT RUN. Незапрошенные шаги не засчитываются как полная приёмка.

### Продолжение локального QA и Node toolchain

- Добавлен --resume для завершённого отчёта с подготовленным окружением и PASS portable regression, в том числе прежнего формата. Сохраняется точный tested commit и отдельно runner_commit. Проверка worktree, Python executable/version/packages, исходных логов, exclusive workspace lock. Новый отчёт и retry artifacts отдельно, без удаления старых данных. При смене Node/npm инвалидируются зависимые стадии; Setup при запросе повторяется.
- Добавлен --allow-newer-node (диагностический, стабильный Node той же major и не ниже pinned). .nvmrc и npm lock не изменены. Для официальной поставки по-прежнему точный Node pin. Windows resume реального прогона ещё NOT RUN. Добавлены тесты политики Node, старого формата отчёта, reuse, зависимостей и блокировки.

Проверка 9072f417: локальный unittest test_local_distribution_gate.py — 9 PASS, 0 FAIL (4.344 s, Linux). local_distribution_resume.py и test_local_distribution_gate.py побайтно совпали с Git blob SHA 475a68bf653c11d678a853b80bd4c9ca7f9d8f59 и 61d67da93739a1298e1536a55152b946912e3a68; run_local_distribution.py восстановлен локально только до run(), поэтому проверен класс Gate и вспомогательные функции, не весь файл/CLI. Проверены реальный subprocess, timeout, старый формат отчёта, политика Node, зависимые шаги и файловая блокировка. Реальный Windows resume, проверка прежнего venv/worktree целиком, полный Ruff и регрессия не запускались. GitHub Actions не запускались.

### Windows regression, 2026-12-15 (user logs)

Первый полный run исходника 11c8ae2c: 15 PASS, 2 FAIL node version, 15 BLOCKED. Resume runner b2a88f5: обе React сборки на Node 24.19.0 и npm 11.17.0 PASS, ZIP/повтор/verify PASS, Compose SQLite/PostgreSQL/S3 и upstream MinIO PASS. 30 PASS, 2 FAIL, 0 BLOCKED, Setup NOT_REQUESTED. Два FAIL на распаковке PySide6 при установке (262 и 265 UTF-16 units for observed BMP paths), pip Errno 2 и предупреждение Windows long paths; ещё ни одной внутренней lifecycle/client проверки не выполнено. Исправлен управляющий runner: реальные тестовые установки в новых коротких отдельных каталогах, JSON evidence копируется к отчёту, предыдущие каталоги остаются. Tested source, ZIP и lock-файлы не изменяются при resume; Node 24.19.0 диагностическая совместимость подтверждена для сборки, не финальный pinned release gate. Повтор Windows smoke ещё NOT RUN; Windows path policy не изменялась.

Проверка исправления f29711ae: Linux Python 3.13, 11/11 PASS (6.519 s), включая 2 новых теста короткого пути, уникальных каталогов, отсутствия удаления тестовых файлов, копирования только summary.json, отказа при отсутствии summary. Файл тестов совпал по Git blob SHA 05fe6849f1862ba150bf5045c83d38bb5f77281f. Класс Gate и short_test_directory проверены на локальной восстановленной копии без run()/CLI; Windows и повторная установка PySide6 NOT RUN. CI/Actions не запускались; прежний tested commit и артефакты не менялись.

### Успешное завершение локального Windows QA — 2026-12-15

Доказательство: предоставленный владельцем вывод терминала PyCharm. Tested source: `11c8ae2c88ca7b6fc80eccc7a7089f969c957213`; runner: `deae607fe099abca7c188a8aa1bcb64c60b64a59`; previous source: `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Итог третьего запуска: 32 PASS (30 reused, 2 executed), 0 FAIL, 0 BLOCKED, два шага Setup NOT_REQUESTED. Requested checks: PASS; Full Windows acceptance: NOT_RUN. Реальный windows-zip-lifecycle и windows-client-e2e PASS в коротких каталогах. По контракту сценариев подтверждены network ZIP install/update (same schema)/backup/uninstall/recovery, React/Qt local launch и registry. Сбой PySide6 устранён для QA без изменения политики long paths. Compose SQLite/PostgreSQL/S3, upstream MinIO и сборки Node 24.19.0/npm 11.17.0 PASS в предыдущих попытках этой цепочки. Полные JSON/JUnit и SHA артефактов ещё не предоставлены для независимой сверки. Результат относится только к tested source, не к новому HEAD. Режим Node диагностический, а не строгий релизный.

### Остаток CD перед F.2.16

1. F.2.2/4/6: короткие пути в самом установщике и upgrade (ранний понятный отказ при недопустимом пути), отдельно выбираемый постоянный каталог данных, согласованный журнал установки и восстановления. QA workaround не заменяет пользовательскую проверку. Уточнить выбор компонентов.
2. F.2.7–9: реальные запуск после перезагрузки, ярлыки и ACL, исключение утечки секретов, управляемая ротация журналов; определить политику автозапуска. Подключение установленного приложения к подготовленным PG17/SILO, отказ неверных/опасных профилей. Provisioning новых локальных PG/SILO ещё не реализован; Compose PASS не доказывает installed attach.
3. F.2.10: скомпилировать Setup.exe, проверить точный EXE и SHA, автономную установку на чистой Windows без сети/Python/Node/Git, bundled Python/wheels, выбор каталога, удаление и повторную установку. Проверить лицензии; определить и выполнить договор подписи до публичной поставки.
4. F.2.11–12: реальный same-schema SQLite lifecycle уже PASS. Проверить прерывание update и busy-file retry на Windows, восстановление полноценного image/annotation/dataset fixture; определить и реализовать либо явно ограничить миграции новой схемы, offline upgrade, rollback после использования новой версии и PG/SILO backup/upgrade. Не заменять live data автоматически без проверенной копии и подтверждения.
5. F.2.13–15: согласовать Node pin (24.19.0 прошёл диагностику; старый historical checkout остаётся pinned), сверить полный отчёт, прогнать актуальный HEAD, закрыть W01–W09, согласовать инструкции и итоговый отчёт. Статически проверить workflow/actionlint и контракт публикации точных испытанных ZIP/EXE (манифест, checksums, лицензии, release notes, проверка mandatory evidence). Стабильная публикация остаётся заблокированной, GitHub Actions не включать без разрешения.
6. F.2.16: финальная приёмка утверждённого SHA, решение по незавершённым ограничениям, merge в master после согласования, затем окончательная регрессия master. TARGET и distributed S3 multi-writer остаются вне MVP.

### CD-01 — toolchain (CODE / NOT_RUN)

Pin текущего frontend/.nvmrc изменён на 24.19.0; npm lock не обновлялся. Runner выбирает node.exe/npm.cmd из одного каталога и допускает отдельный исторический toolchain (--previous-node-dir), записывает его в evidence. При изменении toolchain старые Node-dependent PASS не переносятся. Добавлена профильная проверка парных executable/PATH; реальная строгая сборка нового SHA ещё не выполнена. Actions не запускались.

### CD-01 — preflight путей (CODE / NOT_RUN)

Общий ZIP/Setup installer и candidate update используют check_install_path: проверка переадресации, запрещённых CMD/Windows компонентов, локального диска Windows, максимум 110 UTF-16 units для version directory (149 units резерва для .venv/wheels), проверка каждого пути ZIP против 259/247. Это консервативная политика, не гарантия для произвольной будущей wheel; системный LongPathsEnabled не меняется. При update live DB проверяется read-only до подготовки кандидата; backup выполняется после успешной подготовки и перед trial, под теми же блокировками. При ошибке preflight backup/live state и receipt не изменяются. Старые версии установщика не получают новый guard задним числом. Добавлены 3 installer и 2 update теста; фактическое выполнение pending. Separate data-dir и журнал ещё TODO.

### CD-01 — журнал установки (CODE / NOT_RUN)

Общий installer пишет install-report.json в новом root после preflight, до распаковки; фиксирует verify, protected state, recovery/runtime, venv/pip/dependencies, smoke, launchers, receipt. Только контролируемые поля: версия/SHA, профиль, этапы/время, статус, тип исключения и exit code. Не копирует .env/сообщения исключения/командные строки. Receipt публикуется атомарно после smoke. Ошибка финальной записи отчёта после commit не отменяет действующую установку; выводится warning. Preflight не создаёт каталог/журнал, выдаёт понятную ошибку; Setup показывает отдельный код path failure и предварительный лимит. Регистрация опциональна, предупреждение в отчёте. Тесты расширены, реальные Windows/ISCC ещё NOT_RUN. Отдельный data-dir остаётся открытой частью CD-01.

### CD-01 — отдельный state root, первый кодовый пакет (CODE / NOT_RUN)

Введён receipt format 2 для нового отдельного state (--data-dir / Setup IDMDATA); default root/state сохраняет format 1. Отдельное состояние включает .env, SQLite, runtime locks, backups, logs, config; каталог должен быть новым, локальным, коротким и вне дерева программы. ACL до секретов; ownership marker связывает случайный state_id с code root. Dispatch/manager/backend preflight/backup/update/uninstall проверяют identity, старые format 1 остаются совместимы. При деактивации format 2 receipt переносится атомарно в root/uninstalled.json (даже на разных дисках), внешний state не удаляется. Старый кандидат без новой поддержки не принимается в format 2. Поддержка отдельного state пока CODE; нужны профильные и реальные Windows tests. Текущий CD-01 IN PROGRESS. Компоненты wizard остаются CD-02.

CD-01 separate-state tests: добавлены 5 standalone, 2 installer, 1 update и 1 uninstall сценарий; portable runner теперь 12 групп. Исправлен PowerShell helper после проверки текста (исключено дублирование тела скрипта при генерации). Фактические тесты ещё pending.

CD-01: реальные Windows scenarios расширены: legacy ZIP update сохраняется, восстановление текущего ZIP и GUI-клиенты используют отдельный state, Setup smoke передаёт IDMDATA; проверяется owner и сохранность после uninstall. Тесты нового SHA не выполнялись на Windows. Полный same-schema update от двух format-2 релизов остаётся дополнительным gate после появления совместимой базовой версии. Инструкции installer/setup/uninstall актуализированы.

### CD-01 — частичная локальная проверка и handoff

На 4c99c79c: `python -m unittest discover -s scripts -p test_installed_state_gate.py -v` — 6/6 PASS (Linux Python 3.13.5, 0.013 s). Два полных файла проверены по Git blob SHA: installed_state.py ed315179102404a6d951d800e21b9df4a037ca95, test_installed_state_gate.py b6c0b7b687ad746fc9430162b9a21a9f729cc069. Проверены реальная файловая система, ссылки, owner mismatch, legacy receipt, запрещённые/существующие пути. Отдельно 3/3 PASS (0.018 s) для извлечённых check_install_path/InstallJournal/atomic_json: UTF-16 budget, overlong ZIP member, PASS/FAIL journal и отсутствие fixture secret. Это не запуск полного installer/update или всего checkout; полные файлы этих функций не сверялись. Python 3.13 предупреждает о будущей отмене PurePath.is_reserved; целевой runtime 3.12. Полный checkout недоступен по DNS, Windows/PowerShell/ISCC/Node 24.19.0 strict/Ruff на новом SHA не запускались. QA root ограничен 55 UTF-16 units с запасом на fixture и version, чтобы согласоваться с 110-unit budget. Все четыре реализации CD-01 отмечены CODE COMPLETE, но gate остаётся открытым. Новый профильный прогон — scripts/run_distribution_full.py (12 groups); новый комплексный — scripts/run_local_distribution.py (не --resume старого SHA). Для текущего Node 24.19.0 и исторического 24.15.0 использовать --previous-node-dir для строгости или явно --allow-newer-node для диагностики. CD-02 остаётся TODO. Actions не запускались.

### CD-01 — Windows QA нового SHA, 15.12.2026

По выводу терминала владельца испытан `94a48e8e77a88cbbd029462fc673bbe75486602f`. Portable: 10/12 PASS, security и local-runner FAIL. Комплексный runner: 30/32 запрошенных этапа PASS, portable-regression и all-script-gates FAIL, 0 BLOCKED; Setup NOT_REQUESTED; Full Windows acceptance NOT_RUN. Ruff, portability, history-audit, backend-regression/evidence, Qt, обе React/ZIP сборки, повторная ZIP сборка/verify, windows-zip-lifecycle, windows-client-e2e, Compose SQLite/PG/S3 и upstream-minio — PASS. Сценарии текущего ZIP включали восстановление и запуск с отдельным state, сохранность state после uninstall; same-schema update исторической установки PASS. Режим Node диагностический (--allow-newer-node). Отчёт: IDM-QA/20261215-172055-105707/summary.json. Исходные подробные логи и JSON ещё не сверены. Не считать агрегированные FAIL независимыми дефектами продукта; all-script-gates повторяет профильные тесты. Требуется сравнить security.log, local-runner.log и all-script-gates.log, определить фактические причины, исправить и провести delta regression. Предположение о конфликте 55-unit бюджета с временными каталогами unit tests пока не подтверждено traceback. CD-01 CODE COMPLETE / GATE OPEN; CD-02 TODO. Actions/master не изменялись.

### CD-01 — разбор подробных Windows logs, 15.12.2026

В комплексном прогоне 94a48e8: security.log 10/10 PASS (0.134 s), local-runner 10/12 PASS (2 ERROR), all-script-gates 112 tests: 108 PASS, 3 ERROR, 1 platform SKIP. Подтверждены ошибки двух fixture-тестов local-runner: TEMP + случайный каталог превышают 55 UTF-16 units, хотя фактические короткие каталоги IQ и оба Windows E2E прошли. Исправление отделяет проверку реального 55-unit бюджета (граничные 55/56, Unicode surrogate pair) от fixture allocation/mirroring: только в тестах локально подменяется бюджет на длину временного каталога. Реальный guard, installer path policy и release evidence не ослаблены. Третья ошибка — WinError 32 при удалении timeout.log в test_group_timeout, уже после проверки TIMEOUT; непосредственный держатель файла не установлен. Добавлена ограниченная 5 s повторная попытка удаления только disposable fixture log при WinError 32/33, с отказом при сохраняющейся блокировке/другой ошибке; проверка TIMEOUT сохранена, добавлен тест retry/error/deadline. Производственное завершение дочернего процесса не изменялось. Отдельный ранний security FAIL ещё не объяснён: его лог находится в ../idm-cd01-results/security.log; полученные два security-прогона комплексного runner PASS, поэтому исправление security без traceback не выполняется. Следующее действие — целевая повторная регрессия трёх групп на новом SHA; полная приёмка по-прежнему требует подтверждения актуального SHA, старые отчёты не переписываются. CD-01 GATE OPEN. CD-02 TODO. GitHub Actions не запускались.

### CD-01 — устранение гонки одноразового launch ticket

Владелец предоставил результаты 8265bf98: local-runner 13/13, runner 6/6, security 10/10 PASS. Однако исходный security.log 94a48e8 доказал недетерминированный дефект: test_hash_only_and_single_use, 2 successful consumptions вместо 1. Повторный PASS не закрывает дефект. Предыдущий код читал билет до unlink и полагался на успешность удаления как на единственный арбитр; отложенное удаление Windows является возможным объяснением, конкретный системный механизм не измерялся. Исправление: O_CREAT|O_EXCL на пустом .used файле с хешем билета до чтения; только один победитель, маркер сохраняется даже при ошибке чтения/удаления, удаляется по TTL только после подтверждённого отсутствия JSON. Не сохраняет токен/сырой билет, не меняет origin/Host/instance/TTL. Добавлены 32×8 потоков, 8 процессов, deterministic deferred unlink replay и отказ при ошибке чтения. Windows acceptance нового SHA NOT_RUN; CD-01 GATE OPEN. Новый production backend требует новой полной приёмки перед выпуском. Actions не запускались.

Локальное подтверждение fb29d1d: четыре новых сценария PASS (2.362 s, Linux): 32×8 конкурирующих потоков, 8 процессов, deferred unlink replay + сохранение/очистка claim, ошибка чтения. backend/idm_launch_ticket.py восстановлен целиком, Git blob SHA 7a6558e93fccb928ab6752974841786f94501ddf совпал. Запущены извлечённые методы новых тестов с восстановленным validate_nonce; это не полный security gate и не Windows. Полный checkout недоступен по DNS. Следующая проверка: 14 security tests на Windows, затем свежий portable gate 12 групп и all-script-gates на новом SHA. Старый --resume не подтверждает новый backend. Полный release gate после исправления остаётся открытым; не менять статус CD-01 на ACCEPTED до доказательств.

### CD-01 — Windows targeted acceptance, 16.12.2026

Пользовательский терминал: source 76c1f0a3875d5ea8b0dc874b0b0c7c4844958ba1. Security 14/14 PASS (0.535 s), включая все четыре новых сценария; portable 12/12 PASS; all-script-gates 118 tests, 117 PASS, 0 FAIL, 0 ERROR, 1 SKIP (Linux publication shell), 9.063 s. Вложенные fixture FAIL/BLOCKED/TIMEOUT являются ожидаемыми проверками runner. Предыдущий реальный Windows ZIP/GUI PASS относится к 94a48e8, а не 76c1f0a. CD-01 PORTABLE PASS / RELEASE GATE OPEN: новый backend после исправления ticket race ещё не прошёл свежую интеграционную сборку и installed smoke; строгий two-version Node gate и полный release gate открыты. Переходим к CD-02 IN PROGRESS; не переносить PASS на новый source, не закрывать W01–W09, не публиковать релиз. Полные JSON и хеши ещё не сверены. Actions/master не изменялись.

### CD-02.1 — подготовка сборщика Setup.exe (CODE / NOT_RUN)

Разделены output/dist/evidence и короткая уникальная рабочая область payload/staging/test-venv (--work-root, default LOCALAPPDATA/IQ). До записи проверяется SHA доверенного runtime, после verify_bundle сверяется embedded ZIP с исходным digest; build-report.json фиксирует этап, source SHA, ZIP/runtime/ISCC/payload/EXE/license hashes и status. Комплексный runner передаёт short_base. Workspace сохраняется для диагностики; лицензии не объявляются reviewed. Добавлен portable тест budget/unique workspace. Компиляция ISCC, реальная загрузка wheelhouse и offline install не запускались; CD-02 остаётся IN PROGRESS, задачи wizard/компонентов и полной автономной приёмки открыты. Actions не запускались.

CD-02.1 local verification: extracted setup_workspace function on Linux — 4 PASS (unique real directories, overlong path before creation, unsafe CMD component before creation, source-tree overlap). Full builder/test module and ISCC were not executed. Next: run test_setup_bundle_gate.py on Windows, obtain trusted CPython 3.12 x64 install_only archive with independently verified SHA-256 and ISCC.exe, then run actual Setup build/smoke. CD-01 remains PORTABLE PASS / RELEASE GATE OPEN; CD-02 IN PROGRESS.

### CD-02.1 — Windows portable gate PASS

Пользовательский терминал, SHA a64db65809cfe7834045b4e4abc65e711340d585: test_setup_bundle_gate.py дважды 8/8 PASS (0.162 s и 0.145 s). Ошибок нет; проверены пути, hash/integrity, tar/links, уникальность коротких рабочих каталогов. Фактический ISCC и установка не запускались. Следующий шаг: CD-02.2 реальный экспериментальный EXE из нового SHA; для первой сборки выбран CPython 3.12.16 x86_64 install_only, Astral python-build-standalone release 20261211, asset ID 866114150, SHA-256 f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82 из официальной GitHub API metadata (проверка содержимого, не цифровая подпись). Файл ещё не загружен и локально не проверен. Инструкция PowerShell добавлена в installation_setup_windows.md. Политика лицензирования/подписи и полностью offline clean machine gate остаются открыты. CD-02 IN PROGRESS, CD-01 PORTABLE PASS / RELEASE GATE OPEN. Actions/master не изменялись.

### CD-02.2 — первая реальная сборка и Windows smoke PASS, 16.12.2026

Вывод терминала владельца: исходник bf056c36e24126cfab399f2b9a533fac48c07d8a, свежий запуск IDM-QA/20261216-010632-643262. CPython 3.12.16 archive SHA-256 verified; ISCC.exe найден. 34/34 PASS, 0 FAIL/BLOCKED; все portable/all-script/backend/Qt/Node/ZIP/provider gates, windows-zip-lifecycle, windows-client-e2e, setup-build и windows-setup-lifecycle PASS. Setup lifecycle по контракту включает отдельный state, permanent bundled Python, HTTP/auth/catalog, backup, uninstall и восстановление. Full Windows acceptance NOT_RUN. Strict historical Node gate остаётся открытым (allow-newer-node), clean offline Windows без system runtime, reboot/manual GUI, выбор компонентов, installed external providers, лицензии/подпись остаются открытыми. Не считать текущий HEAD или будущий релиз принятым автоматически. Добавлен read-only scripts/verify_local_setup_evidence.py для сверки именно сохранённого fresh run: обязательные 34 этапа, sidecars, ZIP manifests, build identity, license inventory, три smoke summary; не проверяет подпись и не удостоверяет подлинность локальных отчётов. Не требует новой установки или сборки. Результат сверки и сами хеши ещё не предоставлены. Actions/master не изменялись.

Evidence verifier 00b04c75: Linux fixture tests 5/5 PASS (0.067 s), accepting consistent reports and rejecting modified EXE even with rewritten sidecar, wrong source, absent mandatory stage, mismatched smoke SHA and missing lifecycle check. Full verifier file SHA ad8e9daa159c91c5fc027a08ddbf617600c3db73 matches restored local file. New test_local_setup_evidence_gate.py included in all-script discovery. Real QA directory still must be checked on owner Windows PC; these fixtures do not establish authenticity or full acceptance.

### CD-02.2 — сверка артефактов PASS, 16.12.2026

Владелец выполнил verify_local_setup_evidence.py для fresh bf056c36: status PASS, 34 stages; current ZIP SHA-256 c056a6ba9f97bd89ad0142b80756a92760d0c33910b81ddba46cb9fb4fb80e4d; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup.exe 86dd28e4b296241e994526b9476b47dda1eb1acc5134915d8f5fa7a49a01e982; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest fb55cca46e7d25fb80be331016acab977f501144dd141d153e5867ad8c9dfaf4; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node 24.19.0/npm 11.17.0 diagnostic policy. License review NOT_REVIEWED; full acceptance NOT_RUN; publication_authorized false. Это подтверждение согласованности сохранённых локальных доказательств, а не независимая аттестация или публикация.

### CD-02.3 / CD-03.1 — крупный пакет wizard, client selection, storage selection (CODE)

Web/backend обязательны, PySide6 опционален; default both сохраняет прежний UX и старые receipts (missing client_mode = both). ZIP/EXE содержат оба варианта исходного кода/колёса, но Web-only не устанавливает Qt, не создаёт desktop/both launchers, проверяет отсутствие PySide6, блокирует desktop/both actions до запуска backend; shortcuts и cleanup согласованы. Same-schema update сохраняет client_mode, подбирает зависимости и trial smoke; несовместимый кандидат для Web-only отвергается. Setup wizard и CLI поддерживают явные clients/storage-mode; профиль обязан соответствовать выбору, старый silent auto-detection совместим. SQLite default; existing PG17/SILO only, без provisioning/миграций чужих серверов. Автономная сборка предыдущего SHA PASS, новый wizard/CLI ещё NOT_RUN. Крупные блоки вместо отдельных запросов тестов: сначала закончить проверки компонентного пакета и сценарии, затем единая регрессия. Остальные CD-03 provisioning/installed attach, CD-04 maintenance, CD-05 lifecycle будут отдельными связанными пакетами. Actions/master не изменялись.

### CD-03.2 — реальный installed provider gate (CODE / NOT_RUN)

Добавлен windows-installed-providers (при --with-providers): собственные disposable PG17/SILO containers на локальном Windows Docker Linux Engine, случайные имена/credentials, loopback dynamic ports, pinned images, anonymous volumes; проверяется ownership, удаление только собственного --rm container. Создание/инициализация исключительно свежих тестовых провайдеров через изолированный state; ZIP Web-only attach с disabled initialization, REST readiness/auth/catalog, restart, uninstall и чтение сохранённого домена напрямую из того же провайдера. Private profile/fixture state защищены ACL и не копируются в evidence. Скрипт не развёртывает persistent production provider, не удаляет чужие тома и не открывает remote Docker. Runner с Setup и providers теперь 35 запрошенных этапов; verifier принимает исторические 34 или новый 35-stage отчёт и сверяет provider summary при наличии новой стадии. Добавлены portable unit tests provider port/spec/ownership. Реальные Docker installed scenarios ещё NOT_RUN; production provisioning, полный import/export/annotation graph и удалённый TLS acceptance остаются CD-03. CD-02 component implementation завершён в коде, реальная проверка нового Setup pending. Один крупный следующий прогон после завершения пакета; Actions/master не изменялись.

### CD-02.3 / CD-03.2 — consolidated handoff

Вместо мелких повторных прогонов формируем один интеграционный пакет: component-aware ZIP/Setup/wizard/launchers/upgrade/shortcuts + explicit storage selection + реальный installed PG17/SILO gate. Профильный runner расширен до 15 групп (components, setup-evidence, installed-providers); all-script discovery включает новые тесты. Проверены побайтно два Git blob: installed_components.py 80996d90a0ec4bfbae7463515727b650653a9617, test_installed_components_gate.py 4d6cc0440f42b27415bf0d3c403291bc111fb2f4; Linux 4/4 PASS. Полный checkout недоступен по DNS; новый ISCC, Windows, Docker, полный portable/Ruff на новом SHA не выполнялись. Следующая проверка единым свежим run: 35 этапов с Setup и providers, затем verify_local_setup_evidence.py --require-expanded для нового SHA (исторические 34-stage evidence совместимы без флага). CD-03 persistent provisioning не входит в тестовый gate: рекомендуемая архитектура — отдельные управляемые local Docker containers/volumes, без автоустановки Docker и без удаления данных uninstall; окончательную реализацию выполнить отдельным крупным блоком. Полная автономная проверка чистой Windows, лицензии и подпись остаются открытыми. Не запускать Actions, не изменять master.

### CD-02.3 / CD-03.2 — Windows regression 16.12.2026: 33/35 PASS

Фактический source и runner: 51968f3aa3a0e5560123e32ae012f52b8208a176 (не a3d8c12e; последний на момент диагностики содержал только документацию). Previous: 0b4f46af3dc6cf98fc2227e92a832a630b7b84ad. QA 20261216-020925-478831: 33 PASS, setup-build FAIL, windows-setup-lifecycle BLOCKED, включая 15 portable групп, all-script gates, Ruff, ZIP lifecycle/Web-only recovery, GUI, новый windows-installed-providers PASS. ZIP SHA-256 884a62bb8b1cd5ec64a80ab69f7609256e1a64484c8e653ea39ee89f6830760c, bundle manifest 521b2ef1415d7086fd973c963e9f3f84176eead146ff10a38002d101a3003837; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604. Причина: compile-setup, DatasetManager.iss line 141 col 5, 'END' expected, Pascal Script case else с несколькими операторами. Исправлена цепочка выбора storage через if/else if/begin/end; builder выполняет раннюю компиляцию точного verified .iss с отдельным минимальным fixture payload до загрузки runtime/wheels; probe не запускается и удаляется, не является поставкой. Добавлены два mock-теста compile preflight. Реальный ISCC исправления ещё NOT_RUN. Предыдущие результаты не переносятся на новый SHA; resume старого run не применяет исправление. Следующий запуск целого нового пакета только после обязательного preflight версии. CD-03 локальный installed attach smoke PASS на 51968f3a; persistent provisioning, remote TLS и full graph остаются открытыми. Actions/master не изменялись.

### CD-02.3 / CD-03.2 — Windows diagnostic regression 16.12.2026: 35/35 PASS

16.12.2026: свежий локальный Windows diagnostic run, QA `20261216-032100-662037`, source `f79158bda6641e6f5940ef83aa9cc1308a70d30f`; preflight expected = HEAD = origin, checkout clean, runtime SHA-256 verified. Runner source по контракту fresh run совпадает с tested SHA; поле runner_commit, previous_commit и артефакты ещё требуют проверки summary. Все 35 запрошенных этапов PASS, 0 FAIL/BLOCKED на верхнем уровне, включая portable-regression (15 групп по матрице), all-script-gates, ZIP repeat/verify, Windows ZIP/client E2E, Compose/MinIO, installed PG17/SILO, Setup build и Setup lifecycle. Ошибка Pascal Script предыдущего SHA больше не воспроизводится. Node diagnostic mode (--allow-newer-node). Full Windows acceptance NOT_RUN. Источник — консоль владельца, не полный набор JSON/логов; внутренние skips/warnings и хеши нового ZIP/EXE не проверены. Следующее действие — read-only verify_local_setup_evidence.py --require-expanded для этого QA и tested SHA; не повторять полный run без новой причины. Clean offline Windows, strict historical Node, визуальная приёмка, ACL/reboot, лицензии/подпись, persistent provisioning, remote TLS и полный граф остаются открытыми. Не переносить PASS на последующий documentation HEAD.

Далее CD-03 persistent provisioning: сначала согласовать способ развёртывания и ownership; отдельные постоянные контейнеры/тома, явное согласие на создание, loopback default, запрет удаления данных при uninstall, безопасные диагностика и credentials. До реализации проверить текущий provider API и migration contract. Actions/master не изменялись.

### Сверка локальных доказательств — 16.12.2026

16.12.2026 — evidence verifier --require-expanded PASS, QA 20261216-032100-662037. Source and runner `f79158bda6641e6f5940ef83aa9cc1308a70d30f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`; 35 fresh stages, components both/web PASS, both postgres/s3 initialized/installed-attach/catalog-restart/uninstall-preserves-provider PASS. ZIP SHA-256 9da3b764cc431aa54cf88fad71841ff10be80c0e9dd4daa0c236c0ff9944db8a; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup.exe 81854695dfcd73dffb582db4fbdff1007e092a0529b7b80c32e91ee48707eebd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest cb64c19ec8f6bc855537e9f13f23a07b1d6b24c6e0fa9628384d25c8fc704bce; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope: local evidence consistency only; licenses NOT_REVIEWED, full Windows acceptance NOT_RUN, publication_authorized false. Raw per-test logs not independently inspected. No PASS transfer to a later SHA.

### CD-03.3a — persistent local provisioning (CODE / NOT_RUN)

[Инструкция и ограничения](managed_local_providers.md). Новый явный CLI create/status/start/stop; отдельный защищённый registry, pinned images, named volumes, loopback fixed port, generated bootstrap credentials, no adoption/deletion, проверка Engine/container/volume/port ownership и инициализация только нового провайдера. Existing installer/remote attach неизменны; готовый profile.json передаётся в обычный installer. При ошибке сохраняются ресурсы; автоматический recovery, least-privilege runtime credentials, TLS, GUI и полный graph остаются открытыми. Portable 16 groups (7 новых unit cases); Windows Docker acceptance NOT_RUN. Actions/master не изменять.

### CD-03.3a — expanded integration gate

The existing windows-installed-providers stage now additionally provisions persistent named-volume fixtures for PG17 and SILO, installs the current ZIP Web-only, creates/reads a domain, stops and starts the provider, checks the domain again, uninstalls IDM and verifies provider data directly. On successful disposable tests only, exact container ID and verified fixture volume are removed without force or prune; failed fixtures are retained. Production CLI never deletes resources. Initialization flags are process-local, not stored in the protected initialization-state. Managed provider checks are mandatory for this new source via `verify_local_setup_evidence.py --require-managed` (implies --require-expanded); older evidence remains valid only for its historical SHA without this flag. 35 top-level stages, portable 16 groups, 10 managed unit tests; new real Windows Docker gate NOT_RUN. Full graph, runtime least-privilege accounts, remote TLS and wizard integration remain open.

### CD-03.3a — Windows diagnostic and managed evidence PASS

17.12.2026 (QA started 16.12.2026): CD03-20261216-233416-770, source and runner `e096d3e3369d8b19f909958b55acdc9d26707077`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Version preflight PASS, 35/35 fresh requested stages PASS, including portable regression (16 groups), all-script-gates, Ruff, ZIP/Setup and installed providers. Evidence verifier --require-expanded --require-managed PASS. Components both/web 2/2, existing provider checks 8/8, managed checks 10/10 (provisioned, installed-attach, container-restart-preserves-data, uninstall-preserves-provider, disposable-cleanup for both PG17 and SILO). ZIP SHA-256 21f5ae29bd1779844090c77936cc6ad752341f5b21911e7becb9212648654374; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup aa0e438d94216f45a2cb621e439a7dfc5251f9f121b45c8bfacbb59773a01f2e; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 5521dc36091b817e0668e7e466f7eb94504def6e0403de0cc7c8d4a2ff347d5c; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope local evidence consistency only; raw internal logs not independently inspected; full Windows acceptance NOT_RUN, licenses NOT_REVIEWED, publication_authorized false. CD-03.3a Windows diagnostic/evidence PASS for this exact source; do not inherit PASS on later SHA. CD-03.3b wizard integration, restricted accounts, remote TLS, full graph and other strict gates remain open.

### CD-03.3b — managed provider selection in Setup and ZIP (CODE / NOT_RUN)

New explicit modes `managed-postgres` and `managed-s3` in Setup (silent `/IDMSTORAGE=managed-postgres|managed-s3 /IDMREGISTRY=<new separate path> /IDMPORT=<free loopback port> /IDMCREATE=1`); equivalent ZIP CLI `--storage-mode postgres|s3 --managed-registry <new path> --managed-port <port> --confirm-create-managed`. No automatic Docker installation. Existing profile attachment and SQLite remain unchanged; mixed managed/existing/recovery flags are refused before writes. Registry must be separate from code and state, new with existing parent. Verified application and permanent venv are prepared before invoking the managed provider CLI; state and receipt are published after successful provisioning and smoke. On failure the new resources and registry are retained, no automatic removal. Installed receipt records managed_registry. Docker images must already be cached for offline use; otherwise Docker may fetch pinned images. No guarantee of clean offline installation with Docker absent. The extended Setup lifecycle gate when --with-providers exercises both managed modes with real EXE, Web-only, restart, data retention and disposable cleanup. Evidence flag `--require-managed-setup` implies previous managed and expanded requirements. Portable unit tests cover mixed selection, provisioning order and failure preservation. Full Windows/ISCC/Docker acceptance for this new source NOT_RUN; previous e096d3e PASS is historical. GUI visual checks, restricted accounts, remote TLS, complete graph and partial-provision recovery remain open.

### CD-03.3b — Windows diagnostic and managed Setup evidence PASS

17.12.2026: QA CD03B-20261217-004302-271; source and runner `26a64bc5a877f308da2dd2dfe2ebf3f65dce171f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Clean version preflight PASS, 35/35 fresh requested stages PASS, portable 16 groups, all-script and Ruff PASS. Local evidence verifier --require-expanded --require-managed --require-managed-setup PASS; components 2/2, ordinary providers 8/8, managed CLI 10/10 and actual managed Setup PG17/SILO 2/2 PASS. ZIP SHA-256 8581d89483a731672f6dc8b9003ef97ee0a09f81b19619305e5a9ebe178bcdd0; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup f0e2ce3072c7d220e017f95738d789c9ed6eda7a9bcc2a2fae46119026fbd21c; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 71a4e7da95d69d79ee0b5d720deb76bc34ac3ae17ac55cec7ff5d65990a8a5c2; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95, 47 wheels. Node v24.19.0/npm 11.17.0 diagnostic policy allow-newer-same-major. Local evidence consistency only, raw per-test warnings/skips not audited, licenses NOT_REVIEWED, strict Windows acceptance NOT_RUN, publication_authorized false. CD-03.3a/b diagnostic/evidence PASS for this exact SHA. Do not transfer PASS to later code. Development cadence: consolidate remaining CD-03 security/diagnostic/graph and related CD-04 canonical maintenance/offline update, run one fresh consolidated gate after the package, not after each commit. Remote TLS, least-privilege accounts, changed-schema and strict clean-machine gates remain open.

### Объединённый пакет CD-03 / CD-04 — installed canonical maintenance (CODE / NOT_RUN)

Режимы `storage-check`, `storage-export`, `storage-verify`, `storage-restore` подключены к стабильному installed manager, с остановкой только своего backend, командным/installed-backend/storage-maintenance locks и явным подтверждением отсутствия других writers. Экспорт защищённого пакета и проверка полного графа используют существующий canonical engine Stage6-H; restore только в отдельно выбранную пустую инициализированную SQLite/PG или пустой непересекающийся S3 prefix в существующем bucket, без смены активного профиля. Dry-run и exact-package resume; старые backup/update/restore-copy не изменены по назначению. Ошибки attachment классифицированы безопасными кодами, raw secrets не выводятся. SQLite same-schema update может использовать проверенный offline bundle, с явным trusted SHA-256 bundle-manifest и совпадением embedded ZIP/commit; pip --no-index, --find-links, --only-binary. Реальный offline two-release gate пока NOT_RUN; обновление изменённой схемы, rollback и update внешних providers не реализованы этим пакетом.

Windows gates расширены без новых верхнеуровневых стадий: реальный REST граф (изображение, 2 ревизии аннотации, pinned dataset version, YOLO job и артефакт), canonical check/export/verify, dry-run/restore/resume в отдельную SQLite для каждого из трёх источников, дополнительно native PG и S3 targets, отказ для непустого target, неизменность graph SHA, негативные локальные проверки credentials, недоступности и отсутствующей схемы на обоих providers. Доказательства `canonical_sqlite` и `canonical_checks` обязательны при новом `--require-canonical` (включает managed Setup/managed/expanded). 35 top-level stages, 17 portable groups. Новый Windows gate NOT_RUN. Полные raw logs и graph packages остаются локальными/защищёнными, не выкладывать в Git. Scope representative graph, не все CRUD/UI/import permutations. Least-privilege PG/SILO runtime accounts, custom CA/remote TLS real acceptance, partial provisioning recovery, changed-schema migration и строгая offline/Windows/release acceptance остаются открытыми. GitHub Actions/master/release без изменений. [Инструкция по эксплуатации](installed_canonical_maintenance.md).

Локальная проверка выделенных helpers command_args/ordinary/separate_output и verify_canonical до добавления alias-сценария: 23/23 PASS в Linux (извлечённые функции, не полный checkout или полный unittest). Прямой git checkout недоступен из-за DNS; новый Windows gate NOT_RUN. Дополнены проверка исходного target alias и регрессия передачи trusted offline bundle SHA через perform(); source identity проверяется под ordinary maintenance lock. Требуется единый полный gate после всего пакета; не запрашивать отдельные ручные прогоны для промежуточных commits.

### 17.12.2026 — CD-03/04 canonical Windows diagnostic/evidence PASS

QA `CD03-CD04-20261217-020438-082`; source/runner `69a29320660f683c0f7e8b9b593351bc548727a7`; previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Clean version preflight PASS; fresh 35/35 stages, 17 portable groups, no failed/blocked top-level stages. Verifier --require-canonical PASS; component 2/2, providers 8/8, managed CLI 10/10, managed Setup 2/2, canonical SQLite 6/6, PG17 12/12, SILO 12/12. Each representative graph contains 2 annotation revisions, 17 audit records, image original/preview, dataset/version/item and job snapshot/artifact. Graph SHA-256 SQLite 6701fbe7f4bf24c7bd6120183c9758cd20f632cdb18ea9fb553da783a4f44832; PG 2981a4103876163dc6238a39254cddf1c7237aaebd285d2e1d5534dc6fc0d2e3; SILO c0716ec2e02454c8ebb286531a6a1c579f5348042a27dc08724f7cc64b333033. ZIP a19ff0c1c01db656285655f0f3a280051d704d743387fa61f9a5db1ce21d9351; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup cfa64cf6d7cf4f36b4eb96afcf831cf2d59b85fd10ffab67d235a6c8cf978fbd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 5a1d1c6ace2dc90763069d4b2022feb7492b4248c31151f11caeae08e82534a1; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95, 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope local evidence consistency only; raw inner logs/warnings not independently inspected. Strict Windows acceptance NOT_RUN, license review NOT_REVIEWED, publication_authorized false. Canonical installed operations and negative local attachment checks PASS at this exact SHA; real offline update, changed-schema migration, rollback, external provider update, limited accounts and remote TLS remain open. No PASS inheritance to later SHA.

### CD-03/04 — restricted PostgreSQL, explicit CA, offline update and guarded rollback (CODE / NOT_RUN)

Последняя принятая диагностическая сборка остаётся 69a29320660f683c0f7e8b9b593351bc548727a7 (35/35 и canonical 30/30). Новый пакет реализован, новый SHA ещё не испытан. Новые managed PostgreSQL создают отдельную runtime login idm_runtime после инициализации принадлежащего IDM контейнера; администратор остаётся в защищённом initialization-state, не в опубликованном profile.json. Runtime имеет CONNECT/USAGE, DML и sequence permissions без superuser/createdb/createrole/replication/bypassrls, CREATE в public и TEMP; schema_migrations доступна на чтение, но не на изменение/очистку. Существующие/удалённые провайдеры и прежние managed volumes не переопределяются. SILO restricted account и recovery незавершённого provisioning остаются открытыми.

Опциональное поле ca_file для JSON PG/S3: обычный абсолютный файл, до 16 MiB, только PG verify-full / S3 HTTPS. PG sslrootcert передаётся в DSN и installed attach, S3_CA_BUNDLE — в attach, основной boto3 client, maintenance и cutover; проверка TLS не отключается. CA хранит и обновляет владелец; приложение не копирует CA и не создаёт доверие автоматически. Тесты параметров и mock драйверов не являются проверкой настоящего удалённого TLS handshake, его негативных certificate/hostname сценариев или ротации CA.

SQLite rollback: только явно выбранный local verified snapshot в state/backups, ожидаемый full commit прежней сохранённой версии, --confirm-rollback, совпадающий migration inventory, хеши release files, идентичные конфигурация и SHA-256 автономного SQLite snapshot до/после trial на копии. Проверка ограничивает RAM, но требует дополнительного диска/времени на снимки; физическое изменение БД может консервативно запретить rollback даже при одинаковом логическом графе. Только атомарная смена receipt, не переписывает live DB и не удаляет версии/данные. После новых записей или несовпадения — отказ без потери данных. Не поддерживает смену схемы, PG/SILO update или automatic downgrade. После rollback повторный update в уже существующий candidate dir требует отдельного recovery workflow; автоматического удаления нет.

Новый опциональный runner flag --with-offline-upgrade требует свежий запуск, Setup runtime и explicit --previous-commit (совместимая предыдущая версия с offline-bundle flags, например 69a29320660f683c0f7e8b9b593351bc548727a7). Использует точный проверенный payload того же Setup build; реальный previous ZIP Web-only install, отказ неправильного bundle digest, wheelhouse update, отказ неподтверждённого rollback, receipt-only rollback, restart/uninstall. Дополнительно обычный ZIP gate записывает новый domain после обновления и проверяет отказ rollback без изменения receipt/данных. Verifier --require-offline-upgrade требует всё предыдущее canonical evidence + offline_upgrade, rollback_after_writes, privilege_checks. 35 верхнеуровневых этапов и 17 portable groups (расширено содержимое). Offline wheelhouse update не означает испытание при физически отключённой сети: network_isolation=NOT_RUN. Для этого нового пакета полные тесты и Windows acceptance NOT_RUN. Изолированный Linux эксперимент SQLite backup/DELETE/SHA-256 (16 MiB BLOB, DELETE/WAL, checkpoint, новые committed записи и собственный scratch cleanup) 7/7 assertions PASS, не полный тест репозитория; прямой git checkout блокируется DNS. Изменённая схема, external updates, SILO least privilege, реальные TLS/clean-offline и CD-05–08 остаются открыты. GitHub Actions/master/release не изменены.

### 17.12.2026 — CD-03/04 security and offline upgrade diagnostic PASS

QA `CD03-CD04-SECURITY-20261217-113749-458`; source and runner `999d677ca33aeb175a0efb5d23929a07c9d2693a`; previous `69a29320660f683c0f7e8b9b593351bc548727a7`. Version preflight, fresh requested checks 35/35, 17 portable groups, canonical 30/30, offline_upgrade 5/5, managed-postgres-restricted-role PASS, rollback_after_writes PASS, components 2/2, provider 8/8, managed CLI 10/10, managed Setup 2/2; --require-offline-upgrade verifier PASS. ZIP SHA256 10ad3513e98e70bcc39027c4ff405f0ec697e90c0e28221e5dec640f48158fd5; previous ZIP a19ff0c1c01db656285655f0f3a280051d704d743387fa61f9a5db1ce21d9351; Setup f5eae2da3b035656bc011258a231a143e7c4b6aed4f8930db7f16bc8d822a2d0; bundle 7cae4630c2eb8fd495b84c6851193894c65b2f7bb16825c94278ec6d19847293; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; licenses b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95 (47 wheels). Canonical graph SHA256 SQLite c87096773c5f002526f4536eacc320da118ba0fd2e517540b5529eff1445ffed, PG 5868377865b051fdde924a29c3ed8576fac3b1e3f547fab3eadd486121996c52, SILO 32886647a4a1a7d5e96dff57521f7a534700c11a41fd4a6394fdbeab01a573c0. Node v24.19.0/npm 11.17.0 allow-newer-same-major. Raw per-test logs not independently audited. Full Windows acceptance, network isolation NOT_RUN; license review NOT_REVIEWED; publication_authorized false. Actual wheelhouse update and unchanged-schema receipt rollback accepted diagnostically, including post-write refusal. PG restricted login verified. CA wiring covered by regression, not remote TLS handshake. No PASS inheritance to a new SHA.

### CD-03/05/06 — восстановление прерванной публикации провайдера и аудит DACL (CODE / NOT_RUN)

Последняя испытанная версия — `999d677ca33aeb175a0efb5d23929a07c9d2693a`, diagnostic/evidence 35/35. Новый пакет не наследует этот PASS.

* Managed PostgreSQL/SILO: `inspect` выводит только identity, mode, port, последний записанный phase/status, состояния engine/container/volume/profile и возможность дальнейшей проверки. Не выводит содержимое профиля или Docker Config.Env. `recover --registry <PRIVATE_REGISTRY> --identity <EXACT_IDENTITY> --confirm-recover` завершает только прерванную публикацию уже инициализированного совместимого провайдера. Точный Docker Engine, immutable container ID, pinned image, mount, port, ownership тома, совпадающий локальный runtime profile и read-only attach обязательны. PG runtime role проверяется отдельно. Не сбрасывает пароль, не запускает миграцию и не пересоздаёт ресурсы; pending profile публикуется только после проверки. Поддержаны этапы container-created (если профиль уже готов и schema существует) и initialized, включая прерывание между rename profile и commit receipt. Для planned/volume-created, отсутствующей схемы, неопределённого container ID, непройденной настройки роли и конфликтов требуется ручное исследование; автоматическое повторение раннего provisioning намеренно запрещено. Не останавливает/запускает контейнеры при recovery. Операции одного registry сериализованы OS lock; legacy код не соблюдает этот новый lock, поэтому не использовать старые и новые команды одновременно.
* Windows: `audit_state.cmd` (или `installed_dispatch.py audit-state`) — read-only DACL audit выбранных state paths; проверяются защищённый корень, явные и наследуемые ACE по SID, разрешены только текущий пользователь и LocalSystem. JSON содержит статус и число проверенных путей. Не меняет ACL. Не является рекурсивной проверкой всех файлов, owner/SACL, административного доступа или полноценной security attestation.
* Реальный Windows gate: controlled interruption перед финальной записью ready receipt обоих новых disposable providers, восстановление без смены container ID/credentials, диагностика до/после, проверка приватных ACL registry и profile; затем существующие REST graph/restart/uninstall/canonical gates. Проверки private DACL отдельно на installed Setup state, retained backup и recovered state; portable Windows-specific test добавляет посторонний ACE только к вновь созданному тестовому файлу и требует отказа аудита. Linux: Windows-only проверки явно skipped. Новый evidence flag `--require-recovery` включает все предыдущие `--require-offline-upgrade` проверки и требует `recovery_checks` PG/SILO и `private_acl_checks` (3/3). Число верхнеуровневых stages не изменено. Новый полный gate ещё NOT_RUN.
* Остаются SILO least-privilege runtime, ранний provisioning recovery, настоящий remote TLS handshake, changed-schema migration, same-schema update PG/SILO, CD-05 autostart/log rotation/reboot/Windows Apps, финальная clean-network-off acceptance и CD-06–08. CI workflows/master/release не изменены.

### Recovery/DACL gate — промежуточный FAIL на c626a72d (17.12.2026)

Source/remote preflight PASS: `c626a72d7054cfb7b0f9490e809ba8dd3b6668f3`; previous `999d677ca33aeb175a0efb5d23929a07c9d2693a`. Checkout, venv, dependencies, Ruff, portability и history audit PASS. Portable-regression и all-script-gates FAIL по предоставленному фрагменту; итоговый summary и внутренние traceback ещё не предоставлены. Не считать последующие стадии PASS/BLOCKED без evidence. Статический аудит выявил дефект совместимости Windows PowerShell 5.1: ConvertFrom-Json верхнеуровневого массива внутри @() может вернуть вложенный массив, нарушая индивидуальную проверку путей DACL. Исправлен формат запроса на объект с именованным массивом paths; проверки singleton/multi-path добавлены, требования DACL не ослаблены. Причинная связь с фактическими FAIL требует сверки сохранённых portable/security.log и all-script-gates.log (а также иных failed groups). Не переносить PASS на новый SHA, не повторять полный прогон до анализа сохранённых traceback. Новый fix CODE / NOT_RUN; последняя полностью диагностически принятая сборка остаётся 999d677.

### QA c626a72d — уточнение по сохранённым журналам

QA CD03-CD05-RECOVERY-20261217-124327-722; source/runner c626a72d7054cfb7b0f9490e809ba8dd3b6668f3, previous 999d677ca33aeb175a0efb5d23929a07c9d2693a. Снимок общего summary incomplete: 23 PASS / 2 FAIL из 25 зарегистрированных стадий, 10 ещё не отражены. Portable 16/17 groups PASS. All-script-gates: 176 tests, 174 success, 1 error, 1 expected Linux-only publication skip. Security: 17 tests, 16 success / 1 error. Единственная повторяющаяся ошибка: PrivateACLTests.test_actual_private_dacl_and_inheritance, assert_private_acl(state,data,secret) до инъекции Everyone ACE, RuntimeError Private Windows DACL check failed. Managed provider 17/17 unit tests passed; реальные provider/Setup lifecycle results отсутствуют в этом snapshot. Негативные fixture statuses runner ожидаемы. PowerShell array-envelope correction 60cdaf14c14170252ca64f89fee0e611ad0a42c2 ещё не проверена Windows. Дополнен fail-closed protocol: фиксированный код и индекс пути вместо скрытого общего исключения; raw PowerShell output, ACL identities, paths and credentials never forwarded. Negative ACL test requires UNEXPECTED_ACE, not arbitrary failure; installed audit validates JSON against host audit. New diagnostic code NOT_RUN Windows. First targeted security gate on exact new SHA; then single fresh full acceptance with --with-offline-upgrade/--require-recovery; no resume across SHA or pass inheritance. No further features before this regression is resolved.

### QA 9db3551 — DACL unit regression resolved; installed gates remain FAIL (17.12.2026)

QA `CD03-CD05-DACL-FIX-20261217-130328-546`; checkout version preflight expected/local/remote `9db35517644de44dde2375794964fd15e2057c9c`, previous `999d677ca33aeb175a0efb5d23929a07c9d2693a`. Targeted Windows security gate 19/19 PASS (including former failing actual DACL/inheritance positive and negative tests). Portable regression, all-script-gates, Ruff, backend/evidence, Qt, React, ZIP reproducibility and lifecycle, Windows client E2E, Compose SQLite/PG/S3, upstream MinIO and Setup compilation PASS. 33/35 requested stages PASS; windows-installed-providers and windows-setup-lifecycle FAIL, no BLOCKED shown; verifier --require-recovery correctly refuses with Expected successful fresh run. Full Windows acceptance NOT_RUN. Runner SHA and detailed failure location to be independently confirmed from retained summary files. Do not infer an ACL or provider failure cause from top-level stage names alone. Read existing installed-providers/summary.json and setup-lifecycle/summary.json plus corresponding logs; inspect DACL of retained disposable fixture paths without changing ACL, launching servers, recreating containers, or repeating builds. No new product code in this documentation-only record. No pass inheritance to later SHA. Previous QA c626a72d remained incomplete at time of preflight; do not infer it was still active. Last complete successful diagnostic/evidence SHA remains 999d677ca33aeb175a0efb5d23929a07c9d2693a. Preserve all failed fixtures and user resources. Next: resolve confirmed integration failure causes as one package, then focused gates and fresh consolidated acceptance. No workflows, master, or release changes.

### 17.12.2026 — installed DACL root-cause correction (CODE / NOT_RUN)

Completed fresh QA CD03-CD05-DACL-FIX-20261217-130328-546, source/runner 9db35517644de44dde2375794964fd15e2057c9c, previous 999d677ca33aeb175a0efb5d23929a07c9d2693a: 33/35 PASS, no blocked, 19/19 targeted security. Both failed installed gates have error_type PrivateACLError. External prepared PG/SILO attach/restart/uninstall 8/8 PASS; managed gate fails before recording first provisioning recovery. Setup installed both, HTTP and canonical SQLite 6/6 PASS, then fails private state audit. ZIP SHA256 fa44de5b13967f5a22635bc53ceb6f979e6f3150b8737448e17104380f20cd4f; Setup SHA256 52444ec41408aa4263043d59a35e5399e2f7e52defb60684019565590f612099; canonical SQLite 75581bbe8c7f1a26b8d5075820b6fb9e6c1648776d7bc50e8b9da9c2e841b7fd. Previous logger discarded exact ACL code/index; cannot prove the exact ACE from logs. Source-level defect: CPython >=3.12.4 Windows mkdir(mode=0o700) creates explicit private ACL, whereas previous positive fixture used default mkdir. icacls /inheritance:r /grant:r did not replace all explicit ACEs; backup parent/snapshot/trial also used 0700 without normalization. New protect_state replaces ONLY access descriptor of new ordinary empty directory with protected DACL for current SID and LocalSystem, validates actual DACL before secrets, does not modify existing populated directories or relax audit. Newly created backup parent/snapshot/trial normalized; existing backup parent left unchanged, legacy DACL may require separately authorized remediation. Regression fixtures cover actual 0700 plus injected foreign explicit ACE, create_state, nested registry and atomic profile rename, backup parent/two snapshots, refusal nonempty, fixed redacted error grammar. Installed gates persist allowed ACL error code/index in JSON and log, never raw exceptions or credentials. Windows verification pending. No PASS inheritance, no resume on changed SHA, no data cleanup. Latest complete diagnostic PASS remains 999d677. New features deferred pending regression resolution.

### 17.12.2026 — CD-03/04/05/06 DACL and recovery: diagnostic and evidence PASS

QA `CD03-CD05-DACL-NORMALIZED-20261217-170138-480`; source and runner `ca9084dcc82eafbaa654830702248344a5e2fe0e`; previous `999d677ca33aeb175a0efb5d23929a07c9d2693a`. Expected/local/remote SHA and clean checkout verification PASS. Targeted Windows unit gates: installed security 22/22, installed upgrade 23/23 (45/45). Fresh requested checks and verifier --require-recovery: 35/35 PASS, including previous failing windows-installed-providers and windows-setup-lifecycle. No top-level FAIL/BLOCKED. Provider recovery PG/SILO 2/2; separate state, retained backup, recovered state DACL 3/3; components 2/2; external providers 8/8; managed CLI 10/10; managed Setup 2/2; canonical SQLite 6/6, PG 12/12, SILO 12/12; offline wheelhouse upgrade 5/5; rollback-after-writes and managed PostgreSQL restricted role PASS.

| Evidence | SHA-256 |
|---|---|
| Current ZIP | `1e698bcdbd82c450213612618895450683058af1481a8e0eee0f68abbaba7246` |
| Previous ZIP | `10ad3513e98e70bcc39027c4ff405f0ec697e90c0e28221e5dec640f48158fd5` |
| Setup.exe | `8c0dab5bc1195d07a610edf9c169f8b70611a4de387890413f665cee433aa987` |
| Bundle manifest | `c79052415ecec814c560645fcb514b3a77572e75b06b974c54fa93194b7cc78f` |
| Runtime archive | `f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82` |
| ISCC | `f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604` |
| License inventory (47 wheels) | `b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95` |
| SQLite representative graph | `0336690fac1c34f7f26ca029d3b4700875916068569c26768e8f00860e76c69d` |
| PostgreSQL representative graph | `2dc06104340fc387be0c881c8cd0654000cf9751e35c4694a59b644315fc4453` |
| SILO representative graph | `5fc7d99ab0a2b9f5e34f8b0f145e72c704abcd51e50b63beeb0117bf1212d0f9` |

Node v24.19.0/npm 11.17.0, allow-newer-same-major (diagnostic). Source: предоставленный журнал PowerShell и JSON вывода verifier; raw per-test logs/JUnit и файлы артефактов независимо не проверялись. Full Windows acceptance и network isolation NOT_RUN; licenses NOT_REVIEWED; publication_authorized false. Закрыта конкретная регрессия DACL и уже реализованная recovery publication subset на этом SHA. Не закрыты раннее provisioning recovery, SILO restricted login, real remote TLS, changed-schema/external update, CD-05 reboot/autostart/rotation/Apps и остальные строгие gates. PASS не переносить на последующие SHA.

### 18.12.2026 — CD-02/06/07 exact candidate handoff and independent review (CODE / Windows NOT_RUN)

Новый [протокол приёмки](release_candidate_acceptance.md), `release_candidate.py` (prepare/check/template/assess), read-only PowerShell verifier для clean offline VM и профильные test_release_candidate_gate.py. Prepare из свежих 35/35 + --require-recovery проверенных файлов, без сборки: точные ZIP/EXE, обе контрольные суммы, license inventory и candidate manifest. Привязка независимым manifest SHA; отдельный 12-check review W01–W09, offline isolation, лицензии и подпись, отказ при недостающем/изменённом evidence или нестрогом Node. Успех assess = READY_FOR_OWNER_REVIEW, publication_authorized false. Проверяется consistency, не реальное содержание ручных evidence или идентичность reviewer. Новый portable group release-candidate (18 групп, 35 верхнеуровневых stages). Сценарий clean offline не выполнялся. 17/17 portable Python tests + 7/7 existing evidence tests (включая интеграцию с actual verifier на synthetic fixture) + 6/6 runner unit tests PASS в Python 3.12.16 Linux. Дополнительно введены строгая схема manifest, отказ redirected artifact directory и Windows device names, Windows-only проверка PowerShell (SKIP на Linux). Проверены конкретные файлы по Git blob SHA удалённого ca9084d; это scoped snapshot, не полный checkout/регрессия. PowerShell/полный Windows runner NOT_RUN. Новая разработка не переписывает tested product и не наследует PASS. Следующие крупные пакеты: функциональные остатки CD-03/04/05; strict clean-machine и реальный release contract после согласования ограничений. Workflows/master/release без изменений.
