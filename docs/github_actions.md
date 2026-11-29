> **Актуально 29.11.2026:** Stage 2.7 принят по Windows, но GitHub Actions на последнем проверенном кодовом коммите имеет `failure` **до старта шагов**. По решению владельца повторная проверка отложена на следующие этапы, задача [Issue № 3](https://github.com/VorotilovRoman/Dataset_manager/issues/3). Это **не CI PASS** и не выполнение учебного требования о CI. Инструкция ниже остаётся для возобновления проверки; ничего запускать сейчас не требуется.

# GitHub Actions — проверка CI для этапа 1

> **Статус 18.11.2026:** Stage 1 Actions успешно завершился на `015a166` в `master` (Linux EGL для PySide6 исправлен). **Это инфраструктурный CI:** отсутствуют обязательный для курса шаг `ruff check`, прикладные CRUD/seed E2E и CD публикации релиза/деплоя. План расширения без удаления успешной матрицы — [roadmap.md](roadmap.md); матрица требований — [course_requirements.md](course_requirements.md).


**Workflow:** `.github/workflows/stage1.yml` — `Stage 1 - SQL, S3, React and PySide6`.  
**Когда запускается:** `push`, `pull_request`, а также вручную (`workflow_dispatch`).

## 1. Отправьте код на GitHub

Из корня проекта в PyCharm (PowerShell):

```powershell
git status
git remote -v
git branch --show-current
git add .
git commit -m "Fix Stage 1 test warnings and enable manual CI"
git push
```

`git commit` нужен, только если есть изменения. Если `git push` сообщает, что upstream-ветка не задана, выполните `git push -u origin <имя-ветки>` — имя смотрите в `git branch --show-current`. **Не публикуйте** `.env`, токены, конфигурации `storage-profiles.local.json`, `.venv`, локальные базы или Docker volumes.

## 2. Посмотрите задания в браузере

1. Откройте ваш репозиторий на `github.com`.
2. Выберите вкладку **Actions**.
3. Слева выберите **Stage 1 - SQL, S3, React and PySide6**.
4. Откройте самый свежий запуск по нужной ветке и коммиту.
5. Дождитесь завершения и проверьте **все четыре задания**:

| Job | Что проверяет |
|---|---|
| `Backend + PySide6 tests and React build` | pytest, PySide6 widget tests, проверка переносимости, TypeScript и сборка React |
| `sqlite / Docker Compose + both GUIs` | SQLite, FastAPI, React/Playwright и PySide6 |
| `postgres / Docker Compose + both GUIs` | PostgreSQL, FastAPI, React/Playwright и PySide6 |
| `s3 / Docker Compose + both GUIs` | S3/SILO, FastAPI, оба frontend и сохранность объекта |

**PASS:** все четыре задания зелёные и в запуске отображается **Success**. Если один job красный, этап CI ещё не принят, даже если локальная матрица успешна.

## 3. Как прочитать ошибку

Откройте красное задание → раскройте первый упавший шаг → просмотрите последнюю ошибку и контекст выше неё. Для E2E-проверок доступен артефакт `playwright-<профиль>` с трассировками, если он сформировался. Секретные значения в журнал не вставляйте.

Для повторного запуска выберите **Re-run jobs** / **Re-run all jobs** в правом верхнем углу страницы запуска. Для ручного запуска workflow откройте список Actions → этот workflow → **Run workflow**, выберите ветку и нажмите кнопку запуска. Опция доступна, если workflow-файл с `workflow_dispatch` находится в ветке по умолчанию.

Если workflow не появился, убедитесь, что `.github/workflows/stage1.yml` действительно закоммичен и запушен в GitHub, Actions разрешены в настройках репозитория, и смотрите правильную ветку.

## 4. Проверка через GitHub CLI (необязательно)

Если установлен GitHub CLI (`gh`) и выполнена авторизация `gh auth login`:

```powershell
gh run list --workflow stage1.yml --limit 5
gh run view --web
gh run watch
gh run view --log-failed
```

Идентификатор запуска можно получить через `gh run list` и передать в `gh run view <run-id> --log-failed`. CLI не требуется для приёмки: вкладки Actions достаточно.

## 5. Что зафиксировать в протоколе приёмки

Сохраните URL на запуск, дату, ветку, хеш коммита и результат всех четырёх заданий. Это подтверждает CI именно для версии проекта, а не просто наличие YAML-файла.
