"""Desktop shell: navigation, auth session, asynchronous HTTP requests."""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QThread, Signal, QTimer, Qt, Slot
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from frontend_2.app.api.client import ApiClient, ApiError
from frontend_2.app.config import DEFAULT_API_URL
from frontend_2.app.ui.connection_dialog import ConnectionDialog
from frontend_2.app.ui.catalog_page import CatalogPage
from frontend_2.app.ui.gallery_page import GalleryPage
from frontend_2.app.ui.annotations.page import AnnotationPage
from frontend_2.app.ui.datasets.page import DatasetPage
from frontend_2.app.ui.overview_page import OverviewPage
from frontend_2.app.ui.storage_page import StoragePage
from frontend_2.app.ui.jobs_page import JobsPage


class ApiThread(QThread):
    success = Signal(object)
    failed = Signal(str)

    def __init__(self, operation: Callable[[], dict[str, Any]], parent=None):
        super().__init__(parent)
        self.operation = operation

    def run(self) -> None:
        try:
            self.success.emit(self.operation())
        except ApiError as exc:
            self.failed.emit(str(exc))
        except Exception:
            self.failed.emit("Неожиданная ошибка при запросе API")


class MainWindow(QMainWindow):
    def __init__(self, show_connect_dialog: bool = True):
        super().__init__()
        self.setWindowTitle("Image Dataset Manager · PySide6")
        self.resize(1120, 760)
        self.setMinimumSize(780, 540)
        self._client: ApiClient | None = None
        self._api_url = DEFAULT_API_URL
        self._session = 0
        self._threads: set[ApiThread] = set()
        self._callbacks: dict[ApiThread, tuple] = {}
        self._request_in_progress = False
        self._build_ui()
        if show_connect_dialog:
            QTimer.singleShot(100, self.open_connection_dialog)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(238)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 23, 14, 18)
        side_layout.setSpacing(9)
        brand = QLabel("▣  Dataset Manager")
        brand.setObjectName("brand")
        side_layout.addWidget(brand)
        side_layout.addSpacing(25)
        subtitle = QLabel("РАБОЧАЯ ОБЛАСТЬ")
        subtitle.setObjectName("eyebrow")
        side_layout.addWidget(subtitle)
        self.overview_nav = QPushButton("Обзор")
        self.storage_nav = QPushButton("Хранилище")
        self.catalog_nav = QPushButton("Каталог")
        self.gallery_nav = QPushButton("Галерея")
        self.annotations_nav = QPushButton("Аннотации")
        self.datasets_nav = QPushButton("Датасеты и версии")
        self.jobs_nav = QPushButton("Экспорт и задания")
        for btn, index in ((self.overview_nav, 0), (self.storage_nav, 1),
                           (self.catalog_nav, 2), (self.gallery_nav, 3), (self.annotations_nav, 4), (self.datasets_nav, 5), (self.jobs_nav, 6)):
            btn.setObjectName("nav")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _, i=index: self._show_page(i))
            side_layout.addWidget(btn)
        side_layout.addStretch(1)
        footer = QLabel("Настольный интерфейс · PySide6\nЭтап 6 · API v1")
        footer.setObjectName("muted")
        side_layout.addWidget(footer)
        row.addWidget(sidebar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setSpacing(0)
        content_layout.setContentsMargins(0, 0, 0, 0)
        topbar = QFrame()
        topbar.setObjectName("topbar")
        bar_layout = QHBoxLayout(topbar)
        bar_layout.setContentsMargins(28, 15, 28, 15)
        self.breadcrumb = QLabel("Рабочая область / Обзор")
        bar_layout.addWidget(self.breadcrumb)
        bar_layout.addStretch(1)
        self.connection_state = QLabel("Не подключено")
        self.connection_state.setObjectName("muted")
        bar_layout.addWidget(self.connection_state)
        self.connection_btn = QPushButton("Подключиться")
        self.connection_btn.setObjectName("primary")
        self.connection_btn.clicked.connect(self._toggle_connection)
        self.help_btn = QPushButton("? Помощь")
        self.help_btn.clicked.connect(self._help)
        bar_layout.addWidget(self.help_btn)
        bar_layout.addWidget(self.connection_btn)
        content_layout.addWidget(topbar)

        self.stack = QStackedWidget()
        self.overview = OverviewPage()
        self.storage = StoragePage()
        self.catalog = CatalogPage()
        self.gallery = GalleryPage()
        self.annotations = AnnotationPage()
        self.datasets = DatasetPage()
        self.jobs = JobsPage()
        self.stack.addWidget(self.overview)
        self.stack.addWidget(self.storage)
        self.stack.addWidget(self.catalog)
        self.stack.addWidget(self.gallery)
        self.stack.addWidget(self.annotations)
        self.stack.addWidget(self.datasets)
        self.stack.addWidget(self.jobs)
        self.jobs.requested.connect(self._catalog_request)
        self.jobs.edit_requested.connect(lambda pid,did,vid: self._show_page(5, (pid,did,vid)))
        self.storage.deep_requested.connect(lambda: self._show_page(6))
        self.datasets.requested.connect(self._catalog_request)
        self.annotations.requested.connect(self._catalog_request)
        self.gallery.annotation_requested.connect(self._open_annotations)
        self.catalog.requested.connect(self._catalog_request)
        self.gallery.requested.connect(self._catalog_request)
        self.overview.open_storage.connect(lambda: self._show_page(1))
        self.overview.open_catalog.connect(lambda: self._show_page(2))
        self.storage.refresh_requested.connect(self.refresh_status)
        self.storage.test_requested.connect(self.run_self_test)
        content_layout.addWidget(self.stack)
        row.addWidget(content, 1)
        self._show_page(0)

    def _show_page(self, index: int, dataset_target=None) -> None:
        previous = self.stack.currentIndex()
        if ((previous == 4 and index != 4 and not self.annotations.leave())
                or (previous == 5 and index != 5 and not self.datasets.leave())):
            for i, button in enumerate((self.overview_nav, self.storage_nav, self.catalog_nav,
                                        self.gallery_nav, self.annotations_nav, self.datasets_nav, self.jobs_nav)):
                button.setChecked(i == previous)
            return
        if previous == 6 and index != 6:
            self.jobs.deactivate()
        self.stack.setCurrentIndex(index)
        self.overview_nav.setChecked(index == 0)
        self.storage_nav.setChecked(index == 1)
        self.catalog_nav.setChecked(index == 2)
        self.gallery_nav.setChecked(index == 3)
        self.annotations_nav.setChecked(index == 4)
        self.datasets_nav.setChecked(index == 5)
        self.jobs_nav.setChecked(index == 6)
        if index == 4:
            self.annotations.activate()
        elif index == 5:
            self.datasets.activate(dataset_target)
        elif index == 6:
            self.jobs.activate()
        elif index == 3 and previous in (4, 5):
            self.gallery.refresh_projects()
        self.breadcrumb.setText(
            "Рабочая область / " +
            ("Обзор", "Хранилище", "Каталог", "Галерея", "Аннотации", "Датасеты и версии", "Экспорт и задания")[index]
        )

    def _open_annotations(self, project_id, asset) -> None:
        self._show_page(4)
        if self.stack.currentIndex() == 4:
            self.annotations.open_asset(project_id, asset)

    def _help(self):
        tips = (
            'Подключитесь к серверу. Создайте проект и классы, добавьте изображения в галерее. Затем разметьте снимки, соберите версию датасета и создайте экспорт.',
            'Проверьте доступность базы и хранилища оригиналов. Если есть ошибка, проверьте подключение и настройки сервера перед загрузкой снимков.',
            'Создайте или выберите проект. Добавьте классы объектов и задайте им цвета. Для новых рамок нужны активные классы.',
            'Выберите проект, загрузите снимки и откройте предпросмотр. Колесо меняет масштаб, средняя кнопка сбрасывает его. Для серии перейдите в «Аннотации».',
            'Отметьте снимки на одной или нескольких страницах, задайте имя и тип «Детекция». Нажмите «Открыть серию». Повторный выбор с тем же именем и типом открывает существующие наборы. У каждого снимка своя история.\n\nВыберите класс и BBox. Тяните по пустому месту для новой рамки, за рамку для перемещения, за угол для изменения размера. Shift позволяет рисовать поверх. Рука перемещает вид. Сохраняйте ревизию каждого снимка перед переходом стрелкой.',
            'Выберите проект и создайте черновик версии датасета. В галерее отметьте часть снимков или добавьте весь проект независимо от поиска. Для YOLO нажмите «Закрепить разметку YOLO». При нескольких наборах укажите имя серии.\n\nСохраните состав, распределите снимки по выборкам, проверьте версию. Для изменения опубликованной версии создайте новый черновик.',
            'Выберите датасет и версию. Для черновика явно разрешите экспорт. YOLO использует закреплённые ревизии детекции или смешанного типа и пропускает снимки без ревизии. Проверьте разбиение и формат изображений. После исправлений создайте новое задание, затем скачайте ZIP.',
        )
        QMessageBox.information(self, "Помощь по разделу", tips[self.stack.currentIndex()])

    def _toggle_connection(self) -> None:
        if self._client:
            self.disconnect_api()
        else:
            self.open_connection_dialog()

    def open_connection_dialog(self) -> None:
        if self._client:
            return
        dialog = ConnectionDialog(self._api_url, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        url, token = dialog.credentials()
        self.connect_api(url, token)

    def connect_api(self, url: str, token: str) -> None:
        if self._client:
            return
        try:
            client = ApiClient(url, token)
        except ValueError as exc:
            QMessageBox.warning(self, "Подключение", str(exc))
            return
        self._session += 1
        self._client = client
        self._api_url = client.base_url
        self.connection_state.setText("Подключение…")
        self.connection_btn.setEnabled(False)
        self._show_page(1)
        self.refresh_status(initial=True)

    def disconnect_api(self) -> None:
        if not self.annotations.may_leave() or not self.datasets.may_leave():
            return
        self._session += 1
        self._client = None
        self._request_in_progress = False
        self.connection_state.setText("Не подключено")
        self.connection_btn.setEnabled(True)
        self.connection_btn.setText("Подключиться")
        self.storage.reset()
        self.catalog.reset()
        self.gallery.reset()
        self.annotations.reset()
        self.datasets.reset()
        self.jobs.reset()

    def _start_request(self, operation: Callable[[], dict[str, Any]],
                       on_success: Callable[[dict[str, Any]], None],
                       on_failure: Callable[[str], None]) -> None:
        session = self._session
        thread = ApiThread(operation, self)
        self._threads.add(thread)
        self._callbacks[thread] = (session, on_success, on_failure)
        thread.success.connect(self._request_succeeded, Qt.ConnectionType.QueuedConnection)
        thread.failed.connect(self._request_failed, Qt.ConnectionType.QueuedConnection)
        thread.finished.connect(self._request_finished, Qt.ConnectionType.QueuedConnection)
        thread.start()

    @Slot(object)
    def _request_succeeded(self, data) -> None:
        callbacks = self._callbacks.get(self.sender())
        if callbacks is not None and callbacks[0] == self._session:
            callbacks[1](data)

    @Slot(str)
    def _request_failed(self, message: str) -> None:
        callbacks = self._callbacks.get(self.sender())
        if callbacks is not None and callbacks[0] == self._session:
            callbacks[2](message)

    @Slot()
    def _request_finished(self) -> None:
        thread = self.sender()
        if thread in self._threads:
            # finished may precede native thread-local cleanup.
            thread.wait()
            self._callbacks.pop(thread, None)
            self._threads.discard(thread)
            thread.deleteLater()

    def _catalog_request(self, operation: Callable[[ApiClient], dict[str, Any]],
                         succeeded: Callable[[dict[str, Any]], None],
                         failed: Callable[[str], None]) -> None:
        if self._client is None:
            failed("Подключитесь к backend")
            return
        client = self._client
        self._start_request(lambda: operation(client), succeeded, failed)

    def refresh_status(self, initial: bool = False) -> None:
        if self._client is None or self._request_in_progress:
            return
        self._request_in_progress = True
        client = self._client
        self.storage.set_busy(refreshing=True, testing=False)

        def succeeded(data: dict[str, Any]) -> None:
            self._request_in_progress = False
            self.storage.render_status(data)
            self.storage.set_busy(False, False)
            self.connection_state.setText(f"{data['provider']} · {data['state']}")
            self.connection_btn.setEnabled(True)
            self.connection_btn.setText("Отключиться")
            self.catalog.set_connected(True)
            self.gallery.set_connected(True)
            self.annotations.set_connected(True)
            self.datasets.set_connected(True)
            self.jobs.set_connected(True)
            if self.stack.currentIndex() == 4:
                self.annotations.activate()
            if self.stack.currentIndex() == 5:
                self.datasets.activate()
            self.connection_btn.setObjectName("disconnect")
            self.connection_btn.style().unpolish(self.connection_btn)
            self.connection_btn.style().polish(self.connection_btn)

        def failed(message: str) -> None:
            self._request_in_progress = False
            self.storage.show_error(message)
            self.storage.set_busy(False, False, connected=not initial)
            self.connection_btn.setEnabled(True)
            if initial:
                self.disconnect_api()
                self.storage.show_error(message)
                self.connection_state.setText("Ошибка подключения")
            else:
                self.connection_state.setText("Сервер недоступен")

        self._start_request(client.storage_status, succeeded, failed)

    def run_self_test(self) -> None:
        if self._client is None or self._request_in_progress:
            return
        self._request_in_progress = True
        client = self._client
        self.storage.result_label.clear()
        self.storage.error_label.clear()
        self.storage.set_busy(refreshing=False, testing=True)

        def succeeded(data: dict[str, Any]) -> None:
            self._request_in_progress = False
            self.storage.render_test(data)
            self.storage.set_busy(False, False)
            # Refresh status after completion (without altering or switching the backend).
            self.refresh_status()

        def failed(message: str) -> None:
            self._request_in_progress = False
            self.storage.show_error(message)
            self.storage.set_busy(False, False)

        self._start_request(client.storage_self_test, succeeded, failed)

    def closeEvent(self, event) -> None:
        if not self.annotations.may_leave() or not self.datasets.may_leave():
            event.ignore()
            return
        # QThread objects cannot be destroyed while their native thread is running.
        # Requests have a 10s timeout; wait only when the user closes the window.
        self._session += 1
        self.gallery.cancel_active_transfer(announce=False)
        self.jobs.deactivate()
        for thread in tuple(self._threads):
            if not thread.wait(11000):
                # Never allow Qt to destroy a still-running child QThread.
                event.ignore()
                return
        self._callbacks.clear()
        for thread in tuple(self._threads):
            self._threads.discard(thread)
            thread.deleteLater()
        super().closeEvent(event)
