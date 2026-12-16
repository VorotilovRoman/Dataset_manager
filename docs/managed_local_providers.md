# CD-03.3 — подготовка постоянного локального провайдера (экспериментальный CLI)

Реализован отдельный opt-in CLI `scripts/managed_provider.py`. Он не запускается при установке, не изменяет существующие профили или установки, не устанавливает Docker. SQLite остаётся default. PostgreSQL 17 и SILO используют те же pinned images, что и диагностический gate. Требуется Windows Docker Desktop Linux Engine, локальный named-pipe context, проверенная сборка/checkout, Python 3.12 с зависимостями backend и TestClient (QA venv), доступные локальные images либо сеть для их первого получения. Не использовать с рабочими данными до приёмки. 

Команды ниже — эксплуатационный интерфейс, не протокол приёмки. Перед испытаниями обязательно выполнить [version preflight](testing_guide.md#обязательная-проверка-версии-перед-тестированием). Выберите новый каталог registry вне исходного кода/установки и свободный фиксированный порт. Родитель каталога уже существует. Создавать только при явном согласии.

```powershell
.\.venv\Scripts\python.exe scripts/managed_provider.py create --registry D:\IDM-PG --mode postgres --port 15432 --confirm-create
.\.venv\Scripts\python.exe scripts/managed_provider.py create --registry D:\IDM-SILO --mode s3 --port 19000 --confirm-create
.\.venv\Scripts\python.exe scripts/managed_provider.py status --registry D:\IDM-PG
```

Каждая команда create создаёт новый защищённый registry, случайное имя контейнера и именованного тома, generated credentials, фиксированный loopback port и restart unless-stopped. Консоль SILO не публикуется. Инициализация допустима только в только что созданном отдельном провайдере. После успешной инициализации и read-only проверки публикуется profile.json для существующего installer/Setup wizard (`--storage-profile`, `--confirm-exclusive-storage` или /IDMPROFILE и /IDMEXCLUSIVE=1). Не передавайте registry, profile.json или initialization-state третьим лицам, не добавляйте в Git. Docker administrators могут видеть credentials через inspect; это не изоляция от Docker admin. Локальные credentials первого пакета — bootstrap account (PG/SILO); отдельный runtime least-privilege account ещё не реализован.

Start и stop работают только с подтверждённым Engine, container ID, метками, pinned image, точным mount и loopback port. Перед stop остановите IDM и убедитесь, что никто не использует провайдер. Команда stop требует --confirm-stop. Start не повторяет миграции и не меняет профиль. Status показывает состояние контейнера, не подтверждает readiness/целостность всего графа.

```powershell
.\.venv\Scripts\python.exe scripts/managed_provider.py stop --registry D:\IDM-PG --confirm-stop
.\.venv\Scripts\python.exe scripts/managed_provider.py start --registry D:\IDM-PG
```

Никакого rm, prune, volume rm, автоматической очистки либо adoption. Даже при отказе сохраняется registry, pending-profile.json и всё созданное; provider.json содержит последний пройденный phase. Не повторять create в том же registry, не редактировать receipt для обхода ownership. При частичной ошибке требуется ручная диагностика уполномоченным оператором; автоматическое восстановление незавершённого provisioning пока не реализовано. Удаление IDM не удаляет registry или Docker resources. Не удалять тома вручную без резервной копии. При смене Docker Engine команды отказывают. Existing remote attach остаётся без DDL и с прежней TLS policy.

Статус: CODE, unit tests added; фактический Windows Docker create/stop/start/restart/attach, non-destructive failure и полный CRUD/import/export — NOT_RUN. Графический wizard integration, restricted accounts, TLS trust configuration/remote acceptance и отдельный backup/recovery для постоянных providers остаются открытыми. Не считать 35/35 предыдущего SHA доказательством этого пакета.

### CD-03.3a — expanded integration gate

The existing windows-installed-providers stage now additionally provisions persistent named-volume fixtures for PG17 and SILO, installs the current ZIP Web-only, creates/reads a domain, stops and starts the provider, checks the domain again, uninstalls IDM and verifies provider data directly. On successful disposable tests only, exact container ID and verified fixture volume are removed without force or prune; failed fixtures are retained. Production CLI never deletes resources. Initialization flags are process-local, not stored in the protected initialization-state. Managed provider checks are mandatory for this new source via `verify_local_setup_evidence.py --require-managed` (implies --require-expanded); older evidence remains valid only for its historical SHA without this flag. 35 top-level stages, portable 16 groups, 10 managed unit tests; new real Windows Docker gate NOT_RUN. Full graph, runtime least-privilege accounts, remote TLS and wizard integration remain open.
