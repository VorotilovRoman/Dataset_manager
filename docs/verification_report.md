# Сводная верификация

> **Актуально 04.12.2026:** Stage 0–5 ACCEPTED / MERGED на рабочем ПК. PR #6 merged, master `ff7da5f2f502f1cabcdd3855cec827dd3a0400ab`; свежий full 14/14 на `d762679495908a8fab2b7e30a4d7fbfe5583df1e`. [Stage5 acceptance](stage5_acceptance.md). Stage6 — [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), CODE NOT STARTED. TARGET/CI/CD — Stage6.5 NOT RUN.

Исторический Stage3 полный прогон 6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4: 9/9, 416/22 backend, 51/51 Qt, stability 8/8, React 12/12 executed E2E, seed3/3, 3×1000 PNG, 3×2×128 МиБ и fault/rollback/recovery PASS. [Подробные измерения](stage3_closeout.md), [приёмка](acceptance.md). После merge новый прогон не выполнялся.

Изолированные test resources, реальные REST/GUI, SQL constraints, negative HTTP/TCP, SHA и cleanup. Skipped не PASS; process RSS не whole-host; исторический CI не текущий. TARGET/CI/CD Stage 6.5; полный restore Stage 6. Старые доказательства: [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/verification_report.md).

Stage 4 full 3/3 at 9f19788, additional 5/5 at 20754e2 (486 passed/24 conditional skips), residual 3/3 at c8c5c03 (74 local, real PG/S3, GUI 6/6, Git audit). Full annotated 1000-Asset workloads 3/3, 21 p95 below 2s, 10 physical fault phases PASS. [Stage 4 evidence](stage4_acceptance.md), [coverage limitations](stage4_final_audit.md). No TARGET certification.

> Текущий статус: PR #6 merged; Stage5 [приёмка](stage5_acceptance.md) 14/14; Stage6 [план](stage6_implementation_plan.md), [матрица](stage6_test_matrix.md), [handoff](stage6_handoff.md) PLANNED. Промежуточные статусы прежних прогонов исторические. TARGET/CI/CD 6.5 NOT RUN.
