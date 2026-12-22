"""Mandatory HTTP/Qt client checks, independent of provider and Docker."""
import json
import os
import unittest
from threading import Event
from unittest.mock import MagicMock, patch
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from frontend_2.app.qt_runtime import configure_font_directory

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QMessageBox
from frontend_2.app.api import datasets as api
from frontend_2.app.api.client import ApiClient, ApiError
from frontend_2.app.ui.main_window import MainWindow
from frontend_2.app.ui.datasets.page import DatasetPage


configure_font_directory()


class DatasetClientTests(unittest.TestCase):
    def setUp(self):
        self.client = ApiClient("http://127.0.0.1:8000", "test-dataset-token")
        self.vid = str(uuid4())
        self.version = {"id": self.vid, "revision": 3}

    def test_etag_is_mandatory_for_dataset_records(self):
        for tag in ('"rev-3"', '"rev-2"', None):
            with self.subTest(tag=tag):
                response = MagicMock()
                response.__enter__.return_value = response
                response.status = 200
                response.headers.get.return_value = tag
                response.read.return_value = json.dumps(self.version).encode()
                with patch("frontend_2.app.api.client.urlopen", return_value=response):
                    if tag == '"rev-3"':
                        self.assertEqual(api.get_version(self.client, self.vid), self.version)
                    else:
                        with self.assertRaises(ApiError) as error:
                            api.get_version(self.client, self.vid)
                        self.assertEqual(error.exception.status, 409)

    def test_pagination_rejects_mixed_revisions(self):
        row = {"asset_id": str(uuid4()), "annotation_revision_id": None, "split": "train"}
        page1 = {"items": [row], "total": 2, "offset": 0, "limit": 100, "revision": 3}
        page2 = {"items": [{**row, "asset_id":str(uuid4())}], "total": 2, "offset": 1, "limit": 100, "revision": 4}
        with patch.object(ApiClient, "_request", side_effect=[page1,page2]) as request:
            with self.assertRaises(ApiError) as error:
                api.read_items(self.client, self.version)
            self.assertEqual(error.exception.status, 409)
            self.assertEqual(request.call_count, 2)
        page2["revision"] = 3
        with patch.object(ApiClient, "_request", side_effect=[page1,page2]):
            self.assertEqual(api.read_items(self.client, self.version), page1["items"]+page2["items"])

    def test_cancel_before_pagination_does_not_send_http(self):
        cancel = Event()
        cancel.set()
        with patch.object(ApiClient, "_request") as request:
            with self.assertRaises(ApiError):
                api.read_items(self.client, self.version, cancel)
            request.assert_not_called()

    def test_seed_and_publish_command_serialization(self):
        response = {"revision": 4}
        with patch.object(ApiClient, "_request", return_value=response) as request:
            api.auto_split(self.client, self.version, 70,20,10,"-9223372036854775808")
            self.assertEqual(request.call_args.args[2], {"expected_revision":3,"train":70,"val":20,"test":10,"seed":"-9223372036854775808"})
            command = {"expected_revision":3,"allow_unannotated":False,"operation_id":str(uuid4())}
            api.publish(self.client,self.vid,command)
            self.assertEqual(request.call_args.args[2],command)


class DatasetUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["dataset-tests"])

    def test_project_pages_and_unique_revision_pins(self):
        page = DatasetPage()
        self.addCleanup(self.dispose, page)
        page._run = lambda op, done: done(op(None, Event()))
        page._items = [dict(asset_id="a", split="train", annotation_revision_id="old")]
        pages = [{"total": 3, "items": [{"asset":{"id":i}} for i in ids]} for ids in ["ab", "c"]]
        with patch("frontend_2.app.api.assets.list_assets", side_effect=pages):
            page._bulk(True)
        self.assertEqual([i["asset_id"] for i in page._items], ["a","b","c"])
        row = dict(latest_revision_id="new", name="series", task_kind="detection")
        with patch("frontend_2.app.api.annotations.list_sets", side_effect=[[row], [row, dict(row,name="other")]]):
            page._pin_missing()
        self.assertEqual([i["annotation_revision_id"] for i in page._items], ["old","new",None])
        self.assertEqual(page._items[0]["split"], "train")

    def dispose(self, widget):
        if isinstance(widget, MainWindow):
            widget.datasets.reset()
        else:
            widget.reset()
        widget.close()
        widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_embedded_tab_dirty_guard(self):
        window = MainWindow(show_connect_dialog=False)
        self.addCleanup(self.dispose, window)
        window._show_page(5)
        self.assertIs(window.stack.currentWidget(),window.datasets)
        window.datasets._dirty = True
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.No):
            window._show_page(3)
        self.assertIs(window.stack.currentWidget(),window.datasets)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            window._show_page(3)
        self.assertIs(window.stack.currentWidget(),window.gallery)
        self.assertFalse(window.datasets._dirty)

    def test_cancel_and_reset_reject_late_worker_callbacks(self):
        page = DatasetPage()
        self.addCleanup(self.dispose,page)
        page.set_connected(True)
        calls, applied = [], []
        page.requested.connect(lambda op, done, fail: calls.append((op,done,fail)))
        page._run(lambda c,e: 1,applied.append)
        self.assertTrue(page.cancel_read.isEnabled())
        page.cancel_read.click()
        self.assertTrue(page._busy)
        calls[-1][1]((True,1))
        self.assertEqual(applied,[])
        self.assertEqual(page.status.text(),"Чтение отменено")
        page._run(lambda c,e: 2,applied.append)
        page.reset()
        calls[-1][1]((True,2))
        calls[-1][2]("late failure")
        self.assertEqual(applied,[])
        self.assertEqual(page.status.text(),"Не подключено")
        self.assertFalse(page.save_btn.isEnabled())

    def test_unknown_write_blocks_edits_without_discarding_local_items(self):
        page = DatasetPage()
        self.addCleanup(self.dispose,page)
        page.set_connected(True)
        page._items = [{"asset_id":str(uuid4()),"annotation_revision_id":None,"split":"train"}]
        page._dirty = True
        page._render_items()
        page.items.setCurrentCell(0,0)
        calls = []
        page.requested.connect(lambda op,done,fail: calls.append((done,fail)))
        page._run(lambda c,e: None,lambda _:None,mutation=True)
        self.assertFalse(page.cancel_read.isEnabled())
        calls[0][1]("Lost response")
        self.assertTrue(page._refresh)
        self.assertTrue(page._dirty)
        self.assertEqual(len(page._items),1)
        self.assertFalse(page.save_btn.isEnabled())
        page.reset()
        self.assertEqual(page.items.rowCount(),0)


if __name__ == "__main__":
    unittest.main()
