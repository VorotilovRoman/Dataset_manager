# Независимый PySide6 desktop

> **Актуально 04.12.2026:** Stage 0–5 ACCEPTED / MERGED на рабочем ПК. PR #6 merged, master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`; свежий full 14/14 на `d762679495908a8fab2b7e30a4d7fbfe5583df1e`. [Stage5 acceptance](stage5_acceptance.md). Stage6 — [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), CODE NOT STARTED. TARGET/CI/CD — Stage6.5 NOT RUN.

Каталог Domain/Project/Class, диагностика, single/batch upload, WebP, search/MIME/UTC date, full first-frame display, zoom/pan, byte-exact download, attach/detach, description revisions, integrity. HTTP/QThread, session guards, отмена. Нет прямой SQL/S3. Встроенные вкладки аннотаций и датасетов реализованы, Stage4–5 приняты. Экспорт и задания/глубокая диагностика запланированы 6-J.

## Установка и управление

Из корня проекта, с интерпретатором `.venv/Scripts/python.exe`:

```powershell
.\scripts\setup_frontend_2.cmd  # единожды для установки PySide6
.\scripts\switch_postgres.cmd  # либо switch_sqlite.cmd, switch_s3.cmd
.\scripts\start_frontend_2.cmd
```

В PyCharm можно использовать **Frontend 2 (PySide6)** из `.run/Frontend_2_PySide6.run.xml`. Текущий React остаётся доступен через `scripts/start_frontend.cmd`. Оба интерфейса можно запускать одновременно, так как PySide6 использует нативное окно и **не занимает порт 5173**.

Авторизация: диалог принимает адрес backend и `API_TOKEN`. Кнопка «Взять токен из .env» **явно** читает локальный корневой `.env`; ничего не сохраняет на диск и не показывает токен открытым текстом. Токен отправляется только как Bearer-заголовок HTTP. Для удалённого API требуется HTTPS; обычный HTTP допускается только на localhost.

При отсутствии backend интерфейс остаётся доступен и предлагает повторное подключение. Сетевые запросы выполняются в QThread, поэтому GUI остаётся отзывчивым.

## Проверки
```powershell
.\scripts\test_frontend_2.cmd
.\scripts\test_qt_stability.cmd --full
.\scripts\test_stage3_qt_three_providers.cmd
```
Closeout 51/51, stability 8/8, live gallery3/3. Native nonzero exit = FAIL даже после unittest OK. [Тестирование](testing_guide.md).

## Цветовая палитра и Qt

Общее оформление программы задано пользовательским QSS в `frontend_2/app/ui/theme.py` для сходства с React. **Выбор цвета класса штатный:** `QColorDialog.getColor()` в `catalog_page.py`; отдельного самописного диалога палитры нет. Системный вид QColorDialog зависит от платформы и Qt, а глобальная QSS может влиять на его элементы.

Stage 4: самостоятельный editor labels/bbox/revisions через общий REST. [План](stage4_preliminary_plan.md).

## Stage 4 — embedded Annotations page (stage4 branch)

Permanent «Аннотации» sidebar navigation, no modal editor. Independent project/image lists, set/history, original first-frame canvas via QGraphicsScene, multi-label and bbox, coordinate editor, explicit save/conflict/dirty navigation. Gallery «Разметить» requires selected project. Worker lifecycle uses MainWindow ApiThread. Initial implementation and tests committed; Windows/native and real three-provider E2E NOT RUN. Run scripts/test_stage4_gui.cmd. Remaining UI/closeout items: see [plan](stage4_implementation_plan.md) and [acceptance](stage4_acceptance.md).

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.
