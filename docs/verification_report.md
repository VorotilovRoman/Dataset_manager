# Сводная верификация

> **12.12.2026.** Stage 6 принят в автоматизированном объёме на `eed70872` и слит через PR #7. [Проверка master](master_full_gate.md) остаётся открытой. На `520929d9` прошли 8/9 и 68/71, на `acc988eb` отдельно прошли 3/3 повторных сценария. [Stage 6.5](stage6_5_implementation_plan.md) отложен до единого успешного прогона. [Аудит ТЗ](master_audit.md).

Исторический Stage3 полный прогон 6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4: 9/9, 416/22 backend, 51/51 Qt, stability 8/8, React 12/12 executed E2E, seed3/3, 3×1000 PNG, 3×2×128 МиБ и fault/rollback/recovery PASS. [Подробные измерения](stage3_closeout.md), [приёмка](acceptance.md). После merge новый прогон не выполнялся.

Изолированные test resources, реальные REST/GUI, SQL constraints, negative HTTP/TCP, SHA и cleanup. Skipped не PASS; process RSS не whole-host; исторический CI не текущий. TARGET/CI/CD Stage 6.5; полный restore Stage 6. Старые доказательства: [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/verification_report.md).

Stage 4 full 3/3 at 9f19788, additional 5/5 at 20754e2 (486 passed/24 conditional skips), residual 3/3 at c8c5c03 (74 local, real PG/S3, GUI 6/6, Git audit). Full annotated 1000-Asset workloads 3/3, 21 p95 below 2s, 10 physical fault phases PASS. [Stage 4 evidence](stage4_acceptance.md), [coverage limitations](stage4_final_audit.md). No TARGET certification.
