"""Stage 3-G native Qt gallery tests (offscreen, no external backend)."""
from __future__ import annotations

import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from frontend_2.app.qt_runtime import configure_font_directory
configure_font_directory()

try:
    from PIL import Image
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtGui import QPixmap, QImage
    from PySide6.QtWidgets import QApplication
    from shiboken6 import isValid
    from frontend_2.app.ui.gallery_page import GalleryPage, ImageDialog
    from frontend_2.app.ui.main_window import MainWindow
    from frontend_2.app.api import assets as api
    QT_READY = True
except ImportError:
    QT_READY = False

PID = "22222222-2222-4222-8222-222222222222"
AID = "33333333-3333-4333-8333-333333333333"
ASSET = {
    "id": AID, "original_filename": "ПЛАТА.png", "byte_size": 123,
    "width": 12, "height": 9, "bit_depth": 8, "mime_type": "image/png",
    "sha256": "c" * 64,
}


class StubClient:
    def all_classes(self, project_id):
        return []

    def all_projects(self):
        return [{"id": PID, "name": "Испытания"}]


def _webp():
    with Image.new("RGB", (12, 9), (31, 82, 140)) as image, BytesIO() as stream:
        image.save(stream, format="WEBP")
        return stream.getvalue()


@unittest.skipUnless(QT_READY, "Qt/Pillow required for native Stage 3 gallery")
class GalleryWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test_stage3_gallery"])

    def _dispose(self, widget):
        # close() hides widgets, but does not guarantee QObject destruction.
        # Release native resources while QApplication and Python are alive.
        if isValid(widget):
            self.assertTrue(widget.close())
            widget.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()
            self.assertFalse(isValid(widget))

    def _owned(self, widget):
        self.addCleanup(self._dispose, widget)
        return widget

    def _serve(self, page):
        client = StubClient()
        requests = []
        def serve(operation, success, failure):
            requests.append(operation)
            try:
                success(operation(client))
            except Exception as exc:
                failure(str(exc))
        page.requested.connect(serve)
        return requests

    def test_gallery_projects_filters_paging_and_reset(self):
        page = self._owned(GalleryPage())
        requests = self._serve(page)
        with patch.object(api, "list_assets", return_value={
            "items": [{"asset": dict(ASSET), "display_name": None,
                       "project_id": None, "added_at": None}],
            "total": 1, "limit": 20, "offset": 0,
        }), patch.object(api, "previews", return_value={AID: _webp()}):
            try:
                page.set_connected(True)
                self.assertEqual(page.list.count(), 1)
                self.assertEqual(page.project.count(), 2)
                self.assertTrue(page.gallery_list if hasattr(page, "gallery_list") else page.list)
                self.assertTrue(page.refresh_btn.isEnabled())
                self.assertFalse(page.upload_btn.isEnabled())
                page.project.setCurrentIndex(1)
                self.assertTrue(page.upload_btn.isEnabled())
                page.search.setText("ПЛАТА")
                page.search.returnPressed.emit()
                self.assertGreaterEqual(len(requests), 5)
                self.assertEqual(page.list.item(0).text().split("\n")[0], "ПЛАТА.png")
                self.assertFalse(page.list.item(0).icon().isNull())
                page.reset()
                self.assertEqual(page.list.count(), 0)
                self.assertFalse(page.upload_btn.isEnabled())
                self.assertFalse(page.refresh_btn.isEnabled())
            finally:
                page.close()

    def test_cancel_upload_closes_transfer_and_rejects_late_callback(self):
        page = self._owned(GalleryPage())
        self._serve(page)
        with patch.object(api, "list_assets", return_value={
            "items": [], "total": 0, "limit": 20, "offset": 0,
        }), patch.object(api, "previews", return_value={}):
            try:
                page.set_connected(True)
                page.project.setCurrentIndex(1)
                page.requested.disconnect()
                pending = []
                page.requested.connect(lambda operation, ok, fail: pending.append((ok, fail)))
                with patch("frontend_2.app.ui.gallery_page.QFileDialog.getOpenFileNames",
                           return_value=(["test.png"], "")):
                    page._choose_upload()
                self.assertTrue(page.cancel_transfer_btn.isEnabled())
                self.assertIsNotNone(page._transfer)
                current = page._transfer
                page.cancel_active_transfer()
                self.assertTrue(current.cancelled)
                self.assertFalse(page.cancel_transfer_btn.isEnabled())
                self.assertIn("отменена", page.status.text())
                pending[0][0]({"asset": dict(ASSET), "link_created": True})
                self.assertIn("отменена", page.status.text())
                self.assertIsNone(page._transfer)
            finally:
                page.close()

    def test_webp_viewer_and_reset_scale(self):
        dialog = self._owned(ImageDialog(dict(ASSET), _webp()))
        try:
            self.assertIsNotNone(dialog.view._image)
            dialog.view.scale(1.8, 1.8)
            dialog.view.reset_zoom()
            self.assertEqual(dialog.view._factor, 1.0)
            self.assertIn("ПЛАТА.png", dialog.windowTitle())
            self.assertFalse(dialog.cancel_download_button.isEnabled())
            signals = []
            dialog.cancel_requested.connect(lambda: signals.append("cancel"))
            dialog.set_downloading(True, "Скачивание…")
            self.assertFalse(dialog.download_button.isEnabled())
            self.assertTrue(dialog.cancel_download_button.isEnabled())
            dialog.cancel_download_button.click()
            self.assertEqual(signals, ["cancel"])
            dialog.set_downloading(False, "Отменено")
            self.assertTrue(dialog.download_button.isEnabled())
            self.assertFalse(dialog.cancel_download_button.isEnabled())
            self.assertEqual(dialog.download_status.text(), "Отменено")
        finally:
            dialog.close()

    def test_full_display_and_membership_controls(self):
        dialog = self._owned(ImageDialog(dict(ASSET), _webp()))
        with Image.new("RGB", (640, 480)) as picture, BytesIO() as stream:
            picture.save(stream, format="PNG")
            dialog.set_full_display(stream.getvalue(), 640, 480)
        self.assertEqual(dialog.view._image.pixmap().width(), 640)
        other = "44444444-4444-4444-8444-444444444444"
        dialog.set_memberships(
            [{"id": PID, "name": "Первый"}, {"id": other, "name": "Второй"}],
            [{"project_id": PID, "project_name": "Первый"}],
        )
        attached, detached = [], []
        dialog.attach_requested.connect(attached.append)
        dialog.detach_requested.connect(detached.append)
        dialog.attach_button.click()
        dialog.detach_button.click()
        self.assertEqual(attached, [other])
        self.assertEqual(detached, [PID])
        self.assertIn("Первый", dialog.membership_status.text())
        dialog.set_metadata({"revision": 1, "description": None})
        dialog.metadata_edit.setPlainText("Описание")
        updates = []
        dialog.save_metadata_requested.connect(lambda text, rev: updates.append((text, rev)))
        dialog.save_metadata_button.click()
        self.assertEqual(updates, [("Описание", 1)])

    def test_main_window_gallery_navigation_without_connection(self):
        window = self._owned(MainWindow(show_connect_dialog=False))
        try:
            window._show_page(3)
            self.assertIs(window.stack.currentWidget(), window.gallery)
            self.assertTrue(window.gallery_nav.isChecked())
            self.assertEqual(window.breadcrumb.text(), "Рабочая область / Галерея")
            self.assertFalse(window.gallery.upload_btn.isEnabled())
            window.disconnect_api()
            self.assertEqual(window.gallery.list.count(), 0)
        finally:
            window.close()

    def test_upload_download_are_delegated_without_gui_network(self):
        page = self._owned(GalleryPage())
        calls = self._serve(page)
        with patch.object(api, "list_assets", return_value={
            "items": [{"asset": dict(ASSET), "display_name": None,
                       "project_id": None, "added_at": None}],
            "total": 1, "limit": 20, "offset": 0,
        }), patch.object(api, "previews", return_value={AID: _webp()}):
            page.set_connected(True)
            page.project.setCurrentIndex(1)
            with tempfile.TemporaryDirectory() as tmp:
                image_file = Path(tmp) / "ПЛАТА.png"
                image_file.write_bytes(b"pretend image")
                with patch("frontend_2.app.ui.gallery_page.QFileDialog.getOpenFileNames",
                           return_value=([str(image_file)], "")):
                    with patch.object(api, "upload", return_value={
                        "asset": dict(ASSET), "link_created": True,
                    }) as uploaded:
                        page._choose_upload()
                        self.assertTrue(uploaded.called)
                target = Path(tmp) / "download.png"
                with patch("frontend_2.app.ui.gallery_page.QFileDialog.getSaveFileName",
                           return_value=(str(target), "")):
                    with patch.object(api, "download_original", return_value={
                        "path": str(target), "bytes": 123,
                    }) as downloaded:
                        page._download(dict(ASSET))
                        self.assertTrue(downloaded.called)
            self.assertGreaterEqual(len(calls), 5)
        page.close()

    def test_repeated_viewer_creation_replacement_and_destruction(self):
        preview = _webp()
        for _ in range(20):
            dialog = self._owned(ImageDialog(dict(ASSET), preview))
            item = dialog.view._image
            dialog.view.show_image(QPixmap.fromImage(QImage.fromData(preview, "WEBP")))
            self.assertIs(dialog.view._image, item)
            self.assertTrue(isValid(item))
            dialog.view.reset_zoom()
            self._dispose(dialog)
            self.assertFalse(isValid(item))


if __name__ == "__main__":
    unittest.main()
