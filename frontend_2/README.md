# Frontend 2 — PySide6

> **Актуально 02.12.2026:** Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — предварительный план, код не начат. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/frontend_2/README.md).


Нативный desktop-клиент Stage 0–3: диагностика, CRUD, галерея, full first-frame display, фильтры, оригиналы, связи, описание и целостность. Только HTTP к backend.

```powershell
.\scripts\setup_frontend_2.cmd
.\scripts\switch_sqlite.cmd
.\scripts\start_frontend_2.cmd
.\scripts\test_frontend_2.cmd
```
PyCharm .run/Frontend_2_PySide6.run.xml, локальная .venv; React может работать одновременно. [Руководство](../docs/frontend_2.md), [установка](../docs/first_run_windows.md), [тесты](../docs/testing_guide.md). Closeout 51/51, live3/3. Stage 4 editor пока не реализован.
