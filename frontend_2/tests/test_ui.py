"""Real PySide6 GUI actions with a local HTTP API; no browser and no Docker required."""
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from frontend_2.app.qt_runtime import configure_font_directory
configure_font_directory()

try:
    from PySide6.QtCore import QCoreApplication, QEvent, QThread
    from PySide6.QtWidgets import QApplication
    from frontend_2.app.ui.main_window import MainWindow
    from frontend_2.app.api.client import ApiClient
    QT_READY = True
except ImportError:
    QT_READY = False

from fake_server import TEST_TOKEN, fake_server  # noqa: E402  (Qt setup must happen first)


@unittest.skipUnless(QT_READY, "Install frontend_2/requirements.txt to test GUI")
class DesktopWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test_frontend_2"])

    def _spin_until(self, predicate, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(0.015)
        self.fail("Async UI did not update within timeout")

    def test_storage_status_and_diagnostic_button(self):
        with fake_server() as (url, calls):
            window = MainWindow(show_connect_dialog=False)
            try:
                window._client = ApiClient(url, TEST_TOKEN)
                window._show_page(1)
                window.refresh_status()
                self._spin_until(lambda: window.storage.mode.value_label.text() == "SQL")
                self.assertEqual(window.storage.mode.detail_label.text(), "sqlite")
                self.assertEqual(window.storage.state.value_label.text(), "Готово")
                window.storage.test_btn.click()
                self._spin_until(lambda: "SHA-256" in window.storage.result_label.text())
                self.assertIn("a" * 64, window.storage.result_label.text())
                self.assertTrue(any(method == "POST" and path.endswith("/storage/self-test")
                                    for method, path, _ in calls))
                window.disconnect_api()
                self.assertEqual(window.storage.mode.value_label.text(), "—")
            finally:
                window.close()
                self.assertFalse(window._threads)
                self.assertFalse(window._callbacks)
                window.deleteLater()
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                self.app.processEvents()

    def test_worker_callbacks_run_on_gui_thread_and_release(self):
        window = MainWindow(show_connect_dialog=False)
        results = []
        try:
            window._start_request(lambda: {"ok": True},
                                  lambda data: results.append((data, QThread.currentThread())),
                                  lambda error: self.fail(error))
            self._spin_until(lambda: bool(results) and not window._threads)
            self.assertEqual(results[0][0], {"ok": True})
            self.assertEqual(results[0][1], self.app.thread())
            self.assertFalse(window._callbacks)
        finally:
            window.close()
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
