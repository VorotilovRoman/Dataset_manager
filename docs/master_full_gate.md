# Полная проверка master перед Stage 6.5 (12.12.2026)

**Приёмка master открыта. Последний полный прогон на Windows/Docker завершился с FAIL.** Stage6 gate 71/71 ранее успешно выполнен на stage6 SHA eed70872, PR #7 merged. Новый master baseline требуется по решению владельца перед созданием ветки stage6.5. Не считать прежний PASS доказательством новой чистой установки.

## Результат 12.12.2026 и план повторной проверки

На `520929d9` за 5 ч 7 мин 30 с прошли 8 из 9 внешних групп и 68 из 71 функциональной группы. Обе установки и сравнение версий прошли. Журнал подтверждает чистую сборку SQLite, PostgreSQL и S3.

| Группа | Где прервался тест |
| --- | --- |
| Stage0–4 | В галерее SQLite запрос очистки через Vite получил ECONNREFUSED. Исходная ошибка могла быть скрыта. |
| Stage5 React | При загрузке файла через Vite на SQLite соединение сброшено (ECONNRESET). |
| C4 SILO | Прямой POST к серверу API получил WinError 10061 после отметки 750/10001, до миграции. |

### Точечная проверка на acc988eb

Повторный запуск из рабочей .venv на Windows зафиксирован в выводе от 12.12.2026. SHA приведён в отчёте C4. Все команды выполнены в одной сессии master. Для двух Playwright-сценариев отдельной сверки SHA нет.

| Сценарий | Результат | Граница проверки |
|---|---|---|
| test_stage3_react_browser.cmd | 13/13 проверок запуска, галерея PASS за 11,6 с | Только SQLite, не вся Stage0–4 |
| run_stage3_react_e2e.py --datasets | PASS за 10,3 с | Только SQLite, не вся матрица Stage 5 |
| run_stage6_capacity.py | STAGE6 C4 REAL SILO CAPACITY PASS | 10 001 оригинал, принято 10 000 элементов, 10 001 отклонено как размер набора, проверены 17 прежних и 32 новые публикации, 49 хешей, статистика 1000 размеченных изображений |

Сбои соединений не повторились. Причина не установлена. Версия httpx2 в рабочей среде 2.16.2, в снимке двух чистых установок 2.18.1. Разница не устанавливает причину отказа. Результат 3/3 нельзя суммировать с 68/71. [Замеры и риски](architecture.md) · [Матрица ТЗ](master_audit.md).

### Отдельный прогон MinIO на c950fcc

12.12.2026 на Windows прошли обновление существующего окружения и [проверка оригинального MinIO](master_four_checks.md) 5/5. Этот результат не меняет счётчики 9 и 71 и не подтверждает две чистые установки.

### Следующий полный запуск отложен владельцем

1. Выполнить полный прогон на обновлённом чистом master. При сбое найти в журнале первую ошибку Playwright и строки `[SERVER BEFORE STOP]`. Они показывают PID, порт и код завершения либо результат проверки TCP до остановки процесса. Доступный порт в момент диагностики не доказывает доступность в момент ошибки.
2. При повторном отказе сопоставить состояние Vite и API с журналом соответствующего процесса. Для C4 проверить фазу и состояние API. Повтор POST автоматически не выполняется.
3. Подтвердить 9/9 и 71/71 в одном запуске на одном SHA и проверить журналы. Только после этого создавать ветку Stage 6.5.

## Единственная команда полного прогона

```powershell
git switch master
git pull --ff-only origin master
git rev-parse HEAD
git status --short
.\scripts\test_master_full.cmd
```

Windows, Python 3.12 (py launcher или python), Node/npm, Git, Docker Desktop Linux Engine, доступ к пакетным репозиториям и registry, достаточно свободного места в TEMP и Docker disk. Не нужны существующая .venv, node_modules или рабочая БД. Не запускать другие тесты одновременно. Runner не создаёт ветку Stage6.5 и не меняет рабочую конфигурацию. Требует чистый master, origin/master совпадает с HEAD, полную Git history. Остановка/ошибка не считается PASS.

## Девять обязательных внешних групп

1. Preflight и 5 автономных тестов сценария, Node/npm, Docker Compose и Linux Engine.
2. Чистый checkout 1 (из local Git objects текущего master, не копирование рабочей папки).
3. Установка 1 штатным setup_windows.ps1.
4. Проверка установки 1: isolated .venv, pip check, portability, npm build, npm ls, actual headless Chromium, Qt offscreen widget, полный список Python versions.
5. Чистый checkout 2, независимо от первого.
6. Установка 2.
7. Проверка установки 2.
8. Сравнение Python interpreter/package versions двух независимых установок.
9. Полная функциональная регрессия на второй установке: все прежние 71 группы Stage0–6, на том же master SHA, включая три фактических Compose-профиля с clean Docker build --no-cache --pull, чистыми volumes, реальными API, seed и обоими GUI. Включены все принятые provider/capacity/large image/annotation/dataset/job/export/backup/restore/recovery/network regression gates. Невыполненная обязательная группа или отсутствие ожидаемого marker/JUnit => FAIL.

Встроенный отчёт требует ровно 71/71, master branch, tested/verified SHA, отсутствие blocked/timeout/stream errors и clean-build markers sqlite/postgres/s3. Внешние девять — группы, а не замена 71 тестовой группы.

## Изоляция и воспроизводимость

Два независимых временных клона, caches npm/Chromium раздельны, pip cache disabled. Не копируются .env, .venv, node_modules, data или приватные profiles, application/test env overrides не передаются. .env создаётся из шаблона только в disposable clone. Сохраняются системные/proxy settings, но не PIP/Node test overrides. npm ci использует обязательный package-lock вместо npm install. Существующие provider runners создают собственные случайные ports, контейнеры/volumes и очищают только их. Docker images могут остаться в локальном cache; никакого prune. При полном PASS удаляются только созданные work clones и caches; при FAIL сохраняются для диагностики. Тайм-аут не доказывает cleanup.

Версии Python-пакетов проверяются по [ограничениям](../backend/constraints.txt) в каждом чистом клоне и между установками. Базовые образы Docker закреплены по digest. [Четыре проверки master](master_four_checks.md) описывает границы воспроизводимости. Этот запуск не заменяет TARGET, визуальную приёмку, отдельную проверку upstream MinIO и CI/CD.

## Доказательства
Ожидается MASTER FULL GATE PASS - OWNER LOG REVIEW REQUIRED. Из напечатанного LOG DIRECTORY прислать только master_full.log и summary.json (включает установленный Python snapshot и nested functional_summary). При прерывании — progress.json и log. Нет необходимости присылать developer data, резервные копии, изображения, .env или консоль отдельно.
