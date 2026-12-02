"""Native embedded annotation E2E on the existing attested isolated runner."""
import sys
from uuid import uuid4
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from frontend_2.app.api import annotations as api, assets
from frontend_2.app.api.client import ApiClient
from frontend_2.app.qt_runtime import configure_font_directory
from frontend_2.app.ui.main_window import MainWindow
from scripts.run_stage3_qt_gui_case import await_ui, check, get_env


def main():
    base, token, provider, root = get_env()
    configure_font_directory()
    app = QApplication.instance() or QApplication(["stage4-annotations"])
    client = ApiClient(base, token, timeout=8)
    expected = {"sqlite": "sqlite", "postgres": "postgresql", "s3": "s3-compatible"}[provider]
    check(client.storage_status()["provider"] == expected, "Wrong provider")
    suffix = uuid4().hex[:8]
    project = client.create_project({"name": "Qt annotation " + suffix, "slug": "qt-annotation-" + suffix})
    pid = project["id"]
    cls = client.create_class(pid, {"name": "Defect", "code": "DEFECT", "color_hex": "#FF0000", "kind": "both"})
    source = root / "annotation.png"
    with Image.new("RGB", (640, 480), (11, 55, 100)) as image:
        image.save(source)
    asset = assets.upload(client, pid, [str(source)])["asset"]
    window = MainWindow(show_connect_dialog=False)
    window.resize(1350, 850)
    try:
        window.show()
        window._client = client
        window._session += 1
        window.refresh_status(initial=True)
        page = window.annotations
        await_ui(app, lambda: page._connected and not window._request_in_progress, "Connect annotation tab")
        window.annotations_nav.click()
        await_ui(app, lambda: page.project.findData(pid) >= 0 and not page._busy, "Project list")
        page.project.setCurrentIndex(page.project.findData(pid))
        await_ui(app, lambda: page.images.count() == 1 and not page._busy, "Image list")
        item = page.images.item(0)
        page.images.setCurrentItem(item)
        QTest.mouseClick(page.images.viewport(), Qt.MouseButton.LeftButton,
                         pos=page.images.visualItemRect(item).center())
        await_ui(app, lambda: page.canvas.width_px == 640 and not page._busy, "Full image")
        page.name.setText("Defects")
        page.create_btn.click()
        await_ui(app, lambda: page._set is not None and page._edit(), "Create set")
        page.labels.item(0).setCheckState(Qt.CheckState.Checked)
        page.new_class.setCurrentIndex(page.new_class.findData(cls["id"]))
        page.mode.setCurrentIndex(page.mode.findData("draw"))
        canvas = page.canvas
        canvas.fit()
        app.processEvents()
        a = canvas.mapFromScene(QPointF(40, 50))
        b = canvas.mapFromScene(QPointF(240, 220))
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=b)
        QTest.mouseMove(canvas.viewport(), a)
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=a)
        check(len(page._boxes) == 1, "Native pointer draw did not create bbox")
        for key, value in {"x":40, "y":50, "width":200, "height":170}.items():
            page.fields[key].setText(str(value))
        page.fields["height"].editingFinished.emit()
        canvas.zoom(1.2)
        canvas.fit()
        page.save_btn.click()
        await_ui(app, lambda: page._base is not None and not page._busy, "Save revision")
        sid = page._sid
        revision = api.get_revision(client, page._base)
        check(revision["image_labels"] == [{"class_id": cls["id"]}], "Labels not persisted")
        check(revision["objects"][0]["geometry"] == {"x":40,"y":50,"width":200,"height":170}, "Wrong original coordinates")
        page.labels.item(0).setCheckState(Qt.CheckState.Unchecked)
        api.save_revision(client, sid, {"base_revision_id": revision["id"], "operation_id": str(uuid4()),
                        "image_labels": revision["image_labels"], "objects": revision["objects"]})
        page.save_btn.click()
        await_ui(app, lambda: not page._busy and "Черновик" in page.status.text(), "Stale revision conflict")
        check(page._dirty and not page._labels, "Draft lost on conflict")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            window.gallery_nav.click()
        check(window.stack.currentWidget() is page, "Dirty tab guard failed")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            page.cancel_btn.click()
        await_ui(app, lambda: not page._busy and page._set["latest_revision_no"] == 2, "Reload conflict")
        window.gallery_nav.click()
        gallery = window.gallery
        await_ui(app, lambda: gallery.project.findData(pid) >= 0 and not gallery._busy, "Gallery project")
        gallery.project.setCurrentIndex(gallery.project.findData(pid))
        await_ui(app, lambda: gallery.list.count() == 1 and not gallery._busy, "Gallery asset")
        gallery.annotation_filter.setCurrentIndex(gallery.annotation_filter.findData('empty'))
        await_ui(app, lambda: not gallery._busy and gallery.list.count() == 0, 'Gallery empty filter')
        gallery.annotation_filter.setCurrentIndex(gallery.annotation_filter.findData('annotated'))
        await_ui(app, lambda: not gallery._busy and gallery.list.count() == 1, 'Gallery annotated filter')
        gallery.class_filter.setCurrentIndex(gallery.class_filter.findData(cls['id']))
        await_ui(app, lambda: not gallery._busy and gallery.list.count() == 1, 'Gallery class filter')
        check('Размечено' in gallery.list.item(0).text(), 'Gallery missing summary')
        gallery.list.setCurrentRow(0)
        gallery.annotate_btn.click()
        await_ui(app, lambda: window.stack.currentWidget() is page and not page._busy
                 and page._set is not None and page._base is not None, "Gallery shortcut")
        check(page._asset["id"] == asset["id"] and page._set["latest_revision_no"] == 2, "Wrong shortcut context")
        # Commit on real HTTP and simulate only the lost response at the client boundary.
        from frontend_2.app.api.client import ApiError
        actual_save = api.save_revision
        seen = []
        def lose_response(client, sid, command):
            result = actual_save(client, sid, command)
            seen.append(result)
            raise ApiError("Synthetic lost response after real commit")
        page.labels.item(0).setCheckState(Qt.CheckState.Unchecked)
        with patch.object(api, "save_revision", side_effect=lose_response):
            page.save_btn.click()
            await_ui(app, lambda: not page._busy and page._pending is not None, "Lost response pending state")
        check(len(seen) == 1 and api.list_revisions(client, sid)[0]["operation_id"] == page._pending["operation_id"],
              "Operation identity not preserved")
        page.reconcile_btn.click()
        await_ui(app, lambda: not page._busy and page._pending is None and page._set["latest_revision_no"] == 3,
                 "Reconcile saved operation")
        check(not page._labels, "Wrong recovered labels")
        old = page.history.item(page.history.count()-1)
        page.history.setCurrentItem(old)
        QTest.mouseClick(page.history.viewport(), Qt.MouseButton.LeftButton,
                         pos=page.history.visualItemRect(old).center())
        await_ui(app, lambda: not page._busy and page._historical, "Historical revision")
        check(not page.save_btn.isEnabled() and bool(page._labels), "Historical revision must be readonly")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            page.rebase_btn.click()
        await_ui(app, lambda: not page._busy and not page._historical and page._dirty, "Explicit rebase")
        page.save_btn.click()
        await_ui(app, lambda: not page._busy and page._set["latest_revision_no"] == 4, "Restore as new revision")
        check(api.get_revision(client, revision["id"]) == revision, "Old revision changed")
        await_ui(app, lambda: not window._threads, "Qt thread cleanup")
    finally:
        window.annotations.reset()
        window.close()
        app.processEvents()
    (root / "stage4-qt-annotation.pass").write_text(provider, encoding="utf-8")
    print(f"STAGE 4 Qt annotation native controls and HTTP {provider} PASS", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, RuntimeError, ValueError, OSError) as exc:
        print(f"STAGE 4 Qt FAIL: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
        raise SystemExit(1) from None
