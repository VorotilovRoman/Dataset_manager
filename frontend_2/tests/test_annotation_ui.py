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


    def test_bbox_handles_zoom_and_reset(self):
        from PySide6.QtCore import Qt, QPoint
        from PySide6.QtTest import QTest
        from frontend_2.app.ui.annotations.canvas import AnnotationCanvas
        canvas = AnnotationCanvas()
        self.addCleanup(canvas.close)
        canvas.resize(640, 480)
        canvas.show()
        self.app.processEvents()
        with Image.new("RGB", (640, 480)) as image, BytesIO() as stream:
            image.save(stream, format="PNG")
            canvas.set_image(stream.getvalue(), 640, 480)
        canvas.editable = canvas.can_draw = True
        canvas.mode = "draw"
        geo = dict(x=160, y=120, width=200, height=100)
        canvas.render([dict(id="box", class_id="a", geometry=geo)], {}, "box")
        changes, created = [], []
        canvas.changed.connect(lambda _, g: changes.append(g))
        canvas.created.connect(created.append)
        anchor = QPoint(145, 117)
        original = canvas.mapToScene(anchor)
        canvas.zoom(1.25, anchor)
        self.assertLessEqual((canvas.mapFromScene(original)-anchor).manhattanLength(), 2)
        QTest.mouseClick(canvas.viewport(), Qt.MiddleButton, pos=anchor)
        self.assertEqual(canvas._factor, 1)
        for (x, y), point in canvas._corners(geo):
            start = canvas.mapFromScene(point)
            QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=start)
            QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=start+QPoint(12, 12))
            self.assertAlmostEqual(changes[-1]["width"], 212 if x else 188, delta=1)
            self.assertAlmostEqual(changes[-1]["height"], 112 if y else 88, delta=1)
        self.assertEqual(len(changes), 4)
        self.assertFalse(created)

    def test_series_reuses_matching_set(self):
        page = AnnotationPage()
        self.addCleanup(self._dispose, page)
        page._picked = {"a": {"id": "a"}, "b": {"id": "b"}}
        page.name.setText("Series")
        existing = dict(id="first", name="Series", task_kind=page.kind.currentData())
        page._run = lambda op, done: done(op(None))
        with patch("frontend_2.app.api.annotations.list_sets", side_effect=[[existing], []]), \
             patch("frontend_2.app.api.annotations.create_set", return_value={"id":"second"}) as create, \
             patch.object(page, "_load_asset") as open_image:
            page._series()
            create.assert_called_once()
            open_image.assert_called_once_with({"id": "a"})
            page._sid = "first"
            page._step(1)
            open_image.assert_called_with({"id": "b"})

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
