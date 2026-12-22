# CD-03.3 — постоянные локальные провайдеры (CLI / Setup / ZIP)

Реализован отдельный opt-in CLI `scripts/managed_provider.py`. Он запускается вручную либо из нового явно выбранного режима Setup/ZIP; не изменяет существующие профили или установки, не устанавливает Docker. SQLite остаётся default. PostgreSQL 17 и SILO используют те же pinned images, что и диагностический gate. Требуется Windows Docker Desktop Linux Engine, локальный named-pipe context, проверенная сборка/checkout, Python 3.12 с зависимостями backend и TestClient (QA venv), доступные локальные images либо сеть для их первого получения. Не использовать с рабочими данными до приёмки.

Команды ниже — эксплуатационный интерфейс, не протокол приёмки. Перед испытаниями обязательно выполнить [version preflight](testing_guide.md#обязательная-проверка-версии-перед-тестированием). Выберите новый каталог registry вне исходного кода/установки и свободный фиксированный порт. Родитель каталога уже существует. Создавать только при явном согласии.

```powershell
.\.venv\Scripts\python.exe scripts/managed_provider.py create --registry D:\IDM-PG --mode postgres --port 15432 --confirm-create
.\.venv\Scripts\python.exe scripts/managed_provider.py create --registry D:\IDM-SILO --mode s3 --port 19000 --confirm-create
.\.venv\Scripts\python.exe scripts/managed_provider.py status --registry D:\IDM-PG
```

Каждая команда create создаёт новый защищённый registry, случайное имя контейнера и именованного тома, generated credentials, фиксированный loopback port и restart unless-stopped. Консоль SILO не публикуется. Инициализация допустима только в только что созданном отдельном провайдере. После успешной инициализации и read-only проверки публикуется profile.json для существующего installer/Setup wizard (`--storage-profile`, `--confirm-exclusive-storage` или /IDMPROFILE и /IDMEXCLUSIVE=1). Не передавайте registry, profile.json или initialization-state третьим лицам, не добавляйте в Git. Docker administrators могут видеть credentials через inspect; это не изоляция от Docker admin. Для новых managed PG профиль runtime — отдельная ограниченная роль (bootstrap остаётся только в private initialization-state). Для SILO пока используется bootstrap account: только выделенный loopback diagnostic provider, не считать production-ready до проверки runtime least privilege или согласованного ограничения MVP. Installer, установленный backend и recovery child игнорируют унаследованные PG* переменные libpq; параметры задаются только проверенным профилем (включая explicit CA). Родительская среда и developer checkout не изменяются.

Start и stop работают только с подтверждённым Engine, container ID, метками, pinned image, точным mount и loopback port. Перед stop остановите IDM и убедитесь, что никто не использует провайдер. Команда stop требует --confirm-stop. Start не повторяет миграции и не меняет профиль. Status показывает состояние контейнера, не подтверждает readiness/целостность всего графа.

```powershell
.\.venv\Scripts\python.exe scripts/managed_provider.py stop --registry D:\IDM-PG --confirm-stop
.\.venv\Scripts\python.exe scripts/managed_provider.py start --registry D:\IDM-PG
```

При отказе сохраните реестр, `pending-profile.json`, контейнеры и тома. Не повторяйте создание в том же каталоге. Проверьте фазу через `inspect`. Команда `recover` завершает публикацию только при подтверждённом владении ресурсами и готовом профиле. На более ранних шагах нужна ручная диагностика. Не исправляйте файлы вручную. Удаление приложения сохраняет реестр и ресурсы Docker.

## Выбор при установке

В Setup выберите управляемый PostgreSQL или SILO. Для тихой установки используйте `/IDMSTORAGE=managed-postgres|managed-s3 /IDMREGISTRY=<новый каталог> /IDMPORT=<свободный порт> /IDMCREATE=1`. Для ZIP используйте `--storage-mode postgres|s3 --managed-registry <каталог> --managed-port <порт> --confirm-create-managed`.

Подготовьте родительский каталог отдельно от приложения и данных. Docker должен быть установлен заранее. Для работы без сети заранее загрузите образы. Не совмещайте создание с подключением существующего профиля или восстановлением. При ошибке сохраняются созданные ресурсы и записи для диагностики.
Опциональное поле ca_file для JSON PG/S3: обычный абсолютный файл, до 16 MiB, только PG verify-full / S3 HTTPS. PG sslrootcert передаётся в DSN и installed attach, S3_CA_BUNDLE — в attach, основной boto3 client, maintenance и cutover; проверка TLS не отключается. CA хранит и обновляет владелец; приложение не копирует CA и не создаёт доверие автоматически. Тесты параметров и mock драйверов не являются проверкой настоящего удалённого TLS handshake, его негативных certificate/hostname сценариев или ротации CA.
Новый managed PG: профиль runtime не является профилем DBA. Административный доступ для будущих контролируемых миграций хранится в private initialization-state; не копировать его в installed .env и не публиковать в Git. Старые registry остаются совместимыми, автоматического ALTER/переноса credentials нет.

## Диагностика и восстановление

* Managed PostgreSQL/SILO: `inspect` выводит только identity, mode, port, последний записанный phase/status, состояния engine/container/volume/profile и возможность дальнейшей проверки. Не выводит содержимое профиля или Docker Config.Env. `recover --registry <PRIVATE_REGISTRY> --identity <EXACT_IDENTITY> --confirm-recover` завершает только прерванную публикацию уже инициализированного совместимого провайдера. Точный Docker Engine, immutable container ID, pinned image, mount, port, ownership тома, совпадающий локальный runtime profile и read-only attach обязательны. PG runtime role проверяется отдельно. Не сбрасывает пароль, не запускает миграцию и не пересоздаёт ресурсы; pending profile публикуется только после проверки. Поддержаны этапы container-created (если профиль уже готов и schema существует) и initialized, включая прерывание между rename profile и commit receipt. Для planned/volume-created, отсутствующей схемы, неопределённого container ID, непройденной настройки роли и конфликтов требуется ручное исследование; автоматическое повторение раннего provisioning намеренно запрещено. Не останавливает/запускает контейнеры при recovery. Операции одного registry сериализованы OS lock; legacy код не соблюдает этот новый lock, поэтому не использовать старые и новые команды одновременно.
* Windows: `audit_state.cmd` (или `installed_dispatch.py audit-state`) — read-only DACL audit выбранных state paths; проверяются защищённый корень, явные и наследуемые ACE по SID, разрешены только текущий пользователь и LocalSystem. JSON содержит статус и число проверенных путей. Не меняет ACL. Не является рекурсивной проверкой всех файлов, owner/SACL, административного доступа или полноценной security attestation.

### Команды восстановления

Используйте Python окружения проверенной установленной версии или проекта с этой реализацией. В PowerShell подставьте реальные пути и identity из inspect; это эксплуатационный шаблон, не тестовый протокол.

```powershell
.\.venv\Scripts\python.exe scripts/managed_provider.py inspect --registry "<PRIVATE_REGISTRY>"
.\.venv\Scripts\python.exe scripts/managed_provider.py recover --registry "<PRIVATE_REGISTRY>" --identity "<EXACT_IDENTITY>" --confirm-recover
```

Не изменяйте provider.json или profile.json вручную. Код REQUIRES_READ_ONLY_VALIDATION не является PASS подключения; окончательную проверку выполняет recover. Для MANUAL_REQUIRED сохраните registry, контейнер и том; не запускайте prune. Не публикуйте .env, credentials и приватные профили.

## Права SILO

Новые managed SILO используют штатный `mcli` из уже закреплённого образа [SILO 20261112](https://github.com/pgsty/silo/tree/RELEASE.2026-11-12T00-00-00Z). После инициализации bootstrap account создаётся отдельная случайная секретная строка для `idm_runtime_<identity>`. Политика `idm-runtime`: ListBucket/GetBucketLocation выделенного bucket (включая HeadBucket), GetObject/PutObject/DeleteObject только `idm/v1/*`. Нет прав создания/удаления bucket или управления IAM. Bootstrap credentials остаются в закрытом initialization-state и Docker; не передаются в опубликованный profile.json. Секрет нового пользователя передаётся mcli через stdin, результаты не логируются.

Перед публикацией и при recovery проверяются exact container ownership, enabled identity, единственная политика без групп, точные grants, non-migrating attach и фактический отказ GetBucketPolicy. Старый незавершённый профиль с root credentials не публикуется через recover; ранее созданные ready providers не изменяются автоматически. Для восстановления canonical graph в другой prefix нужен отдельный подготовленный target profile, а не расширение прав текущего IDM; QA теперь использует отдельный disposable SILO target.

Runtime child при установке, старте, обслуживании и recovery игнорирует унаследованные PG*/AWS_* и proxy variables; AWS profile/credentials files отключены, S3 attach/runtime используют прямой endpoint и SDK TLS verification (явный ca_file либо SDK default trust). Pip/dependency downloads сохраняют сетевые настройки. Проверка удалённых серверов и сертификатов описана в [протоколе W04](release_candidate_acceptance.md).
