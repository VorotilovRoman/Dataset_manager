"""Native Qt workspace, real HTTP/provider; only the response loss is injected."""
from uuid import uuid4
from unittest.mock import patch

from PIL import Image
from PySide6.QtWidgets import QApplication, QMessageBox

from frontend_2.app.api import annotations, assets, datasets as api
from frontend_2.app.api.client import ApiClient, ApiError
from frontend_2.app.qt_runtime import configure_font_directory
from frontend_2.app.ui.main_window import MainWindow
from scripts.run_stage3_qt_gui_case import await_ui, check, get_env


def main():
    base, token, provider, root = get_env()
    configure_font_directory()
    app = QApplication.instance() or QApplication(["stage5-datasets"])
    client = ApiClient(base, token, timeout=8)
    check(client.storage_status()["provider"] == {"sqlite":"sqlite","postgres":"postgresql","s3":"s3-compatible"}[provider], "Wrong provider")
    suffix = uuid4().hex[:8]
    pid = client.create_project({"name":"Qt dataset "+suffix,"slug":"qt-dataset-"+suffix})["id"]
    other = client.create_project({"name":"Other "+suffix,"slug":"qt-other-"+suffix})["id"]
    cls = client.create_class(pid, {"name":"Historical defect","code":"DEFECT","color_hex":"#FF0000","kind":"both"})
    image_rows = []
    for index in range(21):
        path = root / f"dataset-{index:02}.png"
        with Image.new("RGB", (40,28), (index,55,100)) as image:
            image.save(path)
        image_rows.append(assets.upload(client,pid,[str(path)])["asset"])
    first, second = image_rows[:2]
    aset = annotations.create_set(client,pid,first["id"],"History","mixed")
    first_rev = annotations.save_revision(client,aset["id"],{
        "base_revision_id":None,"operation_id":str(uuid4()),
        "image_labels":[{"class_id":cls["id"]}],
        "objects":[{"id":str(uuid4()),"class_id":cls["id"],"kind":"bbox",
                    "geometry":{"x":1,"y":1,"width":2,"height":2}}]})
    annotations.save_revision(client,aset["id"],{
        "base_revision_id":first_rev["id"],"operation_id":str(uuid4()),"image_labels":[],"objects":[]})
    window = MainWindow(show_connect_dialog=False)
    window.resize(1350,850)
    page = window.datasets

    def wait(predicate, reason):
        await_ui(app, lambda: not page._busy and predicate(), reason, timeout=35)

    def select(field, identifier):
        idx = field.findData(identifier)
        check(idx >= 0, "Missing selection: " + str(identifier))
        field.setCurrentIndex(idx)

    def button(btn):
        check(btn.isEnabled(), "Disabled action: " + btn.text())
        btn.click()

    def choose_item(aid):
        row = next(i for i, item in enumerate(page._items) if item["asset_id"] == aid)
        page.items.setCurrentCell(row-page._offset, 0)

    def pin(aid, revision):
        choose_item(aid)
        button(page.pin_btn)
        wait(lambda: page._pin_asset == aid, "Annotation sets")
        check(not page.apply_pin.isEnabled(), "Implicit null pin allowed")
        if revision:
            select(page.sets, aset["id"])
            wait(lambda: page.revisions.findData(revision)>=0, "Historical revisions")
        select(page.revisions, revision or "__null__")
        button(page.apply_pin)

    def split(aid, value):
        choose_item(aid)
        select(page.split, value)
        button(page.split_btn)

    def save():
        button(page.save_btn)
        wait(lambda: not page._dirty and not page._refresh, "Save draft")

    def search(name, aid):
        page.search.setText(name)
        button(page.search_btn)
        wait(lambda: page.gallery.count()==1, "Filtered gallery")
        check(page.gallery.item(0).data(256) == aid, "Incorrect gallery asset")
        check(not page.gallery.item(0).icon().isNull(), "Missing preview")
        page.gallery.setCurrentRow(0)
        button(page.add_btn)

    try:
        window.show()
        window._client = client
        window._session += 1
        window.refresh_status(initial=True)
        await_ui(app, lambda: page._connected and not window._request_in_progress, "Connect")
        window.datasets_nav.click()
        wait(lambda: page.project.findData(pid)>=0, "Projects")
        select(page.project,pid)
        wait(lambda: page._pid==pid and page.gallery.count()==20, "First gallery page")
        page.name.setText("Qt dataset "+suffix)
        page.description.setText("Description")
        button(page.create_btn)
        wait(lambda: page._dataset is not None, "Create dataset")
        did = page._dataset["id"]
        page.name.setText("Renamed "+suffix)
        button(page.edit_btn)
        wait(lambda: page._dataset["name"]=="Renamed "+suffix, "Rename")
        button(page.draft_btn)
        wait(lambda: page._version is not None, "First draft")
        vid = page._version["id"]
        page.search.setText("unapplied")
        button(page.gallery_next)
        wait(lambda: page.gallery.count()==1 and page._gallery["offset"]==20, "Next gallery page")
        button(page.gallery_prev)
        wait(lambda: page.gallery.count()==20 and page._gallery["offset"]==0, "Previous gallery page")
        search("dataset-00.png",first["id"])
        search("dataset-01.png",second["id"])
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.No):
            window.gallery_nav.click()
        check(window.stack.currentWidget() is page, "Dirty navigation guard")
        pin(first["id"],first_rev["id"])
        pin(second["id"],None)
        split(first["id"],"train")
        split(second["id"],"val")
        save()
        rows = api.read_items(client,api.get_version(client,vid))
        check(next(r for r in rows if r["asset_id"]==first["id"])["annotation_revision_id"]==first_rev["id"],"Pin must not become latest")
        check(page.totals.item(0,1).text()=="2" and page.totals.item(0,2).text()=="1"
              and page.totals.item(0,4).text()=="1" and page.totals.item(0,5).text()=="1"
              and page.totals.item(0,6).text()=="1"
              and page.totals.item(0,7).text()==str(first["byte_size"]+second["byte_size"]), "Exact totals")
        button(page.validate_btn)
        wait(lambda: page._report is not None, "Blocking validation")
        check(not page._report["valid"] and not page.publish_btn.isEnabled(), "Null policy bypassed")
        page.allow.setChecked(True)
        button(page.validate_btn)
        wait(lambda: page._report and page._report["valid"], "Explicit policy")

        split(first["id"],"test")
        api.save_items(client,api.get_version(client,vid),rows)
        button(page.save_btn)
        wait(lambda: page._refresh, "CAS conflict")
        check(page._dirty and api.read_items(client,api.get_version(client,vid))==rows, "Conflict overwrote provider")
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            button(page.refresh_btn)
        wait(lambda: not page._dirty and not page._refresh, "Reconcile composition")

        choose_item(second["id"])
        button(page.remove_btn)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            button(page.refresh_btn)
        wait(lambda: len(page._items)==2 and not page._dirty,"Cancel local exclusion")
        choose_item(second["id"])
        button(page.remove_btn)
        save()
        check(len(api.read_items(client,api.get_version(client,vid)))==1, "Persist exclusion")
        check(any(row["asset"]["id"]==second["id"] for row in assets.list_assets(client,project_id=pid,q="dataset-01.png")["items"]), "Excluded original lost")
        page.gallery.setCurrentRow(0)
        button(page.add_btn)
        split(second["id"],"val")
        save()
        page.seed.setText("9223372036854775807")
        button(page.auto_btn)
        wait(lambda: (page._version.get("split_provenance") or {}).get("seed")=="9223372036854775807", "int64 seed")
        page.allow.setChecked(True)
        button(page.validate_btn)
        wait(lambda: page._report and page._report["valid"],"Validate for publish")
        actual_publish = api.publish
        commands = []
        def lose(c,v,command):
            commands.append(dict(command))
            actual_publish(c,v,command)
            raise ApiError("Synthetic lost response after real publish")
        with patch.object(api,"publish",side_effect=lose), patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            button(page.publish_btn)
            wait(lambda: page._pending and page._refresh, "Lost publish response")
        check(commands[0]==page._pending, "Pending command changed")
        def retry(c,v,command):
            commands.append(dict(command))
            return actual_publish(c,v,command)
        with patch.object(api,"publish",side_effect=retry):
            button(page.retry_btn)
            wait(lambda: page._pending is None and page._version["state"]=="published","Exact replay")
        check(commands[0]==commands[1], "Retry command differs")
        published = api.get_version(client,vid)
        check(not page.save_btn.isEnabled() and not page.publish_btn.isEnabled(),"Published writable")
        check(page.classes.item(0,0).text()=="Historical defect (DEFECT)","Missing historical class")
        client.patch_class(cls["id"],{"name":"Current name"},cls["revision"])
        button(page.refresh_btn)
        wait(lambda: page._version["state"]=="published","Refresh history")
        check(page.classes.item(0,0).text()=="Historical defect (DEFECT)","Class snapshot changed")
        button(page.draft_btn)
        wait(lambda: page._version["version_no"]==2,"Next draft")
        check(api.get_version(client,vid)==published,"Published record changed")
        check(next(r for r in page._items if r["asset_id"]==first["id"])["annotation_revision_id"]==first_rev["id"],"Copied pin changed")
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            button(page.archive_btn)
        wait(lambda: bool(page._dataset["deleted_at"]),"Archive")
        select(page.version,vid)
        wait(lambda: page._version["id"]==vid,"Read archived history")
        check(not page.draft_btn.isEnabled() and not page.save_btn.isEnabled(),"Archived record writable")
        select(page.project,other)
        wait(lambda: page._pid==other and page.dataset.count()==1,"Project isolation")
        page.archived.setChecked(False)
        wait(lambda: not page.archived.isChecked(),"Disable archived filter")
        select(page.project,pid)
        wait(lambda: page._pid==pid and page.dataset.count()==1,"Archived hidden")
        page.archived.setChecked(True)
        wait(lambda: page.archived.isChecked() and page.dataset.findData(did)>=0,"Archived visible")
        select(page.dataset,did)
        wait(lambda: page._dataset and page._dataset["id"]==did,"Reopen archive")
        select(page.version,vid)
        wait(lambda: page._version["id"]==vid,"Historical version selected")
        check(api.get_version(client,vid)==published,"History changed")
    finally:
        page.reset()
        window.close()
        app.processEvents()
        check(not window._threads, "Qt worker cleanup incomplete")
    (root/"stage5-qt-dataset.pass").write_text(provider,encoding="utf-8")
    print("STAGE 5 QT DATASET WORKSPACE PASS",flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
