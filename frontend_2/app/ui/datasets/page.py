"""Embedded dataset editor; all durable rules and writes are REST v1 operations."""
from copy import deepcopy
from frontend_2.app.ui.workflow import suggest
from threading import Event
from uuid import uuid4

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QSpinBox, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget)

from frontend_2.app.api import annotations, assets, datasets as api
from frontend_2.app.api.client import ApiError

PAGE = 20
USER = Qt.ItemDataRole.UserRole


class DatasetPage(QWidget):
    requested = Signal(object, object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._connected = self._busy = self._dirty = self._refresh = False
        self._generation = 0
        self._cancel = None
        self._loaded = False
        self._pid = ""
        self._dataset = self._version = self._pending = self._report = self._stats = None
        self._datasets, self._versions, self._items = [], [], []
        self._picked = set()
        self._gallery = None
        self._query = ""
        self._offset = 0
        self._pin_asset = ""
        self._setup()
        self._sync()

    def _button(self, layout, text, callback):
        button = QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def _combo(self, layout, label, callback):
        field = QComboBox()
        field.setAccessibleName(label)
        layout.addWidget(QLabel(label))
        layout.addWidget(field, 1)
        field.currentIndexChanged.connect(callback)
        return field

    def _setup(self):
        root = QVBoxLayout(self)
        title = QLabel("Датасеты и версии")
        title.setObjectName("pageTitle")
        root.addWidget(title)
        line = QHBoxLayout()
        self.project = self._combo(line, "Проект", self._project_changed)
        self.archived = QCheckBox("Показать архивные")
        self.archived.toggled.connect(self._archive_filter)
        line.addWidget(self.archived)
        root.addLayout(line)
        line = QHBoxLayout()
        self.dataset = self._combo(line, "Датасет", self._dataset_changed)
        self.version = self._combo(line, "Версия", self._version_changed)
        root.addLayout(line)
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setMaxLength(200)
        self.description = QLineEdit()
        self.description.setMaxLength(2000)
        form.addRow("Имя датасета", self.name)
        form.addRow("Описание", self.description)
        root.addLayout(form)
        line = QHBoxLayout()
        self.create_btn = self._button(line, "Создать", self._create)
        self.edit_btn = self._button(line, "Изменить", self._edit_metadata)
        self.archive_btn = self._button(line, "Архивировать", self._archive)
        self.draft_btn = self._button(line, "Создать черновик", self._draft)
        self.refresh_btn = self._button(line, "Обновить / отменить", self._reload)
        root.addLayout(line)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.info)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        gallery_tab = QWidget()
        gl = QVBoxLayout(gallery_tab)
        line = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск изображения")
        self.search.returnPressed.connect(self._search)
        line.addWidget(self.search, 1)
        self.search_btn = self._button(line, "Найти", self._search)
        gl.addLayout(line)
        self.gallery = QListWidget()
        self.gallery.setIconSize(QSize(80, 60))
        self.gallery.itemChanged.connect(self._pick)
        self.gallery.currentRowChanged.connect(lambda *_: self._sync())
        gl.addWidget(self.gallery, 1)
        line = QHBoxLayout()
        self.gallery_prev = self._button(line, "Назад", lambda: self._gallery_move(-PAGE))
        self.gallery_count = QLabel("0")
        line.addWidget(self.gallery_count)
        self.gallery_next = self._button(line, "Далее", lambda: self._gallery_move(PAGE))
        self.add_btn = self._button(line, "Добавить изображение", self._add)
        gl.addLayout(line)
        line = QHBoxLayout()
        self.add_picked = self._button(line, "Добавить выбранные", lambda: self._bulk(False))
        self.add_all = self._button(line, "Добавить весь проект", lambda: self._bulk(True))
        self.add_all.setToolTip("Включая все страницы и снимки вне поиска")
        self.clear_picked = self._button(line, "Снять отметки", self._clear_picks)
        gl.addLayout(line)
        line = QHBoxLayout()
        self.series_name = QLineEdit()
        self.series_name.setPlaceholderText("Имя серии")
        self.series_name.setToolTip("Оставьте пустым для автоматического выбора единственного набора детекции или смешанного типа.")
        line.addWidget(self.series_name)
        self.pin_many = self._button(line, "Закрепить разметку YOLO", self._pin_missing)
        self.pin_many.setToolTip("Последняя сохранённая ревизия единственного подходящего набора. Существующие привязки сохраняются.")
        self.save_btn = self._button(line, "Сохранить состав", self._save)
        self.next_action = QLabel()
        self.next_action.setWordWrap(True)
        self.next_action.setStyleSheet("color:#244374;font-weight:600")
        line.insertWidget(0, self.next_action, 2)
        root.insertLayout(root.indexOf(self.tabs), line)
        self.tabs.addTab(gallery_tab, "Галерея проекта")

        item_tab = QWidget()
        il = QVBoxLayout(item_tab)
        self.items = QTableWidget(0, 3)
        self.items.setHorizontalHeaderLabels(["Изображение", "Закреплённая ревизия", "Split"])
        self.items.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.items.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.items.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.items.currentCellChanged.connect(lambda *_: self._sync())
        il.addWidget(self.items, 1)
        line = QHBoxLayout()
        self.item_prev = self._button(line, "Назад", lambda: self._item_move(-PAGE))
        self.item_count = QLabel("0")
        line.addWidget(self.item_count)
        self.item_next = self._button(line, "Далее", lambda: self._item_move(PAGE))
        self.remove_btn = self._button(line, "Исключить", self._remove)
        self.pin_btn = self._button(line, "Выбрать ревизию", self._load_sets)
        il.addLayout(line)
        line = QHBoxLayout()
        self.split = QComboBox()
        for value in api.SPLITS:
            self.split.addItem(value, value)
        line.addWidget(self.split)
        self.split_btn = self._button(line, "Назначить split", self._manual_split)
        il.addLayout(line)
        self.pin_info = QLabel("Выберите изображение для закрепления ревизии")
        il.addWidget(self.pin_info)
        line = QHBoxLayout()
        self.sets = self._combo(line, "Набор аннотаций", self._set_changed)
        self.revisions = self._combo(line, "Историческая ревизия", lambda *_: self._sync())
        il.addLayout(line)
        line = QHBoxLayout()
        self.apply_pin = self._button(line, "Закрепить выбранное", self._apply_pin)
        self.cancel_pin = self._button(line, "Отменить выбор", self._clear_pin)
        il.addLayout(line)
        self.tabs.addTab(item_tab, "Состав")

        check_tab = QWidget()
        cl = QVBoxLayout(check_tab)
        line = QHBoxLayout()
        self.ratios = []
        for label, value in zip(("Train %", "Val %", "Test %"), (70, 20, 10)):
            line.addWidget(QLabel(label))
            field = QSpinBox()
            field.setRange(0, 100)
            field.setValue(value)
            self.ratios.append(field)
            line.addWidget(field)
        self.seed = QLineEdit("42")
        self.seed.setAccessibleName("Seed int64")
        line.addWidget(self.seed)
        self.auto_btn = self._button(line, "Авто split", self._auto)
        cl.addLayout(line)
        self.allow = QCheckBox("Разрешить снимки без ревизий (YOLO их пропустит)")
        self.allow.toggled.connect(self._policy_changed)
        cl.addWidget(self.allow)
        line = QHBoxLayout()
        self.validate_btn = self._button(line, "Валидировать", self._validate)
        self.publish_btn = self._button(line, "Опубликовать", self._publish)
        self.reconcile_btn = self._button(line, "Сверить публикацию", lambda: self._reconcile(False))
        self.retry_btn = self._button(line, "Повторить публикацию", lambda: self._reconcile(True))
        self.abandon_btn = self._button(line, "Отменить намерение", self._abandon)
        cl.addLayout(line)
        self.validation = QLabel()
        self.validation.setWordWrap(True)
        cl.addWidget(self.validation)
        self.issues = QListWidget()
        cl.addWidget(self.issues, 1)
        self.tabs.addTab(check_tab, "Split / проверка / публикация")

        stats_tab = QWidget()
        sl = QVBoxLayout(stats_tab)
        self.stats_label = QLabel()
        sl.addWidget(self.stats_label)
        self.totals = QTableWidget(0, 8)
        self.totals.setHorizontalHeaderLabels(["Split", "Изображения", "Без разметки", "Negative",
                                                "Размечено", "Labels", "BBox", "Байт"])
        self.classes = QTableWidget(0, 5)
        self.classes.setHorizontalHeaderLabels(["Класс", "Split", "Изображения", "Labels", "BBox"])
        for table in (self.totals, self.classes):
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            sl.addWidget(table, 1)
        self.tabs.addTab(stats_tab, "Статистика")
        line = QHBoxLayout()
        self.status = QLabel("Не подключено")
        self.status.setWordWrap(True)
        line.addWidget(self.status, 1)
        self.cancel_read = self._button(line, "Отменить чтение", self._cancel_read)
        root.addLayout(line)

    def _ask(self, text):
        return QMessageBox.question(self, "Датасеты", text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def may_leave(self):
        if self._busy or self._pending:
            return False
        return not self._dirty or self._ask("Отбросить несохранённые изменения состава?")

    def leave(self):
        if not self.may_leave():
            return False
        self._clear()
        self._loaded = False
        self._sync()
        return True

    def set_connected(self, value):
        if not value:
            self.reset()
        elif not self._connected:
            self._connected = True
            self.status.setText("Выберите проект")
            self._sync()

    def reset(self):
        self._generation += 1
        if self._cancel:
            self._cancel.set()
        self._cancel = None
        self._connected = self._busy = self._loaded = False
        self._clear()
        self.status.setText("Не подключено")
        self._sync()

    def _clear(self):
        self._pid = ""
        self._dataset = self._version = self._pending = self._report = self._stats = None
        self._dirty = self._refresh = False
        self._datasets, self._versions, self._items = [], [], []
        self._gallery = None
        self._query = ""
        self._offset = 0
        self._fill(self.project, [], "", "Выберите проект")
        with QSignalBlocker(self.archived):
            self.archived.setChecked(False)
        self.search.clear()
        self._render()

    def activate(self, target=None):
        if target and self._connected and not self._busy:
            pid, did, vid = target
            def read(client, cancel):
                projects = client.all_projects()
                snapshot = api.snapshot(client, pid, did, False, vid, cancel)
                if (snapshot["version"] or {}).get("id") != vid:
                    raise ValueError("Версия изменилась. Выберите её заново.")
                return projects, snapshot, self._gallery_read(client, pid, "", 0, cancel)
            def opened(value):
                projects, snapshot, gallery = value
                self._loaded = True
                self._pid = pid
                self._fill(self.project, [(r["name"], r["id"]) for r in projects], pid, "Выберите проект")
                self.series_name.clear()
                self._apply_gallery(gallery)
                self._apply_snapshot(snapshot)
                self.tabs.setCurrentIndex(1 if self._items else 0)
            self._run(read, opened)
            return
        if self._connected and not self._loaded and not self._busy:
            def done(rows):
                self._loaded = True
                self._fill(self.project, [(r["name"], r["id"]) for r in rows], "", "Выберите проект")
            self._run(lambda c, e: c.all_projects(), done)

    def _run(self, operation, done, mutation=False):
        if not self._connected or self._busy:
            return
        self._busy = True
        generation = self._generation
        cancel = Event()
        self._cancel = None if mutation else cancel
        self.status.setText("Выполняется запрос…")
        self._sync()

        def complete(value=None, error=None):
            if generation != self._generation or not self._connected:
                return
            self._busy = False
            self._cancel = None
            if cancel.is_set():
                self.status.setText("Чтение отменено")
            elif error is not None:
                self.status.setText(str(error))
                if mutation or "409" in str(error) or "изменил" in str(error) or "ETag" in str(error):
                    self._refresh = True
                    self._report = None
                    self._render_report()
            else:
                self.status.setText("Готово")
                try:
                    done(value)
                except (ValueError, KeyError, TypeError) as exc:
                    self.status.setText("Некорректный ответ API: " + str(exc))
                    self._refresh = True
            self._restore_selectors()
            self._sync()

        # Preserve HTTP conflict status at the page boundary without changing
        # other MainWindow worker consumers or exposing credentials.
        def work(client):
            try:
                return (True, operation(client, cancel))
            except ApiError as exc:
                return (False, (f"HTTP {exc.status}: " if exc.status else "") + str(exc))
        self.requested.emit(work,
            lambda result: complete(value=result[1]) if result[0] else complete(error=result[1]),
            lambda message: complete(error=message))

    def _cancel_read(self):
        if self._cancel:
            self._cancel.set()
            self.status.setText("Отмена чтения; ожидание завершения HTTP")
            self._sync()

    @staticmethod
    def _fill(field, rows, selected, placeholder):
        with QSignalBlocker(field):
            field.clear()
            field.addItem(placeholder, "")
            for label, identifier in rows:
                field.addItem(label, identifier)
            field.setCurrentIndex(max(0, field.findData(selected)))

    def _restore_selectors(self):
        for field, value in ((self.project, self._pid),
                             (self.dataset, self._dataset["id"] if self._dataset else ""),
                             (self.version, self._version["id"] if self._version else "")):
            with QSignalBlocker(field):
                field.setCurrentIndex(max(0, field.findData(value)))

    def _project_changed(self, *_):
        pid = self.project.currentData() or ""
        if not self.may_leave():
            self._restore_selectors()
            return
        self._load_project(pid, self.archived.isChecked())

    def _archive_filter(self, checked):
        if not self.may_leave():
            with QSignalBlocker(self.archived):
                self.archived.setChecked(not checked)
            return
        self._load_project(self._pid, checked, rollback_filter=not checked)

    @staticmethod
    def _gallery_read(client, pid, q, offset, cancel):
        result = assets.list_assets(client, project_id=pid, q=q, offset=offset, limit=PAGE)
        icons = {}
        for row in result["items"]:
            if cancel.is_set():
                break
            aid = row["asset"]["id"]
            try:
                icons[aid] = assets.preview(client, aid)
            except ApiError:
                pass
        return result, icons

    def _load_project(self, pid, include, rollback_filter=None):
        def work(client, cancel):
            if not pid:
                return [], (None, {})
            rows = api.list_datasets(client, pid, include, cancel)
            return rows, self._gallery_read(client, pid, "", 0, cancel)
        def done(result):
            rows, gallery = result
            self._clear_picks()
            self.series_name.clear()
            self._pid = pid
            self._datasets = rows
            self._dataset = self._version = self._report = self._stats = None
            self._versions, self._items = [], []
            self._dirty = self._refresh = False
            self._offset = 0
            self._query = ""
            self.search.clear()
            with QSignalBlocker(self.archived):
                self.archived.setChecked(include)
            self._apply_gallery(gallery)
            self._render()
        if rollback_filter is not None:
            with QSignalBlocker(self.archived):
                self.archived.setChecked(rollback_filter)
        self._run(work, done)

    def _dataset_changed(self, *_):
        did = self.dataset.currentData()
        if not self.may_leave():
            self._restore_selectors()
        elif did:
            self._load_dataset(did)
        else:
            self._dataset = self._version = self._report = self._stats = None
            self._versions, self._items = [], []
            self._dirty = self._refresh = False
            self._offset = 0
            self._render()

    def _version_changed(self, *_):
        vid = self.version.currentData()
        if not self.may_leave() or not vid or not self._dataset:
            self._restore_selectors()
        else:
            self._load_dataset(self._dataset["id"], vid)

    def _load_dataset(self, did, vid=None):
        pid, include = self._pid, self.archived.isChecked()
        self._run(lambda c, e: api.snapshot(c, pid, did, include, vid, e), self._apply_snapshot)

    def _apply_snapshot(self, result):
        self._clear_picks()
        self._dataset, self._version = result["dataset"], result["version"]
        self._datasets, self._versions = result["datasets"], result["versions"]
        self._items, self._stats = result["items"], result["stats"]
        self._report = None
        self._dirty = self._refresh = False
        self._offset = 0
        with QSignalBlocker(self.archived):
            self.archived.setChecked(result["archived"])
        version = self._version or {}
        with QSignalBlocker(self.allow):
            self.allow.setChecked(bool((version.get("publication") or {}).get("allow_unannotated", False)))
        spec = version.get("split_provenance") or {"train":70, "val":20, "test":10, "seed":"42"}
        for field, key in zip(self.ratios, ("train", "val", "test")):
            field.setValue(spec[key])
        self.seed.setText(str(spec["seed"]))
        self._render()

    def _reload(self):
        if self.may_leave():
            if self._dataset:
                self._load_dataset(self._dataset["id"], self._version["id"] if self._version else None)
            else:
                self._load_project(self._pid, self.archived.isChecked())

    def _mutate(self, command, did=None, vid=None):
        pid, include = self._pid, self.archived.isChecked()
        def work(client, cancel):
            record = command(client)
            target = did or record["id"]
            selected = vid or (record["id"] if "version_no" in record else None)
            return api.snapshot(client, pid, target, include, selected)
        self._run(work, self._apply_snapshot, mutation=True)

    def _create(self):
        pid, name, description = self._pid, self.name.text(), self.description.text() or None
        self._mutate(lambda c: api.create_dataset(c, pid, name, description))

    def _edit_metadata(self):
        dataset, name, description = self._dataset, self.name.text(), self.description.text() or None
        self._mutate(lambda c: api.edit_dataset(c, dataset, name, description),
                     dataset["id"], self._version["id"] if self._version else None)

    def _archive(self):
        if self._ask("Архивировать датасет? История сохранится."):
            dataset = self._dataset
            self._mutate(lambda c: api.archive_dataset(c, dataset), dataset["id"],
                         self._version["id"] if self._version else None)

    def _draft(self):
        dataset = self._dataset
        self._mutate(lambda c: api.create_draft(c, dataset), dataset["id"])

    def _apply_gallery(self, value):
        self._gallery, icons = value
        with QSignalBlocker(self.gallery):
            self.gallery.clear()
            for row in (self._gallery or {}).get("items", []):
                asset = row["asset"]
                item = QListWidgetItem(f'{row.get("display_name") or asset["original_filename"]} · {asset["width"]}×{asset["height"]}')
                item.setData(USER, asset["id"])
                pixmap = QPixmap()
                if pixmap.loadFromData(icons.get(asset["id"], b"")):
                    item.setIcon(QIcon(pixmap))
                item.setCheckState(Qt.Checked if asset["id"] in self._picked else Qt.Unchecked)
                self.gallery.addItem(item)
        g = self._gallery or {"offset":0,"items":[],"total":0}
        self.gallery_count.setText(f'{g["offset"]+1 if g["items"] else 0}–{g["offset"]+len(g["items"])} / {g["total"]}')

    def _load_gallery(self, query, offset):
        pid = self._pid
        def done(result):
            self._query = query
            self._apply_gallery(result)
        self._run(lambda c, e: self._gallery_read(c, pid, query, offset, e), done)

    def _search(self):
        if not self.search_btn.isEnabled():
            return
        self._load_gallery(self.search.text(), 0)

    def _gallery_move(self, delta):
        self._load_gallery(self._query, max(0, self._gallery["offset"] + delta))

    def _selected_item(self):
        row = self.items.currentRow()
        index = self._offset + row
        return self._items[index] if 0 <= row < self.items.rowCount() and 0 <= index < len(self._items) else None

    def _change(self):
        self._dirty = True
        self._report = None
        self._render_items()
        self._render_report()
        self._sync()

    def _pick(self, item):
        if item.checkState() == Qt.Checked:
            self._picked.add(item.data(USER))
        else:
            self._picked.discard(item.data(USER))
        self._sync()

    def _clear_picks(self):
        self._picked.clear()
        with QSignalBlocker(self.gallery):
            for i in range(self.gallery.count()):
                self.gallery.item(i).setCheckState(Qt.Unchecked)
        self._sync()

    def _bulk(self, all_images):
        pid, picked = self._pid, sorted(self._picked)
        def work(client, cancel):
            if not all_images:
                return picked
            ids, total = {}, None
            while total is None or len(ids) < total:
                if cancel.is_set():
                    return []
                before = len(ids)
                page = assets.list_assets(client, project_id=pid, offset=before, limit=100)
                if total is None:
                    total = page["total"]
                if total > 10000:
                    raise ValueError("Лимит версии — 10 000 снимков. Выберите часть проекта.")
                ids.update((r["asset"]["id"], None) for r in page["items"])
                if (page["total"] != total or len(ids) != before + len(page["items"])
                        or len(ids) > total or (before == len(ids) and before < total)):
                    raise ValueError("Состав проекта изменился. Повторите загрузку.")
            return list(ids)
        def done(ids):
            present = {i["asset_id"] for i in self._items}
            new = [aid for aid in ids if aid not in present]
            if len(new) + len(present) > 10000:
                self.status.setText("Лимит версии — 10 000 снимков.")
                return
            if new:
                self._items.extend({"asset_id": aid, "annotation_revision_id": None, "split": "unassigned"} for aid in new)
                self._change()
            self._clear_picks()
            self.status.setText(f"Добавлено снимков: {len(new)}. Для YOLO закрепите ревизии и сохраните состав.")
        self._run(work, done)

    def _pin_missing(self):
        pid, name = self._pid, self.series_name.text().strip()
        missing = [i["asset_id"] for i in self._items if not i["annotation_revision_id"]]
        def work(client, cancel):
            pins, ambiguous = {}, 0
            for aid in missing:
                if cancel.is_set():
                    return {}, 0
                rows = [s for s in annotations.list_sets(client, pid, aid)
                        if s["latest_revision_id"] and s["task_kind"] != "classification"
                        and (not name or s["name"] == name)]
                if len(rows) == 1:
                    pins[aid] = rows[0]["latest_revision_id"]
                elif len(rows) > 1:
                    ambiguous += 1
            return pins, ambiguous
        def done(result):
            pins, ambiguous = result
            if pins:
                for item in self._items:
                    if item["asset_id"] in pins:
                        item["annotation_revision_id"] = pins[item["asset_id"]]
                self._change()
            unmatched = len(missing) - len(pins) - ambiguous
            parts = [f"Закреплено {len(pins)} из {len(missing)}."]
            if unmatched:
                parts.append(f"Нет подходящей ревизии у {unmatched}. Проверьте имя серии и сохраните разметку детекции в «Аннотациях».")
            if ambiguous:
                parts.append(f"Несколько наборов у {ambiguous}. Уточните имя серии или выберите ревизию вручную.")
            if pins:
                parts.append("Сохраните состав.")
            self.status.setText(" ".join(parts))
        self._run(work, done)

    def _add(self):
        item = self.gallery.currentItem()
        if item and not any(x["asset_id"] == item.data(USER) for x in self._items):
            self._items.append({"asset_id":item.data(USER), "annotation_revision_id":None, "split":"unassigned"})
            self._change()

    def _remove(self):
        item = self._selected_item()
        if item:
            self._items.remove(item)
            self._offset = min(self._offset, max(0, ((len(self._items)-1)//PAGE)*PAGE))
            self._clear_pin()
            self._change()

    def _manual_split(self):
        item = self._selected_item()
        if item:
            item["split"] = self.split.currentData()
            self._change()

    def _item_move(self, delta):
        self._offset = max(0, self._offset + delta)
        self._render_items()
        self._sync()

    def _clear_pin(self):
        self._pin_asset = ""
        self.pin_info.setText("Выберите изображение для закрепления ревизии")
        self._fill(self.sets, [], "", "Выберите набор")
        self._fill(self.revisions, [], "", "Выберите ревизию")
        self._sync()

    def _load_sets(self):
        item = self._selected_item()
        if not item:
            return
        pid, aid = self._pid, item["asset_id"]
        def done(rows):
            self._pin_asset = aid
            self.pin_info.setText("Разметка изображения " + aid)
            self._fill(self.sets, [(r["name"],r["id"]) for r in rows], "", "Выберите набор")
            self._fill(self.revisions, [("null — без разметки","__null__")], "", "Выберите ревизию")
        self._run(lambda c, e: annotations.list_sets(c, pid, aid), done)

    def _set_changed(self, *_):
        sid = self.sets.currentData()
        if not sid:
            self._fill(self.revisions, [("null — без разметки","__null__")], "", "Выберите ревизию")
            self._sync()
            return
        self._fill(self.revisions, [], "", "Выберите ревизию")
        def done(rows):
            options = [("null — без разметки","__null__")]
            options += [(f'Ревизия {r["revision_no"]} · {r["image_label_count"]} labels / {r["object_count"]} objects', r["id"]) for r in rows]
            self._fill(self.revisions, options, "", "Выберите ревизию")
        self._run(lambda c, e: annotations.list_revisions(c, sid), done)

    def _apply_pin(self):
        value = self.revisions.currentData()
        item = next((r for r in self._items if r["asset_id"] == self._pin_asset), None)
        if value and item:
            item["annotation_revision_id"] = None if value == "__null__" else value
            self._clear_pin()
            self._change()

    def _save(self):
        version, items = self._version, deepcopy(self._items)
        self._mutate(lambda c: api.save_items(c, version, items), version["dataset_id"], version["id"])

    def _auto(self):
        version, ratios, seed = self._version, [r.value() for r in self.ratios], self.seed.text()
        self._mutate(lambda c: api.auto_split(c, version, *ratios, seed), version["dataset_id"], version["id"])

    def _policy_changed(self, *_):
        self._report = None
        self._render_report()
        self._sync()

    def _validate(self):
        version, allow = self._version, self.allow.isChecked()
        def done(result):
            if (result["version_id"], result["revision"], result["allow_unannotated"]) != (version["id"], version["revision"], allow):
                self._refresh = True
                self._report = None
                self.status.setText("Устаревший отчёт")
            else:
                self._report = result
            self._render_report()
        self._run(lambda c, e: api.validate(c, version, allow), done)

    def _publish(self):
        if self._ask("Опубликовать неизменяемую версию?"):
            self._pending = {"expected_revision":self._version["revision"],
                             "allow_unannotated":self.allow.isChecked(), "operation_id":str(uuid4())}
            self._reconcile(True)

    def _reconcile(self, retry):
        command, vid = dict(self._pending), self._version["id"]
        pid, include = self._pid, self.archived.isChecked()
        def work(client, cancel):
            v = api.publish(client, vid, command) if retry else api.get_version(client, vid)
            if (v.get("publication") or {}).get("operation_id") == command["operation_id"]:
                return ("confirmed", api.snapshot(client, pid, v["dataset_id"], include, vid, cancel))
            if v["state"] == "draft" and v["revision"] == command["expected_revision"]:
                return ("pending", None)
            return ("different", api.snapshot(client, pid, v["dataset_id"], include, vid, cancel))
        def done(result):
            state, snapshot = result
            if snapshot:
                self._pending = None
                self._apply_snapshot(snapshot)
            self.status.setText({"confirmed":"Публикация подтверждена", "pending":"Не подтверждено; повторите ту же операцию",
                                 "different":"Состояние изменено другой операцией"}[state])
        self._run(work, done, mutation=retry)

    def _abandon(self):
        if self._ask("Отменить намерение? Серверная публикация не отменяется."):
            pid, did, vid, include = self._pid, self._dataset["id"], self._version["id"], self.archived.isChecked()
            def done(snapshot):
                self._pending = None
                self._apply_snapshot(snapshot)
            self._run(lambda c,e: api.snapshot(c,pid,did,include,vid,e), done)

    @staticmethod
    def _table(table, rows):
        with QSignalBlocker(table):
            table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, cell in enumerate(row):
                    table.setItem(i, j, QTableWidgetItem(str(cell)))

    def _render_items(self):
        names = {r["asset"]["id"]:r.get("display_name") or r["asset"]["original_filename"]
                 for r in (self._gallery or {}).get("items", [])}
        self._table(self.items, [(names.get(r["asset_id"],r["asset_id"]), r["annotation_revision_id"] or "null — без разметки", r["split"])
                                for r in self._items[self._offset:self._offset+PAGE]])
        self.item_count.setText(f"Состав: {len(self._items)}" + (" · не сохранён" if self._dirty else ""))

    def _render_report(self):
        self.issues.clear()
        report = self._report
        self.validation.clear()
        if not report:
            return
        state = "Проверка пройдена" if report["valid"] else "Есть блокирующие ошибки"
        splits, counts = report["split_counts"], report["annotation_counts"]
        self.validation.setText(f"{state} · Train {splits['train']} · Val {splits['val']} · Test {splits['test']} "
                                f"· Без ревизии {counts['unstarted']} · Размечено {counts['annotated']} · Пустых {counts['empty']}")
        descriptions = {
            "UNANNOTATED_IMAGE": "Нет закреплённой ревизии",
            "UNASSIGNED_SPLIT": "Снимок не распределён по выборкам",
            "EMPTY_SPLIT": "Пустая выборка",
            "NO_CLASSES": "В закреплённых ревизиях нет классов",
            "NO_OBJECTS": "В закреплённых ревизиях нет рамок",
        }
        names = {r["asset"]["id"]:r.get("display_name") or r["asset"]["original_filename"]
                 for r in (self._gallery or {}).get("items", [])}
        for issue in report["issues"]:
            code = issue["code"]
            aid = issue.get("asset_id")
            level = "Ошибка" if issue["severity"] == "error" else "Предупреждение"
            data = (level, descriptions.get(code,code), names.get(aid,aid), issue.get("class_id"), issue.get("split"))
            item = QListWidgetItem(" · ".join(str(v) for v in data if v))
            item.setToolTip(code + (" · " + aid if aid else ""))
            self.issues.addItem(item)

    def _render_stats(self):
        summary = self._stats
        self.stats_label.setText(f'Сохранённая версия rev {summary["revision"]}; несохранённые изменения не учитываются' if summary else "")
        totals, classes = [], []
        if summary:
            names = {c["id"]:c["name"]+" ("+c["code"]+")" for c in self._version["classes_snapshot"]}
            for key in ("Всего", *api.SPLITS):
                row = summary["totals"] if key == "Всего" else summary["splits"][key]
                totals.append([key]+[row[k] for k in ("images","unstarted","empty","annotated","image_labels","bboxes","original_bytes")])
            for cls in summary["classes"]:
                for key in ("Всего", *api.SPLITS):
                    row = cls if key == "Всего" else cls["splits"][key]
                    classes.append([names.get(cls["class_id"],cls["class_id"]),key,row["images"],row["image_labels"],row["bboxes"]])
        self._table(self.totals, totals)
        self._table(self.classes, classes)

    def _render(self):
        d, v = self._dataset, self._version
        self._fill(self.dataset, [(r["name"]+(" (архив)" if r["deleted_at"] else ""),r["id"]) for r in self._datasets],
                   d["id"] if d else "", "Выберите датасет")
        self._fill(self.version, [(f'v{r["version_no"]} · {r["state"]} · rev {r["revision"]}',r["id"]) for r in self._versions],
                   v["id"] if v else "", "Нет версии")
        self.name.setText(d["name"] if d else "")
        self.description.setText((d["description"] or "") if d else "")
        spec = (v or {}).get("split_provenance")
        self.info.setText((f'Датасет rev {d["revision"]}' + (" · архив" if d["deleted_at"] else "") if d else "") +
                          (f' | Версия {v["version_no"]} · {v["state"]} · rev {v["revision"]}' if v else "") +
                          (f' | SHA-256: {v["publication"]["content_sha256"]}' if v and v.get("publication") else "") +
                          (f' | Train {spec["train"]}% · Val {spec["val"]}% · Test {spec["test"]}%' if spec else ""))
        if not self._gallery:
            self._apply_gallery((None, {}))
        self._clear_pin()
        self._render_items()
        self._render_report()
        self._render_stats()

    def _sync(self):
        ready = self._connected and not self._busy
        free = ready and not self._pending
        clean = free and not self._dirty and not self._refresh
        d, v = self._dataset, self._version
        editable = free and not self._refresh and bool(d and not d["deleted_at"] and v and v["state"] == "draft")
        catalog = clean and bool(self._pid)
        active = catalog and bool(d and not d["deleted_at"])
        for widget in (self.project,):
            widget.setEnabled(free)
        for widget in (self.archived,self.dataset,self.refresh_btn):
            widget.setEnabled(free and bool(self._pid))
        self.version.setEnabled(free and bool(d))
        for widget in (self.name,self.description,self.create_btn):
            widget.setEnabled(catalog)
        for widget in (self.edit_btn,self.archive_btn):
            widget.setEnabled(active)
        self.draft_btn.setEnabled(active and not any(r["state"]=="draft" for r in self._versions))
        for widget in (self.search,self.search_btn,self.gallery):
            widget.setEnabled(editable)
        g = self._gallery or {"offset":0,"total":0}
        self.gallery_prev.setEnabled(editable and g["offset"]>0)
        self.gallery_next.setEnabled(editable and g["offset"]+PAGE<g["total"])
        current = self.gallery.currentItem()
        self.add_picked.setText(f"Добавить выбранные ({len(self._picked)})")
        self.add_picked.setEnabled(editable and bool(self._picked))
        self.clear_picked.setEnabled(editable and bool(self._picked))
        self.add_all.setEnabled(editable)
        self.pin_many.setEnabled(editable and any(not i["annotation_revision_id"] for i in self._items))
        self.add_btn.setEnabled(editable and current is not None and not any(r["asset_id"]==current.data(USER) for r in self._items))
        self.item_prev.setEnabled(ready and self._offset>0)
        self.item_next.setEnabled(ready and self._offset+PAGE<len(self._items))
        selected = editable and self._selected_item() is not None
        for widget in (self.split,self.split_btn,self.remove_btn,self.pin_btn):
            widget.setEnabled(selected)
        for widget in (self.sets,self.revisions,self.cancel_pin):
            widget.setEnabled(editable and bool(self._pin_asset))
        self.apply_pin.setEnabled(editable and bool(self._pin_asset and self.revisions.currentData()))
        self.save_btn.setEnabled(editable and self._dirty)
        for widget in (*self.ratios,self.seed,self.auto_btn,self.allow,self.validate_btn):
            widget.setEnabled(editable and clean)
        self.publish_btn.setEnabled(editable and clean and bool(self._report and self._report["valid"]))
        for widget in (self.reconcile_btn,self.retry_btn,self.abandon_btn):
            widget.setEnabled(ready and self._pending is not None)
        self.cancel_read.setEnabled(self._busy and self._cancel is not None and not self._cancel.is_set())
        missing = sum(not row["annotation_revision_id"] for row in self._items)
        target, hint = None, ""
        if editable:
            if not self._items and not self._dirty:
                target = self.add_picked if self._picked else self.add_all
                hint = "Добавьте снимки из галереи проекта."
            elif missing < len(self._items) and missing and self.allow.isChecked() and not self._dirty:
                target = self.auto_btn if any(row["split"] == "unassigned" for row in self._items) else self.validate_btn
                hint = f"Без ревизий {missing}. Для частичного экспорта разрешите пропуск и в YOLO."
                if self._report and self._report["valid"]:
                    target = self.publish_btn
            elif missing and not self._dirty:
                target, hint = self.pin_many, f"Без ревизий {missing} из {len(self._items)}. Закрепите разметку."
            elif self._dirty:
                target, hint = self.save_btn, "Сохраните изменения состава."
                if missing == len(self._items) and missing:
                    target, hint = self.pin_many, "Для YOLO закрепите разметку перед сохранением."
            elif any(row["split"] == "unassigned" for row in self._items):
                target, hint = self.auto_btn, "На вкладке Split распределите снимки."
            elif not self._report:
                target, hint = self.validate_btn, "На вкладке Split нажмите «Валидировать»."
            elif self._report["valid"]:
                target, hint = self.publish_btn, "Можно опубликовать версию или экспортировать черновик."
        elif active and not v:
            target, hint = self.draft_btn, "Создайте черновик."
        elif catalog and not d and not self._datasets:
            target, hint = self.create_btn, "Введите имя и создайте датасет."
        self.next_action.setText(hint)
        self.series_name.setEnabled(editable)
        for button in (self.add_picked, self.add_all, self.pin_many, self.save_btn, self.auto_btn,
                       self.validate_btn, self.publish_btn, self.draft_btn, self.create_btn):
            suggest(button, button is target)
