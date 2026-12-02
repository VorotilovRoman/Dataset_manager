> **Актуально 02.12.2026:** Stage 0–3 приняты на рабочем ПК, Closeout 9/9 на `6e33d7ef8d5a022ddbbba7669fe87748dfbf86c4`; PR #4 MERGED 02.12.2026 (`f35746ed4efc965c013a22035f121eb29989d331`). TARGET и CI/CD — обязательный Stage 6.5, NOT RUN. [Прежняя редакция](https://github.com/VorotilovRoman/Dataset_manager/blob/f35746ed4efc965c013a22035f121eb29989d331/docs/stage3_i_host_resources.md).

# Stage 3 — измерение ресурсов всего Windows-хоста

Два входа, один измерительный модуль, одинаковая нагрузка:
- `scripts/test_stage3_i_resources_current.cmd [--full]`: произвольный Windows ПК (до 64 логических CPU); без аппаратного порога.
- `scripts/test_stage3_i_resources_target.cmd [--full]`: 4 логических CPU, 7–8 GiB видимой физической RAM (резерв оборудования допустим), SSD для TEMP; локальный Docker Linux Engine не более 4 CPU и 8 GiB. Неподходящий хост отклоняется до нагрузки.
- Оба принимают `--self-test`: unit-тесты и реальный сбор счётчиков с дочерним процессом, выделяющим 64 MiB; без Docker, аппаратного gate и нагрузки на хранилища. Не является аттестацией target.

Без флага — smoke; --full — шесть последовательных сценариев: 2×128 MiB TIFF POST/GET с SHA/dedup и 1000 PNG/30 измерений каталога (существующий NFR-04 runner) для SQLite, PostgreSQL17, SILO/S3. Используются только существующие изолированные runners. Не запускать параллельно с другими матрицами. Режимы не меняют системные настройки, Docker limits, рабочие хранилища.

Каждые 200 ms снимаются Windows GlobalMemoryStatusEx, GetSystemTimes, GetPerformanceInfo, свободное место TEMP и диска репозитория. В итогах: CPU peak/weighted mean, RAM baseline/peak/min available, commit peak/headroom, handles/processes/threads peak, disk free minima, число отсчётов, максимальный интервал и исходный отчёт runner (время, SHA, p95, uvicorn resources). Все цифры относятся ко всему наблюдаемому хосту, включая Docker VM и посторонние процессы; максимум по отсчётам не равен точному мгновенному максимуму. TEMP и repo могут быть одним диском; не суммировать. Не утверждать, что измерена ёмкость виртуального диска Docker или доказаны cgroup limits. SSD gate касается TEMP, не Docker data disk. Отчёт в уникальной папке TEMP, путь выводится в консоль. Ошибка счётчика, runner, отсутствующий отчёт либо изменённый Git исключает PASS. Нормативные FR/NFR не меняются, новые численные пороги потребления не вводятся.

Target PASS означает успешное прохождение наблюдаемого профиля и нагрузки, не полную сертификацию физического диска Docker/жёстких лимитов. Поле target_certified намеренно false до отдельного подтверждения. Для проверки инструмента на обычном ПК выполнить оба --self-test, затем current smoke и current --full; target smoke на неподходящем ПК должен отказать. Для target --full нужен настоящий подходящий стенд.

Статус 02.12.2026: self-test обоих входов PASS на c34855c; CURRENT full 6/6 PASS на bda0112; TARGET неподходящий хост отклонён, target full NOT RUN. Финальная development-host матрица Closeout 9/9 на 6e33d7e (ранее 10d7f5f) не заменяет whole-host TARGET. Ранее принятые результаты относятся к своим SHA. См. [текущую приёмку](stage3_i_acceptance_current.md).
