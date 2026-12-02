"""Stage 3-G independent PySide6 Asset gallery.

Qt widgets never call HTTP in the GUI thread. MainWindow owns the QThread
controller. Grid images are WebP previews; the viewer loads full-resolution PNG.
Original files are downloaded
through a SHA-verified streaming API operation.
"""
from __future__ import annotations

from pathlib import Path
from datetime import date
from typing import Any

from PySide6.QtCore import Qt, QSize, Signal, QSignalBlocker
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QGraphicsScene, QGraphicsView,
    QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout, QWidget, QPlainTextEdit,
)

from frontend_2.app.api import assets as api
from frontend_2.app.api.transfer import TransferControl

PAGE_SIZE = 20
IMAGE_FILTER = "Изображения (*.png *.jpg *.jpeg *.tif *.tiff *.webp)"


class ZoomView(QGraphicsView):
    """Fit, scroll-to-zoom, left-drag pan, middle-click/double-click reset."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHints(self.renderHints())
        self.setBackgroundBrush(Qt.GlobalColor.darkGray)
        self._factor = 1.0
        self._image = None

    def show_image(self, pixmap: QPixmap) -> None:
        # Keep one scene-owned item; never retain a wrapper to an item
        # destroyed by QGraphicsScene.clear().
        if self._image is None:
            self._image = self._scene.addPixmap(pixmap)
        else:
            self._image.setPixmap(pixmap)
        self._scene.setSceneRect(self._image.boundingRect())
        self.reset_zoom()

    def reset_zoom(self) -> None:
        self.resetTransform()
        self._factor = 1.0
        if self._image is not None:
            self.fitInView(self._image, Qt.AspectRatioMode.KeepAspectRatio)

    def wheelEvent(self, event) -> None:
        new_factor = self._factor * (1.25 if event.angleDelta().y() > 0 else 0.8)
        if 0.2 <= new_factor <= 8:
            ratio = new_factor / self._factor
            self.scale(ratio, ratio)
            self._factor = new_factor
        event.accept()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.MiddleButton:
            self.reset_zoom()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        self.reset_zoom()
        event.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._factor == 1.0 and self._image is not None:
            self.fitInView(self._image, Qt.AspectRatioMode.KeepAspectRatio)


class ImageDialog(QDialog):
    download_requested = Signal()
    cancel_requested = Signal()
    attach_requested = Signal(str)
    detach_requested = Signal(str)
    integrity_requested = Signal()
    save_metadata_requested = Signal(object, int)
    reload_metadata_requested = Signal()

    def __init__(self, asset: dict, preview: bytes, parent=None):
        super().__init__(parent)
        self.setWindowTitle(asset["original_filename"])
        self.resize(900, 680)
        layout = QVBoxLayout(self)
        info = QLabel(
            f"{asset['original_filename']}  ·  "
            f"{asset['width']} × {asset['height']}  ·  "
            f"{asset['bit_depth']} бит  ·  {asset['mime_type']}"
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        self.display_status = QLabel("Миниатюра — загрузка полного разрешения…")
        self.display_status.setObjectName("muted")
        layout.addWidget(self.display_status)
        self.view = ZoomView()
        if preview:
            image = QImage.fromData(preview, "WEBP")
            if not image.isNull():
                self.view.show_image(QPixmap.fromImage(image))
            else:
                self.display_status.setText("Миниатюра повреждена; загрузка полного разрешения…")
        else:
            self.display_status.setText("Загрузка полного разрешения…")
        layout.addWidget(self.view, 1)
        toolbar = QHBoxLayout()
        reset = QPushButton("Сбросить масштаб")
        reset.clicked.connect(self.view.reset_zoom)
        toolbar.addWidget(reset)
        toolbar.addStretch()
        download = QPushButton("Скачать оригинал")
        download.setObjectName("primary")
        download.clicked.connect(self.download_requested.emit)
        self.download_button = download
        toolbar.addWidget(download)
        self.cancel_download_button = QPushButton("Отменить скачивание")
        self.cancel_download_button.setEnabled(False)
        self.cancel_download_button.clicked.connect(self.cancel_requested.emit)
        toolbar.addWidget(self.cancel_download_button)
        close = QPushButton("Закрыть")
        close.clicked.connect(self.accept)
        toolbar.addWidget(close)
        layout.addLayout(toolbar)
        self.download_status = QLabel("")
        self.download_status.setWordWrap(True)
        layout.addWidget(self.download_status)
        membership = QHBoxLayout()
        self.membership_status = QLabel("Загрузка принадлежностей…")
        self.membership_status.setWordWrap(True)
        layout.addWidget(self.membership_status)
        self.available_projects = QComboBox()
        self.available_projects.setObjectName("assetAttachProject")
        self.linked_projects = QComboBox()
        self.linked_projects.setObjectName("assetDetachProject")
        self.attach_button = QPushButton("Привязать изображение")
        self.detach_button = QPushButton("Отвязать от проекта")
        self.integrity_button = QPushButton("Проверить целостность")
        self.attach_button.clicked.connect(lambda: self.attach_requested.emit(self.available_projects.currentData() or ""))
        self.detach_button.clicked.connect(lambda: self.detach_requested.emit(self.linked_projects.currentData() or ""))
        self.integrity_button.clicked.connect(self.integrity_requested.emit)
        for widget in (self.available_projects, self.attach_button, self.linked_projects,
                       self.detach_button, self.integrity_button):
            membership.addWidget(widget)
        layout.addLayout(membership)
        self.set_membership_busy(True)
        self.metadata_revision = None
        self.metadata_edit = QPlainTextEdit()
        self.metadata_edit.setObjectName("assetDescription")
        self.metadata_edit.setPlaceholderText("Пользовательское описание")
        self.metadata_edit.setMaximumHeight(65)
        self.metadata_status = QLabel("")
        self.metadata_status.setWordWrap(True)
        metadata_buttons = QHBoxLayout()
        self.save_metadata_button = QPushButton("Сохранить описание")
        self.reload_metadata_button = QPushButton("Обновить описание")
        self.save_metadata_button.clicked.connect(self._save_description)
        self.reload_metadata_button.clicked.connect(self.reload_metadata_requested.emit)
        metadata_buttons.addWidget(self.save_metadata_button)
        metadata_buttons.addWidget(self.reload_metadata_button)
        metadata_buttons.addWidget(self.metadata_status, 1)
        layout.addWidget(self.metadata_edit)
        layout.addLayout(metadata_buttons)
        self.set_metadata_busy(True)

    def _save_description(self):
        if self.metadata_revision is None:
            return
        value = self.metadata_edit.toPlainText()
        if len(value) > 4000:
            self.metadata_status.setText("Не более 4000 символов")
            return
        self.save_metadata_requested.emit(value or None, self.metadata_revision)

    def set_metadata_busy(self, busy: bool) -> None:
        ready = self.metadata_revision is not None
        self.metadata_edit.setEnabled(not busy and ready)
        self.save_metadata_button.setEnabled(not busy and ready)
        self.reload_metadata_button.setEnabled(not busy)

    def set_metadata(self, value: dict, notice: str = "") -> None:
        self.metadata_revision = int(value["revision"])
        self.metadata_edit.setPlainText(value["description"] or "")
        self.metadata_status.setText(notice)
        self.set_metadata_busy(False)

    def set_full_display(self, raw: bytes, width: int, height: int) -> None:
        image = QImage.fromData(raw, "PNG")
        if image.isNull() or (image.width(), image.height()) != (width, height):
            raise ValueError("Некорректное разрешение изображения")
        self.view.show_image(QPixmap.fromImage(image))
        self.display_status.setText("Полное разрешение первого кадра; оригинал не изменён")

    def set_membership_busy(self, busy: bool) -> None:
        self.available_projects.setEnabled(not busy)
        self.linked_projects.setEnabled(not busy)
        self.attach_button.setEnabled(not busy and self.available_projects.count() > 0)
        self.detach_button.setEnabled(not busy and self.linked_projects.count() > 0)
        self.integrity_button.setEnabled(not busy)

    def set_memberships(self, projects: list[dict], rows: list[dict]) -> None:
        self.available_projects.clear()
        self.linked_projects.clear()
        linked = {row["project_id"] for row in rows}
        for row in rows:
            self.linked_projects.addItem(row["project_name"], row["project_id"])
        for project in projects:
            if project["id"] not in linked:
                self.available_projects.addItem(project["name"], project["id"])
        self.membership_status.setText("Проекты: " + (", ".join(
            row["project_name"] for row in rows) or "нет"))
        self.set_membership_busy(False)

    def set_downloading(self, active: bool, text: str = "") -> None:
        self.download_button.setEnabled(not active)
        self.cancel_download_button.setEnabled(active)
        self.download_status.setText(text)


class GalleryPage(QWidget):
    requested = Signal(object, object, object)
    annotation_requested = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._connected = False
        self._class_project = None
        self._class_scope = None
        self._generation = 0
        self._offset = 0
        self._rows: dict[str, dict[str, Any]] = {}
        self._thumbs: dict[str, bytes] = {}
        self._total = 0
        self._busy = False
        self._transfer: TransferControl | None = None
        self._viewer: ImageDialog | None = None
        self._setup()

    def _setup(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(25, 23, 25, 23)
        root.setSpacing(12)
        title = QLabel("Галерея изображений")
        title.setObjectName("pageTitle")
        root.addWidget(title)
        hint = QLabel("Просмотр, поиск, загрузка и скачивание оригиналов через единый REST API")
        hint.setObjectName("muted")
        root.addWidget(hint)
        row = QHBoxLayout()
        self.project = QComboBox()
        self.project.setObjectName("galleryProject")
        self.project.addItem("Все изображения", "")
        self.project.currentIndexChanged.connect(self._filters_changed)
        row.addWidget(self.project, 2)
        self.refresh_btn = QPushButton("Обновить")
        self.refresh_btn.clicked.connect(self.refresh_projects)
        row.addWidget(self.refresh_btn)
        self.upload_btn = QPushButton("Загрузить изображения")
        self.upload_btn.setObjectName("primary")
        self.upload_btn.clicked.connect(self._choose_upload)
        row.addWidget(self.upload_btn)
        self.cancel_transfer_btn = QPushButton("Отменить передачу")
        self.cancel_transfer_btn.setObjectName("galleryCancelTransfer")
        self.cancel_transfer_btn.clicked.connect(lambda: self.cancel_active_transfer())
        row.addWidget(self.cancel_transfer_btn)
        self.annotate_btn = QPushButton("Разметить")
        self.annotate_btn.clicked.connect(self._annotate_selected)
        row.addWidget(self.annotate_btn)
        root.addLayout(row)

        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("gallerySearch")
        self.search.setPlaceholderText("Имя исходного файла / имя внутри проекта")
        self.search.setMaxLength(200)
        self.search.returnPressed.connect(self._filters_changed)
        filters.addWidget(self.search, 3)
        find = QPushButton("Найти")
        find.clicked.connect(self._filters_changed)
        filters.addWidget(find)
        self.mime = QComboBox()
        self.mime.setObjectName("galleryMime")
        for label, value in [
            ("Все форматы", ""), ("PNG", "image/png"),
            ("JPEG", "image/jpeg"), ("TIFF", "image/tiff"),
            ("WebP", "image/webp"),
        ]:
            self.mime.addItem(label, value)
        self.mime.currentIndexChanged.connect(self._filters_changed)
        filters.addWidget(self.mime)
        self.sort = QComboBox()
        self.sort.setObjectName("gallerySort")
        for label, value in [
            ("Сначала новые", "-created_at"), ("Сначала старые", "created_at"),
            ("Имя ↑", "original_filename"), ("Имя ↓", "-original_filename"),
            ("Размер ↓", "-byte_size"),
        ]:
            self.sort.addItem(label, value)
        self.sort.currentIndexChanged.connect(self._filters_changed)
        filters.addWidget(self.sort)
        root.addLayout(filters)
        dates = QHBoxLayout()
        self.date_from = QLineEdit()
        self.date_to = QLineEdit()
        for field, label in ((self.date_from, "Дата с UTC (ГГГГ-ММ-ДД)"),
                             (self.date_to, "Дата по UTC (ГГГГ-ММ-ДД)")):
            field.setPlaceholderText(label)
            field.setAccessibleName(label)
            field.returnPressed.connect(self._filters_changed)
            dates.addWidget(field)
        root.addLayout(dates)
        annotations = QHBoxLayout()
        self.annotation_filter = QComboBox()
        self.annotation_filter.setAccessibleName("Состояние разметки в галерее")
        for label, value in (("Все состояния", ""), ("Не начата", "unstarted"), ("Пустая", "empty"), ("Размечено", "annotated")):
            self.annotation_filter.addItem(label, value)
        self.annotation_filter.currentIndexChanged.connect(self._filters_changed)
        annotations.addWidget(self.annotation_filter)
        self.class_filter = QComboBox()
        self.class_filter.setAccessibleName("Класс разметки в галерее")
        self.class_filter.addItem("Все классы", "")
        self.class_filter.currentIndexChanged.connect(self._filters_changed)
        annotations.addWidget(self.class_filter, 1)
        self.reset_annotations_btn = QPushButton("Сбросить фильтры разметки")
        self.reset_annotations_btn.clicked.connect(self._reset_annotation_filters)
        annotations.addWidget(self.reset_annotations_btn)
        root.addLayout(annotations)

        self.list = QListWidget()
        self.list.setObjectName("galleryList")
        self.list.setViewMode(QListView.ViewMode.IconMode)
        self.list.setMovement(QListView.Movement.Static)
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setWordWrap(True)
        self.list.setSpacing(10)
        self.list.setIconSize(QSize(150, 110))
        self.list.setGridSize(QSize(187, 176))
        self.list.itemDoubleClicked.connect(self._open_selected)
        self.list.currentItemChanged.connect(lambda *_: self._buttons())
        root.addWidget(self.list, 1)

        pager = QHBoxLayout()
        self.status = QLabel("Не подключено")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        pager.addWidget(self.status, 1)
        self.prev_btn = QPushButton("Назад")
        self.prev_btn.clicked.connect(lambda: self._set_offset(max(0, self._offset - PAGE_SIZE)))
        pager.addWidget(self.prev_btn)
        self.page_label = QLabel("0 / 0")
        pager.addWidget(self.page_label)
        self.next_btn = QPushButton("Далее")
        self.next_btn.clicked.connect(lambda: self._set_offset(self._offset + PAGE_SIZE))
        pager.addWidget(self.next_btn)
        root.addLayout(pager)
        self._buttons()

    def _buttons(self) -> None:
        scoped = self._connected and bool(self.project.currentData()) and not self._busy
        self.annotation_filter.setEnabled(scoped)
        self.class_filter.setEnabled(scoped)
        self.reset_annotations_btn.setEnabled(scoped)
        self.annotate_btn.setEnabled(self._connected and not self._busy and bool(self.project.currentData())
                                     and self._selected_asset(self.list.currentItem()) is not None)
        self.refresh_btn.setEnabled(self._connected and not self._busy)
        self.upload_btn.setEnabled(self._connected and not self._busy and
                                   self._transfer is None and bool(self.project.currentData()))
        self.cancel_transfer_btn.setEnabled(self._connected and self._transfer is not None)
        self.prev_btn.setEnabled(self._connected and not self._busy and self._offset > 0)
        self.next_btn.setEnabled(
            self._connected and not self._busy and self._offset + PAGE_SIZE < self._total,
        )

    def set_connected(self, value: bool) -> None:
        self.reset()
        self._connected = value
        self._buttons()
        if value:
            self.refresh_projects()

    def reset(self) -> None:
        self.cancel_active_transfer(announce=False)
        if self._viewer is not None:
            self._viewer.reject()
        self._generation += 1
        self._connected = False
        self._busy = False
        self._offset = 0
        self._total = 0
        self._rows.clear()
        self._thumbs.clear()
        self._class_project = None
        self._class_scope = None
        with QSignalBlocker(self.class_filter), QSignalBlocker(self.annotation_filter):
            self.class_filter.clear()
            self.class_filter.addItem("Все классы", "")
            self.annotation_filter.setCurrentIndex(0)
        self.list.clear()
        with QSignalBlocker(self.project):
            self.project.clear()
            self.project.addItem("Все изображения", "")
        self.search.clear()
        self.date_from.clear()
        self.date_to.clear()
        self.status.setText("Не подключено")
        self.page_label.setText("0 / 0")
        self._buttons()

    def cancel_active_transfer(self, *, announce: bool = True) -> None:
        """Abort the active HTTP socket, not merely the stale Qt callback.

        An already-accepted POST can still commit; never claim server rollback.
        """
        control = self._transfer
        if control is None:
            return
        self._transfer = None
        control.cancel()
        self._busy = False
        if self._viewer is not None:
            self._viewer.set_downloading(False, "Скачивание отменено на клиенте.")
        self._buttons()
        if announce:
            self.status.setText(
                "Передача отменена на клиенте. Сервер мог сохранить файл; "
                "нажмите «Обновить» для сверки каталога."
            )

    def _reset_annotation_filters(self):
        with QSignalBlocker(self.class_filter), QSignalBlocker(self.annotation_filter):
            self.class_filter.setCurrentIndex(0)
            self.annotation_filter.setCurrentIndex(0)
        self._filters_changed()

    def _filters_changed(self, *_args) -> None:
        self._offset = 0
        self.refresh()

    def _set_offset(self, offset: int) -> None:
        if 0 <= offset < max(self._total, 1) and offset != self._offset:
            self._offset = offset
            self.refresh()

    def refresh_projects(self) -> None:
        if not self._connected:
            return
        self._generation += 1
        generation = self._generation
        self._busy = True
        self._buttons()
        self.status.setText("Получение проектов…")

        def success(payload: dict) -> None:
            if generation != self._generation or not self._connected:
                return
            previous = self.project.currentData()
            with QSignalBlocker(self.project):
                self.project.clear()
                self.project.addItem("Все изображения", "")
                for project in payload["projects"]:
                    self.project.addItem(project["name"], project["id"])
                index = self.project.findData(previous)
                self.project.setCurrentIndex(index if index >= 0 else 0)
            self._busy = False
            self._class_project = None
            self.refresh()

        self.requested.emit(
            lambda client: {"projects": client.all_projects()},
            success,
            lambda msg: self._failed(msg) if generation == self._generation else None,
        )

    def refresh(self) -> None:
        if not self._connected:
            return
        self._generation += 1
        generation = self._generation
        self._busy = True
        self._buttons()
        self.status.setText("Загрузка списка изображений…")
        project = self.project.currentData() or ""
        if project != self._class_project:
            same_scope = self._class_scope == project
            previous_class = self.class_filter.currentData() or "" if same_scope else ""
            with QSignalBlocker(self.class_filter), QSignalBlocker(self.annotation_filter):
                if not same_scope:
                    self.class_filter.clear()
                    self.class_filter.addItem("Все классы", "")
                    self.annotation_filter.setCurrentIndex(0)
            self._class_scope = project
            if project:
                def classes_loaded(rows):
                    if generation != self._generation or not self._connected:
                        return
                    self._class_project = project
                    with QSignalBlocker(self.class_filter):
                        self.class_filter.clear()
                        self.class_filter.addItem("Все классы", "")
                        for cls in rows:
                            self.class_filter.addItem(cls["name"] + ("" if cls["is_active"] else " (архив)"), cls["id"])
                        self.class_filter.setCurrentIndex(max(0, self.class_filter.findData(previous_class)))
                    self._busy = False
                    self.refresh()
                def classes_failed(msg):
                    if generation == self._generation:
                        self._class_project = None
                        self._failed(msg)
                self.requested.emit(lambda client: client.all_classes(project), classes_loaded, classes_failed)
                return
            self._class_project = project
        class_id = self.class_filter.currentData() or "" if project else ""
        state = self.annotation_filter.currentData() or "" if project else ""
        q = self.search.text().strip()
        mime = self.mime.currentData() or ""
        sort = self.sort.currentData() or "-created_at"
        offset = self._offset
        lower, upper = self.date_from.text().strip(), self.date_to.text().strip()
        try:
            if lower:
                lower = date.fromisoformat(lower).isoformat()
            if upper:
                upper = date.fromisoformat(upper).isoformat()
            if lower and upper and lower > upper:
                raise ValueError("range")
        except ValueError:
            self._failed("Укажите корректный диапазон дат ГГГГ-ММ-ДД")
            return

        def success(page: dict) -> None:
            if not self._connected or generation != self._generation:
                return
            self._busy = False
            self._total = page["total"]
            self.list.clear()
            self._rows.clear()
            self._thumbs.clear()
            ids = []
            for row in page["items"]:
                asset = row["asset"]
                aid = asset["id"]
                label = row.get("display_name") or asset["original_filename"]
                item = QListWidgetItem(
                    f"{label}\n{asset['width']}×{asset['height']} · "
                    f"{asset['bit_depth']} бит",
                )
                summary = row.get("annotation_summary")
                if summary:
                    state_text = {"unstarted": "Не начата", "empty": "Пустая", "annotated": "Размечено"}
                    item.setText(item.text() + "\n" + state_text[summary["state"]] + f" · наборов {summary['set_count']}")
                item.setData(Qt.ItemDataRole.UserRole, aid)
                item.setToolTip(
                    f"{asset['original_filename']}\n{asset['mime_type']}\n"
                    f"{asset['byte_size']} байт",
                )
                self.list.addItem(item)
                self._rows[aid] = asset
                ids.append(aid)
            self.page_label.setText(
                f"{self._offset // PAGE_SIZE + 1} / "
                f"{max(1, (self._total + PAGE_SIZE - 1) // PAGE_SIZE)}",
            )
            self.status.setText(
                f"Всего: {self._total} · Показано: {len(page['items'])}"
            )
            self._buttons()
            if ids:
                self._load_previews(ids, generation)

        self.requested.emit(
            lambda client: api.list_assets(
                client, project_id=project, q=q, mime_type=mime,
                sort=sort, offset=offset, limit=PAGE_SIZE,
                class_id=class_id, annotation_state=state, include_annotation_summary=bool(project),
                created_from=lower + "T00:00:00Z" if lower else "",
                created_to=upper + "T23:59:59.999999Z" if upper else "",
            ),
            success,
            lambda msg: self._failed(msg) if generation == self._generation else None,
        )

    def _load_previews(self, ids: list[str], generation: int) -> None:
        def success(images: dict) -> None:
            if generation != self._generation or not self._connected:
                return
            self._thumbs.update(images)
            for index in range(self.list.count()):
                item = self.list.item(index)
                aid = item.data(Qt.ItemDataRole.UserRole)
                if aid not in images:
                    continue
                image = QImage.fromData(images[aid], "WEBP")
                if not image.isNull():
                    pixmap = QPixmap.fromImage(image).scaled(
                        150, 110, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    item.setIcon(QIcon(pixmap))

        self.requested.emit(
            lambda client: api.previews(client, ids), success,
            lambda msg: self._failed(msg) if generation == self._generation else None,
        )

    def _selected_asset(self, item: QListWidgetItem | None) -> dict | None:
        if item is None:
            return None
        return self._rows.get(item.data(Qt.ItemDataRole.UserRole))

    def _annotate_selected(self) -> None:
        asset = self._selected_asset(self.list.currentItem())
        project = self.project.currentData()
        if asset and project:
            self.annotation_requested.emit(project, asset)

    def _open_selected(self, item: QListWidgetItem) -> None:
        asset = self._selected_asset(item)
        if not asset:
            return
        preview = self._thumbs.get(asset["id"], b"")
        try:
            dialog = ImageDialog(asset, preview, self)
        except ValueError as exc:
            self._failed(str(exc))
            return
        dialog.download_requested.connect(lambda: self._download(asset))
        dialog.cancel_requested.connect(lambda: self.cancel_active_transfer())
        self._viewer = dialog

        def current():
            return self._viewer is dialog and self._connected

        def full_loaded(raw):
            if current():
                try:
                    dialog.set_full_display(raw, asset["width"], asset["height"])
                except ValueError as exc:
                    dialog.display_status.setText(f"Только миниатюра: {exc}")

        def failed_display(reason):
            if current():
                dialog.display_status.setText(f"Только миниатюра: {reason}")

        def memberships_loaded(payload):
            if current():
                dialog.set_memberships(payload["projects"], payload["items"])

        def membership_failed(reason):
            if current():
                dialog.membership_status.setText(f"Ошибка принадлежностей: {reason}")
                # Do not allow changes using a stale membership snapshot.
                dialog.set_membership_busy(True)

        def load_memberships():
            self.requested.emit(
                lambda client: {"projects": client.all_projects(),
                                "items": api.memberships(client, asset["id"])},
                memberships_loaded, membership_failed,
            )

        def change_membership(project_id, remove=False):
            if not current() or not project_id or not dialog.available_projects.isEnabled():
                return
            if remove and QMessageBox.question(
                dialog, "Отвязка", "Удалить только связь с проектом? Оригинал сохранится.",
            ) != QMessageBox.StandardButton.Yes:
                return
            dialog.set_membership_busy(True)

            def changed(_result):
                self.refresh()
                if current():
                    load_memberships()

            def uncertain(reason):
                self.refresh()
                if current():
                    membership_failed(reason)
                    load_memberships()

            self.requested.emit(
                lambda client: (api.detach if remove else api.attach)(client, project_id, asset["id"]),
                changed, uncertain,
            )

        def verify():
            if not current():
                return
            dialog.set_membership_busy(True)

            def checked(result):
                if current():
                    dialog.membership_status.setText(
                        "Проверка оригинала и миниатюры пройдена" if result.get("ok") else "Ошибка проверки")
                    dialog.set_membership_busy(False)

            def verification_failed(reason):
                if current():
                    dialog.membership_status.setText(f"Ошибка целостности: {reason}")
                    dialog.set_membership_busy(False)

            self.requested.emit(lambda client: api.check_integrity(client, asset["id"]),
                                checked, verification_failed)

        def metadata_failed(reason):
            if current():
                dialog.metadata_status.setText(f"Ошибка: {reason}. Обновите описание перед повторной записью.")
                dialog.set_metadata_busy(False)

        def load_metadata():
            if current():
                dialog.set_metadata_busy(True)
                self.requested.emit(lambda client: api.get_metadata(client, asset["id"]),
                    lambda value: dialog.set_metadata(value, "Описание обновлено") if current() else None,
                    metadata_failed)

        def save_metadata(description, revision):
            if current():
                dialog.set_metadata_busy(True)
                self.requested.emit(
                    lambda client: api.save_metadata(client, asset["id"], description, revision),
                    lambda value: dialog.set_metadata(value, "Описание сохранено") if current() else None,
                    metadata_failed)

        dialog.attach_requested.connect(change_membership)
        dialog.detach_requested.connect(lambda project_id: change_membership(project_id, True))
        dialog.integrity_requested.connect(verify)
        dialog.reload_metadata_requested.connect(load_metadata)
        dialog.save_metadata_requested.connect(save_metadata)
        self.requested.emit(lambda client: api.display(client, asset), full_loaded, failed_display)
        load_memberships()
        load_metadata()
        try:
            dialog.exec()
        finally:
            if self._viewer is dialog:
                self._viewer = None
            # Closing a modal viewer must not leave its download alive.
            if self._transfer is not None:
                self.cancel_active_transfer(announce=False)
            # The parent otherwise retains every closed modal viewer.
            dialog.deleteLater()

    def _download(self, asset: dict) -> None:
        if self._transfer is not None:
            return
        name = Path(asset["original_filename"]).name
        target, _ = QFileDialog.getSaveFileName(self, "Скачать оригинал", name)
        if not target:
            return
        if Path(target).exists() and QMessageBox.question(
            self, "Перезапись", f"Перезаписать существующий файл?\n{target}",
        ) != QMessageBox.StandardButton.Yes:
            return
        control = TransferControl()
        self._transfer = control
        self._buttons()
        if self._viewer is not None:
            self._viewer.set_downloading(True, "Скачивание и проверка SHA-256…")
        self.status.setText("Скачивание и проверка SHA-256…")

        def success(result: dict) -> None:
            if self._transfer is not control:
                return
            self._transfer = None
            self._buttons()
            text = f"Оригинал сохранён: {result['path']} ({result['bytes']} байт)"
            if self._viewer is not None:
                self._viewer.set_downloading(False, text)
            self.status.setText(text)

        def failed(reason: str) -> None:
            if self._transfer is control:
                self._transfer = None
                if self._viewer is not None:
                    self._viewer.set_downloading(False, f"Ошибка: {reason}")
                self._failed(reason)

        self.requested.emit(
            lambda client: api.download_original(
                client, asset["id"], target, asset["sha256"], asset["byte_size"],
                cancel=control,
            ),
            success, failed,
        )

    def _choose_upload(self) -> None:
        if self._transfer is not None:
            return
        project = self.project.currentData()
        if not project:
            self._failed("Перед загрузкой выберите проект")
            return
        filenames, _ = QFileDialog.getOpenFileNames(
            self, "Выберите изображения", "", IMAGE_FILTER,
        )
        if not filenames:
            return
        control = TransferControl()
        self._transfer = control
        self._busy = True
        self._buttons()
        self.status.setText(f"Отправка изображений: {len(filenames)}…")

        def success(payload: dict) -> None:
            if self._transfer is not control:
                return
            self._transfer = None
            self._busy = False
            if "items" in payload:
                failures = [
                    f"{item['filename']}: {item['error']['message']}"
                    for item in payload["items"] if item.get("error")
                ]
                result = f"Успешно: {payload['success']} · Ошибок: {payload['failed']}"
                if failures:
                    QMessageBox.warning(
                        self, "Результат пакетной загрузки",
                        result + "\n" + "\n".join(failures[:20]),
                    )
            else:
                result = ("Файл привязан к проекту" if payload.get("link_created")
                          else "Файл уже находится в проекте")
            self._offset = 0
            self.refresh()
            self.status.setText(result)

        def failed(reason: str) -> None:
            if self._transfer is not control:
                return
            self._transfer = None
            self._busy = False
            self._failed(reason)

        self.requested.emit(
            lambda client: api.upload(client, project, filenames, cancel=control),
            success, failed,
        )

    def _failed(self, message: str) -> None:
        self._busy = False
        self._buttons()
        self.status.setText(f"Ошибка: {message}")
