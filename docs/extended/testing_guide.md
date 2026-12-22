# Проверки master

## Обязательная проверка версии перед тестированием

В корне чистого клона в Git Bash проверьте ветку и обновите её без слияния. При ошибке остановитесь. Сверьте напечатанный полный SHA с согласованным коммитом. Установочные файлы дополнительно проверяйте по SHA-256 из доверенного источника.

```bash
test "$(git branch --show-current)" = master &&
git status --porcelain && test -z "$(git status --porcelain)" &&
git pull --ff-only origin master &&
test "$(git rev-parse HEAD)" = "$(git rev-parse origin/master)" &&
git rev-parse HEAD
```

## Выбор сценария

| Цель | Команда из корня в Git Bash |
|---|---|
| [Установка из исходников и 71 группа регрессии](master_full_gate.md) | `./scripts/test_master_full.cmd` |
| [Сборка и проверка ZIP и Setup](test_pc.md) | `bash scripts/check_mvp.sh --confirm-disposable` |
| [Диагностика поставки](distribution_local_acceptance.md) | `bash scripts/check_mvp.sh --diagnose` |
| Backend | `./scripts/test_backend.cmd` |
| PySide6 | `./scripts/test_frontend_2.cmd` |
| React | `npm --prefix frontend run build` |

Полные проверки выполняйте по одной на выделенном ПК с Windows, Python 3.12 и Docker Desktop. Для сборки Setup нужен Inno Setup 6. Версия Node.js задана в [frontend/.nvmrc](../../frontend/.nvmrc). Для обновления используется зафиксированный предыдущий коммит из истории master.

Для повторного запуска сохраняйте SHA, сводку, журналы и контрольные суммы. Результаты предыдущего коммита действуют только для него. [Приёмка интерфейсов](gui_acceptance.md) и [проверка точных артефактов](release_candidate_acceptance.md) проводятся отдельно.

## Проверка ресурсов
```powershell
.\scripts\test_stage3_i_resources_current.cmd --full
.\scripts\test_stage3_i_resources_target.cmd --full
```
Для TARGET нужны 4 CPU, 8 ГиБ, SSD и подтверждённые лимиты Docker. Проверки отказов и seed выполняйте только на тестовой БД.
