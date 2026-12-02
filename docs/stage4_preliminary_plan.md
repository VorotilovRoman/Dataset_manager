> **Историческая предварительная декомпозиция.** Подробный [технический план Stage 4](stage4_implementation_plan.md) и [матрица испытаний](stage4_test_matrix.md) подготовлены 02.12.2026 в stage4. Код не реализован. При расхождениях руководствоваться ТЗ и новым планом.

# Stage 4 — предварительный план разметки и ревизий

**PRELIMINARY / NOT IMPLEMENTED.** Базовый master f35746ed4efc965c013a22035f121eb29989d331; stage4 создана от него. Перед реализацией синхронизировать master. Нормативы: [ТЗ §5.3, §6.3, §10](TZ_Image_Dataset_Manager_v1.0.md).

## Объём
FR-020–025: multi-label, bbox, независимые annotation sets, immutable revisions, управление отображением, геометрическая валидация. Остаток FR-014: фильтры по классам и состоянию разметки. React и PySide6, SQLite/PostgreSQL/S3. Координаты — исходная сетка первого кадра, не миниатюра и не экран. Не менять оригиналы. Dataset/split/export/Segment/OBB, TARGET и CI/CD вне Stage 4.

| Пакет | Работы | Критерий |
|---|---|---|
| 4-A | Аудит имеющихся annotation_sets/revisions, DTO, API, инварианты, политика классов и ошибок | Спецификация и негативные unit tests |
| 4-B | SQL repository, append revision + CAS current pointer, при необходимости 0004 | SQLite/PG clean/upgrade, concurrent save, rollback/history |
| 4-C | S3 repository, independent journal/index/replay | Parity, restart, fault injection, no phantom revision |
| 4-D | REST sets/revisions и class/annotation filters | 3 providers, auth, geometry, 409/422 |
| 4-E | React editor: labels, bbox, zoom/pan, история, unsaved draft | Live E2E 3 providers |
| 4-F | PySide6 editor, HTTP/QThread, те же операции | Qt unit/stability/live E2E 3 providers |
| 4-G | Единая регрессия Stage 0–4, аудит и документация | PASS на точном SHA, cleanup, PR |

## Предлагаемые инварианты
- AnnotationSet принадлежит project/asset; наборы независимы. UUID/UTC, существующая принадлежность и класс того же проекта; scope image/object/both. Политику archived classes и unlink при наличии истории уточнить.
- Ревизия append-only, base_revision_id или согласованный expected_revision; первый null, stale 409, старые ревизии не переписывать. Сохранять полный payload.
- bbox x/y/width/height конечны, размеры положительны, границы в original dimensions. Пустая разметка и повреждённый набор различаются. UI масштабирует отображение, не сохранённые координаты.
- Обработка 401/404/409/422/503, конфликт не уничтожает черновик; Esc/Del, явные сохранить/отменить, предупреждение перед выходом. SQL/S3 единый контракт, S3 single writer.
- Запланированные маршруты: GET /projects/{id}/assets/{asset_id}/annotation-sets, POST /annotation-sets, GET /annotation-sets/{id}, GET /annotation-sets/{id}/revisions, GET /annotation-revisions/{id}, POST /annotation-sets/{id}/revisions. Точный DTO/лимиты/фильтры/архивация определяются 4-A.

## Приёмка
Создать проект/классы/Asset, два набора, labels и bbox, сохранить, конфликт, прочитать историю, restart, фильтры, SHA original. Негативные geometry/class/project/authorization/fault tests, оба GUI на трёх профилях. Новый объединённый runner разработать к 4-G; пока не существует. Stage 6.5 [без изменений](mvp_pre_release_plan.md).

Открытые решения: аудит существующих таблиц/индексов, revision payload, лимиты, уникальность имён, архивирование, точное UX/координаты. Это предварительная декомпозиция, не утверждённый детальный контракт.

Уточнение: редактор в постоянной вкладке «Аннотации» обоих GUI, не модальное окно; самостоятельность только на уровне модулей кода. Независимый выбор проекта и изображения внутри вкладки; shortcut «Разметить» из галереи.
