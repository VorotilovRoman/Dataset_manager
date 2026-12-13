"""Native Qt page ownership and original coordinate round-trip."""
import os
import unittest
from io import BytesIO
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from frontend_2.app.qt_runtime import configure_font_directory

from PIL import Image
from PySide6.QtCore import QCoreApplication, QEvent, QPointF
from PySide6.QtWidgets import QApplication, QMessageBox
from shiboken6 import isValid

from frontend_2.app.ui.main_window import MainWindow
from frontend_2.app.ui.annotations.page import AnnotationPage


configure_font_directory()


class AnnotationPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["annotation-tests"])

    def _dispose(self, widget):
        if isValid(widget):
            widget.reset() if isinstance(widget, AnnotationPage) else widget.annotations.reset()
            widget.close()
            widget.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()

    def test_permanent_tab_and_dirty_guard(self):
        window = MainWindow(show_connect_dialog=False)
        self.addCleanup(self._dispose, window)
        window._show_page(4)
        self.assertIs(window.stack.currentWidget(), window.annotations)
        self.assertEqual(window.annotations_nav.text(), "Аннотации")
        window.annotations._dirty = True
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            window._show_page(3)
        self.assertIs(window.stack.currentWidget(), window.annotations)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            window._show_page(3)
        self.assertIs(window.stack.currentWidget(), window.gallery)
        self.assertFalse(window.annotations._dirty)

    def test_canvas_preserves_geometry_and_releases_overlays(self):
        page = AnnotationPage()
        self.addCleanup(self._dispose, page)
        page.resize(900, 650)
        page.show()
        self.app.processEvents()
        with Image.new("RGB", (640, 480)) as image, BytesIO() as stream:
            image.save(stream, format="PNG")
            page.canvas.set_image(stream.getvalue(), 640, 480)
        canvas = page.canvas
        boxes = [{"id": "object-1", "class_id": "A", "geometry": {"x": 40, "y": 50, "width": 100, "height": 80}}]
        canvas.render(boxes, {"A": {"name": "Defect", "color_hex": "#ff0000"}}, "object-1")
        for _ in range(5):
            canvas.zoom(1.2)
            point = canvas.mapToScene(canvas.mapFromScene(QPointF(40, 50)))
            self.assertLess(abs(point.x()-40), 3)
            self.assertEqual(boxes[0]["geometry"]["width"], 100)
            canvas.fit()
        page.reset()
        self.assertTrue(canvas.pixmap_item.pixmap().isNull())
        self.assertFalse(canvas._overlays)


    def test_invalid_display_and_late_worker_result(self):
        page = AnnotationPage()
        self.addCleanup(self._dispose, page)
        with self.assertRaises(ValueError):
            page.canvas.set_image(b"not a PNG", 640, 480)
        self.assertEqual(page.canvas.width_px, 0)
        self.assertTrue(page.canvas.pixmap_item.pixmap().isNull())
        self.assertFalse(page.save_btn.isEnabled())
        page.set_connected(True)
        received = []
        page.requested.connect(lambda op, done, failed: received.append((done, failed)))
        applied = []
        page._run(lambda client: None, applied.append)
        self.assertEqual(len(received), 1)
        page.reset()
        received[0][0]("late result")
        received[0][1]("late failure")
        self.assertEqual(applied, [])
        self.assertEqual(page.status.text(), "Не подключено")
        self.assertFalse(page.save_btn.isEnabled())
