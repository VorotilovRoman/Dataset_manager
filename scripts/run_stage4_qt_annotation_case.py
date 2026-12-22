"""Native embedded annotation E2E on the existing attested isolated runner."""
import os
import sys
from uuid import uuid4
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QPoint, QPointF, QTimer, Qt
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
        if os.getenv("IDM_STAGE4_VERIFY_SCALE") == "1":
            check(abs(page.canvas.devicePixelRatioF() - 1.25) < 0.01, "Scaled Qt device ratio not applied")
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
        second = client.create_class(pid, {"name": "Alternate", "code": "ALT",
                                     "color_hex": "#008844", "kind": "both"})
        page.cancel_btn.click()
        await_ui(app, lambda: not page._busy and page.new_class.findData(second["id"]) >= 0, "Refresh classes")
        user = Qt.ItemDataRole.UserRole
        def label_item(cid):
            return next(page.labels.item(i) for i in range(page.labels.count())
                        if page.labels.item(i).data(user) == cid)
        label_item(second["id"]).setCheckState(Qt.CheckState.Checked)
        page.mode.setCurrentIndex(page.mode.findData("select"))
        canvas.fit()
        app.processEvents()
        def drag(x1, y1, x2, y2):
            a = canvas.mapFromScene(QPointF(x1, y1))
            b = canvas.mapFromScene(QPointF(x2, y2))
            QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=a)
            QTest.mouseMove(canvas.viewport(), b)
            QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=b)
        drag(120, 100, 160, 130)
        g = dict(page._boxes[0]["geometry"])
        check(abs(g["x"]-80)<5 and abs(g["y"]-80)<5, "Native move did not change original coordinates")
        drag(g["x"]+g["width"], g["y"]+g["height"],
             g["x"]+g["width"]+40, g["y"]+g["height"]+30)
        g = dict(page._boxes[0]["geometry"])
        check(abs(g["width"]-240)<5 and abs(g["height"]-200)<5, "Native resize failed")
        page.object_class.setCurrentIndex(page.object_class.findData(second["id"]))
        check(page._boxes[0]["class_id"] == second["id"], "Reclassification failed")
        page.show_boxes.setChecked(False)
        check(not canvas._overlays, "Hidden boxes still rendered")
        page.show_boxes.setChecked(True)
        page.show_names.setChecked(False)
        check(len(canvas._overlays) == 5, "Expected rectangle and four corner handles without label")
        page.show_names.setChecked(True)
        check(len(canvas._overlays) == 6, "Expected label, rectangle and four handles")
        canvas.zoom(3)
        app.processEvents()
        page.mode.setCurrentIndex(page.mode.findData("pan"))
        canvas.horizontalScrollBar().setValue(canvas.horizontalScrollBar().maximum()//2)
        start = canvas.horizontalScrollBar().value()
        center = canvas.viewport().rect().center()
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(canvas.viewport(), center + QPoint(30, 0))
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=center + QPoint(30, 0))
        check(canvas.horizontalScrollBar().value() != start, "Native pan failed")
        canvas.fit()
        check(page._boxes[0]["geometry"] == g, "Viewport altered original geometry")
        page.save_btn.click()
        await_ui(app, lambda: not page._busy and page._set["latest_revision_no"] == 5, "Save native edits")
        fifth = api.get_revision(client, page._base)
        check({label["class_id"] for label in fifth["image_labels"]} == {cls["id"],second["id"]}, "Multi-label mismatch")
        check(fifth["objects"][0] == {**revision["objects"][0], "class_id":second["id"], "geometry":g},
              "Pointer geometry or identity changed in storage")
        label_item(second["id"]).setCheckState(Qt.CheckState.Unchecked)
        seen.clear()
        with patch.object(api, "save_revision", side_effect=lose_response):
            page.save_btn.click()
            await_ui(app, lambda: not page._busy and page._pending is not None, "Retry pending")
        pending = page._pending["operation_id"]
        page.save_btn.click()
        await_ui(app, lambda: not page._busy and page._set["latest_revision_no"] == 6, "Explicit retry")
        check(api.get_revision(client, page._base)["operation_id"] == pending, "Retry operation changed")
        client.archive_class(second["id"], second["revision"])
        page.cancel_btn.click()
        await_ui(app, lambda: not page._busy and not page._compatible(), "Archived class refresh")
        check(not page.save_btn.isEnabled(), "Archived object accepted for save")
        page.objects.setCurrentRow(0)
        page.delete_btn.click()
        page.save_btn.click()
        await_ui(app, lambda: not page._busy and page._set["latest_revision_no"] == 7, "Remove archived object")
        for kind in ("classification", "detection"):
            page.kind.setCurrentIndex(page.kind.findData(kind))
            page.name.setText(kind)
            page.create_btn.click()
            await_ui(app, lambda: not page._busy and page._set and page._set["task_kind"] == kind, "Create " + kind)
            if kind == "classification":
                check(not canvas.can_draw, "Classification permits bbox")
                label_item(cls["id"]).setCheckState(Qt.CheckState.Checked)
            else:
                check(page.labels.count() == 0, "Detection permits image labels")
                page.new_class.setCurrentIndex(page.new_class.findData(cls["id"]))
                page.mode.setCurrentIndex(page.mode.findData("draw"))
                canvas.fit()
                app.processEvents()
                drag(50, 60, 150, 160)
                check(len(page._boxes) == 1, "Detection draw failed")
            page.save_btn.click()
            await_ui(app, lambda: not page._busy and page._set["latest_revision_no"] == 1, "Save " + kind)
            saved = api.get_revision(client, page._base)
            check(len(saved["image_labels"]) == (1 if kind == "classification" else 0), "Wrong task labels")
            check(len(saved["objects"]) == (1 if kind == "detection" else 0), "Wrong task objects")
        check(api.get_revision(client, revision["id"]) == revision, "Original revision changed")
        # Recolor current class, then inspect the actual historical rectangle and text.
        page.sets.setCurrentIndex(page.sets.findData(sid))
        await_ui(app, lambda: not page._busy and page._sid == sid and page._set["latest_revision_no"] == 7,
                 "Return to mixed set")
        client.patch_class(cls["id"], {"name":"Renamed defect", "color_hex":"#2244FF"}, cls["revision"])
        page.cancel_btn.click()
        await_ui(app, lambda: not page._busy and any(c["name"] == "Renamed defect" for c in page._classes),
                 "Refresh renamed class")
        old = page.history.item(page.history.count()-1)
        page.history.setCurrentItem(old)
        QTest.mouseClick(page.history.viewport(), Qt.MouseButton.LeftButton,
                         pos=page.history.visualItemRect(old).center())
        await_ui(app, lambda: not page._busy and page._historical, "Historical color")
        check(canvas._overlays[0].pen().color().name() == "#ff0000", "Wrong historical stroke")
        check(canvas._overlays[1].text() == "Defect", "Wrong historical label")
        old_geometry = dict(page._boxes[0]["geometry"])
        window.resize(1500, 950)
        app.processEvents()
        canvas.fit()
        check(page._boxes[0]["geometry"] == old_geometry, "Resize changed geometry")
        check(not page.save_btn.isEnabled(), "Historical revision editable")

        window.gallery_nav.click()
        await_ui(app, lambda: not gallery._busy, "Gallery before membership")
        gallery.project.setCurrentIndex(gallery.project.findData(""))
        await_ui(app, lambda: not gallery._busy and gallery.list.count() == 1, "Global gallery")
        failures = []
        def membership_case():
            try:
                viewer = gallery._viewer
                check(viewer is not None, "Viewer missing")
                await_ui(app, lambda: viewer.linked_projects.findData(pid) >= 0
                         and viewer.available_projects.isEnabled(), "Membership loaded")
                viewer.linked_projects.setCurrentIndex(viewer.linked_projects.findData(pid))
                with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                    viewer.detach_button.click()
                await_ui(app, lambda: viewer.linked_projects.findData(pid) < 0
                         and viewer.available_projects.isEnabled(), "Detach annotated image")
                detached = api.get_set(client, sid)
                check(not detached["is_editable"] and detached["latest_revision_no"] == 7, "Detached history changed")
                try:
                    api.save_revision(client, sid, {"base_revision_id":detached["latest_revision_id"],
                                      "operation_id":str(uuid4()), "image_labels":[], "objects":[]})
                except ApiError as error:
                    check(error.status == 409, "Wrong detached save status")
                else:
                    raise AssertionError("Detached save succeeded")
                viewer.available_projects.setCurrentIndex(viewer.available_projects.findData(pid))
                viewer.attach_button.click()
                await_ui(app, lambda: viewer.linked_projects.findData(pid) >= 0
                         and viewer.detach_button.isEnabled(), "Reattach annotated image")
            except Exception as exc:
                failures.append(exc)
            finally:
                if gallery._viewer is not None:
                    gallery._viewer.accept()
        QTimer.singleShot(0, membership_case)
        gallery.list.itemDoubleClicked.emit(gallery.list.item(0))
        check(not failures, str(failures[0]) if failures else "")
        await_ui(app, lambda: not gallery._busy and not window._threads, "Viewer cleanup")
        gallery.project.setCurrentIndex(gallery.project.findData(pid))
        await_ui(app, lambda: not gallery._busy and gallery.list.count() == 1, "Relinked project gallery")
        gallery.list.setCurrentRow(0)
        gallery.annotate_btn.click()
        await_ui(app, lambda: not page._busy and page._set is not None and page._set["is_editable"], "Reopen relinked editor")
        page.sets.setCurrentIndex(page.sets.findData(sid))
        await_ui(app, lambda: not page._busy and page._sid == sid and page._set["latest_revision_no"] == 7,
                 "Relinked mixed history")
        check(page._edit() and api.get_revision(client, revision["id"]) == revision, "Relink lost original history")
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
