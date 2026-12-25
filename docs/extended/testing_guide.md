# Проверки master

Выполняйте команды из корня чистой копии в Git Bash на выделенном тестовом ПК или в одноразовой виртуальной машине Windows. Для полного прогона нужны Python 3.12 x64, Git, Docker Desktop с Linux-контейнерами и Inno Setup 6.3+. Оставьте не менее 12 ГиБ на каждом тестовом диске и дополнительное место для Docker.

## Полная проверка

```bash
git switch master && git pull --ff-only origin master &&
test -z "$(git status --porcelain)" && git rev-parse HEAD &&
IDM_MASTER_START_DOCKER=1 ./scripts/test_master_full.cmd &&
bash scripts/check_mvp.sh --confirm-disposable
```

Первая часть проверяет две установки из исходников и функциональную регрессию. Вторая собирает и проверяет ZIP и Setup, обновление и восстановление. При ошибке цепочка останавливается. Сохраните SHA, `summary.json` и журнал первого неудачного этапа. Перед передачей журналов удалите токены и реквизиты подключения.

## Выборочная проверка

| Задача | Команда |
|---|---|
| Backend | `./scripts/test_backend.cmd` |
| Сборка React | `npm --prefix frontend run build` |
| Настольный клиент | `./scripts/test_frontend_2.cmd` |
| Только поставка | `bash scripts/check_mvp.sh --confirm-disposable` |
| Диагностика последнего сбоя поставки | `bash scripts/check_mvp.sh --diagnose` |
| Отдельная проверка Compose S3 | `bash scripts/check_mvp.sh --compose-s3 --confirm-disposable` |

При недоступном порте 8000 проверка поставки выбирает свободный порт до 8010. Для обновления используется `ca9084d` при свободном 8000 или `9fc1529` при занятом. Исходную версию показывает поле `previous_commit`.

Проверка S3 создаёт отдельный отчёт в `%LOCALAPPDATA%\IDM-QA-DIAG`. Она не изменяет исходный результат. Для итоговой [приёмки](release_candidate_acceptance.md) нужны отчёты на одном SHA и файлы именно этой сборки.
