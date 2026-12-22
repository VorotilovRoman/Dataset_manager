"""Native MainWindow jobs E2E against the isolated real-provider GUI server."""
from copy import deepcopy
from hashlib import sha256
import json
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from PIL import Image
from PySide6.QtWidgets import QApplication
from frontend_2.app.api.client import ApiClient, ApiError
from frontend_2.app.api import assets, annotations, datasets as ds, jobs as api
from frontend_2.app.qt_runtime import configure_font_directory
from frontend_2.app.ui.main_window import MainWindow
from scripts.run_stage3_qt_gui_case import await_ui, check, get_env


def main():
    base, token, provider, root=get_env()
    configure_font_directory()
    app=QApplication.instance() or QApplication(["stage6-jobs"])
    from frontend_2.app.ui.theme import STYLE
    app.setStyleSheet(STYLE)
    client=ApiClient(base,token,timeout=8)
    check(client.storage_status()["provider"]=={"sqlite":"sqlite","postgres":"postgresql","s3":"s3-compatible"}[provider],"Wrong provider")
    pid=client.create_project({"name":"GUI jobs","slug":"gui-"+uuid4().hex})["id"]
    cls=client.create_class(pid,{"name":"Pinned class","code":"PINNED","kind":"object","color_hex":"#123456"})
    source=root/"job-fixture.png"
    Image.new("RGB",(12,9),(42,31,80)).save(source)
    asset=assets.upload(client,pid,[str(source)])["asset"]
    scope=annotations.create_set(client,pid,asset["id"],"Historical","detection")
    pin=annotations.save_revision(client,scope["id"],{"base_revision_id":None,"operation_id":str(uuid4()),
              "image_labels":[],"objects":[{"id":str(uuid4()),"class_id":cls["id"],"kind":"bbox",
              "geometry":{"x":1,"y":1,"width":2,"height":2}}]})
    dataset=ds.create_dataset(client,pid,"GUI corpus",None)
    items=[{"asset_id":asset["id"],"annotation_revision_id":pin["id"],"split":"train"}]
    filled=ds.save_items(client,ds.create_draft(client,dataset),items)
    published=ds.publish(client,filled["id"],{"expected_revision":filled["revision"],"operation_id":str(uuid4()),"allow_unannotated":False})
    draft=ds.save_items(client,ds.create_draft(client,ds.get_dataset(client,dataset["id"])),items)
    annotations.save_revision(client,scope["id"],{"base_revision_id":pin["id"],"operation_id":str(uuid4()),"image_labels":[],"objects":[]})
    try:
        api.list_jobs(ApiClient(base,"wrong-token-for-test"))
    except ApiError as exc:
        check(exc.status==401,"Wrong auth status")
    else:
        raise AssertionError("Unauthenticated job list")
    window=None
    def open_window():
        w=MainWindow(show_connect_dialog=False)
        w.resize(1200,850)
        w.show()
        w._client=client
        w._session+=1
        w.refresh_status(initial=True)
        await_ui(app,lambda:w.jobs._connected and not w._request_in_progress,"Connect",timeout=30)
        w.jobs_nav.click()
        await_ui(app,lambda:not w.jobs._busy and w.jobs._page is not None,"Jobs catalog",timeout=30)
        return w
    def select(combo,identifier):
        idx=combo.findData(identifier)
        check(idx>=0,"Missing selection")
        combo.setCurrentIndex(idx)
    try:
        window=open_window()
        page=window.jobs
        def wait(pred,reason):
            await_ui(app,lambda:not page._busy and pred(),reason,timeout=45)
        def click(button):
            wait(button.isEnabled,"Disabled action: "+button.text())
            button.click()
        select(page.project,pid)
        wait(lambda:page.dataset.findData(dataset["id"])>=0,"Datasets")
        select(page.dataset,dataset["id"])
        wait(lambda:page._version and page._version["id"]==published["id"],"Published default")
        check(page.format_policy.currentData()=="skip","Unexpected conversion default")
        page.format_policy.setCurrentIndex(page.format_policy.findData("png"))
        original=api.admit
        accepted=[]
        seen=[]
        def lost(c,pending):
            seen.append(deepcopy(pending))
            result=original(c,pending)
            accepted.append(result["id"])
            raise ApiError("Simulated lost accepted response")
        with patch.object(api,"admit",lost):
            click(page.export_btn)
            wait(lambda:page._pending is not None and bool(accepted),"Lost accepted response")
        pending=deepcopy(page._pending)
        check(pending==seen[0],"Pending key or request lost")
        check(pending["command"]["unsupported_format"]=="png","Conversion policy lost")
        click(page.replay_btn)
        wait(lambda:page._job and page._job["id"]==accepted[0] and page._job["state"]=="completed","Replay completed")
        check(api.list_jobs(client)["total"]==1,"Duplicate admission")
        check(page._pending is None,"Accepted pending not cleared")
        click(page.detail_btn)
        wait(lambda:page._detail and "exported_counts" in page._detail,"Export summary")
        check(page._detail["items"][0]["name"]=="Pinned class","Wrong pinned mapping")
        job=deepcopy(page._job)
        dest=root/"verified.zip"
        # Use a bad expected descriptor. Transport must fail without publishing.
        page._job={**job,"artifact":{**job["artifact"],"sha256":"0"*64}}
        page.save(str(dest))
        wait(lambda:bool(page.error.text()),"Wrong SHA refused")
        check(not dest.exists(),"Corrupt download published")
        page._job=job
        page.save(str(dest))
        wait(lambda:dest.exists(),"Download")
        raw=dest.read_bytes()
        check(len(raw)==job["artifact"]["byte_size"] and sha256(raw).hexdigest()==job["artifact"]["sha256"],"Wrong downloaded bytes")
        with ZipFile(dest) as z:
            manifest=json.loads(z.read("manifest.json"))
            check(manifest["items"][0]["annotation_revision_id"]==pin["id"],"Wrong historical pin")
            check(z.read(manifest["items"][0]["image_path"])==source.read_bytes(),"Original changed")
            check(z.read(manifest["items"][0]["label_path"]).startswith(b"0 "),"Wrong BBox mapping")
        page.save(str(dest))
        check(dest.read_bytes()==raw,"Existing file overwritten")
        select(page.version,draft["id"])
        wait(lambda:page._version and page._version["id"]==draft["id"],"Draft loaded")
        check(not page.export_btn.isEnabled(),"Implicit draft export")
        page.draft.setChecked(True)
        click(page.export_btn)
        wait(lambda:page._job and page._job["id"]!=job["id"] and page._job["state"]=="running","Running draft")
        cancelled=page._job["id"]
        click(page.cancel_btn)
        wait(lambda:page._job["state"]=="cancelled","Cancelled")
        page.nulls.setChecked(True)
        click(page.export_btn)
        wait(lambda:page._job["id"]!=cancelled and page._job["state"]=="failed","Retryable fault")
        check(page.retry_btn.isEnabled(),"Retry unavailable")
        click(page.retry_btn)
        wait(lambda:page._job["state"]=="completed" and page._job["attempt"]==2,"Retry completed")
        retried=page._job["id"]
        click(page.integrity_btn)
        wait(lambda:page._job["id"]!=retried and page._job["state"]=="completed","Integrity completed")
        jid=page._job["id"]
        click(page.detail_btn)
        wait(lambda:page._detail and page._detail.get("status")=="pass","Integrity result")
        report=root/"integrity.json"
        page.save(str(report))
        wait(report.exists,"Report saved")
        check(json.loads(report.read_bytes())["status"]=="pass","Wrong report")
        check(window.close(),"Close first window")
        window=open_window()
        page=window.jobs
        row=next(i for i,j in enumerate(page._page["items"]) if j["id"]==jid)
        page.table.setCurrentCell(row,0)
        wait(lambda:page._job and page._job["id"]==jid,"Reopened job")
        click(page.detail_btn)
        wait(lambda:page._detail and page._detail.get("status")=="pass","Reopened integrity report")
        check(api.list_jobs(client)["total"]==4,"Unexpected job count")
        check(not list(root.glob(".idm-job-*.part")),"Temporary download leaked")
        # Reproduce a 2/1/0 split where every saved item is missing its pin.
        corpus = ds.create_dataset(client, pid, "Pin recovery", None)
        rows, pins = [], {}
        for i in range(3):
            image = root/f"recovery-{i}.png"
            Image.new("RGB",(32,24),(50+i,60,70)).save(image)
            aid = assets.upload(client,pid,[str(image)])["asset"]["id"]
            group = annotations.create_set(client,pid,aid,"Recovery","detection")
            revision = annotations.save_revision(client,group["id"],{
                "base_revision_id":None,"operation_id":str(uuid4()),"image_labels":[],
                "objects":[{"id":str(uuid4()),"class_id":cls["id"],"kind":"bbox",
                            "geometry":{"x":3,"y":2,"width":10,"height":12}}]})
            pins[aid] = revision["id"]
            rows.append({"asset_id":aid,"annotation_revision_id":None,"split":"train" if i < 2 else "val"})
        blank = ds.save_items(client,ds.create_draft(client,corpus),rows)
        select(page.project,pid)
        wait(lambda: page.dataset.findData(corpus["id"]) >= 0, "Recovery dataset")
        select(page.dataset,corpus["id"])
        wait(lambda: page.version.findData(blank["id"]) >= 0, "Recovery version")
        select(page.version,blank["id"])
        wait(lambda: page._version and page._version["id"] == blank["id"], "Recovery stats")
        page.draft.setChecked(True)
        page.nulls.setChecked(True)
        check(not page.export_btn.isEnabled() and "0 из 3" in page.version_info.text(), "Empty YOLO export enabled")
        page.submit_export()
        check(api.list_jobs(client)["total"]==4, "Empty job submitted")
        check(page.version_info.height() >= page.version_info.heightForWidth(page.version_info.width()),
              "Export hint is clipped")
        click(page.edit_btn)
        editor = window.datasets
        def loaded(predicate, reason):
            await_ui(app,lambda:not editor._busy and predicate(),reason,timeout=45)
        loaded(lambda:editor._version and editor._version["id"]==blank["id"], "Open exact draft")
        editor.tabs.setCurrentIndex(2)
        editor.validate_btn.click()
        loaded(lambda:editor._report and not editor._report["valid"],"Unpinned validation")
        check(editor.pin_many.isVisible() and editor.pin_many.property("suggested"),"Missing pin suggestion")
        check(editor.validation.isVisible() and "Без ревизии 3" in editor.validation.text(),"Missing validation counts")
        editor.pin_many.click()
        loaded(lambda:editor._dirty,"Pin items")
        check(editor.save_btn.property("suggested"),"Missing save suggestion")
        editor.save_btn.click()
        loaded(lambda:not editor._dirty and editor._version["revision"] > blank["revision"],"Save pins")
        saved = ds.read_items(client,editor._version)
        expected = sorted((dict(row,annotation_revision_id=pins[row["asset_id"]]) for row in rows),
                          key=lambda row:row["asset_id"])
        check(saved == expected,"Split or pins changed")
        saved_version = editor._version
        editor.validate_btn.click()
        loaded(lambda:editor._report and editor._report["valid"],"Empty test split must only warn")
        window.jobs_nav.click()
        wait(lambda:"3 из 3" in page.version_info.text(), "Refresh pinned version after return")
        check(not page.draft.isChecked(), "Draft consent survived revision change")
        page.draft.setChecked(True)
        check(page.export_btn.isEnabled() and page.export_btn.property("suggested"), "Missing export suggestion")
        ds.publish(client,blank["id"],{"expected_revision":saved_version["revision"],
                   "operation_id":str(uuid4()),"allow_unannotated":False})
        click(page.version_refresh)
        wait(lambda:page._version and page._version["state"]=="published", "Select corrected publication")
        click(page.export_btn)
        wait(lambda:page._job and page._job["id"]!=jid and page._job["state"]=="completed","Recovery export")
        recovered = root/"recovered.zip"
        page.save(str(recovered))
        wait(recovered.exists, "Recovery download")
        with ZipFile(recovered) as archive:
            result = json.loads(archive.read("manifest.json"))
            check(result["exported_counts"] == {"train":2,"val":1,"test":0}, "Wrong recovery split")
            check(len(result["items"]) == 3, "Missing exported images")
            for item, expected_item in zip(sorted(result["items"],key=lambda row:row["asset_id"]), expected):
                check(all(item[k] == value for k,value in expected_item.items()),"Exported pin or split changed")
                check(archive.read(item["label_path"]).startswith(b"0 "), "Missing recovered bbox")
        print("STAGE6 PYSIDE6 JOBS FLOW PASS - verified ZIP/pins, same-key replay, actual cancel/retry, integrity and reopen",flush=True)
    finally:
        if window is not None:
            check(window.close(),"Window cleanup")
            check(not window._threads and not window._callbacks,"Worker leak")
    (root/"stage6-qt-jobs.pass").write_text(provider,encoding="utf-8")


if __name__=="__main__":
    main()
