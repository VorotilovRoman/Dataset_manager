# Stage 2 — завершённый план

> **Актуально 02.12.2026:** Stage 0–3 приняты в реализованном функциональном объёме на рабочем Windows-ПК. Closeout 9/9 PASS на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026, merge SHA `f35746ed4efc965c013a22035f121eb29989d331`. TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. Stage 4 — предварительный план, код не начат. [Полная прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/stage2_implementation_plan.md).

PR #2 MERGED 29.11.2026 (a6642fd): 140/8 backend, Qt20/20, React9/9, Compose/seed3/3. Повторно покрыт Closeout.

| Пакет | Итог |
|---|---|
| 2.0–2.1 | DTO/ports, SQL CRUD, 0002, revision/rollback |
| 2.2 | Автономный S3 CRUD, journal/recovery |
| 2.3 | Общий REST, pagination, 409/412/422/428 |
| 2.4 | Безопасный seed dry-run/apply/idempotency/conflicts/restart |
| 2.5–2.6 | React/PySide6 CRUD и live E2E |
| 2.7 | Windows acceptance, merge |
| 2.8-A/B | Среда и SQL 2/2/3 statement budget CLOSED |
| 2.8-E тема | Согласование подтверждено |

Остаток 2.8-C exact dependencies, D CI, E public/LMS, F CD → [Stage 6.5](mvp_pre_release_plan.md), при ранней сдаче раньше. [API](api.md), [seed](seed.md), [приёмка](acceptance.md). Полный исторический контракт и тесты в ссылке на прежнюю редакцию.
