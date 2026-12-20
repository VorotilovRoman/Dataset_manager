# CD-02 / CD-06 / CD-07 — приёмка точных артефактов

Статус инструментария: CODE; независимая Windows-приёмка NOT_RUN. Это локальный handoff, не публикация и не замена [плана CD](stage6_5_distribution_plan.md).
По журналу владельца на `8dd381602ff1c2cf8d1b9a75f8f7d4505e771376` получены 35/35 и Evidence PASS, затем удалён временный каталог Setup вместе с payload. Для следующего исходного SHA нужен свежий прогон. Старый кандидат можно проверить отдельно, но нельзя выдавать его за новый.

## 1. Builder: создание кандидата из уже испытанного ZIP и EXE

Перед тестированием [проверить ветку, HEAD и чистоту checkout](testing_guide.md#обязательная-проверка-версии-перед-тестированием); ожидаемый полный SHA должен быть согласован заранее. Подставьте пути и SHA фактически пройденной свежей QA, а не значение HEAD автоматически.

PowerShell из репозитория с установленным Python 3.12:

```powershell
$commit = '<EXPECTED_FULL_TESTED_SOURCE_SHA>'
$qa = '<ABSOLUTE_FRESH_QA_DIRECTORY>'
$candidate = '<NEW_ABSOLUTE_CANDIDATE_DIRECTORY>'
$python = '.\.venv\Scripts\python.exe'
& $python scripts/verify_local_setup_evidence.py --qa $qa --commit $commit --require-recovery
if ($LASTEXITCODE -ne 0) { throw 'QA evidence failed' }
& $python scripts/release_candidate.py prepare --qa $qa --commit $commit --out $candidate
if ($LASTEXITCODE -ne 0) { throw 'Candidate preparation failed' }
```

Для нового кандидата `--require-recovery` также требует реальные результаты `managed-postgres-restricted-role` и `managed-silo-restricted-policy`; старые PG-only отчёты не являются evidence этого кандидата. W04 (реальный remote TLS) по-прежнему независим.


Вывод содержит manifest_sha256. Запишите **точный полный SHA исходников и этот SHA-256** отдельно от переносимого каталога, например в закрытом протоколе передачи. Не вычисляйте «ожидаемое» значение на принимающей машине из полученного файла. Новая папка должна находиться вне QA и checkout. При ошибке сохраняйте частичный результат, повторяйте в новой папке.

Состав каталога: только текущий проверенный ZIP, Setup.exe, их исходные .sha256, license-inventory.json и candidate-manifest.json. Хешируются все пять файлов. Оба verifier проверяют строгий набор полей manifest, привязку предыдущей версии, build digests и известную политику Node. Перенаправленные каталоги исходных артефактов и специальные имена Windows в review не допускаются. Ничего не собирается заново, не копируются рабочие БД, .env, raw QA logs, wheelhouse и внутренние пути. Manifest привязан к предыдущей версии и хешу её ZIP, runtime, ISCC, bundle и режиму Node gate. Целостность manifest не доказывает происхождение без отдельно доверенной суммы.

`prepare` допускает диагностический режим Node. Для финального `assess` нужен свежий полный прогон с **exact** policy (не передавать --allow-newer-node; при разных закреплённых Node использовать --previous-node-dir). Пройти все требуемые provider, offline-upgrade и recovery проверки: [локальный runner](distribution_local_acceptance.md). Не менять QA отчёты вручную и не дописывать отсутствующие PASS.

При свежем строгом `run_local_distribution.py --full --confirm-disposable` после PASS всех этапов и evidence подготовка выполняется автоматически: соседняя папка `handoff-<QA>` содержит точный `candidate/`, незаполненный `review.json`, отдельный `verify_candidate_windows.ps1` из tested checkout и `handoff.json` с manifest SHA-256 и SHA-256 скрипта. Зафиксируйте контрольные суммы независимо до переноса. Handoff не означает выполненной независимой приёмки и не публикует релиз.

После очистки дождитесь строки `W06 offline payload verified` и успешного завершения команды. Исходный payload переносится из временного work_directory в `<QA>/setup-build/payload` со сверкой манифеста, файлов и ZIP. Для W06 переносите эту папку и предыдущий ZIP из `<QA>/zip-previous` отдельно от candidate. При отсутствии проверенного payload остановитесь. Для нового кандидата нужен новый полный прогон. Не дополняйте старый комплект файлами другой сборки.

## 2. Независимая машина: проверка без Python, Node и Git

Используйте чистую одноразовую VM Windows 10/11 x64 с локальной учётной записью и свободным портом 8000; не проверяйте удаление, reboot или отключение сети на рабочем ПК. Снимите исходный snapshot VM. Перенесите кандидат и отдельно доверенный `scripts/verify_candidate_windows.ps1` из известного коммита. Отключите сетевые адаптеры **в гипервизоре/VM**, не на компьютере-хосте, и не включайте их до завершения офлайн-сценария. Не устанавливайте Python/Node/Git. Если Windows execution aliases создают python.exe/py.exe, отключите именно эти aliases в VM и повторите preflight.

Обычный 64-битный Windows PowerShell 5.1, с разрешённым по политике подписанным/доверенным локальным скриптом (не ослабляйте системную ExecutionPolicy):

```powershell
$commit = '<EXPECTED_FULL_TESTED_SOURCE_SHA>'
$manifest = '<INDEPENDENTLY_RECORDED_MANIFEST_SHA256>'
$candidate = 'C:\QA\candidate'
$check = 'C:\QA\verify_candidate_windows.ps1'
powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File $check -Candidate $candidate -Commit $commit -ManifestSha256 $manifest -RequireCleanOffline
# При отказе остановиться. Только CANDIDATE_IDENTITY_PASS + OBSERVED_PASS допускает W02.
```

RemoteSigned действует только в новом процессе PowerShell. Используйте исключительно доверенный локальный скрипт из проверенного checkout; ограничения Group Policy сохраняются, при отказе не обходите их. Запишите вывод в отдельный файл протокола; не добавляйте его в candidate. Скрипт проверяет хеши, точный набор имён файлов, архитектуру и наблюдаемые условия (PATH и активные адаптеры). Это не доказательство полной чистоты ОС или отсутствия сетевого доступа на всём интервале. Оператор проверяет отсутствие установленных build/runtime tools, сеть на протяжении теста, snapshot, OS build, время начала/конца. Сохраните preflight и повторите его после W02/W06-offline; не используйте успешный сетевой smoke вместо офлайн-приёмки.

## 3. Проверки W01–W09 и обязательные дополнительные записи

Все тесты проводят только на disposable fixtures без рабочих данных. Записывайте точный source/manifest/EXE SHA, версию предыдущего релиза, условия, реальные действия, ожидаемые и фактические результаты. Перед каждым новым входом сверяйте SHA. Одна запись не закрывает другие сценарии.

| Ключ в review.json | Условия PASS и сохраняемые доказательства |
|---|---|
| W01-build-inventory | Проверены точные ZIP/EXE, manifest payload и сборочный отчёт, список содержимого без рабочих данных/секретов; хеши из доверенной QA и исходного manifest. |
| W02-clean-offline-install | На чистой VM без сети и toolchain запустить именно Setup.exe; GUI: новый каталог с кириллицей/пробелом, отдельный новый data-dir, SQLite, Web+Qt; проверить receipt (full commit, bundled runtime, both), readiness и локальный вход. Повторить Web-only в отдельном snapshot/VM, Qt должен быть недоступен штатно. Сохранить pre/postflight, скриншоты wizard, redacted install-report и receipt identity. |
| W03-reboot-web-qt-crud | Создать тестовый домен/проект с изображением, классом, двумя ревизиями аннотации, dataset version и YOLO export; проверить оба GUI. Перезагрузить VM, открыть через ярлыки оба клиента, подтвердить сохранность и один backend; ручной визуальный протокол и graph evidence. |
| W04-local-remote-providers-tls | Отдельный сетевой стенд: prepared local и remote PG17/SILO, настоящий TLS и custom CA, ошибочные credentials/cert/hostname, несовместимая схема, CRUD/import/export, сохранность источника при uninstall. Проверить managed restricted identity/recovery в пределах поддержанного контракта. Не вмешиваться в production providers. |
| W05-acl-registry-shortcuts-ownership | Под исходным Windows-пользователем выполнить audit_state.cmd, проверить backup/recovered state, HKCU и ярлыки, недопустимые ACE только на новой disposable fixture; убедиться в отказе при чужом PID/порте, чужой процесс не остановлен. Не сохранять секреты. |
| W06-two-release-update-interruption | Две проверенные совместимые версии; сверить prior SHA/ZIP, candidate SHA/ZIP/bundle; успешное обновление, отказ неправильного digest, controlled interruption/error до commit receipt, отказ rollback после новых writes, сравнение live graph и receipt. Не выдавать same-schema update за миграцию новой схемы или external-provider update. |
| W06-offline-network-isolation | Отдельно повторить same-schema update с проверенным предыдущим релизом, исходным bundle payload из `<QA>/setup-build/payload` и доверенным bundle-manifest SHA полностью без сети. Перенести их отдельно, сверить prior ZIP/build identity и хеши всех payload; при отсутствии payload остановиться, не пересобирать. Сохранить pre/post isolation evidence и результат update/rollback. |
| W07-apps-cmd-uninstall-busy-files | Windows Apps и uninstall.cmd в разных fixtures, занятый файл/безопасный повтор, сохранение state, backup и внешних провайдеров; проверить, что чужие файлы/процессы не затронуты. |
| W08-verified-recovery-graph | Перед удалением сделать verified backup, в новой установке выбрать этот snapshot как recovery, отдельно сверить graph с оригиналом, оригинал не изменён. Проверить повторный запуск/удаление. |
| W09-regression-and-skips | Fresh 35/35 на согласованном исходном SHA и exact Node, разобрать полный JUnit и журналы, ожидаемые skips отдельно с обоснованием, нет необъяснённых FAIL/BLOCKED/skips, артефакты не пересобраны. |
| license-redistribution-review | Владелец/ответственный проверил runtime, Python wheels (включая Qt), JavaScript и прочие включённые компоненты, условия распространения, notices, исходники/предложения исходников при необходимости, инвентарь и отсутствие NOASSERTION без разбора. Инвентарь сам по себе не означает юридического разрешения. |
| installer-signature-policy | Согласована политика подписи и проверен именно этот EXE. Если подпись обязательна, изменение бинарника после QA недопустимо: подписанный файл проходит самостоятельную проверку/привязку к сборке, существующий gate не умеет аттестовать постфактум изменённый EXE. Не обходить блокировку пересчётом sidecar. |

Для W02 запускать EXE из candidate, в wizard выбрать **новые** каталоги. После установки открыть installation.json только для проверки commit/version/runtime (не выкладывать профиль целиком). Далее использовать start_both.cmd, start.cmd, audit_state.cmd, backup.cmd, uninstall.cmd согласно [инструкции Setup](installation_setup_windows.md) и [update/rollback](upgrade_and_rollback.md). Не корректировать state вручную. При сбое сохранить VM/журналы, отметить FAIL или BLOCKED. На чистой VM не нужны сборочные инструменты; все последующие verification команды Python выполняются на builder.

## 4. Раздельный протокол и контроль готовности

На builder из исходного репозитория (не из установленного приложения):

```powershell
$manifest = '<INDEPENDENTLY_RECORDED_MANIFEST_SHA256>'
$review = '<NEW_ABSOLUTE_REVIEW_JSON_OUTSIDE_CANDIDATE>'
$evidence = '<SEPARATE_EVIDENCE_DIRECTORY>'
& $python scripts/release_candidate.py template --candidate $candidate --commit $commit --manifest-sha256 $manifest --out $review
if ($LASTEXITCODE -ne 0) { throw 'Review template failed' }
```

Шаблон создаёт пустой reviewer и все 12 записей NOT_RUN; автоматически ничего не принимает. В заполненном JSON у каждой записи `status` (PASS/FAIL/BLOCKED/NOT_RUN), имя сохранённого непустого файла доказательств `file` (ASCII basename, без разделителя пути) и его `sha256` (Get-FileHash SHA256, lowercase). Укажите реального reviewer. Одного хеша лога недостаточно: reviewer проверяет содержание и привязку к испытанным артефактам. Разрешены несколько ссылок на один полный протокол; секреты и рабочие данные запрещены. JSON и evidence не добавлять в Git.

```powershell
& $python scripts/release_candidate.py assess --qa $qa --candidate $candidate --commit $commit --manifest-sha256 $manifest --review $review --evidence $evidence
if ($LASTEXITCODE -ne 0) { throw 'Candidate not ready' }
```

`assess` заново сверяет исходную QA, файлы кандидата, режим exact, полноту review и контрольные суммы файлов. При любой незакрытой записи отказывает. Успех — только READY_FOR_OWNER_REVIEW, не ACCEPTED и не разрешение на релиз. Проверяется согласованность локальных данных и введённых оператором результатов, а не доверенность reviewer, подпись или фактическое содержание произвольного файла. Владелец отдельно проверяет протокол, оставшиеся задачи CD (в частности отложенные функциональные возможности), подпись и принимает самостоятельное решение по merge / публикации / Actions. Ни один режим скрипта не изменяет Git, не запускает установщик и не публикует файлы.
