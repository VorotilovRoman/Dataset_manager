# Stage 3 — отмена передач

> **Актуально 02.12.2026:** Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — предварительный план, код не начат. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/stage3_transfer_cancellation.md).

React AbortController, PySide6 cancel/socket shutdown, deadlines, session guards/queued callbacks. Reconcile uncertain write, не слепой retry. Real TCP и GUI трёх провайдеров PASS. CDP server-ingress bytes не измерены. Verified stream close on ASGI cancel. Диагностика scripts/test_stage3_h_http_faults.cmd и scripts/test_stage3_tcp_abort_three_providers.cmd.

[Closeout](stage3_closeout.md) · [Тесты](testing_guide.md). Полные прежние метрики, сценарии и команды сохранены по исторической ссылке.
