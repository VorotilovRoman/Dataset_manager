# Distribution regression and Windows acceptance

**Mandatory version preflight:** every test invocation (including focused reruns and resume) must identify the expected and actual full source commit, runner commit where applicable, branch and clean checkout; verify version/source SHA and SHA-256 of ZIP/Setup artifacts. Stop on mismatch. See [PowerShell / Git Bash preflight](testing_guide.md#обязательная-проверка-версии-перед-тестированием). Results lacking identity are not acceptance evidence.

## Portable regression

From a clean checkout with the project development dependencies installed, in Git Bash:

```bash
bash scripts/test_distribution_full.sh --out "../idm-distribution-results"
```

The directory must not exist and must be outside the checkout. Each group runs in a separate bounded process, writes a log, and publishes summary.json. Exit 0 = portable PASS, 1 = group failure, 2 = runner/identity error. Windows acceptance remains NOT_RUN even when every portable group passes.

Failed-only rerun with the same clean Git commit and Python interpreter:

```bash
bash scripts/test_distribution_full.sh --out "../idm-distribution-retry" \
  --failed-only "../idm-distribution-results/summary.json"
```

Previously passing groups are carried forward with their report reference; interrupted or mismatched reports are refused. This option is for diagnostics, not final acceptance; execute a fresh full portable run for release.

## Independent Windows acceptance (not automated by the portable runner)

| Gate | Required evidence |
|---|---|
| W01 | Build verified release ZIP and ISCC Setup; checksums and license inventory |
| W02 | Clean Windows 10/11 x64 without system Python/Node/Git, offline SQLite Setup, Cyrillic/space paths |
| W03 | Reboot, restart Web and Qt, local authentication, representative CRUD/import/export |
| W04 | Local/remote PostgreSQL 17 and SILO with prepared storage, reject unsafe or incompatible profile |
| W05 | Actual ACL, registry, shortcut creation and ownership, no foreign process termination |
| W06 | Real two-release same-schema update, interrupted validation and receipt publication; preserved data |
| W07 | Uninstall via Apps/CMD, busy file retry, unchanged state/backup/external stores |
| W08 | Reinstall from verified SQLite backup into a fresh directory; verify image/annotation/dataset graph |
| W09 | Full existing project regression and Ruff; release artifact identity |

No prior result can be inherited after source changes. GitHub Actions remain disabled until explicitly authorized.

## Автоматизированный Windows smoke

После отдельного разрешения владельца: windows_setup и windows_install в stage1.yml.disabled, точный SHA + digest ZIP/EXE. Windows script scripts/test_windows_distribution.py проверяет шесть этапов чистой установки/SQLite/удаления/recovery. Он требует --confirm-disposable и свободный порт 8000. Сценарий не заменяет W02 (без сети и системного Python), W03 GUI/reboot, W04/05/06/09. W07/08 частично покрыты; реальный запуск ещё NOT RUN. Portable runner дополнен группой ci-contract.

## Единый локальный запуск

См. [distribution_local_acceptance.md](distribution_local_acceptance.md): подготовка окружения, полный portable runner (11 групп), Ruff, backend/Qt, ZIP, реальное обновление и E2E клиентов, опциональные Setup и Compose. Все Windows проверки требуют отдельного фактического запуска.

## Windows QA evidence — 2026-12-15

User console: tested source 11c8ae2c, previous 0b4f46af, runner deae607f. 32 requested steps PASS (30 reused, 2 executed); 0 FAIL/BLOCKED; Setup NOT_REQUESTED. W01: ZIP build/verify/reproducibility PASS, ISCC pending. W02: network ZIP install PASS, offline Setup pending. W03: React/Qt local auth smoke PASS, reboot and full installed GUI CRUD/import/export pending. W04: Compose and upstream MinIO PASS, installed PG/SILO attach pending. W05: registry smoke PASS, actual ACL/shortcut/foreign ownership acceptance pending. W06: same-schema SQLite two-version success PASS, real interruption scenarios pending. W07: CMD uninstall PASS, Apps UI and busy-file retry pending. W08: recovery with domain fixture PASS, full asset/annotation/dataset graph pending. W09: Ruff and regression for tested source PASS in diagnostic Node mode, exact final release SHA and strict toolchain pending. Full acceptance NOT_RUN. Full raw JSON/JUnit reports have not yet been independently inspected.

## Связь оставшихся проверок с рабочими пакетами CD

Актуальный [план CD-01–CD-08](stage6_5_distribution_plan.md) от 15.12.2026 устанавливает порядок закрытия W01–W09. CD-01: W01/W02/W05/W06; CD-02: W01–W03/W07/W08; CD-03: W04; CD-04: W06–W08; CD-05: W03/W05/W07; CD-06: полный W01–W09; CD-07: exact-artifact release gate; CD-08: итоговая приёмка. Успешный ZIP smoke не означает закрытие всего W-gate. Приёмка на новом исходном SHA требует свежего подтверждения.

## CD-01 — новый source gate

Portable runner расширен до 12 групп (separate-state). Добавлены проверка длины/компонентов пути и отказ до writes, журнал без raw exception/secrets, format-2 owner/receipt, внешнее состояние для recovery и GUI-клиентов, проверка сохранности после uninstall. Строгий исторический Node может выбираться отдельным каталогом. Локально 6/6 standalone state gate PASS, 3/3 extracted path/journal checks PASS; полный Windows gate нового SHA NOT_RUN. W01/W02/W05/W06 остаются открытыми. Проверка actual external same-schema update требует двух совместимых format-2 релизов.

CD-01 Windows user console, tested SHA `94a48e8e77a88cbbd029462fc673bbe75486602f`: portable 10/12 PASS, security/local-runner FAIL; local requested 30/32 PASS, portable-regression/all-script-gates FAIL, no BLOCKED. Real ZIP lifecycle, installed clients including separate state, builds, backend/Qt, Compose providers and MinIO PASS. Setup NOT_REQUESTED; full acceptance NOT_RUN. Detailed failing test logs pending; do not mark CD-01 accepted.

CD-01 detailed logs: complex security 10/10 PASS; local-runner two fixture path errors; all-script-gates 108 PASS/3 ERROR/1 SKIP, additional timeout.log WinError 32 during fixture cleanup. Test fixes keep real 55-unit limit; bounded sharing violation retry only in timeout test. Earlier standalone security FAIL requires its own log. New SHA targeted verification pending.

CD-01 targeted Windows 8265bf98: local-runner 13/13, runner 6/6, security 10/10 PASS. Original security log from 94a48e8 showed 2 consumers of one ticket. Corrective exclusive .used claim and 4 additional security cases added; targeted regression on new SHA pending. Do not promote prior PASS across this security code change.

CD-01 Windows console 76c1f0a: security 14/14 PASS, portable 12/12 PASS, all-script-gates 117 PASS / 1 SKIP / 0 FAIL / 0 ERROR (118 total). Skip is Linux-only publication shell. Latest real ZIP/client E2E evidence remains 94a48e8; rebuild/retest exact new SHA required for final release. CD-02 begins; full Windows acceptance NOT_RUN.

CD-02.1 on a64db658: Windows setup-payload unit gate twice 8/8 PASS (0.162 s, 0.145 s). ISCC, wheelhouse build and actual Setup lifecycle remain NOT_RUN. Pinned runtime and PowerShell build instructions documented; no full Windows acceptance claim.

CD-02.2 user console bf056c36: 34/34 fresh requested steps PASS, including Setup build and actual Windows Setup lifecycle, ZIP/client E2E and providers. Runtime archive hash PASS; Node diagnostic mode. Full Windows acceptance NOT_RUN. Exact artifact evidence review pending; local evidence verifier added, no publication approval.

CD-02/03 consolidated code: Web-only/both selector, receipt and lifecycle parity, storage mode mismatch preflight, Setup and ZIP recovery without Qt, installed PG17/SILO attach/restart/uninstall-preservation. Portable 15 groups, expanded local 35 stages; verifier --require-expanded checks both component modes and both providers. New SHA Windows NOT_RUN. Historical bf056c36 34-stage artifact evidence PASS (user JSON), not inherited.

16.12.2026: tested 51968f3a (runner same), not documentation HEAD a3d8c12e: 33 PASS / 1 FAIL / 1 BLOCKED. New installed providers PASS. Setup compiler line 141 'END' expected; fixed storage selection and added early exact-script compiler probe before wheels. New SHA not yet tested on Windows; no reuse across source change.

16.12.2026: свежий локальный Windows diagnostic run, QA `20261216-032100-662037`, source `f79158bda6641e6f5940ef83aa9cc1308a70d30f`; preflight expected = HEAD = origin, checkout clean, runtime SHA-256 verified. Runner source по контракту fresh run совпадает с tested SHA; поле runner_commit, previous_commit и артефакты ещё требуют проверки summary. Все 35 запрошенных этапов PASS, 0 FAIL/BLOCKED на верхнем уровне, включая portable-regression (15 групп по матрице), all-script-gates, ZIP repeat/verify, Windows ZIP/client E2E, Compose/MinIO, installed PG17/SILO, Setup build и Setup lifecycle. Ошибка Pascal Script предыдущего SHA больше не воспроизводится. Node diagnostic mode (--allow-newer-node). Full Windows acceptance NOT_RUN. Источник — консоль владельца, не полный набор JSON/логов; внутренние skips/warnings и хеши нового ZIP/EXE не проверены. Следующее действие — read-only verify_local_setup_evidence.py --require-expanded для этого QA и tested SHA; не повторять полный run без новой причины. Clean offline Windows, strict historical Node, визуальная приёмка, ACL/reboot, лицензии/подпись, persistent provisioning, remote TLS и полный граф остаются открытыми. Не переносить PASS на последующий documentation HEAD.

W01–W09 remain open where additional evidence or scenarios are required. Do not interpret an overall stage PASS as zero internal skips.

### Сверка локальных доказательств — 16.12.2026

16.12.2026 — evidence verifier --require-expanded PASS, QA 20261216-032100-662037. Source and runner `f79158bda6641e6f5940ef83aa9cc1308a70d30f`, previous `0b4f46af3dc6cf98fc2227e92a832a630b7b84ad`; 35 fresh stages, components both/web PASS, both postgres/s3 initialized/installed-attach/catalog-restart/uninstall-preserves-provider PASS. ZIP SHA-256 9da3b764cc431aa54cf88fad71841ff10be80c0e9dd4daa0c236c0ff9944db8a; previous ZIP a24bbf8e9e1e08812a3d0e99ea22d3e2bc6c4bd39b13af35e6f94241f56d3dbb; Setup.exe 81854695dfcd73dffb582db4fbdff1007e092a0529b7b80c32e91ee48707eebd; runtime f9dad5bbd14035202bf9598e2032ac15d3036b6ab3e1acaaa13d3f9986168b82; ISCC f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604; bundle manifest cb64c19ec8f6bc855537e9f13f23a07b1d6b24c6e0fa9628384d25c8fc704bce; license inventory b0638bc792fa8bd7842b324aec504228aa976dab720260d2fb901d17af42dd95; 47 wheels. Node v24.19.0/npm 11.17.0, allow-newer-same-major. Scope: local evidence consistency only; licenses NOT_REVIEWED, full Windows acceptance NOT_RUN, publication_authorized false. Raw per-test logs not independently inspected. No PASS transfer to a later SHA.

CD-03.3a: portable 16 groups, new managed-providers group (7 unit cases: pinned/loopback/persistence, secret-free argv, identity/port, preflight, foreign volume/container, failure preservation, cross-engine refusal). Actual persistent create/start/stop and installed graph gate NOT_RUN; historical 35-stage diagnostic remains unchanged.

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
