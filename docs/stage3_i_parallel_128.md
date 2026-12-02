# Stage 3-I — параллельные 128 МиБ

> **Актуально 02.12.2026:** Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — предварительный план, код не начат. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/stage3_i_parallel_128.md).

2×128 МиБ на SQLite/PG17/S3: distinct, SHA, dedup, cleanup PASS. Peak backend MiB 427.79/652.56/427.04, cycle s 3.301/20.781/9.218. Не whole-host peak. Диагностика scripts/test_stage3_i_integrity_parallel.cmd --full. TARGET в 6.5.

[Closeout](stage3_closeout.md) · [Тесты](testing_guide.md). Полные прежние метрики, сценарии и команды сохранены по исторической ссылке.
