"""Domain / Project / Class editor for the independent PySide6 HTTP client.

The view never owns an HTTP connection or storage adapter. Operations are
delegated to the MainWindow QThread controller through the requested signal.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QColorDialog, QDialog, QDialogButtonBox, QFormLayout,
    QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QTabBar,
    QTextEdit, QVBoxLayout, QWidget,
)

from frontend_2.app.api.client import ApiClient

SECTIONS = ("domains", "projects", "classes")
TITLES = ("Предметные области", "Проекты", "Классы")
KINDS = {"image": "Изображение", "object": "Объект", "both": "Оба"}
PAGE_SIZE = 20
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
_CODE = re.compile(r"[A-Za-z0-9_-]+\Z")
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}\Z")


class CatalogForm(QDialog):
    """Validate locally without weakening the backend's authoritative rules."""

    def __init__(self, section: str, domains: list[dict[str, Any]],
                 current: dict[str, Any] | None = None, parent=None):
        super().__init__(parent)
        self.section = section
        self.current = current
        self.setWindowTitle(("Изменить" if current else "Создать") + " · " +
                            TITLES[SECTIONS.index(section)])
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(12)
        self.name = QLineEdit(current["name"] if current else "")
        self.name.setObjectName("catalogFormName")
        self.name.setMaxLength(200)
        form.addRow("Название", self.name)

        self.slug: QLineEdit | None = None
        self.description: QTextEdit | None = None
        self.domain: QComboBox | None = None
        self.code: QLineEdit | None = None
        self.kind: QComboBox | None = None
        self.color: QLineEdit | None = None

        if section != "classes":
            self.slug = QLineEdit(current["slug"] if current else "")
            self.slug.setObjectName("catalogFormSlug")
            self.slug.setMaxLength(200)
            form.addRow("Slug", self.slug)
            self.description = QTextEdit(current.get("description") or "" if current else "")
            self.description.setObjectName("catalogFormDescription")
            self.description.setFixedHeight(92)
            form.addRow("Описание", self.description)
            self.domain = QComboBox()
            self.domain.setObjectName("catalogFormDomain")
            self.domain.addItem("Без привязки", "")
            field = "parent_id" if section == "domains" else "domain_id"
            for item in domains:
                if section == "domains" and current and item["id"] == current["id"]:
                    continue
                self.domain.addItem(item["name"] + " (" + item["slug"] + ")", item["id"])
            if current and current.get(field):
                idx = self.domain.findData(current[field])
                if idx >= 0:
                    self.domain.setCurrentIndex(idx)
                else:
                    self.domain.addItem("Отсутствующая область (сохранить нельзя)", current[field])
                    self.domain.setCurrentIndex(self.domain.count() - 1)
            form.addRow("Родительская область" if section == "domains" else "Предметная область", self.domain)
        else:
            self.code = QLineEdit(current["code"] if current else "")
            self.code.setObjectName("catalogFormCode")
            self.code.setMaxLength(100)
            form.addRow("Код класса", self.code)
            self.kind = QComboBox()
            self.kind.setObjectName("catalogFormKind")
            for value, label in KINDS.items():
                self.kind.addItem(label, value)
            if current:
                self.kind.setCurrentIndex(self.kind.findData(current["kind"]))
            form.addRow("Тип", self.kind)
            self.color = QLineEdit(current["color_hex"] if current else "#3366CC")
            self.color.setObjectName("catalogFormColor")
            color_row = QWidget()
            color_layout = QHBoxLayout(color_row)
            color_layout.setContentsMargins(0, 0, 0, 0)
            color_layout.addWidget(self.color, 1)
            pick = QPushButton("Выбрать")
            pick.clicked.connect(self._pick_color)
            color_layout.addWidget(pick)
            form.addRow("Цвет (#RRGGBB)", color_row)
        layout.addLayout(form)
        self.error = QLabel()
        self.error.setObjectName("errorText")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                        QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("Сохранить")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def _pick_color(self) -> None:
        assert self.color is not None
        selected = QColorDialog.getColor(QColor(self.color.text()), self, "Цвет класса")
        if selected.isValid():
            self.color.setText(selected.name().upper())

    def values(self) -> dict[str, Any]:
        name = self.name.text().strip()
        if not name or len(name) > 200:
            raise ValueError("Введите название длиной 1–200 символов")
        if self.section == "classes":
            assert self.code and self.kind and self.color
            code = self.code.text().strip()
            color = self.color.text().strip().upper()
            if not _CODE.fullmatch(code):
                raise ValueError("Код: только латинские буквы, цифры, '-' и '_'")
            if not _COLOR.fullmatch(color):
                raise ValueError("Цвет должен соответствовать формату #RRGGBB")
            return {"name": name, "code": code, "kind": self.kind.currentData(),
                    "color_hex": color}
        assert self.slug and self.description and self.domain
        slug = self.slug.text().strip().lower()
        if len(slug) > 200 or not _SLUG.fullmatch(slug):
            raise ValueError("Slug: строчные латинские слова и числа через дефис")
        description = self.description.toPlainText().strip()
        if len(description) > 2000:
            raise ValueError("Описание не должно превышать 2000 символов")
        return {"name": name, "slug": slug, "description": description or None,
                ("parent_id" if self.section == "domains" else "domain_id"):
                    self.domain.currentData() or None}

    def accept(self) -> None:
        try:
            self.values()
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        super().accept()


class CatalogPage(QScrollArea):
    """View with asynchronous data loading, server pagination and confirmed edits."""

    # (operation(ApiClient), success_callback(result), error_callback(message))
    requested = Signal(object, object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._connected = False
        self._busy = False
        self._offset = 0
        self._records: list[dict[str, Any]] = []
        self._total = 0
        self._domains: list[dict[str, Any]] = []
        self._projects: list[dict[str, Any]] = []
        self._pending_notice = ""
        self._build()
        self.reset()

    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("contentRoot")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 26, 28, 26)
        layout.setSpacing(15)
        eyebrow = QLabel("ПРЕДМЕТНЫЙ КАТАЛОГ · ЭТАП 2.6")
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)
        title = QLabel("Управление каталогом")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        hint = QLabel("Domain, Project и Class через единый REST API. Активный провайдер определяется сервером.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(hint)
        self.tabs = QTabBar()
        self.tabs.setObjectName("catalogTabs")
        self.tabs.setExpanding(False)
        for label in TITLES:
            self.tabs.addTab(label)
        self.tabs.currentChanged.connect(self._change_section)
        layout.addWidget(self.tabs)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("catalogSearch")
        self.search.setPlaceholderText("Поиск по названию, slug или коду")
        self.search.returnPressed.connect(self.apply_search)
        filters.addWidget(self.search, 1)
        self.search_btn = QPushButton("Найти")
        self.search_btn.clicked.connect(self.apply_search)
        filters.addWidget(self.search_btn)
        self.relation_filter = QComboBox()
        self.relation_filter.setObjectName("catalogRelation")
        self.relation_filter.currentIndexChanged.connect(self._change_filter)
        filters.addWidget(self.relation_filter, 1)
        self.inactive = QCheckBox("Показывать архивные")
        self.inactive.setObjectName("catalogInactive")
        self.inactive.toggled.connect(self._change_filter)
        filters.addWidget(self.inactive)
        self.sort = QComboBox()
        self.sort.setObjectName("catalogSort")
        self.sort.currentIndexChanged.connect(self._change_sort)
        filters.addWidget(self.sort)
        layout.addLayout(filters)
        actions = QHBoxLayout()
        self.refresh_btn = QPushButton("Обновить")
        self.refresh_btn.setObjectName("catalogRefresh")
        self.refresh_btn.clicked.connect(self.refresh)
        actions.addWidget(self.refresh_btn)
        actions.addStretch()
        self.create_btn = QPushButton("Создать")
        self.create_btn.setObjectName("primary")
        self.create_btn.clicked.connect(self.create_record)
        actions.addWidget(self.create_btn)
        self.edit_btn = QPushButton("Изменить")
        self.edit_btn.clicked.connect(self.edit_record)
        actions.addWidget(self.edit_btn)
        self.classes_btn = QPushButton("Классы проекта")
        self.classes_btn.setObjectName("catalogOpenClasses")
        self.classes_btn.clicked.connect(self._open_selected_classes)
        actions.addWidget(self.classes_btn)
        self.delete_btn = QPushButton("Удалить")
        self.delete_btn.clicked.connect(self.delete_record)
        actions.addWidget(self.delete_btn)
        layout.addLayout(actions)
        self.message = QLabel()
        self.message.setObjectName("errorText")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.table = QTableWidget(0, 5)
        self.table.setObjectName("catalogTable")
        self.table.setHorizontalHeaderLabels(["Название", "Slug / код", "Связь / тип", "Ревизия", "Состояние"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit_record())
        layout.addWidget(self.table)
        footer = QHBoxLayout()
        self.counter = QLabel("Всего: 0")
        footer.addWidget(self.counter)
        footer.addStretch()
        self.previous = QPushButton("← Назад")
        self.previous.clicked.connect(lambda: self._goto(max(0, self._offset - PAGE_SIZE)))
        footer.addWidget(self.previous)
        self.page_label = QLabel("1 / 1")
        footer.addWidget(self.page_label)
        self.next = QPushButton("Далее →")
        self.next.clicked.connect(lambda: self._goto(self._offset + PAGE_SIZE))
        footer.addWidget(self.next)
        layout.addLayout(footer)
        layout.addStretch()
        self.setWidget(root)
        self._sync_filters()

    def _section(self) -> str:
        return SECTIONS[self.tabs.currentIndex()]

    def _selected(self) -> dict[str, Any] | None:
        if not self.table.selectionModel().hasSelection():
            return None
        row = self.table.currentRow()
        return self._records[row] if 0 <= row < len(self._records) else None

    def _set_busy(self, active: bool) -> None:
        self._busy = active
        self.tabs.setEnabled(self._connected and not active)
        for widget in (self.search, self.search_btn, self.refresh_btn,
                       self.relation_filter, self.sort, self.inactive,
                       self.previous, self.next):
            widget.setEnabled(self._connected and not active)
        self._update_buttons()

    def _update_buttons(self) -> None:
        record = self._selected()
        editable = self._connected and not self._busy and record is not None
        if record and self._section() == "classes" and not record.get("is_active", True):
            editable = False
        self.create_btn.setEnabled(self._connected and not self._busy and
                                   (self._section() != "classes" or bool(self.relation_filter.currentData())))
        self.edit_btn.setEnabled(editable)
        self.classes_btn.setVisible(self._section() == "projects")
        self.classes_btn.setEnabled(editable and self._section() == "projects")
        self.delete_btn.setEnabled(editable)
        self.delete_btn.setText("Архивировать" if self._section() == "classes" else "Удалить")
        if not self._busy:
            self.previous.setEnabled(self._connected and self._offset > 0)
            self.next.setEnabled(self._connected and self._offset + PAGE_SIZE < self._total)

    def _sync_filters(self) -> None:
        section = self._section()
        self.relation_filter.blockSignals(True)
        self.relation_filter.clear()
        if section == "classes":
            self.relation_filter.addItem("Выберите проект", "")
            for project in self._projects:
                self.relation_filter.addItem(project["name"], project["id"])
        elif section == "projects":
            self.relation_filter.addItem("Все области", "")
            for domain in self._domains:
                self.relation_filter.addItem(domain["name"], domain["id"])
        self.relation_filter.setVisible(section != "domains")
        self.relation_filter.blockSignals(False)
        self.inactive.setVisible(section == "classes")
        self.sort.blockSignals(True)
        self.sort.clear()
        if section == "classes":
            self.sort.addItem("Код: А–Я", "code")
            self.sort.addItem("Код: Я–А", "-code")
            self.sort.addItem("Название", "name")
        else:
            self.sort.addItem("Название: А–Я", "name")
            self.sort.addItem("Название: Я–А", "-name")
            self.sort.addItem("Новые", "-created_at")
            self.sort.addItem("Старые", "created_at")
        self.sort.blockSignals(False)
        self._update_buttons()

    def reset(self) -> None:
        self._connected = False
        self._pending_notice = ""
        self._offset = 0
        self._records = []
        self._total = 0
        self._domains = []
        self._projects = []
        self.message.setText("Подключитесь к backend, чтобы открыть каталог.")
        self.table.setRowCount(0)
        self.counter.setText("Всего: 0")
        self.page_label.setText("1 / 1")
        self._sync_filters()
        self._set_busy(False)

    def set_connected(self, connected: bool) -> None:
        if not connected:
            self.reset()
        else:
            self._connected = True
            self.message.clear()
            self._set_busy(False)
            self.refresh()

    def _change_section(self, _index: int) -> None:
        self._offset = 0
        self.search.clear()
        self._sync_filters()
        if self._connected:
            self.refresh()

    def _change_filter(self, *_: Any) -> None:
        self._offset = 0
        if self._connected:
            self.refresh()

    def _change_sort(self, *_: Any) -> None:
        self._offset = 0
        if self._connected:
            self.refresh()

    def apply_search(self) -> None:
        self._offset = 0
        self.refresh()

    def _goto(self, offset: int) -> None:
        self._offset = offset
        self.refresh()

    def _open_selected_classes(self) -> None:
        selected = self._selected()
        if selected and self._section() == "projects":
            self.open_project_classes(selected["id"])

    def open_project_classes(self, project_id: str) -> None:
        if self._busy:
            return
        self.tabs.blockSignals(True)
        self.tabs.setCurrentIndex(2)
        self.tabs.blockSignals(False)
        self._offset = 0
        self.search.clear()
        self._sync_filters()
        index = self.relation_filter.findData(project_id)
        if index >= 0:
            self.relation_filter.blockSignals(True)
            self.relation_filter.setCurrentIndex(index)
            self.relation_filter.blockSignals(False)
        self.refresh()

    def refresh(self) -> None:
        if not self._connected or self._busy:
            return
        section = self._section()
        q = self.search.text().strip()
        offset = self._offset
        sort = self.sort.currentData() or ("code" if section == "classes" else "name")
        related_id = self.relation_filter.currentData() or ""
        inactive = self.inactive.isChecked()
        self.message.setText("Загрузка…")
        self._set_busy(True)

        def request(client: ApiClient) -> dict[str, Any]:
            domains = client.all_domains()
            projects = client.all_projects()
            if section == "classes":
                page = (client.list_classes(related_id, limit=PAGE_SIZE, offset=offset, q=q,
                                            sort=sort, include_inactive=inactive)
                        if related_id else {"items": [], "total": 0, "offset": 0, "limit": PAGE_SIZE})
            elif section == "projects":
                page = client.list_projects(limit=PAGE_SIZE, offset=offset, q=q,
                                            sort=sort, domain_id=related_id)
            else:
                page = client.list_domains(limit=PAGE_SIZE, offset=offset, q=q, sort=sort)
            return {"page": page, "domains": domains, "projects": projects}

        def succeeded(data: dict[str, Any]) -> None:
            self._set_busy(False)
            self._domains = data["domains"]
            self._projects = data["projects"]
            # Preserve the exact selected filters across lookup refresh.
            chosen = self.relation_filter.currentData()
            previous_sort = self.sort.currentData()
            self._sync_filters()
            sort_index = self.sort.findData(previous_sort)
            if sort_index >= 0:
                self.sort.blockSignals(True)
                self.sort.setCurrentIndex(sort_index)
                self.sort.blockSignals(False)
            index = self.relation_filter.findData(chosen)
            if index >= 0:
                self.relation_filter.blockSignals(True)
                self.relation_filter.setCurrentIndex(index)
                self.relation_filter.blockSignals(False)
            page = data["page"]
            self._records = page["items"]
            self._total = page["total"]
            self.table.setRowCount(len(self._records))
            for row, record in enumerate(self._records):
                related = (KINDS.get(record.get("kind", ""), "") + " · " + record.get("color_hex", "")
                           if section == "classes" else
                           next((domain["name"] for domain in self._domains if domain["id"] ==
                                 record.get("domain_id" if section == "projects" else "parent_id")), "—"))
                cells = [
                    record["name"],
                    record.get("code", record.get("slug", "")),
                    related,
                    str(record["revision"]),
                    ("Активен" if record["is_active"] else "Архив")
                    if section == "classes" else "Активен",
                ]
                for col, value in enumerate(cells):
                    cell = QTableWidgetItem(value)
                    cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.table.setItem(row, col, cell)
            self.table.clearSelection()
            self.counter.setText(f"Всего: {self._total}")
            self.page_label.setText(
                f"{self._offset // PAGE_SIZE + 1} / {max(1, (self._total + PAGE_SIZE - 1) // PAGE_SIZE)}"
            )
            status = (
                "Выберите проект, чтобы просмотреть классы." if section == "classes" and not related_id
                else "Записи не найдены." if not self._records else ""
            )
            self.message.setText(self._pending_notice or status)
            self._pending_notice = ""
            self._update_buttons()

        def failed(message: str) -> None:
            self._set_busy(False)
            self.message.setText(message)
            self.table.setRowCount(0)
            self._records = []
            self._total = 0
            self._pending_notice = ""
            self._update_buttons()

        self.requested.emit(request, succeeded, failed)

    def _submit(self, operation: Callable[[ApiClient], dict[str, Any]], success: str) -> None:
        self._set_busy(True)
        self.message.setText("Сохранение…")

        def succeeded(_result: dict[str, Any]) -> None:
            self._set_busy(False)
            self._offset = 0
            self._pending_notice = success
            self.refresh()

        def failed(message: str) -> None:
            self._set_busy(False)
            self.message.setText(message)
            self._update_buttons()

        self.requested.emit(operation, succeeded, failed)

    def create_record(self) -> None:
        if not self._connected or self._busy:
            return
        section = self._section()
        project_id = self.relation_filter.currentData() if section == "classes" else ""
        if section == "classes" and not project_id:
            self.message.setText("Сначала выберите проект.")
            return
        dialog = CatalogForm(section, self._domains, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        def operation(client: ApiClient) -> dict[str, Any]:
            if section == "domains":
                return client.create_domain(values)
            if section == "projects":
                return client.create_project(values)
            return client.create_class(project_id, values)

        self._submit(operation, "Запись создана.")

    def edit_record(self) -> None:
        current = self._selected()
        if not current or self._busy or (self._section() == "classes" and not current.get("is_active", True)):
            return
        section = self._section()
        dialog = CatalogForm(section, self._domains, current, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        identifier, revision = current["id"], current["revision"]
        def operation(client: ApiClient) -> dict[str, Any]:
            if section == "domains":
                return client.patch_domain(identifier, values, revision)
            if section == "projects":
                return client.patch_project(identifier, values, revision)
            return client.patch_class(identifier, values, revision)

        self._submit(operation, "Изменения сохранены.")

    def delete_record(self) -> None:
        current = self._selected()
        if not current or self._busy or (self._section() == "classes" and not current.get("is_active", True)):
            return
        section = self._section()
        explanation = (
            "Класс будет архивирован." if section == "classes" else
            "Проект будет логически удалён и скрыт из активного списка." if section == "projects" else
            "Предметная область будет удалена, если у неё нет дочерних областей и проектов."
        )
        reply = QMessageBox.question(
            self, "Подтверждение", f"{explanation}\n\n{current['name']}\nПродолжить?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        identifier, revision = current["id"], current["revision"]
        def operation(client: ApiClient) -> dict[str, Any]:
            if section == "domains":
                return client.delete_domain(identifier, revision)
            if section == "projects":
                return client.delete_project(identifier, revision)
            return client.archive_class(identifier, revision)

        self._submit(operation, "Операция завершена.")
