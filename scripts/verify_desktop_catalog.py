"""Stage 2.6 live GUI CRUD acceptance, only on disposable Docker storage.

Run via test_stage1_matrix.py. The test clicks real PySide6 widgets, opens
QDialogs, and observes the same public FastAPI used by the React client.
"""
from __future__ import annotations

import os
import sys
import time
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def verify(url: str, token: str, provider: str, timeout: float = 25.0) -> None:
    from frontend_2.app.qt_runtime import configure_font_directory
    configure_font_directory()
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    from frontend_2.app.api.client import ApiClient
    from frontend_2.app.ui.catalog_page import CatalogForm
    from frontend_2.app.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication(["IDM Stage 2.6 Qt live CRUD"])
    client = ApiClient(url, token)
    window = MainWindow(show_connect_dialog=False)
    page = window.catalog
    suffix = uuid.uuid4().hex[:8]
    area_slug = "qt-domain-" + suffix
    project_slug = "qt-project-" + suffix
    klass_code = "QT_" + suffix.upper()

    def until(predicate, label: str) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            app.processEvents()
            if predicate():
                return
            time.sleep(0.015)
        raise AssertionError(f"Qt {label}: timeout; message={page.message.text()!r}")

    def loaded() -> bool:
        return not page._busy and page.message.text() != "Загрузка…"

    def popup(button, values: dict[str, str]) -> None:
        problems: list[Exception] = []

        def fill() -> None:
            dialog = QApplication.activeModalWidget()
            try:
                if not isinstance(dialog, CatalogForm):
                    raise AssertionError(f"Qt expected CatalogForm, got {type(dialog)}")
                if "name" in values:
                    dialog.name.setText(values["name"])
                if "slug" in values:
                    assert dialog.slug
                    dialog.slug.setText(values["slug"])
                if "domain_id" in values:
                    assert dialog.domain
                    index = dialog.domain.findData(values["domain_id"])
                    assert index >= 0, "Qt Domain not selectable"
                    dialog.domain.setCurrentIndex(index)
                if "code" in values:
                    assert dialog.code
                    dialog.code.setText(values["code"])
                if "color_hex" in values:
                    assert dialog.color
                    dialog.color.setText(values["color_hex"])
                if "kind" in values:
                    assert dialog.kind
                    dialog.kind.setCurrentIndex(dialog.kind.findData(values["kind"]))
                dialog.accept()
            except Exception as exc:
                problems.append(exc)
                if isinstance(dialog, QDialog):
                    dialog.reject()

        QTimer.singleShot(0, fill)
        button.click()
        if problems:
            raise AssertionError(f"Qt form interaction failed: {problems[0]}") from problems[0]

    def choose(slug: str) -> None:
        page.search.setText(slug)
        page.search_btn.click()
        until(lambda: loaded() and len(page._records) == 1 and
              page._records[0].get("slug") == slug, "selected project")
        page.table.selectRow(0)

    try:
        # Do not rely on local configured connections or any existing .env.
        window._client = client
        window._show_page(2)
        page.set_connected(True)
        until(loaded, "initial catalogue load")
        assert page.tabs.count() == 3
        assert page.tabs.tabText(0) == "Предметные области"
        assert page.create_btn.isEnabled()

        popup(page.create_btn, {"name": "Qt рентгеновский контроль", "slug": area_slug})
        until(lambda: loaded() and page.message.text() == "Запись создана.", "create Domain")
        domain = next(x for x in client.all_domains() if x["slug"] == area_slug)

        page.tabs.setCurrentIndex(1)
        until(loaded, "Project table")
        popup(page.create_btn, {
            "name": "Проект Qt", "slug": project_slug, "domain_id": domain["id"],
        })
        until(lambda: loaded() and page.message.text() == "Запись создана.", "create Project")
        project = next(x for x in client.all_projects() if x["slug"] == project_slug)
        assert project["domain_id"] == domain["id"]
        choose(project_slug)

        # Confirm the server rejects stale revision sent by the GUI, without retrying.
        current_revision = project["revision"]
        external = client.patch_project(project["id"], {"description": "Изменено другим клиентом"},
                                        current_revision)
        popup(page.edit_btn, {"name": "Нельзя перезаписать"})
        until(lambda: not page._busy and "412" in page.message.text(), "stale If-Match")
        assert client.get_project(project["id"])["name"] == "Проект Qt"
        assert client.get_project(project["id"])["revision"] == external["revision"]

        page.refresh_btn.click()
        until(lambda: loaded() and page._records and
              page._records[0]["revision"] == external["revision"], "reload revision")
        page.table.selectRow(0)
        popup(page.edit_btn, {"name": "Проект Qt обновлён"})
        until(lambda: loaded() and page.message.text() == "Изменения сохранены.", "patch Project")
        updated = client.get_project(project["id"])
        assert updated["name"] == "Проект Qt обновлён"

        page.open_project_classes(project["id"])
        until(loaded, "Class list")
        assert page._section() == "classes"
        popup(page.create_btn, {
            "name": "Контакт", "code": klass_code,
            "kind": "object", "color_hex": "#234567",
        })
        until(lambda: loaded() and page.message.text() == "Запись создана.", "create Class")
        classes = client.list_classes(project["id"])["items"]
        klass = next(c for c in classes if c["code"] == klass_code)
        assert klass["kind"] == "object" and klass["color_hex"] == "#234567"

        page.table.selectRow(next(i for i, x in enumerate(page._records)
                                  if x["id"] == klass["id"]))
        popup(page.edit_btn, {"name": "Контакт обновлён"})
        until(lambda: loaded() and page.message.text() == "Изменения сохранены.", "patch Class")
        assert client.get_class(klass["id"])["name"] == "Контакт обновлён"

        page.table.selectRow(next(i for i, x in enumerate(page._records)
                                  if x["id"] == klass["id"]))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            page.delete_btn.click()
        until(lambda: loaded() and page.message.text() == "Операция завершена.", "archive Class")
        page.inactive.setChecked(True)
        until(lambda: loaded() and any(x["id"] == klass["id"] for x in page._records),
              "include archived classes")
        assert client.get_class(klass["id"])["is_active"] is False

        page.tabs.setCurrentIndex(1)
        until(loaded, "Project list after archive")
        choose(project_slug)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            page.delete_btn.click()
        assert client.get_project(project["id"])["id"] == project["id"]
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            page.delete_btn.click()
        until(lambda: loaded() and page.message.text() == "Операция завершена.",
              "soft-delete Project")
        assert all(x["id"] != project["id"] for x in client.all_projects())
        # The Domain remains because the soft-deleted Project still references it.
        assert client.get_domain(domain["id"])["slug"] == area_slug
        page.tabs.setCurrentIndex(0)
        until(loaded, "Domain list after project delete")
        page.search.setText(area_slug)
        page.search_btn.click()
        until(lambda: loaded() and len(page._records) == 1 and
              page._records[0]["slug"] == area_slug, "referenced Domain")
        page.table.selectRow(0)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            page.delete_btn.click()
        until(lambda: not page._busy and "409" in page.message.text(), "referenced Domain 409")
        assert client.get_domain(domain["id"])["slug"] == area_slug

        # Verify successful Domain deletion separately (no Project references).
        free_slug = "qt-free-" + suffix
        popup(page.create_btn, {"name": "Свободная область", "slug": free_slug})
        until(lambda: loaded() and page.message.text() == "Запись создана.", "free Domain create")
        page.search.setText(free_slug)
        page.search_btn.click()
        until(lambda: loaded() and len(page._records) == 1 and
              page._records[0]["slug"] == free_slug, "free Domain search")
        page.table.selectRow(0)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            page.delete_btn.click()
        until(lambda: loaded() and page.message.text() == "Операция завершена.",
              "free Domain delete")
        assert all(d["slug"] != free_slug for d in client.all_domains())
        print(f"PySide6 catalog live PASS: {provider} -> Domain/Project/Class CRUD, "
              "stale 412, referenced Domain 409, archive, soft-delete and Qt QThread", flush=True)
    finally:
        window.close()
        app.processEvents()


def main() -> int:
    url = os.getenv("IDM_LIVE_BACKEND_URL", "").strip()
    token = os.getenv("IDM_E2E_TOKEN", "")
    provider = os.getenv("IDM_EXPECTED_PROVIDER", "")
    if (os.getenv("IDM_E2E_DESKTOP_CATALOG") != "1" or not url or
            not token or not provider):
        print("PySide6 CRUD E2E requires an explicitly isolated Compose profile", file=sys.stderr)
        return 2
    try:
        verify(url, token, provider)
    except Exception as exc:
        print(f"PySide6 catalog live FAIL: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
