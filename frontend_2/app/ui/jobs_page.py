"""Native jobs workspace. All HTTP runs through MainWindow's queued workers."""
from uuid import uuid4
from pathlib import Path

from PySide6.QtCore import Signal, QTimer, QSignalBlocker, Qt
from PySide6.QtWidgets import (QWidget, QScrollArea, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QProgressBar, QFileDialog, QMessageBox, QAbstractItemView, QFrame)

from frontend_2.app.api import jobs as api, datasets as ds
from frontend_2.app.api.transfer import TransferControl
from frontend_2.app.ui.workflow import suggest

STATES = ("queued","running","completed","failed","cancelled")
NAMES = dict(queued="В очереди",running="Выполняется",completed="Завершено",failed="Ошибка",cancelled="Отменено")


def export_version(client, vid):
    version = ds.get_version(client, vid)
    stats = ds.stats(client, vid)
    if (stats["version_id"], stats["revision"], stats["state"]) != (vid, version["revision"], version["state"]):
        raise ValueError("Версия изменилась. Обновите версию экспорта.")
    return dict(version, totals=stats["totals"], unassigned=stats["splits"]["unassigned"]["images"])


def export_hint(version, allow_missing):
    totals = version["totals"]
    count, missing = totals["images"], totals["unstarted"]
    summary = f'Закреплено {count-missing} из {count} · Рамок {totals["bboxes"]}'
    draft = version["state"] == "draft"
    if not count:
        return False, "В версии нет снимков. Добавьте их в черновик и сохраните состав."
    if missing == count or (missing and not allow_missing):
        action = "Откройте состав" if draft else "Создайте новый черновик"
        return False, f"{summary}. {action}, закрепите разметку YOLO и сохраните состав."
    if version["unassigned"]:
        return False, f"{summary}. Распределите снимки по выборкам в разделе «Авто split»."
    if missing:
        summary += f" · Будет пропущено без ревизии {missing}"
    if not totals["bboxes"]:
        summary += ". Рамок нет. Проверьте, что выбраны ревизии детекции, если нужны объекты."
    return True, summary


class JobsPage(QScrollArea):
    edit_requested = Signal(str, str, str)
    requested = Signal(object, object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._timer=QTimer(self)
        self._timer.setInterval(2500)
        self._timer.timeout.connect(self.refresh)
        self._generation=0
        self._transfer=None
        self._active=False
        self._connected=False
        self._busy=False
        self._pending=None
        self._job=None
        self._version=None
        self._page=None
        self._detail=None
        self._offset=0
        self._build()
        self.reset()

    def _build(self):
        root=QWidget()
        layout=QVBoxLayout(root)
        layout.setContentsMargins(16,12,16,12)
        layout.setSpacing(7)
        root.setStyleSheet("QWidget#jobsRoot {background:#f5f7fb;} QFrame#jobCard {background:white; border:1px solid #dae3f2; border-radius:9px;}")
        root.setObjectName("jobsRoot")
        self.setWidget(root)
        line=QHBoxLayout()
        heading=QLabel("Экспорт и задания")
        heading.setObjectName("pageTitle")
        line.addWidget(heading)
        line.addStretch()
        self.provider=self._label(line)
        self.integrity_btn=self._button(line,"Запустить глубокую диагностику",self.submit_integrity)
        self.integrity_btn.setToolTip("Проверяет хранилище отдельно от экспорта. Откройте сводку для просмотра нарушений.")
        layout.addLayout(line)
        self.error=self._label(layout)
        self.error.setObjectName("errorText")
        self.notice=self._label(layout)
        panels=QHBoxLayout()
        layout.addLayout(panels)
        def card(title):
            frame=QFrame()
            frame.setObjectName("jobCard")
            column=QVBoxLayout(frame)
            column.setContentsMargins(14,10,14,10)
            self._label(column,title).setStyleSheet("font-weight:700;color:#244374")
            panels.addWidget(frame,1)
            return column
        source=card("1. Сохранённая версия")
        settings=card("2. Экспорт YOLO Detect")
        self.project=self._combo(source,"Проект экспорта",self._project_changed)
        self.dataset=self._combo(source,"Датасет экспорта",self._dataset_changed)
        self.version=self._combo(source,"Версия экспорта",self._version_changed)
        self.archived=QCheckBox("Архивные датасеты")
        self.archived.toggled.connect(self._project_changed)
        source.addWidget(self.archived)
        line=QHBoxLayout()
        self.catalog_btn=self._button(line,"Обновить каталог",self.load_catalog)
        self.version_refresh=self._button(line,"Обновить версию",self._version_changed)
        source.addLayout(line)
        self.version_info=self._label(settings)
        self.version_info.setMinimumHeight(3 * self.version_info.fontMetrics().lineSpacing() + 6)
        self.draft=QCheckBox("Разрешить экспорт черновика")
        self.nulls=QCheckBox("Пропускать снимки без закреплённой ревизии")
        for item in (self.draft,self.nulls):
            settings.addWidget(item)
            item.toggled.connect(self._buttons)
        self._label(settings,"Несовместимые изображения")
        self.format_policy=QComboBox()
        self.format_policy.setAccessibleName("Несовместимые изображения")
        self.format_policy.addItem("Пропустить с предупреждением","skip")
        self.format_policy.addItem("Преобразовать в PNG","png")
        self.format_policy.addItem("Преобразовать в JPEG (с потерями)","jpeg")
        settings.addWidget(self.format_policy)
        self.format_policy.setToolTip("Только для копий в ZIP. 16 бит → 8 бит, фон белый. Многостраничные снимки и нестандартная ориентация пропускаются.")
        line=QHBoxLayout()
        self.edit_btn=self._button(line,"Открыть состав",self._open_items)
        self.export_btn=self._button(line,"Создать экспорт",self.submit_export)
        settings.addLayout(line)
        line=QHBoxLayout()
        self.replay_btn=self._button(line,"Повторить тот же запрос",self.replay)
        self.abandon_btn=self._button(line,"Отказаться от повтора",self.abandon)
        layout.addLayout(line)
        self.pending_info=self._label(layout)
        line=QHBoxLayout()
        self.filter=self._combo(line,"Состояние заданий",self._filter_changed)
        self._fill(self.filter,[("Все","")]+[(NAMES[s],s) for s in STATES],"")
        self.refresh_btn=self._button(line,"Обновить задания",self.refresh)
        self.prev_btn=self._button(line,"Предыдущие задания",lambda:self._move(-20))
        self.next_btn=self._button(line,"Следующие задания",lambda:self._move(20))
        self.page_info=QLabel("0 / 0")
        line.addWidget(self.page_info)
        layout.addLayout(line)
        self.table=self._table(["UUID","Вид","Состояние","Прогресс","Попытка / rev"])
        self.table.setMinimumHeight(115)
        self.table.currentCellChanged.connect(self._select)
        layout.addWidget(self.table,1)
        self.job_info=self._label(layout)
        self.job_info.setMinimumHeight(3 * self.job_info.fontMetrics().lineSpacing() + 18)
        self.progress=QProgressBar()
        self.progress.setRange(0,1000)
        self.progress.setFormat("Обработано %p%")
        layout.addWidget(self.progress)
        line=QHBoxLayout()
        self.cancel_btn=self._button(line,"Отменить задание",lambda:self.mutate("cancel"))
        self.retry_btn=self._button(line,"Повторить задание",lambda:self.mutate("retry"))
        self.download_btn=self._button(line,"Скачать результат",self.save_dialog)
        self.stop_btn=self._button(line,"Отменить скачивание",self.cancel_transfer)
        layout.addLayout(line)
        line=QHBoxLayout()
        self.detail_btn=self._button(line,"Сводка / нарушения",lambda:self.read_detail(0))
        self.detail_prev=self._button(line,"Предыдущие детали",lambda:self.read_detail(self._detail["offset"]-20))
        self.detail_next=self._button(line,"Следующие детали",lambda:self.read_detail(self._detail["offset"]+20))
        layout.addLayout(line)
        self.detail_info=self._label(layout)
        self.severity=self._combo(layout,"Важность (текущая страница)",self._render_detail)
        self._fill(self.severity,[("Все",""),("error","error"),("warning","warning")],"")
        self.detail_table=self._table(["Код / индекс","Важность / класс","Тип / UUID","Ревизия / ID"])
        self.detail_table.setMinimumHeight(150)
        layout.addWidget(self.detail_table)


    @staticmethod
    def _label(layout,text=""):
        label=QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        return label

    @staticmethod
    def _table(headers):
        table=QTableWidget(0,len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        return table

    @staticmethod
    def _button(layout,text,callback):
        button=QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    @staticmethod
    def _combo(layout,title,callback):
        row=QHBoxLayout()
        caption=QLabel(title)
        row.addWidget(caption)
        combo=QComboBox()
        combo.caption=caption
        combo.setAccessibleName(title)
        combo.currentIndexChanged.connect(callback)
        row.addWidget(combo,1)
        layout.addLayout(row)
        return combo

    @staticmethod
    def _fill(combo,rows,selected=""):
        with QSignalBlocker(combo):
            combo.clear()
            for label,identifier in rows:
                combo.addItem(label,identifier)
            idx=combo.findData(selected)
            combo.setCurrentIndex(max(0,idx))

    def reset(self):
        self._generation+=1
        self.cancel_transfer()
        self._timer.stop()
        self._connected=False
        self._busy=False
        self._pending=self._job=self._version=self._page=self._detail=None
        self._offset=0
        self._fill(self.project,[("Выберите проект","")])
        self._fill(self.dataset,[("Выберите датасет","")])
        self._fill(self.version,[("Выберите версию","")])
        self._fill(self.filter,[("Все","")]+[(NAMES[s],s) for s in STATES])
        with QSignalBlocker(self.archived):
            self.archived.setChecked(False)
        self.draft.setChecked(False)
        self.nulls.setChecked(False)
        self.format_policy.setCurrentIndex(0)
        self.provider.setText("Не подключено")
        self.version_info.clear()
        self.error.clear()
        self.notice.clear()
        self._render_jobs()
        self._render_job()
        self._buttons()

    def set_connected(self, connected):
        self._connected=connected
        if connected and self._active:
            self.activate()
        self._buttons()

    def activate(self):
        self._active=True
        if self._connected:
            self._timer.start()
            if not self._busy:
                self.load_catalog()

    def deactivate(self):
        self._active=False
        self._timer.stop()
        self.cancel_transfer()

    def _request(self, operation, done, *, quiet=False):
        if not self._connected or self._busy:
            return
        generation=self._generation
        self._busy=True
        if not quiet:
            self.error.clear()
            self.notice.clear()
        self._buttons()
        def success(value):
            if generation!=self._generation:
                return
            self._busy=False
            try:
                done(value)
                if not quiet:
                    self.error.clear()
            except Exception:
                self.error.setText("Некорректный ответ API")
            self._buttons()
        def failure(reason):
            if generation!=self._generation:
                return
            self._busy=False
            self._transfer=None
            self.error.setText(reason)
            self._buttons()
        self.requested.emit(operation,success,failure)

    def load_catalog(self):
        # Capture all Qt state on GUI thread, not worker.
        offset,state=self._offset,self.filter.currentData() or ""
        vid = self.version.currentData() if self._pending is None else None
        def operation(client):
            return {"version":export_version(client, vid) if vid else None,
                    "projects":client.all_projects(),"provider":client.storage_status(),
                    "page":api.list_jobs(client,offset,state)}
        def done(value):
            self._fill(self.project,[("Выберите проект","")]+[(p["name"],p["id"]) for p in value["projects"]],self.project.currentData())
            self.provider.setText(value["provider"]["provider"]+" · "+value["provider"]["state"])
            if vid and value["version"] != self._version:
                refreshed=value["version"]
                self._set_version(refreshed)
            self._page=value["page"]
            self._render_jobs()
        self._request(operation,done)

    def _project_changed(self,*_):
        if self._busy:
            return
        pid=self.project.currentData()
        self._fill(self.dataset,[("Выберите датасет","")])
        self._clear_versions()
        include=self.archived.isChecked()
        if pid:
            self._request(lambda c:ds.list_datasets(c,pid,include),lambda rows:self._fill(self.dataset,
                [("Выберите датасет","")]+[(r["name"]+(" (архив)" if r["deleted_at"] else ""),r["id"]) for r in rows]))
        self._buttons()

    def _clear_versions(self):
        self._version=None
        self._fill(self.version,[("Выберите версию","")])
        self.draft.setChecked(False)
        self.nulls.setChecked(False)
        self.version_info.clear()

    @staticmethod
    def _version_label(row):
        state = "черновик" if row["state"] == "draft" else "опубликована"
        return f'v{row["version_no"]} · {state} · ревизия {row["revision"]}'

    def _dataset_changed(self,*_):
        if self._busy:
            return
        did=self.dataset.currentData()
        self._clear_versions()
        if did:
            def operation(c):
                versions=ds.list_versions(c,did)
                published=sorted((r for r in versions if r["state"]=="published"),key=lambda x:x["version_no"],reverse=True)
                default = published[0] if published else (versions[0] if len(versions) == 1 else None)
                return versions, export_version(c, default["id"]) if default else None
            def done(value):
                rows,v=value
                self._fill(self.version,[("Выберите версию","")]+[(self._version_label(r),r["id"]) for r in rows],v["id"] if v else "")
                self._set_version(v)
            self._request(operation,done)
        self._buttons()

    def _set_version(self,v):
        self._version=v
        if v and self.version.currentData() == v["id"]:
            self.version.setItemText(self.version.currentIndex(), self._version_label(v))
        self.draft.setChecked(False)
        self.nulls.setChecked(False)
        self.format_policy.setCurrentIndex(0)
        self._buttons()

    def _open_items(self):
        if self._version and self.edit_btn.isEnabled():
            self.edit_requested.emit(self.project.currentData(),self.dataset.currentData(),self._version["id"])

    def _version_changed(self,*_):
        if self._busy:
            return
        vid=self.version.currentData()
        self._set_version(None)
        if vid:
            self._request(lambda c:export_version(c,vid),self._set_version)
        self._buttons()

    def submit_export(self):
        v=self._version
        if not self.export_btn.isEnabled() or not v or self._pending or self._busy or (v["state"]=="draft" and not self.draft.isChecked()):
            return
        self._pending={"key":str(uuid4()),"version_id":v["id"],"command":{"expected_revision":v["revision"],
            "unsupported_format":self.format_policy.currentData(),
            "allow_draft":self.draft.isChecked(),"allow_unannotated":self.nulls.isChecked()}}
        self.replay()

    def submit_integrity(self):
        if self._pending or self._busy:
            return
        self._pending={"key":str(uuid4())}
        self.replay()

    def replay(self):
        pending=self._pending
        if not pending:
            return
        def done(job):
            self._pending=None
            self._job=job
            self._detail=None
            self._offset=0
            self._fill(self.filter,[("Все","")]+[(NAMES[s],s) for s in STATES])
            self._render_job()
            self.notice.setText("Задание принято: "+job["id"])
            self.refresh()
        self._request(lambda c:api.admit(c,pending),done)

    def abandon(self):
        if self._pending and QMessageBox.question(self,"Неопределённый результат",
                "Задание могло быть принято. Проверьте историю перед новым запросом.")==QMessageBox.StandardButton.Yes:
            self._pending=None
            self._buttons()

    def _filter_changed(self,*_):
        self._offset=0
        self.refresh()

    def _move(self,delta):
        self._offset=max(0,self._offset+delta)
        self.refresh()

    def refresh(self):
        if not self._active or not self._connected or self._busy:
            return
        offset,state=self._offset,self.filter.currentData() or ""
        identifier=self._job["id"] if self._job else None
        def operation(c):
            page=api.list_jobs(c,offset,state)
            if offset and offset>=page["total"]:
                page=api.list_jobs(c,0,state)
            return page,api.get_job(c,identifier) if identifier else None
        def done(value):
            page,job=value
            self._page=page
            self._offset=page["offset"]
            if job:
                if self._job["revision"]!=job["revision"]:
                    self._detail=None
                self._job=job
            self._render_jobs()
            self._render_job()
        self._request(operation,done,quiet=True)

    def _render_jobs(self):
        rows=self._page["items"] if self._page else []
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(rows))
            for i,j in enumerate(rows):
                values=(j["id"],"Диагностика" if j["kind"]=="integrity_check" else "YOLO Detect",
                    NAMES[j["state"]]+(" · отмена запрошена" if j["cancel_requested"] else ""),
                    f'{j["progress"]*100:.0f}% ({j["done"]}/{j["total"]})',f'{j["attempt"]} / {j["revision"]}')
                for col,value in enumerate(values):
                    cell = QTableWidgetItem(str(value))
                    cell.setToolTip(str(value))
                    self.table.setItem(i,col,cell)
                if self._job and j["id"]==self._job["id"]:
                    self.table.selectRow(i)
        self.page_info.setText(f'{self._offset+1 if rows else 0}–{self._offset+len(rows)} / {self._page["total"] if self._page else 0}')

    def _select(self,row,*_):
        if self._busy or row<0 or not self._page or row>=len(self._page["items"]):
            return
        identifier=self._page["items"][row]["id"]
        def done(job):
            self._job=job
            self._detail=None
            self._render_job()
        self._request(lambda c:api.get_job(c,identifier),done)

    def mutate(self,action):
        job=self._job
        if not job:
            return
        def operation(c):
            from frontend_2.app.api.client import ApiError
            try:
                return {"job":api.mutate(c,job,action)}
            except ApiError as exc:
                return {"job":api.get_job(c,job["id"]),"error":str(exc)}
        def done(value):
            self._job=value["job"]
            self._detail=None
            self._render_job()
            if value.get("error"):
                self.notice.setText(value["error"]+" · состояние сверено")
            self.refresh()
        self._request(operation,done)

    def read_detail(self,offset):
        job=self._job
        if not job:
            return
        def done(value):
            self._detail=value
            self._render_detail()
        self._request(lambda c:api.detail(c,job,offset),done)

    def _render_job(self):
        j=self._job
        if j:
            a=j.get("artifact")
            self.job_info.setText(f'{j["id"]} · {NAMES[j["state"]]} · rev {j["revision"]} · попытка {j["attempt"]} · {j["error_code"] or "—"}'+
               (f'\n{a["byte_size"]} байт · SHA-256 {a["sha256"]}' if a else ""))
            if j["kind"] == "yolo_detect_export":
                hints = {
                    'JOB_NO_PINNED_ANNOTATIONS': 'Нет закреплённых ревизий. В черновике нажмите «Закрепить разметку YOLO», сохраните состав и создайте новый экспорт.',
                    'JOB_NO_DETECTION_ANNOTATIONS': 'Закреплена только классификация. Выберите ревизии детекции или смешанного типа и создайте новый экспорт.',
                    'JOB_NO_SUPPORTED_IMAGES': 'Все снимки с разметкой детекции пропущены. Проверьте формат и ориентацию. Используйте однокадровые 8-битные PNG/JPEG без альфа-канала или разрешите конвертацию подходящих снимков.',
                    'JOB_INVALID_INPUT': 'Проверьте версию, закреплённые ревизии, классы и форматы изображений. После исправлений создайте новое задание.',
                }
                if j["error_code"] in hints:
                    self.job_info.setText(self.job_info.text() + "\n" + hints[j["error_code"]])
            self.progress.setValue(round(j["progress"]*1000))
        else:
            self.job_info.clear()
            self.progress.setValue(0)
        self._render_detail()

    def _render_detail(self,*_):
        d=self._detail
        self.detail_table.setRowCount(0)
        self.detail_info.clear()
        self.detail_info.setToolTip("")
        if not d:
            return
        if "status" in d:
            self.detail_info.setText(f'Целостность: {d["status"].upper()} · нарушений: {d["total"]}')
            rows=[(r["code"],r["severity"],r["entity_type"],r["entity_id"] or "—") for r in d["items"]
                  if not self.severity.currentData() or r["severity"]==self.severity.currentData()]
        else:
            self.detail_info.setToolTip("\n".join(
                f"{code} · {count}" for key in ("exported_counts","skipped_counts","warning_counts")
                for code,count in d[key].items()))
            self.detail_info.setText(f'YOLO Detect · {d["version_id"]} · rev {d["revision"]}\n'+
                  "Snapshot SHA-256: "+d["snapshot_sha256"]+"\n"+
                  " · ".join(f"{label} {sum(d[key].values())}" for key,label in (
                      ("exported_counts","В ZIP"),("skipped_counts","Пропущено"),("warning_counts","Предупреждений"))))
            rows=[(r["index"],r["name"],r["id"],r["class_revision"]) for r in d["items"]]
        self.detail_table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for col,value in enumerate(row):
                self.detail_table.setItem(i,col,QTableWidgetItem(str(value)))

    def save_dialog(self):
        if not self._job:
            return
        extension=".json" if self._job["kind"]=="integrity_check" else ".zip"
        path,_=QFileDialog.getSaveFileName(self,"Скачать проверенный результат",self._job["id"]+extension)
        if path:
            self.save(path)

    def save(self,path):
        if self._busy or not self._connected or not self._job:
            return
        if Path(path).exists() or Path(path).is_symlink():
            self.error.setText("Файл уже существует. Выберите другое имя.")
            self.error.show()
            return
        control=TransferControl()
        self._transfer=control
        job=self._job
        def done(result):
            self._transfer=None
            self.notice.setText(f'Сохранено после проверки SHA-256: {result["bytes"]} байт')
        self._request(lambda c:api.download(c,job,path,control),done)

    def cancel_transfer(self):
        if self._transfer is not None:
            self._transfer.cancel()
            self._transfer=None
            self._buttons()

    def _buttons(self,*_):
        free=self._connected and not self._busy
        form=free and self._pending is None
        j=self._job or {}
        d=self._detail or {}
        p=self._page or {}
        v=self._version or {}
        for w in (self.project,self.archived,self.catalog_btn):
            w.setEnabled(form)
        self.dataset.setEnabled(form and bool(self.project.currentData()))
        self.version.setEnabled(form and bool(self.dataset.currentData()))
        self.draft.setEnabled(form and v.get("state")=="draft")
        self.nulls.setEnabled(form and bool(v))
        self.format_policy.setEnabled(form and bool(v))
        self.version_refresh.setEnabled(form and bool(self.version.currentData()))
        ready, hint = export_hint(v, self.nulls.isChecked()) if v else (False, "Выберите проект, датасет и версию.")
        self.version_info.setText(hint)
        self.version_info.setToolTip(hint)
        self.version_info.setStyleSheet("color:#a34612;font-weight:600" if v and not ready else "color:#244374")
        self.edit_btn.setEnabled(form and bool(v))
        consent = v.get("state") != "draft" or self.draft.isChecked()
        self.export_btn.setEnabled(form and ready and consent)
        suggest(self.edit_btn, bool(v) and not ready)
        if v:
            total = v["totals"]
            partial = 0 < total["unstarted"] < total["images"]
            self.nulls.setToolTip("Пропуск разрешён, только если остаются снимки с ревизиями." if not partial else
                                  "YOLO исключит снимки без ревизий. Состав версии сохранится.")
        suggest(self.draft, ready and not consent)
        suggest(self.export_btn, ready and consent)
        self.integrity_btn.setEnabled(form)
        self.replay_btn.setEnabled(free and self._pending is not None)
        self.abandon_btn.setEnabled(free and self._pending is not None)
        self.pending_info.setText("Запрос не подтверждён. Повтор использует тот же ключ: "+self._pending["key"] if self._pending else "")
        for w in (self.filter,self.refresh_btn,self.table):
            w.setEnabled(free)
        self.prev_btn.setEnabled(free and self._offset>0)
        self.next_btn.setEnabled(free and self._offset+len(p.get("items",[]))<p.get("total",0))
        self.cancel_btn.setEnabled(free and j.get("state") in ("queued","running") and not j.get("cancel_requested"))
        self.retry_btn.setEnabled(free and j.get("state")=="failed" and j.get("retryable",False))
        artifact=free and j.get("state")=="completed" and bool(j.get("artifact"))
        self.download_btn.setEnabled(artifact)
        suggest(self.download_btn, bool(artifact) and j.get("kind") == "yolo_detect_export")
        self.progress.setVisible(j.get("state") in ("running","queued"))
        self.job_info.setStyleSheet("color:#ab301e;background:#fff0ec;padding:8px" if j.get("state")=="failed" else "")
        for label in (self.notice, self.error, self.pending_info, self.job_info, self.detail_info):
            label.setVisible(bool(label.text()))
        for button in (self.replay_btn,self.abandon_btn):
            button.setVisible(self._pending is not None)
        self.stop_btn.setVisible(self._transfer is not None)
        self.detail_table.setVisible(bool(d.get("total")))
        for widget in (self.detail_prev,self.detail_next):
            widget.setVisible(d.get("total",0) > 20)
        self.severity.setVisible(bool(d.get("total")) and "status" in d)
        self.detail_btn.setEnabled(artifact)
        self.detail_btn.setVisible(bool(j.get("artifact")))
        self.stop_btn.setEnabled(self._transfer is not None)
        self.detail_prev.setEnabled(free and d.get("offset",0)>0)
        self.detail_next.setEnabled(free and d.get("offset",0)+len(d.get("items",[]))<d.get("total",0))
        self.severity.caption.setVisible(bool(d.get("total")) and "status" in d)
        self.severity.setEnabled(bool(d.get("total")) and "status" in d)
