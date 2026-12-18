# Автономный Setup.exe — Windows x64 (экспериментальный кандидат)

Stage 6.5-F.2.10. Установщик основан на Inno Setup и общем ядре scripts/install_windows.py. **Актуально 18.12.2026:** ca9084d (предыдущий 999d677): 35/35 fresh local QA, 45/45 targeted, --require-recovery PASS, recovery PG/SILO 2/2 и DACL 3/3. [Полный протокол и хеши](stage6_5_distribution_plan.md#17122026--cd-03040506-dacl-and-recovery-diagnostic-and-evidence-pass). Независимая приёмка/сеть NOT_RUN, лицензии NOT_REVIEWED, публикация запрещена. Новый инструментарий [exact candidate handoff](release_candidate_acceptance.md) — CODE, Windows NOT_RUN. История ниже относится только к указанным SHA. Не публиковать как стабильную версию.

**До сборки и перед каждым испытанием Setup.exe:** [проверить версию](testing_guide.md#обязательная-проверка-версии-перед-тестированием), сверить source SHA в ZIP manifest и build-report, SHA-256 конкретного EXE с доверенной суммой; после установки проверить version/commit в installation.json. Не тестировать другой файл под тем же именем.

## Что входит в поставку

- Проверенный release ZIP с React dist, backend и PySide6.
- Переносимый CPython 3.12 x64 (python-build-standalone, install_only, динамическая Windows-сборка).
- Wheelhouse с закреплёнными Python-зависимостями; pip работает с --no-index.
- Манифест SHA-256 всех файлов payload, отдельная сумма готового EXE, инвентаризация лицензий runtime и wheel.
- Графический выбор нового постоянного каталога, опциональный JSON существующего PG17/S3, подтверждение исключительного доступа, ярлыки.

Python размещается в versions/<версия>/python, venv создаётся от этого постоянного интерпретатора. Конфигурация и данные находятся в state. TEMP содержит только установочные ресурсы. SQLite не требует сети; подключение существующего удалённого сервера требует доступа к нему.

## Сборка на Windows через MINGW64

Потребуются: Python 3.12 x64, Node.js и npm для сборки React, Git, Inno Setup 6.3+ (ISCC.exe), интернет для подготовки wheelhouse, свободное место для staging, распаковки и EXE.

1. Получить доверенный новый ZIP из этой ветки по [инструкции сборки](installation_mingw64.md). Рядом должен быть .zip.sha256. Не использовать исторический ZIP из CI до F.2.10.
2. Скачать совместимый CPython 3.12 x86_64-pc-windows-msvc install_only.tar.gz из [python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases). Проверить издателя и контрольную сумму независимым доверенным способом. Не использовать обычный embeddable ZIP: нужен рабочий venv. Указать точный SHA-256, а не произвольное значение.
3. Установить Inno Setup с [официального сайта](https://jrsoftware.org/isdl.php). Из корня checkout выполнить, заменив пути:

```bash
SHA="$(git rev-parse HEAD)"
./.venv/Scripts/python.exe scripts/build_windows_setup.py \
  --archive "D:/Releases/Dataset_manager-candidate-${SHA:0:12}.zip" \
  --runtime "D:/Releases/cpython-3.12-windows-install_only.tar.gz" \
  --runtime-sha256 "EXPECTED_RUNTIME_SHA256" \
  --commit "$SHA" \
  --iscc "C:/Program Files (x86)/Inno Setup 6/ISCC.exe" \
  --out "D:/Releases/idm-setup-build"
```

Каталог --out не должен существовать. Сборщик проверяет ZIP и runtime, загружает только binary wheels, проверяет офлайн-разрешение зависимостей в новом venv, формирует лицензионную ведомость и payload, затем вызывает ISCC. При ошибке итоговый EXE не считается принятым. Артефакты ожидаются в dist внутри --out: DatasetManager-<версия>-Setup.exe, .exe.sha256, license-inventory.json. Лицензионная ведомость не заменяет ревизию прав распространения. Для публичной поставки нужна отдельная проверка лицензий и подпись EXE; SHA-256 не удостоверяет издателя.

## Установка

Проверить источник Setup.exe и SHA-256. Запустить EXE от обычного пользователя, выбрать новый каталог (по умолчанию LOCALAPPDATA/DatasetManager). Для новой SQLite оставить поле JSON пустым. Для существующих PostgreSQL/S3 указать приватный JSON по инструкции MINGW64 и подтвердить отсутствие других писателей. Пароли в аргументы не передаются. Setup должен вернуть ошибку при неуспехе общего ядра. При частичной установке каталог сохраняется для диагностики; существующие каталоги не перезаписываются.

Для автоматизированной приёмки из Git Bash:

```bash
./DatasetManager-candidate-EXAMPLE-Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /IDMDIR="D:/IDM Acceptance" /IDMSHORTCUTS=0
```

Пример имени EXE заменить реальным. Мастер поддерживает выбор Web-only или Web + Desktop, отдельный data-dir и тип хранилища (новый wizard ещё требует Windows smoke). Встроенные страницы мастера могут быть на русском, пользовательские страницы пока на английском. Регистрация удаления теперь выполняется общим ядром через HKCU, а не встроенным Inno uninstaller. См. [безопасное удаление и повторную установку](uninstall_and_reinstall.md). Запуск — start.cmd, start_both.cmd, start_desktop.cmd. Остановка — stop.cmd.

## Приёмка

1. Скомпилировать EXE и проверить итоговый код возврата.
2. Проверить чистую Windows 10/11 x64 без системного Python, Git, Node.js, с отключённым интернетом (SQLite). Убедиться в создании permanent python и .venv и удалении временных ресурсов Setup.
3. После выхода из Setup и перезагрузки запустить React/PySide6, проверить авторизацию, импорт, чтение, разметку и экспорт, сохранность SQLite.
4. Проверить повторную установку, пробелы/кириллицу в пути, испорченный ZIP и wheel, отсутствие места, отказ ACL, ошибки профилей, остановку и ярлыки.
5. Проверить отдельные PostgreSQL 17 и SILO. Миграции существующей схемы, создание нового внешнего хранилища и обновление пока не входят в этот кандидат.

До строгой приёмки статус F.2.10 — диагностический Windows smoke PASS / full gate OPEN (f79158bd). GitHub Actions оставлены отключёнными.

Для новых установок с dispatcher см. [резервное копирование и обновление SQLite](upgrade_and_rollback.md). Это ограниченный same-schema сетевой update; Setup.exe обновление существующей установки не выполняет.

### Проверка пути (CD-01)

Новые версии общего установщика требуют короткий локальный каталог: путь `install-dir/versions/<version>` не длиннее 110 UTF-16 units (запас для `.venv` и вложенных файлов PySide6); пути членов ZIP также проверяются. Например `D:/IDM`. Пробелы и кириллица поддерживаются, CMD-метасимволы и redirected paths отклоняются. Политика консервативна и не меняет настройки Windows. Старый установленный updater может не иметь этого guard; не применять прежние версии к длинным каталогам. При update нового кода проверка пути и подготовка кандидата выполняются до резервной копии, а backup остаётся обязательным до trial и переключения receipt.

### Журнал установки

После успешной предварительной проверки в новом install-dir создаётся `install-report.json`. В нём текущий этап, PASS/FAIL, время, SHA и версия, тип ошибки/код возврата без токенов и содержимого `.env`. При отказе preflight каталоги не создаются; смотрите сообщение консоли/Setup. При прерывании процесса возможен RUNNING, не считайте его успешной установкой. `installation.json` — единственный commit point успешного smoke; при сбое финальной записи отчёта возможен warning с действующим receipt. Не отправляйте state и необезличенные логи pip. Старые partial roots не удаляются автоматически.

### Выбор отдельного state

Новый wizard имеет optional Data directory (пусто = root/state), silent параметр `/IDMDATA=D:\IDM-data`. Общий installer проверяет новый локальный абсолютный путь, его отсутствие и непересечение с каталогом кода, защищает state ACL и связывает receipt format 2 с marker владельца. Сборка Inno Setup PASS на f79158bd; чистая автономная приёмка ещё NOT_RUN.

### CD-02: рабочая область и доказательства сборки

`--out` остаётся новым каталогом результатов. Вложенные runtime, wheelhouse, payload и тестовый venv теперь формируются в отдельной короткой уникальной рабочей области (по умолчанию LOCALAPPDATA/IQ/s<random>; переопределяется `--work-root`). Лимит 55 UTF-16 units для work directory защищает от ошибки PySide6 в длинном TEMP/QA пути, но не гарантирует совместимость всех будущих wheel. Рабочая область сохраняется для диагностики; следите за свободным местом. `build-report.json` в --out содержит этап, статус, исходный commit, SHA-256 ZIP, runtime, ISCC, bundle manifest, EXE и license inventory. PASS означает успешную сборку, не подпись, не разрешение распространения и не чистую Windows-приёмку. Новый builder ещё не испытан с реальными ISCC/runtime. В локальном комплексном runner передайте `--setup-runtime`, `--runtime-sha256`, `--iscc` и при необходимости `--windows-test-root` (также используется для рабочей области сборки).

## Первая реальная сборка CD-02.2 из PowerShell (PyCharm)

На 16.12.2026 выбран фиксированный runtime для пробной сборки: [Astral Python Build Standalone release 20261211](https://github.com/astral-sh/python-build-standalone/releases/tag/20261211), asset ID 866114150, файл `cpython-3.12.16+20261211-x86_64-pc-windows-msvc-install_only.tar.gz`, ожидаемый SHA-256 `f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82` (опубликованный digest в GitHub REST API, не вычисленный из только что скачанного файла). Не заменять архив без отдельного изменения версии и проверенной суммы. Эта проверка контролирует целостность, не заменяет проверку издателя и лицензий.

Установите Inno Setup 6.3+ из [официального источника](https://jrsoftware.org/inno-setup/downloads) с учётом условий лицензии. Для первого прогона предпочтителен Inno Setup 6.x, на котором рассчитан существующий скрипт. При другом каталоге установки укажите путь к ISCC.exe вручную. В корне checkout выполните:

```powershell
$ErrorActionPreference = 'Stop'
$tools = Join-Path $env:LOCALAPPDATA 'IDM-Tools'
New-Item -ItemType Directory -Path $tools -Force | Out-Null
$runtime = Join-Path $tools 'cpython-3.12.16+20261211-x86_64-pc-windows-msvc-install_only.tar.gz'
$runtimeSha = 'f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82'
$url = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.12.16%2B20261211-x86_64-pc-windows-msvc-install_only.tar.gz'
if (-not (Test-Path -LiteralPath $runtime -PathType Leaf)) {
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile "$runtime.part"
    if ((Get-FileHash -LiteralPath "$runtime.part" -Algorithm SHA256).Hash -ne $runtimeSha) { throw 'Runtime SHA-256 mismatch' }
    Move-Item -LiteralPath "$runtime.part" -Destination $runtime
}
if ((Get-FileHash -LiteralPath $runtime -Algorithm SHA256).Hash -ne $runtimeSha) { throw 'Runtime SHA-256 mismatch' }
$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    (Get-Command ISCC.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
if (-not $iscc) { throw 'ISCC.exe not found. Install Inno Setup or specify its path manually.' }
Get-Item -LiteralPath $runtime, $iscc | Select-Object FullName, Length
Get-FileHash -LiteralPath $runtime -Algorithm SHA256
```

После проверки инструментов, в том же терминале (из чистой ветки, только disposable Windows, порт 8000 свободен, Docker Linux Engine доступен):

```powershell
.\.venv\Scripts\python.exe scripts/run_local_distribution.py --confirm-disposable --with-providers --allow-newer-node --setup-runtime "$runtime" --runtime-sha256 "$runtimeSha" --iscc "$iscc"
```

Это **новый** прогон нового source SHA, не resume старых ZIP. Диагностический allow-newer-node относится к исторической версии; строгий двухверсионный gate требует точного historical toolchain. Должны появиться setup-build и windows-setup-lifecycle; build-report.json находится в setup-build, итоговый EXE + checksum + license inventory в setup-build/dist. При FAIL сохранить лог соответствующего этапа и build-report.json; не стирать рабочую область. Успех smoke на машине разработчика не доказывает автономную установку на чистой отключённой от сети Windows.

### Сверка сохранённого результата первой сборки

По выводу терминала 16.12.2026 setup-build и windows-setup-lifecycle PASS (bf056c36). Не пересобирать уже испытанный EXE для получения доказательств. В PowerShell после обновления checkout:

```powershell
.\.venv\Scripts\python.exe scripts/verify_local_setup_evidence.py --qa "$env:LOCALAPPDATA\IDM-QA\20261216-010632-643262" --commit bf056c36e24126cfab399f2b9a533fac48c07d8a
```

Проверка читает существующие summary, sidecars и файлы, не меняет их. Вывод PASS означает согласованность локальных доказательств, а не чистую offline-приёмку, независимую аттестацию или право публикации. Не передавать wheelhouse, state или сырые секреты. Следующие этапы CD-02: выбор компонентов и приёмка на отдельной чистой Windows без сети/системного Python; review лицензий и подпись до публичной поставки.

## CD-02.3: варианты комплектации

Backend и React обязательны. Web + Desktop (по умолчанию) дополнительно устанавливает PySide6; Web-only не устанавливает Qt и не создаёт desktop/both CMD и ярлыки. Исходный ZIP и offline EXE общие (оба варианта находятся в payload); выбор уменьшает установленный объём, а не размер EXE. Silent: `/IDMCLIENTS=web` или `/IDMCLIENTS=both`, `/IDMSTORAGE=sqlite|postgres|s3`. Для существующего PG17/SILO указать /IDMPROFILE и /IDMEXCLUSIVE=1; тип должен совпадать. Старый /IDMPROFILE без storage mode сохраняет автоопределение. Отдельный data-dir и recovery поддерживаются. Для existing modes провайдеры должны быть подготовлены; отдельные new managed modes описаны ниже (CODE / NOT_RUN).

Чистая Windows-приёмка: на отдельной VM snapshot проверить отсутствие системных Python/Node/Git, отключить сетевой адаптер (не отключать на рабочей машине), перенести именно испытанный EXE и .sha256, сравнить Get-FileHash, выполнить обе комплектации в новых коротких каталогах, проверить GUI/REST, restart после перезагрузки, сохранность SQLite, backup/uninstall/recovery. Записать SHA EXE, ОС, конфигурацию, результат каждой проверки; не считать dev-PC smoke доказательством offline clean acceptance. Ревизия лицензий и подпись остаются обязательными до публичного релиза.

**16.12.2026:** expanded setup-build и windows-setup-lifecycle PASS на `f79158bda6641e6f5940ef83aa9cc1308a70d30f`; хеши нового артефакта и component_checks проверить по сохранённому QA. Не считать это независимой offline-приёмкой.

### Сверка локальных доказательств — 16.12.2026

16.12.2026 — evidence verifier --require-expanded PASS, QA 20261216-032100-662037. Source and runner `f79158bda6641e6f5940ef83aa9cc1308a70d30f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`; 35 fresh stages, components both/web PASS, both postgres/s3 initialized/installed-attach/catalog-restart/uninstall-preserves-provider PASS. ZIP SHA-256 9da3b764cc431aa54cf88fad71841ff10be80c0e9dd4daa0c236c0ff9944db8a; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup.exe 81854695dfcd73dffb582db4fbdff1007e092a0529b7b80c32e91ee48707eebd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest cb64c19ec8f6bc855537e9f13f23a07b1d6b24c6e0fa9628384d25c8fc704bce; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope: local evidence consistency only; licenses NOT_REVIEWED, full Windows acceptance NOT_RUN, publication_authorized false. Raw per-test logs not independently inspected. No PASS transfer to a later SHA.

### CD-03.3a: отдельная подготовка локального провайдера

[Экспериментальный managed-provider CLI](managed_local_providers.md) создаёт новый отдельный PostgreSQL/SILO и profile.json, который можно выбрать в текущем мастере. Явное создание внутри Setup реализовано в CD-03.3b; Windows acceptance этого кода NOT_RUN.

### CD-03.3b — managed provider selection in Setup and ZIP (CODE / NOT_RUN)

New explicit modes `managed-postgres` and `managed-s3` in Setup (silent `/IDMSTORAGE=managed-postgres|managed-s3 /IDMREGISTRY=<new separate path> /IDMPORT=<free loopback port> /IDMCREATE=1`); equivalent ZIP CLI `--storage-mode postgres|s3 --managed-registry <new path> --managed-port <port> --confirm-create-managed`. No automatic Docker installation. Existing profile attachment and SQLite remain unchanged; mixed managed/existing/recovery flags are refused before writes. Registry must be separate from code and state, new with existing parent. Verified application and permanent venv are prepared before invoking the managed provider CLI; state and receipt are published after successful provisioning and smoke. On failure the new resources and registry are retained, no automatic removal. Installed receipt records managed_registry. Docker images must already be cached for offline use; otherwise Docker may fetch pinned images. No guarantee of clean offline installation with Docker absent. The extended Setup lifecycle gate when --with-providers exercises both managed modes with real EXE, Web-only, restart, data retention and disposable cleanup. Evidence flag `--require-managed-setup` implies previous managed and expanded requirements. Portable unit tests cover mixed selection, provisioning order and failure preservation. Full Windows/ISCC/Docker acceptance for this new source NOT_RUN; previous e096d3e PASS is historical. GUI visual checks, restricted accounts, remote TLS, complete graph and partial-provision recovery remain open.

### CD-03.3b — Windows diagnostic and managed Setup evidence PASS

17.12.2026: QA CD03B-20261217-004302-271; source and runner `26a64bc5a877f308da2dd2dfe2ebf3f65dce171f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`. Clean version preflight PASS, 35/35 fresh requested stages PASS, portable 16 groups, all-script and Ruff PASS. Local evidence verifier --require-expanded --require-managed --require-managed-setup PASS; components 2/2, ordinary providers 8/8, managed CLI 10/10 and actual managed Setup PG17/SILO 2/2 PASS. ZIP SHA-256 8581d89483a731672f6dc8b9003ef97ee0a09f81b19619305e5a9ebe178bcdd0; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup f0e2ce3072c7d220e017f95738d789c9ed6eda7a9bcc2a2fae46119026fbd21c; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest 71a4e7da95d69d79ee0b5d720deb76bc34ac3ae17ac55cec7ff5d65990a8a5c2; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95, 47 wheels. Node v24.19.0/npm 11.17.0 diagnostic policy allow-newer-same-major. Local evidence consistency only, raw per-test warnings/skips not audited, licenses NOT_REVIEWED, strict Windows acceptance NOT_RUN, publication_authorized false. CD-03.3a/b diagnostic/evidence PASS for this exact SHA. Do not transfer PASS to later code. Development cadence: consolidate remaining CD-03 security/diagnostic/graph and related CD-04 canonical maintenance/offline update, run one fresh consolidated gate after the package, not after each commit. Remote TLS, least-privilege accounts, changed-schema and strict clean-machine gates remain open.

### Объединённый пакет CD-03 / CD-04 — installed canonical maintenance (CODE / NOT_RUN)

Режимы `storage-check`, `storage-export`, `storage-verify`, `storage-restore` подключены к стабильному installed manager, с остановкой только своего backend, командным/installed-backend/storage-maintenance locks и явным подтверждением отсутствия других writers. Экспорт защищённого пакета и проверка полного графа используют существующий canonical engine Stage6-H; restore только в отдельно выбранную пустую инициализированную SQLite/PG или пустой непересекающийся S3 prefix в существующем bucket, без смены активного профиля. Dry-run и exact-package resume; старые backup/update/restore-copy не изменены по назначению. Ошибки attachment классифицированы безопасными кодами, raw secrets не выводятся. SQLite same-schema update может использовать проверенный offline bundle, с явным trusted SHA-256 bundle-manifest и совпадением embedded ZIP/commit; pip --no-index, --find-links, --only-binary. Реальный offline two-release gate пока NOT_RUN; обновление изменённой схемы, rollback и update внешних providers не реализованы этим пакетом.

Windows gates расширены без новых верхнеуровневых стадий: реальный REST граф (изображение, 2 ревизии аннотации, pinned dataset version, YOLO job и артефакт), canonical check/export/verify, dry-run/restore/resume в отдельную SQLite для каждого из трёх источников, дополнительно native PG и S3 targets, отказ для непустого target, неизменность graph SHA, негативные локальные проверки credentials, недоступности и отсутствующей схемы на обоих providers. Доказательства `canonical_sqlite` и `canonical_checks` обязательны при новом `--require-canonical` (включает managed Setup/managed/expanded). 35 top-level stages, 17 portable groups. Новый Windows gate NOT_RUN. Полные raw logs и graph packages остаются локальными/защищёнными, не выкладывать в Git. Scope representative graph, не все CRUD/UI/import permutations. Least-privilege PG/SILO runtime accounts, custom CA/remote TLS real acceptance, partial provisioning recovery, changed-schema migration и строгая offline/Windows/release acceptance остаются открытыми. GitHub Actions/master/release без изменений. [Инструкция по эксплуатации](installed_canonical_maintenance.md).

### CD-03/04 — restricted PostgreSQL, explicit CA, offline update and guarded rollback (CODE / NOT_RUN)

Последняя принятая диагностическая сборка остаётся 69a29320660f683c0f7e8b9b593351bc548727a7 (35/35 и canonical 30/30). Новый пакет реализован, новый SHA ещё не испытан. Новые managed PostgreSQL создают отдельную runtime login idm_runtime после инициализации принадлежащего IDM контейнера; администратор остаётся в защищённом initialization-state, не в опубликованном profile.json. Runtime имеет CONNECT/USAGE, DML и sequence permissions без superuser/createdb/createrole/replication/bypassrls, CREATE в public и TEMP; schema_migrations доступна на чтение, но не на изменение/очистку. Существующие/удалённые провайдеры и прежние managed volumes не переопределяются. SILO restricted account и recovery незавершённого provisioning остаются открытыми.

Опциональное поле ca_file для JSON PG/S3: обычный абсолютный файл, до 16 MiB, только PG verify-full / S3 HTTPS. PG sslrootcert передаётся в DSN и installed attach, S3_CA_BUNDLE — в attach, основной boto3 client, maintenance и cutover; проверка TLS не отключается. CA хранит и обновляет владелец; приложение не копирует CA и не создаёт доверие автоматически. Тесты параметров и mock драйверов не являются проверкой настоящего удалённого TLS handshake, его негативных certificate/hostname сценариев или ротации CA.

SQLite rollback: только явно выбранный local verified snapshot в state/backups, ожидаемый full commit прежней сохранённой версии, --confirm-rollback, совпадающий migration inventory, хеши release files, идентичные конфигурация и SHA-256 автономного SQLite snapshot до/после trial на копии. Проверка ограничивает RAM, но требует дополнительного диска/времени на снимки; физическое изменение БД может консервативно запретить rollback даже при одинаковом логическом графе. Только атомарная смена receipt, не переписывает live DB и не удаляет версии/данные. После новых записей или несовпадения — отказ без потери данных. Не поддерживает смену схемы, PG/SILO update или automatic downgrade. После rollback повторный update в уже существующий candidate dir требует отдельного recovery workflow; автоматического удаления нет.

Новый опциональный runner flag --with-offline-upgrade требует свежий запуск, Setup runtime и explicit --previous-commit (совместимая предыдущая версия с offline-bundle flags, например 69a29320660f683c0f7e8b9b593351bc548727a7). Использует точный проверенный payload того же Setup build; реальный previous ZIP Web-only install, отказ неправильного bundle digest, wheelhouse update, отказ неподтверждённого rollback, receipt-only rollback, restart/uninstall. Дополнительно обычный ZIP gate записывает новый domain после обновления и проверяет отказ rollback без изменения receipt/данных. Verifier --require-offline-upgrade требует всё предыдущее canonical evidence + offline_upgrade, rollback_after_writes, privilege_checks. 35 верхнеуровневых этапов и 17 portable groups (расширено содержимое). Offline wheelhouse update не означает испытание при физически отключённой сети: network_isolation=NOT_RUN. Для этого нового пакета полные тесты и Windows acceptance NOT_RUN. Изолированный Linux эксперимент SQLite backup/DELETE/SHA-256 (16 MiB BLOB, DELETE/WAL, checkpoint, новые committed записи и собственный scratch cleanup) 7/7 assertions PASS, не полный тест репозитория; прямой git checkout блокируется DNS. Изменённая схема, external updates, SILO least privilege, реальные TLS/clean-offline и CD-05–08 остаются открыты. GitHub Actions/master/release не изменены.

Для удалённого PostgreSQL с private CA дополнительно передайте JSON поле `ca_file` с абсолютным путём к доверенному PEM и `sslmode: verify-full`. Для удалённого SILO/S3 с private CA — `ca_file` и HTTPS endpoint. Не используйте disable/HTTP для удалённых endpoints. Если файл CA удалён, повреждён или сертификат не доверен, соединение должно отказать; реальная проверка удалённого TLS остаётся отдельной приёмкой.

### CD-03/05/06 — восстановление прерванной публикации провайдера и аудит DACL (CODE / NOT_RUN)

Последняя испытанная версия — `999d677ca33aeb175a0efb5d23929a07c9d2693a`, diagnostic/evidence 35/35. Новый пакет не наследует этот PASS.

* Managed PostgreSQL/SILO: `inspect` выводит только identity, mode, port, последний записанный phase/status, состояния engine/container/volume/profile и возможность дальнейшей проверки. Не выводит содержимое профиля или Docker Config.Env. `recover --registry <PRIVATE_REGISTRY> --identity <EXACT_IDENTITY> --confirm-recover` завершает только прерванную публикацию уже инициализированного совместимого провайдера. Точный Docker Engine, immutable container ID, pinned image, mount, port, ownership тома, совпадающий локальный runtime profile и read-only attach обязательны. PG runtime role проверяется отдельно. Не сбрасывает пароль, не запускает миграцию и не пересоздаёт ресурсы; pending profile публикуется только после проверки. Поддержаны этапы container-created (если профиль уже готов и schema существует) и initialized, включая прерывание между rename profile и commit receipt. Для planned/volume-created, отсутствующей схемы, неопределённого container ID, непройденной настройки роли и конфликтов требуется ручное исследование; автоматическое повторение раннего provisioning намеренно запрещено. Не останавливает/запускает контейнеры при recovery. Операции одного registry сериализованы OS lock; legacy код не соблюдает этот новый lock, поэтому не использовать старые и новые команды одновременно.
* Windows: `audit_state.cmd` (или `installed_dispatch.py audit-state`) — read-only DACL audit выбранных state paths; проверяются защищённый корень, явные и наследуемые ACE по SID, разрешены только текущий пользователь и LocalSystem. JSON содержит статус и число проверенных путей. Не меняет ACL. Не является рекурсивной проверкой всех файлов, owner/SACL, административного доступа или полноценной security attestation.
* Реальный Windows gate: controlled interruption перед финальной записью ready receipt обоих новых disposable providers, восстановление без смены container ID/credentials, диагностика до/после, проверка приватных ACL registry и profile; затем существующие REST graph/restart/uninstall/canonical gates. Проверки private DACL отдельно на installed Setup state, retained backup и recovered state; portable Windows-specific test добавляет посторонний ACE только к вновь созданному тестовому файлу и требует отказа аудита. Linux: Windows-only проверки явно skipped. Новый evidence flag `--require-recovery` включает все предыдущие `--require-offline-upgrade` проверки и требует `recovery_checks` PG/SILO и `private_acl_checks` (3/3). Число верхнеуровневых stages не изменено. Новый полный gate ещё NOT_RUN.
* Остаются SILO least-privilege runtime, ранний provisioning recovery, настоящий remote TLS handshake, changed-schema migration, same-schema update PG/SILO, CD-05 autostart/log rotation/reboot/Windows Apps, финальная clean-network-off acceptance и CD-06–08. CI workflows/master/release не изменены.

Для новой версии запустите из корня установки `audit_state.cmd`; для старого stable launcher используйте action `audit-state` через dispatcher. При отказе не назначайте Everyone/Users права на state. Проверяйте ACL под исходной учётной записью установки.

### 17.12.2026 — installed DACL root-cause correction (CODE / NOT_RUN)

Completed fresh QA CD03-CD05-DACL-FIX-20261217-130328-546, source/runner 9db35517644de44dde2375794964fd15e2057c9c, previous 999d677ca33aeb175a0efb5d23929a07c9d2693a: 33/35 PASS, no blocked, 19/19 targeted security. Both failed installed gates have error_type PrivateACLError. External prepared PG/SILO attach/restart/uninstall 8/8 PASS; managed gate fails before recording first provisioning recovery. Setup installed both, HTTP and canonical SQLite 6/6 PASS, then fails private state audit. ZIP SHA256 fa44de5b13967f5a22635bc53ceb6f979e6f3150b8737448e17104380f20cd4f; Setup SHA256 52444ec41408aa4263043d59a35e5399e2f7e52defb60684019565590f612099; canonical SQLite 75581bbe8c7f1a26b8d5075820b6fb9e6c1648776d7bc50e8b9da9c2e841b7fd. Previous logger discarded exact ACL code/index; cannot prove the exact ACE from logs. Source-level defect: CPython >=3.12.4 Windows mkdir(mode=0o700) creates explicit private ACL, whereas previous positive fixture used default mkdir. icacls /inheritance:r /grant:r did not replace all explicit ACEs; backup parent/snapshot/trial also used 0700 without normalization. New protect_state replaces ONLY access descriptor of new ordinary empty directory with protected DACL for current SID and LocalSystem, validates actual DACL before secrets, does not modify existing populated directories or relax audit. Newly created backup parent/snapshot/trial normalized; existing backup parent left unchanged, legacy DACL may require separately authorized remediation. Regression fixtures cover actual 0700 plus injected foreign explicit ACE, create_state, nested registry and atomic profile rename, backup parent/two snapshots, refusal nonempty, fixed redacted error grammar. Installed gates persist allowed ACL error code/index in JSON and log, never raw exceptions or credentials. Windows verification pending. No PASS inheritance, no resume on changed SHA, no data cleanup. Latest complete diagnostic PASS remains 999d677. New features deferred pending regression resolution.
