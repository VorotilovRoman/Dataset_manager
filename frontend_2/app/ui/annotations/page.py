"""Permanent Annotations page in MainWindow. HTTP workers are owned by the shell."""
from __future__ import annotations

from copy import deepcopy
from frontend_2.app.ui.workflow import suggest
from uuid import uuid4

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSplitter,
    QVBoxLayout, QWidget,
)

from frontend_2.app.api import annotations as api, assets
from frontend_2.app.api.client import ApiError
from frontend_2.app.ui.annotations.canvas import AnnotationCanvas
from frontend_2.app.ui.annotations.geometry import valid

PAGE = 20
STATES = {"unstarted": "Не начата", "empty": "Пустая", "annotated": "Размечено"}
USER = Qt.ItemDataRole.UserRole


class AnnotationPage(QWidget):
    requested = Signal(object, object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._connected = self._busy = self._dirty = self._historical = False
        self._generation = 0
        self._pending = self._asset = self._set = self._revision = None
        self._entry = None
        self._projects_loaded = False
        self._pid = self._sid = self._selected = ""
        self._base = None
        self._geometry_valid = True
        self._offset = self._total = 0
        self._rows, self._classes, self._sets, self._history = [], [], [], []
        self._labels, self._boxes = [], []
        self._picked, self._queue = {}, []
        self._setup()
        self._sync()

    def _button(self, text, callback, layout):
        button = QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def _setup(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        title = QLabel("Аннотации")
        title.setObjectName("pageTitle")
        root.addWidget(title)
        toolbar = QHBoxLayout()
        self.project = QComboBox()
        self.project.setAccessibleName("Проект аннотаций")
        self.project.currentIndexChanged.connect(self._project_changed)
        toolbar.addWidget(self.project, 2)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск изображений")
        self.search.returnPressed.connect(self._filter_changed)
        toolbar.addWidget(self.search, 2)
        self.filter = QComboBox()
        self.filter.addItem("Все состояния", "")
        for key, name in STATES.items():
            self.filter.addItem(name, key)
        self.filter.currentIndexChanged.connect(self._filter_changed)
        toolbar.addWidget(self.filter)
        self.class_filter = QComboBox()
        self.class_filter.addItem("Все классы", "")
        self.class_filter.currentIndexChanged.connect(self._filter_changed)
        toolbar.addWidget(self.class_filter)
        self.refresh_btn = self._button("Найти / обновить", self._filter_changed, toolbar)
        root.addLayout(toolbar)

        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("Изображения"))
        self.images = QListWidget()
        self.images.setObjectName("annotationImages")
        self.images.itemChanged.connect(self._pick)
        self._pressed_check = None
        self.images.itemPressed.connect(lambda item: setattr(self, "_pressed_check", item.checkState()))
        self.images.itemClicked.connect(self._choose_asset)
        ll.addWidget(self.images, 3)
        checks = QHBoxLayout()
        self.pick_page = self._button("Вся страница", lambda: self._mark_page(True), checks)
        self.unpick = self._button("Снять отметки", lambda: self._mark_page(False), checks)
        ll.addLayout(checks)
        pager = QHBoxLayout()
        self.prev = self._button("Назад", lambda: self._page(-PAGE), pager)
        self.count = QLabel("0")
        pager.addWidget(self.count)
        self.next = self._button("Далее", lambda: self._page(PAGE), pager)
        ll.addLayout(pager)
        ll.addWidget(QLabel("Набор разметки"))
        self.sets = QComboBox()
        self.sets.setAccessibleName("Набор разметки")
        self.sets.currentIndexChanged.connect(self._set_changed)
        ll.addWidget(self.sets)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Имя набора")
        self.name.setMaxLength(200)
        self.name.textChanged.connect(lambda *_: self._sync())
        ll.addWidget(self.name)
        self.kind = QComboBox()
        for label, key in (("Смешанный", "mixed"), ("Классификация", "classification"), ("Детекция", "detection")):
            self.kind.addItem(label, key)
        ll.addWidget(self.kind)
        self.series_btn = self._button("Открыть серию", self._series, ll)
        self.series_btn.setToolTip("Отметьте снимки и задайте имя. Одноимённые наборы того же типа откроются, недостающие будут созданы.")
        nav = QHBoxLayout()
        self.back_image = self._button("← Назад", lambda: self._step(-1), nav)
        self.progress = QLabel()
        nav.addWidget(self.progress)
        self.next_image = self._button("Далее →", lambda: self._step(1), nav)
        ll.addLayout(nav)
        self.create_btn = self._button("Создать набор", self._create, ll)
        ll.addWidget(QLabel("Ревизии"))
        self.history = QListWidget()
        self.history.itemClicked.connect(self._choose_revision)
        ll.addWidget(self.history, 2)
        split.addWidget(left)

        center = QWidget()
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        self.filename = QLabel("Выберите изображение")
        self.filename.setWordWrap(True)
        cl.addWidget(self.filename)
        tools = QHBoxLayout()
        self.mode = QComboBox()
        for label, key in (("Выбор", "select"), ("BBox", "draw"), ("Рука", "pan")):
            self.mode.addItem(label, key)
        self.mode.currentIndexChanged.connect(lambda: setattr(self.canvas, "mode", self.mode.currentData()))
        tools.addWidget(self.mode)
        self._button("−", lambda: self.canvas.zoom(.8), tools)
        self._button("+", lambda: self.canvas.zoom(1.25), tools)
        self._button("Fit", lambda: self.canvas.fit(), tools)
        cl.addLayout(tools)
        hint = QLabel("Колесо — зум к курсору, средняя кнопка — сброс. Тяните рамку или её угол. Рука — панорама. Shift + BBox — рисовать поверх.")
        hint.setWordWrap(True)
        cl.addWidget(hint)
        self.canvas = AnnotationCanvas()
        self.canvas.created.connect(self._new_box)
        self.canvas.changed.connect(self._change_box)
        self.canvas.selected.connect(self._select_box)
        self.canvas.delete_requested.connect(self._remove_box)
        cl.addWidget(self.canvas, 1)
        toggles = QHBoxLayout()
        self.show_boxes = QCheckBox("Рамки")
        self.show_names = QCheckBox("Подписи")
        for field in (self.show_boxes, self.show_names):
            field.setChecked(True)
            field.toggled.connect(self._render)
            toggles.addWidget(field)
        cl.addLayout(toggles)
        split.addWidget(center)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("Метки изображения"))
        self.labels = QListWidget()
        self.labels.itemChanged.connect(self._label_changed)
        rl.addWidget(self.labels, 1)
        rl.addWidget(QLabel("Класс нового объекта"))
        self.new_class = QComboBox()
        self.new_class.currentIndexChanged.connect(lambda *_: self._sync())
        rl.addWidget(self.new_class)
        rl.addWidget(QLabel("Объекты"))
        self.objects = QListWidget()
        self.objects.currentItemChanged.connect(lambda item, _: self._select_box(item.data(USER) if item else ""))
        rl.addWidget(self.objects, 1)
        self.object_class = QComboBox()
        self.object_class.currentIndexChanged.connect(self._object_class_changed)
        rl.addWidget(self.object_class)
        form = QFormLayout()
        self.fields = {}
        for key in ("x", "y", "width", "height"):
            field = QLineEdit()
            field.setAccessibleName(key)
            field.editingFinished.connect(self._geometry_changed)
            self.fields[key] = field
            form.addRow(key, field)
        rl.addLayout(form)
        self.delete_btn = self._button("Удалить объект", self._remove_box, rl)
        split.addWidget(right)
        split.setSizes([210, 560, 230])
        root.addWidget(split, 1)
        bottom = QHBoxLayout()
        self.status = QLabel("Не подключено")
        self.status.setWordWrap(True)
        bottom.addWidget(self.status, 1)
        self.rebase_btn = self._button("На основе актуальной", self._rebase, bottom)
        self.cancel_btn = self._button("Отменить / обновить", self._reload, bottom)
        self.reconcile_btn = self._button("Сверить сохранение", self._reconcile, bottom)
        self.save_btn = self._button("Сохранить ревизию", self._save, bottom)
        self.save_btn.setObjectName("primary")
        root.addLayout(bottom)

    def set_connected(self, value):
        if not value:
            self.reset()
        else:
            self._connected = True
            self.status.setText("Выберите проект")
            self._sync()

    def reset(self):
        self._picked.clear()
        self._queue.clear()
        self._generation += 1
        self._connected = self._busy = False
        self._projects_loaded = False
        self._entry = None
        self._pid = ""
        self._offset = self._total = 0
        self._classes, self._rows = [], []
        self._clear_asset()
        with QSignalBlocker(self.project):
            self.project.clear()
        with QSignalBlocker(self.class_filter):
            self.class_filter.clear()
            self.class_filter.addItem("Все классы", "")
        self.images.clear()
        self.status.setText("Не подключено")
        self._sync()

    def may_leave(self):
        if self._busy:
            return False
        if self._pending is not None or self._dirty:
            text = ("Результат сохранения не определён. Покинуть без сверки?"
                    if self._pending is not None else "Отбросить несохранённые изменения?")
            return QMessageBox.question(self, "Аннотации", text,
                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                       QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes
        return True

    def leave(self):
        if not self.may_leave():
            return False
        # Reload on next activation; never retain a discarded stale draft.
        self._clear_asset()
        self._projects_loaded = False
        self._sync()
        return True

    def activate(self):
        if self._connected and not self._projects_loaded and not self._busy:
            self._load_projects()

    def open_asset(self, project_id, asset):
        if self._dirty or self._pending is not None:
            if not self.may_leave():
                return
        self._entry = (project_id, dict(asset))
        if not self._connected:
            return
        if self._projects_loaded and not self._busy:
            self._apply_entry()
        elif not self._busy:
            self._load_projects()

    def _run(self, operation, done, failed=None):
        if not self._connected or self._busy:
            return
        self._busy = True
        generation = self._generation
        self._sync()
        def success(value):
            if generation != self._generation or not self._connected:
                return
            self._busy = False
            try:
                done(value)
            except (ValueError, KeyError, TypeError) as exc:
                self.status.setText(str(exc))
            self._sync()
        def failure(message):
            if generation != self._generation or not self._connected:
                return
            self._busy = False
            self.status.setText(message)
            if failed:
                failed(message)
            self._sync()
        self.requested.emit(operation, success, failure)

    def _load_projects(self):
        def done(rows):
            self._projects_loaded = True
            with QSignalBlocker(self.project):
                self.project.clear()
                self.project.addItem("Выберите проект", "")
                for row in rows:
                    self.project.addItem(row["name"], row["id"])
                self.project.setCurrentIndex(max(0, self.project.findData(self._pid)))
            if self._entry:
                self._apply_entry()
            elif self._pid:
                self._load_project()
        self._run(lambda client: client.all_projects(), done)

    def _apply_entry(self):
        if not self._entry:
            return
        pid, asset = self._entry
        self._entry = None
        index = self.project.findData(pid)
        if index < 0:
            self.status.setText("Проект недоступен")
            return
        self._pid = pid
        self._offset = 0
        self._clear_asset()
        with QSignalBlocker(self.project):
            self.project.setCurrentIndex(index)
        self._load_project(asset)

    def _clear_set(self):
        self._set = self._revision = None
        self._sid = self._selected = ""
        self._base = None
        self._labels, self._boxes, self._history = [], [], []
        self._dirty = self._historical = False
        self._geometry_valid = True
        self._pending = None
        self._render()

    def _clear_asset(self):
        self._asset = None
        self._sets = []
        self._clear_set()
        with QSignalBlocker(self.sets):
            self.sets.clear()
        self.canvas.clear_image()
        self.filename.setText("Выберите изображение")

    def _project_changed(self, *_):
        if self._busy or not self.may_leave():
            with QSignalBlocker(self.project):
                self.project.setCurrentIndex(max(0, self.project.findData(self._pid)))
            return
        self._pid = self.project.currentData() or ""
        self._offset = 0
        self._clear_asset()
        self._load_project()

    def _load_project(self, entry_asset=None):
        self._picked.clear()
        self._queue.clear()
        self.images.clear()
        self._rows = []
        self._classes = []
        with QSignalBlocker(self.class_filter):
            self.class_filter.clear()
            self.class_filter.addItem("Все классы", "")
        pid = self._pid
        if not pid:
            self._render()
            return
        def fetch(client):
            return client._all(client.list_classes, project_id=pid, include_inactive=True)
        def done(rows):
            self._classes = rows
            with QSignalBlocker(self.class_filter):
                for cls in rows:
                    self.class_filter.addItem(cls["name"] + ("" if cls["is_active"] else " (архив)"), cls["id"])
            self._load_images(entry_asset)
        self._run(fetch, done)

    def _filter_changed(self, *_):
        if not self._busy and self._pending is None:
            self._offset = 0
            self._load_images()

    def _page(self, delta):
        self._offset = max(0, self._offset + delta)
        self._load_images()

    def _load_images(self, entry_asset=None):
        if not self._pid:
            return
        pid, q, state, cid, offset = self._pid, self.search.text(), self.filter.currentData(), self.class_filter.currentData(), self._offset
        def done(page):
            self._rows, self._total = page["items"], page["total"]
            self.images.clear()
            for row in self._rows:
                asset = row["asset"]
                item = QListWidgetItem((row.get("display_name") or asset["original_filename"]) +
                                       " · " + STATES.get(row.get("annotation_summary", {}).get("state"), ""))
                item.setData(USER, asset["id"])
                item.setCheckState(Qt.Checked if asset["id"] in self._picked else Qt.Unchecked)
                self.images.addItem(item)
                if self._asset and self._asset["id"] == asset["id"]:
                    self.images.setCurrentItem(item)
            self.count.setText(f"{self._offset+1 if self._total else 0} / {self._total}")
            if entry_asset:
                self._load_asset(entry_asset)
        self._run(lambda client: assets.list_assets(client, project_id=pid, q=q, offset=offset,
                      class_id=cid or "", annotation_state=state or "", include_annotation_summary=True), done)

    def _pick(self, item):
        aid = item.data(USER)
        if item.checkState() == Qt.Checked:
            self._picked[aid] = next(r["asset"] for r in self._rows if r["asset"]["id"] == aid)
        else:
            self._picked.pop(aid, None)
        self._sync()

    def _mark_page(self, checked):
        if not checked:
            self._picked.clear()
        for i in range(self.images.count()):
            self.images.item(i).setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self._sync()

    def _series(self):
        if not self._picked or not self.may_leave():
            return
        pid, name, kind = self._pid, self.name.text().strip(), self.kind.currentData()
        images = list(self._picked.values())
        def work(client):
            queue = []
            for image in images:
                aid = image["id"]
                matches = [s for s in api.list_sets(client, pid, aid)
                           if s["name"] == name and s["task_kind"] == kind]
                if len(matches) > 1:
                    raise ValueError("Несколько одноимённых наборов. Укажите другое имя.")
                row = matches[0] if matches else api.create_set(client, pid, aid, name, kind)
                queue.append((image, row["id"]))
            return queue
        def done(queue):
            self._queue = queue
            self._load_asset(queue[0][0])
        self._run(work, done)

    def _position(self):
        return next((i for i, (_, sid) in enumerate(self._queue) if sid == self._sid), -1)

    def _step(self, delta):
        index = self._position() + delta
        if 0 <= index < len(self._queue) and self.may_leave():
            self._load_asset(self._queue[index][0])

    def _choose_asset(self, item):
        if self._pressed_check is not None and item.checkState() != self._pressed_check:
            return
        if not self.may_leave():
            return
        aid = item.data(USER)
        row = next((r["asset"] for r in self._rows if r["asset"]["id"] == aid), None)
        if row:
            self._load_asset(row)

    def _load_asset(self, asset):
        self._clear_asset()
        self._asset = dict(asset)
        self.filename.setText(f"{asset['original_filename']} · {asset['width']}×{asset['height']} · кадр 0")
        pid, aid = self._pid, asset["id"]
        def done(result):
            raw, sets = result
            self.canvas.set_image(raw, asset["width"], asset["height"])
            self._sets = sets
            selected = next((sid for image, sid in self._queue if image["id"] == aid
                             and any(s["id"] == sid for s in sets)), None)
            self._populate_sets(selected or (sets[0]["id"] if sets else ""))
        self._run(lambda client: (assets.display(client, asset), api.list_sets(client, pid, aid)), done)

    def _populate_sets(self, selected):
        with QSignalBlocker(self.sets):
            self.sets.clear()
            self.sets.addItem("Выберите набор", "")
            for row in self._sets:
                self.sets.addItem(row["name"], row["id"])
            self.sets.setCurrentIndex(max(0, self.sets.findData(selected)))
        if selected:
            self._load_set(selected)

    def _set_changed(self, *_):
        sid = self.sets.currentData() or ""
        if not self.may_leave():
            with QSignalBlocker(self.sets):
                self.sets.setCurrentIndex(max(0, self.sets.findData(self._sid)))
            return
        self._clear_set()
        if sid:
            self._load_set(sid)

    def _load_set(self, sid, *, refresh_images=False, notice=None):
        self._sid = sid
        pid = self._pid
        def fetch(client):
            row = api.get_set(client, sid)
            history = api.list_revisions(client, sid)
            revision = api.get_revision(client, row["latest_revision_id"]) if row["latest_revision_id"] else None
            classes = client._all(client.list_classes, project_id=pid, include_inactive=True)
            return row, history, revision, classes
        def done(result):
            self._classes = result[3]
            self._apply_set(result[:3])
            if notice:
                self.status.setText(notice)
            if refresh_images:
                self._load_images()
        self._run(fetch, done)

    def _apply_set(self, result):
        self._set, self._history, self._revision = result
        self._sid = self._set["id"]
        self._base = self._set["latest_revision_id"]
        self._historical = bool(self._revision and self._revision["id"] != self._base)
        self._labels = deepcopy(self._revision["image_labels"]) if self._revision else []
        self._boxes = deepcopy(self._revision["objects"]) if self._revision else []
        self._dirty = False
        self._geometry_valid = True
        self._pending = None
        self._selected = ""
        self.status.setText("Историческая ревизия · чтение" if self._historical else "Готово")
        self._render()

    def _create(self):
        if not self._asset or not self.name.text().strip() or not self.may_leave():
            return
        pid, aid, name, kind = self._pid, self._asset["id"], self.name.text(), self.kind.currentData()
        def done(row):
            self._clear_set()
            self._sets.append(row)
            self.name.clear()
            self._populate_sets(row["id"])
        self._run(lambda client: api.create_set(client, pid, aid, name, kind), done)

    def _choose_revision(self, item):
        if not self._sid or not self.may_leave():
            return
        sid, rid = self._sid, item.data(USER)
        self._run(lambda client: (api.get_set(client, sid), api.list_revisions(client, sid),
                                  api.get_revision(client, rid)), self._apply_set)

    def _edit(self):
        return bool(self._connected and self._set and self._set["is_editable"]
                    and not self._historical and not self._busy and self._pending is None)

    def _allowed(self, kind):
        return [c for c in self._classes if c["is_active"] and c["kind"] in (kind, "both")]

    def _compatible(self):
        if not self._asset:
            return False
        image, obj = ({c["id"] for c in self._allowed(k)} for k in ("image", "object"))
        return (all(label["class_id"] in image for label in self._labels)
                and all(b["class_id"] in obj and valid(b["geometry"], self._asset["width"], self._asset["height"]) for b in self._boxes))

    def _mark(self):
        self._dirty = True
        self._geometry_valid = True
        self.status.setText("Несохранённые изменения")
        self._render()
        self._sync()

    def _render(self, *_):
        if not hasattr(self, "canvas"):
            return
        snapshot = self._revision["classes_snapshot"] if self._revision else []
        colors = {c["id"]: c for c in snapshot + ([] if self._historical else self._classes)}
        labels = {label["class_id"] for label in self._labels}
        allowed = {c["id"] for c in self._allowed("image")}
        edit = self._edit()
        with QSignalBlocker(self.labels):
            self.labels.clear()
            if self._set and self._set["task_kind"] != "detection":
                for cid in sorted(labels | allowed):
                    item = QListWidgetItem(colors.get(cid, {}).get("name", cid) + ("" if cid in allowed else " (архив)"))
                    item.setData(USER, cid)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    if not edit:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                    item.setCheckState(Qt.CheckState.Checked if cid in labels else Qt.CheckState.Unchecked)
                    self.labels.addItem(item)
        with QSignalBlocker(self.history):
            self.history.clear()
            for row in self._history:
                item = QListWidgetItem(f"Ревизия {row['revision_no']}" + (" · актуальная" if row["id"] == self._base else ""))
                item.setData(USER, row["id"])
                self.history.addItem(item)
                if self._revision and row["id"] == self._revision["id"]:
                    self.history.setCurrentItem(item)
        with QSignalBlocker(self.new_class):
            previous = self.new_class.currentData()
            self.new_class.clear()
            for cls in self._allowed("object"):
                self.new_class.addItem(cls["name"], cls["id"])
            self.new_class.setCurrentIndex(max(0, self.new_class.findData(previous)))
        with QSignalBlocker(self.objects):
            self.objects.clear()
            for index, box in enumerate(self._boxes, 1):
                item = QListWidgetItem(f"{index}. " + colors.get(box["class_id"], {}).get("name", box["class_id"]))
                item.setData(USER, box["id"])
                self.objects.addItem(item)
                if box["id"] == self._selected:
                    self.objects.setCurrentItem(item)
        box = next((b for b in self._boxes if b["id"] == self._selected), None)
        with QSignalBlocker(self.object_class):
            self.object_class.clear()
            for cls in self._allowed("object"):
                self.object_class.addItem(cls["name"], cls["id"])
            if box:
                index = self.object_class.findData(box["class_id"])
                if index < 0:
                    self.object_class.addItem("Недоступный класс", box["class_id"])
                    index = self.object_class.count()-1
                self.object_class.setCurrentIndex(index)
        for key, field in self.fields.items():
            with QSignalBlocker(field):
                field.setText(str(box["geometry"][key]) if box else "")
        self.canvas.show_boxes = self.show_boxes.isChecked()
        self.canvas.show_names = self.show_names.isChecked()
        self.canvas.editable = edit
        self.canvas.render(self._boxes, colors, self._selected)

    def _sync(self):
        available = self._connected and not self._busy and self._pending is None
        for widget in (self.project, self.search, self.filter, self.class_filter, self.refresh_btn,
                       self.images, self.sets, self.history, self.name, self.kind):
            widget.setEnabled(available)
        self.prev.setEnabled(available and self._offset > 0)
        self.next.setEnabled(available and self._offset + PAGE < self._total)
        self.pick_page.setEnabled(available and bool(self._rows))
        self.unpick.setEnabled(available and bool(self._picked))
        self.series_btn.setText(f"Открыть серию ({len(self._picked)})")
        self.series_btn.setEnabled(available and bool(self._picked and self.name.text().strip()))
        pos = self._position()
        self.progress.setText(f"{pos+1} / {len(self._queue)}")
        self.back_image.setEnabled(available and pos > 0)
        self.next_image.setEnabled(available and pos+1 < len(self._queue))
        self.create_btn.setEnabled(available and bool(self._asset and self.name.text().strip() and self.canvas.width_px))
        edit = self._edit()
        self.canvas.editable = edit
        self.canvas.can_draw = edit and self._set["task_kind"] != "classification" and bool(self.new_class.currentData())
        self.labels.setEnabled(edit)
        self.new_class.setEnabled(edit)
        self.object_class.setEnabled(edit and bool(self._selected))
        for field in self.fields.values():
            field.setEnabled(edit and bool(self._selected))
        self.delete_btn.setEnabled(edit and bool(self._selected))
        self.cancel_btn.setEnabled(available and bool(self._sid))
        self.rebase_btn.setEnabled(available and bool(self._sid))
        self.reconcile_btn.setEnabled(self._connected and not self._busy and self._pending is not None)
        self.save_btn.setText("Повторить ту же операцию" if self._pending is not None else "Сохранить ревизию")
        self.save_btn.setEnabled(self._connected and not self._busy and bool(self._set and self._set["is_editable"])
                                 and not self._historical and bool(self._pending is not None or
                                      self.canvas.width_px and self._geometry_valid and self._compatible()))

        target = None
        if self._dirty or self._pending:
            target = self.save_btn
        elif self._revision and pos >= 0 and pos + 1 < len(self._queue):
            target = self.next_image
        elif self._picked and not self._queue:
            target = self.series_btn
        elif not self._set and not self._picked:
            target = self.create_btn
        for button in (self.save_btn, self.next_image, self.series_btn, self.create_btn):
            suggest(button, button is target)

    def _label_changed(self, item):
        if not self._edit():
            return
        cid = item.data(USER)
        self._labels = [label for label in self._labels if label["class_id"] != cid]
        if item.checkState() == Qt.CheckState.Checked:
            self._labels.append({"class_id": cid})
        # Do not delete the emitting QListWidgetItem within its native signal.
        self._dirty = True
        self.status.setText("Несохранённые изменения")
        self._sync()

    def _select_box(self, ident):
        self._selected = ident
        self._geometry_valid = True
        # Do not rebuild the emitting objects list during currentItemChanged.
        with QSignalBlocker(self.objects):
            if not ident:
                self.objects.setCurrentRow(-1)
            for index in range(self.objects.count()):
                if self.objects.item(index).data(USER) == ident:
                    self.objects.setCurrentRow(index)
                    break
        box = next((b for b in self._boxes if b["id"] == ident), None)
        with QSignalBlocker(self.object_class):
            self.object_class.clear()
            for cls in self._allowed("object"):
                self.object_class.addItem(cls["name"], cls["id"])
            if box:
                index = self.object_class.findData(box["class_id"])
                if index < 0:
                    self.object_class.addItem("Недоступный класс", box["class_id"])
                    index = self.object_class.count()-1
                self.object_class.setCurrentIndex(index)
        for key, field in self.fields.items():
            with QSignalBlocker(field):
                field.setText(str(box["geometry"][key]) if box else "")
        self.canvas.render(self._boxes, self.canvas.colors, ident)
        self._sync()

    def _new_box(self, geometry):
        cid = self.new_class.currentData()
        if not self.canvas.can_draw or not cid:
            return
        self._selected = str(uuid4())
        self._boxes.append({"id": self._selected, "class_id": cid, "kind": "bbox", "geometry": geometry})
        self._mark()

    def _change_box(self, ident, geometry):
        if self._edit():
            for box in self._boxes:
                if box["id"] == ident:
                    box["geometry"] = geometry
            self._mark()

    def _geometry_changed(self):
        if not self._edit() or not self._selected:
            return
        try:
            geometry = {key: float(field.text()) for key, field in self.fields.items()}
        except ValueError:
            self._geometry_valid = False
            self._dirty = True
            self.status.setText("Некорректные координаты")
            self._sync()
            return
        if not valid(geometry, self.canvas.width_px, self.canvas.height_px):
            self._geometry_valid = False
            self._dirty = True
            self.status.setText("Некорректные координаты")
            self._sync()
            return
        box = next((b for b in self._boxes if b["id"] == self._selected), None)
        self._geometry_valid = True
        if box and geometry != box["geometry"]:
            self._change_box(self._selected, geometry)
        else:
            self._sync()

    def _object_class_changed(self, *_):
        if self._edit() and self._selected and self.object_class.currentData():
            for box in self._boxes:
                if box["id"] == self._selected:
                    box["class_id"] = self.object_class.currentData()
            self._mark()

    def _remove_box(self):
        if self._edit() and self._selected:
            self._boxes = [b for b in self._boxes if b["id"] != self._selected]
            self._selected = ""
            self._mark()

    def _reload(self):
        if self._sid and self.may_leave():
            self._load_set(self._sid)

    def _rebase(self):
        if not self._sid or self._pending is not None:
            return
        if QMessageBox.question(self, "Ревизия", "Использовать черновик поверх актуальной ревизии?") != QMessageBox.StandardButton.Yes:
            return
        sid = self._sid
        def done(result):
            self._set, self._history = result
            self._base = self._set["latest_revision_id"]
            self._historical = False
            self._mark()
        self._run(lambda client: (api.get_set(client, sid), api.list_revisions(client, sid)), done)

    def _reconcile(self):
        if not self._pending or not self._sid:
            return
        command, sid = deepcopy(self._pending), self._sid
        def fetch(client):
            match = next((r for r in api.list_revisions(client, sid)
                          if r["operation_id"] == command["operation_id"]), None)
            return api.get_revision(client, match["id"]) if match else None
        def done(saved):
            if saved is None:
                self.status.setText("Операция пока не найдена. Повторите ту же операцию.")
                return
            if (saved["parent_revision_id"] != command["base_revision_id"]
                    or sorted(saved["image_labels"], key=lambda label: label["class_id"]) != sorted(command["image_labels"], key=lambda label: label["class_id"])
                    or sorted(saved["objects"], key=lambda b: b["id"]) != sorted(command["objects"], key=lambda b: b["id"])):
                self.status.setText("Найден operation_id с другим содержимым; подтверждение запрещено")
                return
            self._pending = None
            self._dirty = False
            self._load_set(sid, refresh_images=True, notice=f"Сохранение подтверждено: ревизия {saved['revision_no']}")
        self._run(fetch, done)

    def _save(self):
        if not self.save_btn.isEnabled():
            return
        sid = self._sid
        command = self._pending or {"base_revision_id": self._base, "operation_id": str(uuid4()),
                                   "image_labels": deepcopy(self._labels), "objects": deepcopy(self._boxes)}
        self._pending = command
        def fetch(client):
            try:
                return {"revision": api.save_revision(client, sid, command)}
            except ApiError as exc:
                return {"error": str(exc), "status": exc.status}
        def done(result):
            if "error" in result:
                if result["status"] is not None and 400 <= result["status"] < 500:
                    self._pending = None
                self.status.setText(result["error"] + (" · Повторите ту же операцию" if self._pending else " · Черновик сохранён"))
                return
            self._pending = None
            self._dirty = False
            self._load_set(sid, refresh_images=True)
        self._run(fetch, done)
