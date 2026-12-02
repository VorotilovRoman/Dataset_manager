"""Real offscreen PySide6 MainWindow + worker QThreads + Asset HTTP E2E.

Only invoked by run_stage3_qt_provider_e2e.py after fail-closed empty storage
attestation. Test credentials and base URL arrive by subprocess ENV only.
Creates its own project(s) via real API to set up GUI; gallery itself
exercises real user-triggered upload/search/preview/zoom/download.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch
from uuid import uuid4

from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton

from frontend_2.app.api import assets as asset_api
from scripts.stage3_qt_e2e_diagnostics import format_gallery_gate
from scripts.run_stage3_tcp_abort_sqlite import start_proxy
from frontend_2.app.api.client import ApiClient, ApiError
from frontend_2.app.qt_runtime import configure_font_directory
from frontend_2.app.ui.gallery_page import ImageDialog
from frontend_2.app.ui.main_window import MainWindow


def check(condition: bool, reason: str) -> None:
    if not condition:
        raise AssertionError(reason)


def await_ui(app: QApplication, predicate, reason: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("PySide6 E2E: " + reason)


def get_env() -> tuple[str, str, str, Path]:
    base = os.environ.get("IDM_STAGE3_QT_E2E_BASE_URL", "")
    token = os.environ.get("IDM_STAGE3_QT_E2E_TOKEN", "")
    provider = os.environ.get("IDM_STAGE3_QT_E2E_PROVIDER", "")
    root = Path(os.environ.get("IDM_STAGE3_QT_E2E_DIR", "/")).resolve()
    if (provider not in ("sqlite", "postgres", "s3")
            or not base.startswith("http://127.0.0.1:")
            or not token.startswith("idm-stage3i-qt-")
            or not root.is_dir() or not root.name.startswith("idm-stage3-")):
        raise RuntimeError("Refusing Qt E2E without isolated test environment")
    return base, token, provider, root


def image_png(path: Path) -> bytes:
    with Image.new("RGB", (40, 28), (31, 102, 183)) as image:
        image.putpixel((3, 4), (250, 13, 51))
        image.save(path, format="PNG")
    return path.read_bytes()


def main() -> int:
    base, token, provider, root = get_env()
    configure_font_directory()
    app = QApplication.instance() or QApplication(["stage3_qt_e2e"])
    client = ApiClient(base, token, timeout=8)
    doc = client.storage_status()
    expected = {"sqlite": "sqlite", "postgres": "postgresql",
                "s3": "s3-compatible"}[provider]
    check(doc["provider"] == expected, "Wrong provider in Qt child")
    suffix = uuid4().hex[:10]
    source = root / f"stage3-ui-{suffix}.png"
    original = image_png(source)
    destination = root / f"retrieved-{suffix}.png"
    window = None
    projects: list[str] = []
    asset_id: str | None = None
    try:
        created = client.create_project({
            "name": "Stage 3 Qt isolated UI " + suffix,
            "slug": "stage3-qt-" + suffix,
        })
        project_id = created["id"]
        projects.append(project_id)

        window = MainWindow(show_connect_dialog=False)
        window.show()
        window._client = client
        window._session += 1
        window._show_page(3)
        window.refresh_status(initial=True)
        page = window.gallery

        await_ui(
            app,
            lambda: page._connected and not page._busy
            and page.project.findData(project_id) >= 0,
            "MainWindow failed to connect and list real project")
        check(expected in window.connection_state.text(),
              "GUI connection label does not match backend")
        index = page.project.findData(project_id)
        page.project.setCurrentIndex(index)
        await_ui(
            app,
            lambda: page._connected and not page._busy
            and page.upload_btn.isEnabled(),
            "Gallery did not select project")

        # Test the native Qt upload-button path with real HTTP through
        # MainWindow/ApiThread. Do not silently retry: that could hide a
        # duplicate upload or turn a failed write into a false PASS.
        check(page.project.currentData() == project_id,
              "Qt gallery selected an unexpected project before upload")
        check(page.upload_btn.isEnabled(),
              "Qt gallery upload button was disabled before click")

        def upload_diagnostics() -> str:
            try:
                state = asset_api.list_assets(client, project_id=project_id)
                backend_total: int | str = state.get("total", "invalid")
            except ApiError as exc:
                backend_total = f"HTTP_{exc.status or 'unavailable'}"
            return format_gallery_gate(
                "Qt PNG upload", busy=page._busy,
                connected=page._connected, list_count=page.list.count(),
                row_count=len(page._rows),
                selected_project=page.project.currentData() == project_id,
                active_workers=len(window._threads),
                backend_asset_total=backend_total,
                ui_status=page.status.text(),
                secrets=(token, str(root), base),
            )

        with patch.object(
            QFileDialog, "getOpenFileNames",
            return_value=([str(source)], "PNG")
        ):
            page.upload_btn.click()

        def uploaded_and_displayed() -> bool:
            # Fail promptly if real API/client returned an error rather than
            # burning the entire gate timeout without the HTTP status.
            if (not page._busy
                    and page.status.text().startswith("Ошибка:")):
                raise AssertionError(upload_diagnostics())
            return (
                not page._busy and page.list.count() == 1
                and len(page._rows) == 1
            )

        try:
            await_ui(app, uploaded_and_displayed,
                     "Qt gallery did not upload genuine PNG", timeout=35)
        except AssertionError as exc:
            raise AssertionError(
                f"{exc}; {upload_diagnostics()}"
            ) from None

        # Require the database to agree with what the Qt widget rendered.
        check(asset_api.list_assets(client, project_id=project_id)["total"] == 1,
              "Qt upload left a mismatched backend catalogue")
        await_ui(
            app, lambda: len(page._thumbs) == 1
            and not page.list.item(0).icon().isNull(),
            "Qt WebP preview was not loaded")
        asset_id = next(iter(page._rows))
        asset = page._rows[asset_id]
        check(asset["sha256"] == hashlib.sha256(original).hexdigest(),
              "Qt gallery Asset SHA mismatch")
        check(asset["byte_size"] == len(original),
              "Qt gallery Asset byte size mismatch")

        # Open native Qt ImageDialog. The download is initiated by clicking
        # its real button, with only the filesystem save chooser patched.
        dialog = ImageDialog(asset, page._thumbs[asset_id], window)
        try:
            check(dialog.view._image is not None, "Native viewer has no pixmap")
            dialog.view.scale(1.8, 1.8)
            dialog.view.reset_zoom()
            check(dialog.view._factor == 1.0, "Native zoom reset broken")
            dialog.download_requested.connect(lambda: page._download(asset))
            buttons = dialog.findChildren(QPushButton)
            download = next((b for b in buttons
                             if b.text() == "Скачать оригинал"), None)
            check(download is not None, "Native original download button missing")
            with patch.object(
                QFileDialog, "getSaveFileName",
                return_value=(str(destination), "PNG")
            ):
                download.click()
            await_ui(
                app,
                lambda: (destination.is_file()
                         and page.status.text().startswith("Оригинал сохранён:")),
                "Qt original streaming download did not complete", timeout=35)
            check(destination.read_bytes() == original,
                  "Qt streamed download bytes differ")

            # Physical TCP cancellation through the REAL Qt button:
            # an isolated local proxy forwards the verified original from
            # this live provider, sends its first bytes and then stalls.
            # The gallery transfer Cancel button must close the socket,
            # preserve the existing destination, and clean its .part file.
            # This is NOT a simulated QThread callback or Playwright route.
            proxy, proxy_thread = start_proxy(
                urlsplit(base).port, token,
                f"/api/v1/projects/{project_id}/assets")
            proxy.download_path = f"/api/v1/assets/{asset_id}/file"
            proxy.original_size = len(original)
            proxy_client = ApiClient(
                f"http://127.0.0.1:{proxy.server_port}", token, timeout=12)
            try:
                window._client = proxy_client
                with patch.object(
                    QFileDialog, "getSaveFileName",
                    return_value=(str(destination), "PNG")
                ), patch.object(
                    QMessageBox, "question",
                    return_value=QMessageBox.StandardButton.Yes
                ):
                    download.click()
                await_ui(
                    app, lambda: (
                        proxy.download_started.is_set()
                        and page._transfer is not None
                        and page.cancel_transfer_btn.isEnabled()
                        and page._transfer.wait_until_reading_body(timeout=0)
                    ),
                    "Qt transfer did not reach real stalled HTTP body",
                    timeout=12)
                active_control = page._transfer
                check(active_control is not None, "Qt transfer disappeared before Cancel")
                page.cancel_transfer_btn.click()
                await_ui(
                    app, lambda: (
                        active_control.cancelled
                        and page._transfer is None
                        and not window._threads
                    ),
                    "Qt GUI Cancel did not release real HTTP transfer worker",
                    timeout=12)
                check(page.status.text().startswith("Передача отменена на клиенте"),
                      "Qt GUI Cancel did not announce client-only cancellation")
                check(destination.read_bytes() == original,
                      "Qt GUI Cancel overwrote existing verified original")
                check(not list(root.glob(".idm-asset-*.part")),
                      "Qt GUI Cancel leaked a partial original")
            finally:
                window._client = client
                proxy.download_release.set()
                proxy.shutdown()
                proxy.server_close()
                proxy_thread.join(timeout=4)
                check(not proxy_thread.is_alive(),
                      "Qt GUI TCP fault proxy failed to stop")

            # Recover with the original real backend after cancelling the
            # stalled relay. The *same Qt download button* must succeed
            # without stale worker callbacks or a leaked transfer control.
            recovered_after_cancel = root / f"recovered-after-cancel-{suffix}.png"
            with patch.object(
                QFileDialog, "getSaveFileName",
                return_value=(str(recovered_after_cancel), "PNG")
            ):
                download.click()
            await_ui(
                app, lambda: (
                    page._transfer is None
                    and recovered_after_cancel.is_file()
                    and page.status.text().startswith("Оригинал сохранён:")
                ),
                "Qt GUI did not recover after real transport cancellation",
                timeout=35)
            check(recovered_after_cancel.read_bytes() == original,
                  "Qt GUI recovery download SHA/bytes differ from original")
            check(not list(root.glob(".idm-asset-*.part")),
                  "Qt GUI recovery left an incomplete original")
            print(
                f"[STAGE3-I QT TCP] {provider}: native Cancel during actual "
                "backend GET body stall; destination preserved, no partial, "
                "worker released, byte-exact recovery PASS", flush=True)
        finally:
            dialog.close()

        # Real widget search + MIME filter.
        page.search.setText(source.name)
        page.search.returnPressed.emit()
        await_ui(app, lambda: not page._busy and page.list.count() == 1,
                 "Qt search failed")
        page.mime.setCurrentIndex(page.mime.findData("image/tiff"))
        await_ui(app, lambda: not page._busy and page.list.count() == 0,
                 "Qt TIFF MIME filtering failed")
        page.mime.setCurrentIndex(page.mime.findData("image/png"))
        await_ui(app, lambda: not page._busy and page.list.count() == 1,
                 "Qt PNG MIME filtering failed")

        # Same image uploaded again through the real Qt button.
        with patch.object(
            QFileDialog, "getOpenFileNames",
            return_value=([str(source)], "PNG")
        ):
            page.upload_btn.click()
        await_ui(
            app,
            lambda: (not page._busy and page.list.count() == 1
                     and next(iter(page._rows), None) == asset_id),
            "Qt repeated upload did not finish cleanly", timeout=35)
        saved = asset_api.list_assets(client, project_id=project_id)
        check(saved["total"] == 1
              and saved["items"][0]["asset"]["id"] == asset_id,
              "Qt repeated upload duplicated Asset membership")

        # A corrupted second PNG in a batch must be reported without a
        # dialog blocking the test. The real API returns partial success.
        bad = root / f"bad-{suffix}.png"
        bad.write_bytes(b"not an image")
        with patch.object(
            QFileDialog, "getOpenFileNames",
            return_value=([str(source), str(bad)], "PNG")
        ), patch.object(
            QMessageBox, "warning",
            return_value=QMessageBox.StandardButton.Ok,
        ) as warnings:
            page.upload_btn.click()
            await_ui(
                app,
                lambda: not page._busy and page.list.count() == 1
                and warnings.call_count == 1,
                "Qt batch partial-error handling failed", timeout=35)
            check("Ошибок: 1" in warnings.call_args.args[2],
                  "Qt did not report one corrupt PNG")
        check(asset_api.list_assets(client, project_id=project_id)["total"] == 1,
              "Qt batch partial failure mutated existing project count")

        # UI error and recovery: send an actual unauthorized HTTP request
        # through the MainWindow QThread/session dispatcher.
        page.search.clear()
        window._client = ApiClient(base, "invalid-test-token", timeout=3)
        page.refresh()
        await_ui(
            app,
            lambda: page.status.text().startswith("Ошибка:")
            and not page._busy,
            "Qt did not display backend 401")
        window._client = client
        page.refresh()
        await_ui(app, lambda: not page._busy and page.list.count() == 1,
                 "Qt did not recover after 401")

        # Network-refused case: independent unused loopback port, no
        # privileged/existing server modification.
        window._client = ApiClient("http://127.0.0.1:1", token, timeout=1)
        page.refresh()
        await_ui(
            app,
            lambda: page.status.text().startswith("Ошибка:")
            and not page._busy,
            "Qt did not surface unreachable API error")
        window._client = client
        page.refresh()
        await_ui(app, lambda: not page._busy and page.list.count() == 1,
                 "Qt did not recover after connection refusal")

        # Exercise the real modal viewer and membership controls, not
        # direct REST mutations from the test.
        another = client.create_project({
            "name": "Stage 3 Qt linked " + suffix,
            "slug": "stage3-qt-linked-" + suffix,
        })
        second_id = another["id"]
        projects.append(second_id)
        page.refresh_projects()
        await_ui(app, lambda: not page._busy and page.project.findData(second_id) >= 0,
                 "Qt did not display second live project")
        failures = []

        def exercise_viewer():
            try:
                viewer = page._viewer
                check(viewer is not None, "Real modal viewer did not open")
                await_ui(app, lambda: (
                    viewer.display_status.text().startswith("Полное разрешение")
                    and viewer.available_projects.findData(second_id) >= 0
                    and viewer.metadata_revision is not None
                ), "Qt full display/memberships/metadata not loaded", timeout=25)
                check(viewer.view._image.pixmap().width() == asset["width"],
                      "Qt viewer lost original width")
                viewer.available_projects.setCurrentIndex(viewer.available_projects.findData(second_id))
                viewer.attach_button.click()
                await_ui(app, lambda: viewer.linked_projects.findData(second_id) >= 0
                         and viewer.detach_button.isEnabled(), "Qt attach button failed")
                check(asset_api.list_assets(client, project_id=second_id)["total"] == 1,
                      "Qt attach not persisted")
                viewer.metadata_edit.setPlainText("Closeout Qt description")
                viewer.save_metadata_button.click()
                await_ui(app, lambda: viewer.metadata_status.text() == "Описание сохранено",
                         "Qt metadata save failed")
                check(asset_api.get_metadata(client, asset_id)["description"] == "Closeout Qt description",
                      "Qt description not persisted")
                viewer.integrity_button.click()
                await_ui(app, lambda: viewer.membership_status.text().startswith("Проверка оригинала"),
                         "Qt integrity button failed")
                viewer.linked_projects.setCurrentIndex(viewer.linked_projects.findData(second_id))
                with patch.object(QMessageBox, "question",
                                  return_value=QMessageBox.StandardButton.Yes):
                    viewer.detach_button.click()
                await_ui(app, lambda: viewer.linked_projects.findData(second_id) < 0
                         and viewer.available_projects.isEnabled(), "Qt detach button failed")
                check(asset_api.list_assets(client, project_id=second_id)["total"] == 0,
                      "Qt detach not persisted")
            except Exception as exc:
                failures.append(exc)
            finally:
                if page._viewer is not None:
                    page._viewer.accept()

        QTimer.singleShot(0, exercise_viewer)
        page.list.itemDoubleClicked.emit(page.list.item(0))
        check(not failures, str(failures[0]) if failures else "")
        await_ui(app, lambda: not page._busy and not window._threads,
                 "Qt viewer callbacks not released")
        page.date_from.setText("2099-01-01")
        page.date_from.returnPressed.emit()
        await_ui(app, lambda: not page._busy and page.list.count() == 0,
                 "Qt date filter failed")
        page.date_from.clear()
        page.date_from.returnPressed.emit()
        await_ui(app, lambda: not page._busy and page.list.count() == 1,
                 "Qt date filter reset failed")
        recovered = root / "after-unlink.png"
        download_result = asset_api.download_original(
            client, asset_id, str(recovered),
            asset["sha256"], asset["byte_size"],
        )
        check(download_result["bytes"] == len(original)
              and recovered.read_bytes() == original,
              "Original unavailable after cross-project unlink")

        # User disconnect during a delayed *real HTTP* request: stale
        # callback must not repaint disconnected UI. QThread is allowed
        # to finish; this does NOT abort network I/O mid-transfer.
        callbacks: list[str] = []
        def delayed_http():
            time.sleep(0.25)
            return client.storage_status()
        window._start_request(
            delayed_http,
            lambda _: callbacks.append("stale-success"),
            lambda _: callbacks.append("stale-error"))
        window.disconnect_api()
        await_ui(app, lambda: not window._threads,
                 "Detached QThread failed to release", timeout=20)
        check(not callbacks and not page._connected,
              "Disconnected Qt window accepted stale HTTP callback")
        check(not window._threads,
              "Disconnect left an active Qt worker")

        print(
            f"[STAGE3-I QT CASE] {provider}: live gallery upload/preview/"
            "zoom/download SHA/search/filter/dedup/batch-error/401/"
            "connection-refused/full-display/membership/metadata/integrity/date-filter/disconnect PASS", flush=True)
        return 0
    finally:
        if window is not None:
            # Remaining workers have a bounded timeout in ApiClient.
            deadline = time.monotonic() + 12
            while window._threads and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.02)
            window.close()
            app.processEvents()
        # Cleanup runs only against the *already attested empty disposable*
        # store. Test data never shares a developer database or S3 bucket.
        for pid in reversed(projects):
            try:
                if asset_id:
                    client._request(
                        f"/projects/{pid}/assets/{asset_id}", "DELETE")
                project = client.get_project(pid)
                client.delete_project(pid, project["revision"])
            except (ApiError, OSError, ValueError):
                # Storage container is disposed even if HTTP cleanup failed.
                pass


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, RuntimeError, ApiError, OSError, ValueError) as exc:
        # Never print exception repr including API URLs or credentials.
        print(f"[STAGE3-I QT CASE FAIL] {type(exc).__name__}: "
              f"{str(exc)[:250] if isinstance(exc, AssertionError) else 'test failed'}",
              file=sys.stderr, flush=True)
        raise SystemExit(1) from None
