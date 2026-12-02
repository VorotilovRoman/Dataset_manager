# Сводная верификация

> **Актуально 02.12.2026:** Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — все три заключительные группы испытаний PASS (full 3/3, audit 5/5, residual 3/3); рекомендован к приёмке в реализованном функциональном объёме на рабочем ПК, утверждение владельцем и merge ещё не выполнены. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/verification_report.md).

Последний полный прогон 6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4: 9/9, 416/22 backend, 51/51 Qt, stability 8/8, React 12/12 executed E2E, seed3/3, 3×1000 PNG, 3×2×128 МиБ и fault/rollback/recovery PASS. [Подробные измерения](stage3_closeout.md), [приёмка](acceptance.md). После merge новый прогон не выполнялся.

Изолированные test resources, реальные REST/GUI, SQL constraints, negative HTTP/TCP, SHA и cleanup. Skipped не PASS; process RSS не whole-host; исторический CI не текущий. TARGET/CI/CD Stage 6.5; полный restore Stage 6. Старые доказательства: [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/verification_report.md).

Stage 4 full 3/3 at 9f19788, additional 5/5 at 20754e2 (486 passed/24 conditional skips), residual 3/3 at c8c5c03 (74 local, real PG/S3, GUI 6/6, Git audit). Full annotated 1000-Asset workloads 3/3, 21 p95 below 2s, 10 physical fault phases PASS. [Stage 4 evidence](stage4_acceptance.md), [coverage limitations](stage4_final_audit.md). No TARGET certification.
