# Локальное автоматизированное тестирование Stage 6.5-F.2 (Windows / MINGW64)

GitHub Actions не включать. Все команды выполняются из Git Bash. Использовать отдельную тестовую Windows VM или disposable учётную запись, без рабочего IDM и подключённых производственных данных. Порт 8000 должен быть свободен. Runner не останавливает чужой backend.

**Обязательно перед каждой командой тестирования, включая resume:** выполнить [проверку версии](testing_guide.md#обязательная-проверка-версии-перед-тестированием) с ожидаемым полным SHA конкретного пакета. Для resume сверить source и runner SHA отдельно с summary.json; новый HEAD не меняет source старого прогона. Примеры ниже не отменяют preflight. При несовпадении остановиться.

## 1. Предпосылки

Windows 10/11 x64, Python 3.12 x64 (py -3.12), Git и Node.js из frontend/.nvmrc (24.19.0 для CD-01; старые коммиты сохраняют 24.15.0), интернет для pip/npm/Chromium и свободное место для двух checkout, wheel/venv и тестовых установок. Текущая .venv не используется. Сборка EXE и Docker требуют дополнительных условий ниже.

## 2. Одна команда

Из локального репозитория:

```bash
git fetch origin
git switch stage6.5-distribution
git pull --ff-only origin stage6.5-distribution
git status --short
bash scripts/test_distribution_local.sh --confirm-disposable
```

Если ветка ещё не создана локально, git switch автоматически создаст tracking branch при наличии origin/stage6.5-distribution. При локальных изменениях сначала сохраните их; runner тестирует только HEAD (не незакоммиченные файлы). По умолчанию отчёт в LOCALAPPDATA/IDM-QA/<уникальная дата-время>. Можно задать новый короткий путь:

```bash
bash scripts/test_distribution_local.sh --confirm-disposable --out "D:/IDM-QA/run-01"
```

Не использовать существующий каталог, рабочий каталог проекта или путь с CMD метасимволами. Runner создаёт два detached Git worktree: текущий HEAD и базовый 0b4f46af3dc6cf98fc2227e92a832a630b7b84ad (до добавления этого runner). В исходном checkout не меняются файлы и ветка; Git регистрирует worktree. Старый SHA должен быть доступен локально и являться предком HEAD. При необходимости явно указать --previous-commit <full SHA> с совместимым форматом и одинаковыми миграциями; старый архив должен содержать предыдущий установленный lifecycle.

Проверки: новые локальные зависимости, Ruff, portability, Git history, все 12 portable-групп, все script gate tests, backend pytest + обязательный JUnit, Qt unit, две сборки React, два побайтно совпадающих текущих ZIP, ZIP verify, реальная установка предыдущего ZIP, REST CRUD (создание/чтение домена), реальное same-schema обновление до текущего ZIP, стабильные CMD launchers, backup, uninstall, recovery и чтение прежнего домена. Отдельно устанавливается текущий ZIP и Chromium проверяет автоматический вход/отказ replay, Qt offscreen проверяет реальное подключение окна, проверяется HKCU registration/uninstall.

Все независимые группы продолжаются после ошибки; зависящие получают BLOCKED. Exit 0 = все запрошенные проверки PASS, 1 = сбой или блокировка, 2 = ошибка запуска/предпосылок. Статус полной Windows-приёмки всегда NOT_RUN. Незапрошенные Setup и Compose явно NOT_REQUESTED.

## 3. Дополнительные автоматизированные испытания

Docker Linux Engine должен быть запущен заранее на disposable VM. Без --with-providers контейнеры не запускаются. С этим флагом запускаются существующие изолированные Compose gates sqlite/postgres/s3 и upstream MinIO с уникальными именами и тестовыми данными. Это не автоматизированная приёмка подключения production installer к реальному удалённому хранилищу.

```bash
bash scripts/test_distribution_local.sh --confirm-disposable --with-providers
```

Для Setup.exe подготовить Inno Setup и доверенный standalone CPython 3.12 Windows x64 install_only.tar.gz, проверить источник и SHA-256. Подробнее installation_setup_windows.md. Все три параметра обязательны вместе. Можно объединить с Docker:

```bash
bash scripts/test_distribution_local.sh --confirm-disposable --with-providers \
  --setup-runtime "D:/Releases/cpython-3.12-windows-install_only.tar.gz" \
  --runtime-sha256 "EXPECTED_RUNTIME_SHA256" \
  --iscc "C:/Program Files (x86)/Inno Setup 6/ISCC.exe" \
  --out "D:/IDM-QA/full-01"
```

Подставить реальные путь и 64-символьную сумму. EXE строится из точного текущего ZIP, затем проверяется на том же disposable ПК. Это не тест на машине без установленного Python/Node и не проверка отключённой сети.

## 4. Что отправить для анализа

- summary.json из корня каталога отчёта.
- backend.xml и portable/summary.json, если созданы.
- zip-lifecycle/summary.json, client-e2e/summary.json, setup-lifecycle/summary.json, если созданы.
- *.log только для FAIL/TIMEOUT/ERROR и только после проверки отсутствия секретов.

Отчёт указывает конкретные журналы и пропуски. Не отправлять весь каталог QA: внутри временные тестовые .env, БД, backups и другие файлы. При падении сохраняются все материалы, допускается штатная остановка только backend этой установки. Не удалять весь каталог, пока не завершены процессы и не сняты зарегистрированные worktree (git worktree list; git worktree remove для каждого конкретного QA/src и QA/old после проверки отсутствия нужных данных). На ошибке тайм-аута дочерние процессы могут потребовать ручной проверки. Не выполнять глобальную очистку Docker или реестра.

## 5. Продолжение прогона

```powershell
.\.venv\Scripts\python.exe scripts/run_local_distribution.py --confirm-disposable --with-providers --resume "C:/Users/USER/AppData/Local/IDM-QA/RUN-ID"
```

--resume принимает каталог с завершённым summary.json, включая отчёты первоначальной версии runner. Требуются успешные checkout, venv, зависимости, dependency-check и portable-regression; исходные worktree и Python inventory должны совпадать с отчётом. Предыдущие PASS повторно используются только для исходного commit, а не нового HEAD; в отчёте есть runner_commit и resumed_from. FAIL/BLOCKED/TIMEOUT/ERROR выполняются снова, зависимые этапы повторяются при повторении входного этапа. Новые артефакты и логи пишутся в workspace/resume-<дата>, старые не удаляются. Для дальнейшего продолжения укажите новый каталог отчёта. При изменённом Node/npm или отсутствии ранее записанного toolchain повторяются все зависящие от Node этапы. Для ранее запрошенного Setup повторно передайте его три параметра; эти шаги повторяются. Режим не принимает незавершённый отчёт и не восстанавливает повреждённую venv. --out и --resume несовместимы. Снимки данных остаются в своих каталогах; не удалять ранее созданные worktree. Это диагностическое продолжение, не новая приёмка HEAD.

### Node.js

Точная версия из frontend/.nvmrc остаётся стандартом воспроизводимости CI. Для локальной диагностики более новый стабильный Node той же основной версии (например 24.19.0 при pinned 24.15.0) можно разрешить явно:

```powershell
.\.venv\Scripts\python.exe scripts/run_local_distribution.py --confirm-disposable --with-providers --allow-newer-node --resume "C:/Users/USER/AppData/Local/IDM-QA/RUN-ID"
```

При этом npm ci устанавливает зависимости из package-lock.json без их обновления. Отчёт фиксирует фактическую версию Node и npm, путь к инструментам и политику. Другие major, более старые версии и prerelease не допускаются. Такой результат не означает воспроизводимость на зафиксированной версии CI. Для финальной поставки требуется отдельный строгий прогон. Обновление package-lock.json только ради смены Node не требуется.

Для повторной диагностики отдельных portable-групп см. distribution_test_matrix.md; --failed-only работает для прежнего summary.json, того же checkout и интерпретатора.

Обязательные дополнительные проверки вне этого runner: перезагрузка, чистый offline ПК без системного Python/Node/Git, ручная визуальная приёмка, реальные ACL/ярлыки и подключение установленных PG/SILO, миграции изменённой схемы, подпись и лицензии EXE. Запуск полного local runner на Windows на момент создания не выполнен.

## Короткие пути установок Windows

Логи Windows от 2026-12-15 подтвердили падение pip при установке PySide6 в вложенном resume-каталоге: пути 262 и 265 символов. Поэтому реальные тестовые установки ZIP/GUI/Setup теперь выполняются в новых коротких каталогах LOCALAPPDATA/IQ/q<random>/i, а summary.json копируется в привычный каталог отчёта. Полные пути установок сохранены в windows_test_dirs основного summary.json. Никаких изменений LongPathsEnabled или глобального реестра, удаления предыдущих тестовых установок и переноса существующих venv. Если профиль Windows имеет слишком длинный путь, явно укажите --windows-test-root "D:/IQ" (новые случайные подкаталоги создаются автоматически). Путь должен быть коротким, вне checkout; остаётся запас для PySide6 и других wheel-файлов. Не отправляйте каталог IQ: там тестовые .env и базы. Сборка Setup.exe остаётся отдельной проверкой. Для реального пользовательского install-dir тоже рекомендуется короткий путь, например D:/IDM; изменение установщика в уже испытанном ZIP этим исправлением не производится.

### CD-01: точный Node для двух версий

Текущий `frontend/.nvmrc` теперь 24.19.0; CI setup-node читает этот файл. Dockerfile Node 22 и package-lock не меняются в этом пакете: отдельные Compose-профили уже прошли диагностику. Для строгого two-version теста исторический checkout может потребовать 24.15.0. Укажите отдельно каталог переносимого Node 24.15.0 с `node.exe` и `npm.cmd`: `--previous-node-dir "D:/Tools/node-v24.15.0-win-x64"`. Текущий Node 24.19.0 остаётся в PATH. Runner записывает обе версии и пути и подставляет соответствующий PATH на стадиях npm/React. Для диагностики с единственной установленной 24.19.0 допустим прежний `--allow-newer-node`, но не строгая релизная приёмка. Не изменять исторический .nvmrc и не обновлять npm lock вручную ради смены runtime.

### CD-01: расширенный gate

Portable runner теперь 12 групп (добавлена separate-state). Новый ZIP lifecycle оставляет начальную историческую установку format 1 и проверяет recovery текущего ZIP в отдельный state; windows-client-e2e создаёт format 2 и проверяет его после запуска/удаления. Setup smoke передаёт IDMDATA, проверяет отдельный state и backup. Для проверки новых исходников необходим **новый** run (не resume исходного 11c8ae2c). Сохранить старый отчёт 32/32; новые проверки не считаются пройденными до фактического запуска.

После CD-01, в PyCharm Terminal (PowerShell), на чистой ветке сначала ` .\.venv\Scripts\python.exe scripts/run_distribution_full.py --out "../idm-cd01-results" ` (новый каталог), затем ` .\.venv\Scripts\python.exe scripts/run_local_distribution.py --confirm-disposable --with-providers --allow-newer-node ` на disposable Windows. Для строгого прогона убрать --allow-newer-node и предоставить --previous-node-dir с точной исторической версией. Установки QA используют короткий родитель; при ошибке укажите --windows-test-root с коротким новым/существующим родителем. Прежний 32/32 отчёт сохраняется отдельно.

### Единый пакет CD-02.3 / CD-03.2

Новый комплексный run с --with-providers и --setup-runtime / --runtime-sha256 / --iscc: 35 запрошенных этапов, portable 15 групп. Дополнительно Windows Setup full + Web-only recovery, ZIP Web-only recovery, windows-installed-providers (disposable PG17/SILO, loopback, generated credentials, uninstall preserves provider). Не использовать --resume от старого source. После завершения сверить actual tested SHA: `python scripts/verify_local_setup_evidence.py --qa <каталог> --commit <SHA> --require-expanded`. Не передавать private profiles, state, Docker inspect, .env и необезличенные логи. Если FAIL, прислать имя этапа и summary/тип ошибки. Persistent provisioning и чистая Windows VM не заменяются этим gate.

### 16.12.2026 — текущий результат

16.12.2026: свежий локальный Windows diagnostic run, QA `20261216-032100-662037`, source `f79158bda6641e6f5940ef83aa9cc1308a70d30f`; preflight expected = HEAD = origin, checkout clean, runtime SHA-256 verified. Runner source по контракту fresh run совпадает с tested SHA; поле runner_commit, previous_commit и артефакты ещё требуют проверки summary. Все 35 запрошенных этапов PASS, 0 FAIL/BLOCKED на верхнем уровне, включая portable-regression (15 групп по матрице), all-script-gates, ZIP repeat/verify, Windows ZIP/client E2E, Compose/MinIO, installed PG17/SILO, Setup build и Setup lifecycle. Ошибка Pascal Script предыдущего SHA больше не воспроизводится. Node diagnostic mode (--allow-newer-node). Full Windows acceptance NOT_RUN. Источник — консоль владельца, не полный набор JSON/логов; внутренние skips/warnings и хеши нового ZIP/EXE не проверены. Следующее действие — read-only verify_local_setup_evidence.py --require-expanded для этого QA и tested SHA; не повторять полный run без новой причины. Clean offline Windows, strict historical Node, визуальная приёмка, ACL/reboot, лицензии/подпись, persistent provisioning, remote TLS и полный граф остаются открытыми. Не переносить PASS на последующий documentation HEAD.

### Сверка локальных доказательств — 16.12.2026

16.12.2026 — evidence verifier --require-expanded PASS, QA 20261216-032100-662037. Source and runner `f79158bda6641e6f5940ef83aa9cc1308a70d30f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`; 35 fresh stages, components both/web PASS, both postgres/s3 initialized/installed-attach/catalog-restart/uninstall-preserves-provider PASS. ZIP SHA-256 9da3b764cc431aa54cf88fad71841ff10be80c0e9dd4daa0c236c0ff9944db8a; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup.exe 81854695dfcd73dffb582db4fbdff1007e092a0529b7b80c32e91ee48707eebd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest cb64c19ec8f6bc855537e9f13f23a07b1d6b24c6e0fa9628384d25c8fc704bce; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope: local evidence consistency only; licenses NOT_REVIEWED, full Windows acceptance NOT_RUN, publication_authorized false. Raw per-test logs not independently inspected. No PASS transfer to a later SHA.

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

### 17.12.2026 — CD-03/04 canonical Windows diagnostic/evidence PASS

QA `CD03-CD04-20261217-020438-082`; source/runner `69a29320660f683c0f7e8b9b593351bc548727a7`; previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Clean version preflight PASS; fresh 35/35 stages, 17 portable groups, no failed/blocked top-level stages. Verifier --require-canonical PASS; component 2/2, providers 8/8, managed CLI 10/10, managed Setup 2/2, canonical SQLite 6/6, PG17 12/12, SILO 12/12. Each representative graph contains 2 annotation revisions, 17 audit records, image original/preview, dataset/version/item and job snapshot/artifact. Graph SHA-256 SQLite 6701fbe7f4bf24c7bd6120183c9758cd20f632cdb18ea9fb553da783a4f44832; PG 2981a4103876163dc6238a39254cddf1c7237aaebd285d2e1d5534dc6fc0d2e3; SILO c0716ec2e02454c8ebb286531a6a1c579f5348042a27dc08724f7cc64b333033. ZIP a19ff0c1c01db656285655f0f3a280051d704d743387fa61f9a5db1ce21d9351; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup cfa64cf6d7cf4f36b4eb96afcf831cf2d59b85fd10ffab67d235a6c8cf978fbd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 5a1d1c6ace2dc90763069d4b2022feb7492b4248c31151f11caeae08e82534a1; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95, 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope local evidence consistency only; raw inner logs/warnings not independently inspected. Strict Windows acceptance NOT_RUN, license review NOT_REVIEWED, publication_authorized false. Canonical installed operations and negative local attachment checks PASS at this exact SHA; real offline update, changed-schema migration, rollback, external provider update, limited accounts and remote TLS remain open. No PASS inheritance to later SHA.

### CD-03/04 — restricted PostgreSQL, explicit CA, offline update and guarded rollback (CODE / NOT_RUN)

Последняя принятая диагностическая сборка остаётся 69a29320660f683c0f7e8b9b593351bc548727a7 (35/35 и canonical 30/30). Новый пакет реализован, новый SHA ещё не испытан. Новые managed PostgreSQL создают отдельную runtime login idm_runtime после инициализации принадлежащего IDM контейнера; администратор остаётся в защищённом initialization-state, не в опубликованном profile.json. Runtime имеет CONNECT/USAGE, DML и sequence permissions без superuser/createdb/createrole/replication/bypassrls, CREATE в public и TEMP; schema_migrations доступна на чтение, но не на изменение/очистку. Существующие/удалённые провайдеры и прежние managed volumes не переопределяются. SILO restricted account и recovery незавершённого provisioning остаются открытыми.

Опциональное поле ca_file для JSON PG/S3: обычный абсолютный файл, до 16 MiB, только PG verify-full / S3 HTTPS. PG sslrootcert передаётся в DSN и installed attach, S3_CA_BUNDLE — в attach, основной boto3 client, maintenance и cutover; проверка TLS не отключается. CA хранит и обновляет владелец; приложение не копирует CA и не создаёт доверие автоматически. Тесты параметров и mock драйверов не являются проверкой настоящего удалённого TLS handshake, его негативных certificate/hostname сценариев или ротации CA.

SQLite rollback: только явно выбранный local verified snapshot в state/backups, ожидаемый full commit прежней сохранённой версии, --confirm-rollback, совпадающий migration inventory, хеши release files, идентичные конфигурация и SHA-256 автономного SQLite snapshot до/после trial на копии. Проверка ограничивает RAM, но требует дополнительного диска/времени на снимки; физическое изменение БД может консервативно запретить rollback даже при одинаковом логическом графе. Только атомарная смена receipt, не переписывает live DB и не удаляет версии/данные. После новых записей или несовпадения — отказ без потери данных. Не поддерживает смену схемы, PG/SILO update или automatic downgrade. После rollback повторный update в уже существующий candidate dir требует отдельного recovery workflow; автоматического удаления нет.

Новый опциональный runner flag --with-offline-upgrade требует свежий запуск, Setup runtime и explicit --previous-commit (совместимая предыдущая версия с offline-bundle flags, например 69a29320660f683c0f7e8b9b593351bc548727a7). Использует точный проверенный payload того же Setup build; реальный previous ZIP Web-only install, отказ неправильного bundle digest, wheelhouse update, отказ неподтверждённого rollback, receipt-only rollback, restart/uninstall. Дополнительно обычный ZIP gate записывает новый domain после обновления и проверяет отказ rollback без изменения receipt/данных. Verifier --require-offline-upgrade требует всё предыдущее canonical evidence + offline_upgrade, rollback_after_writes, privilege_checks. 35 верхнеуровневых этапов и 17 portable groups (расширено содержимое). Offline wheelhouse update не означает испытание при физически отключённой сети: network_isolation=NOT_RUN. Для этого нового пакета полные тесты и Windows acceptance NOT_RUN. Изолированный Linux эксперимент SQLite backup/DELETE/SHA-256 (16 MiB BLOB, DELETE/WAL, checkpoint, новые committed записи и собственный scratch cleanup) 7/7 assertions PASS, не полный тест репозитория; прямой git checkout блокируется DNS. Изменённая схема, external updates, SILO least privilege, реальные TLS/clean-offline и CD-05–08 остаются открыты. GitHub Actions/master/release не изменены.

### 17.12.2026 — CD-03/04 security and offline upgrade diagnostic PASS

QA `CD03-CD04-SECURITY-20261217-113749-458`; source and runner `999d677ca33aeb175a0efb5d23929a07c9d2693a`; previous `69a29320660f683c0f7e8b9b593351bc548727a7`. Version preflight, fresh requested checks 35/35, 17 portable groups, canonical 30/30, offline_upgrade 5/5, managed-postgres-restricted-role PASS, rollback_after_writes PASS, components 2/2, provider 8/8, managed CLI 10/10, managed Setup 2/2; --require-offline-upgrade verifier PASS. ZIP SHA256 10ad3513e98e70bcc39027c4ff405f0ec697e90c0e28221e5dec640f48158fd5; previous ZIP a19ff0c1c01db656285655f0f3a280051d704d743387fa61f9a5db1ce21d9351; Setup f5eae2da3b035656bc011258a231a143e7c4b6aed4f8930db7f16bc8d822a2d0; bundle 7cae4630c2eb8fd495b84c6851193894c65b2f7bb16825c94278ec6d19847293; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; licenses b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95 (47 wheels). Canonical graph SHA256 SQLite c87096773c5f002526f4536eacc320da118ba0fd2e517540b5529eff1445ffed, PG 5868377865b051fdde924a29c3ed8576fac3b1e3f547fab3eadd486121996c52, SILO 32886647a4a1a7d5e96dff57521f7a534700c11a41fd4a6394fdbeab01a573c0. Node v24.19.0/npm 11.17.0 allow-newer-same-major. Raw per-test logs not independently audited. Full Windows acceptance, network isolation NOT_RUN; license review NOT_REVIEWED; publication_authorized false. Actual wheelhouse update and unchanged-schema receipt rollback accepted diagnostically, including post-write refusal. PG restricted login verified. CA wiring covered by regression, not remote TLS handshake. No PASS inheritance to a new SHA.
