"""Stage 2.6 native Qt catalog form and asynchronous view contract tests."""
from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from frontend_2.app.qt_runtime import configure_font_directory
configure_font_directory()

try:
    from PySide6.QtWidgets import QApplication  # noqa: E402
    from frontend_2.app.ui.catalog_page import CatalogForm, CatalogPage  # noqa: E402
    QT_READY = True
except ImportError:
    QT_READY = False


DOMAIN = {
    "id": "11111111-1111-4111-8111-111111111111", "name": "Сварка",
    "slug": "weld", "description": None, "parent_id": None, "revision": 1,
}
PROJECT = {
    "id": "22222222-2222-4222-8222-222222222222", "name": "Проект",
    "slug": "project-one", "description": None, "domain_id": DOMAIN["id"],
    "revision": 1,
}
CLASS = {
    "id": "33333333-3333-4333-8333-333333333333",
    "name": "Трещина", "code": "CRACK", "color_hex": "#112233",
    "kind": "object", "is_active": True, "project_id": PROJECT["id"], "revision": 1,
}


class StubClient:
    def all_domains(self):
        return [dict(DOMAIN)]

    def all_projects(self):
        return [dict(PROJECT)]

    def list_domains(self, **query):
        assert query["limit"] == 20
        return {"items": [dict(DOMAIN)], "total": 1, "offset": 0, "limit": 20}

    def list_projects(self, **query):
        assert query["limit"] == 20
        return {"items": [dict(PROJECT)], "total": 1, "offset": 0, "limit": 20}

    def list_classes(self, project_id, **query):
        assert project_id == PROJECT["id"]
        return {"items": [dict(CLASS)], "total": 1, "offset": 0, "limit": 20}


@unittest.skipUnless(QT_READY, 'Install Qt and EGL/OpenGL libraries for widget tests')
class CatalogWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test_stage2_catalog_ui"])

    def test_domain_form_and_relations(self):
        form = CatalogForm("projects", [DOMAIN])
        try:
            form.name.setText("  Проверка  ")
            form.slug.setText("my-project")
            form.domain.setCurrentIndex(1)
            values = form.values()
            self.assertEqual(values["name"], "Проверка")
            self.assertEqual(values["domain_id"], DOMAIN["id"])
            self.assertEqual(values["slug"], "my-project")
            form.slug.setText("BAD SLUG")
            with self.assertRaises(ValueError):
                form.values()
            form.slug.setText("fixed-slug")
            form.description.setPlainText("a" * 2001)
            with self.assertRaises(ValueError):
                form.values()
        finally:
            form.close()

    def test_class_validation_and_prefill(self):
        form = CatalogForm("classes", [], CLASS)
        try:
            self.assertEqual(form.name.text(), CLASS["name"])
            self.assertEqual(form.code.text(), "CRACK")
            self.assertEqual(form.kind.currentData(), "object")
            self.assertEqual(form.values()["color_hex"], "#112233")
            form.color.setText("#GGFFFF")
            with self.assertRaises(ValueError):
                form.values()
            form.color.setText("#aabbcc")
            self.assertEqual(form.values()["color_hex"], "#AABBCC")
            form.code.setText("bad code with space")
            with self.assertRaises(ValueError):
                form.values()
        finally:
            form.close()

    def test_page_tabs_filters_selection_and_disconnect(self):
        page = CatalogPage()
        client = StubClient()
        requests = []

        def serve(operation, success, failed):
            requests.append(operation)
            try:
                success(operation(client))
            except Exception as exc:
                failed(str(exc))

        page.requested.connect(serve)
        try:
            page.set_connected(True)
            self.assertEqual(page.table.rowCount(), 1)
            self.assertEqual(page.table.item(0, 0).text(), "Сварка")
            page.table.selectRow(0)
            self.assertTrue(page.edit_btn.isEnabled())
            self.assertTrue(page.delete_btn.isEnabled())
            page.tabs.setCurrentIndex(1)
            self.assertEqual(page.table.item(0, 0).text(), "Проект")
            page.table.selectRow(0)
            self.assertTrue(page.classes_btn.isEnabled())
            page.classes_btn.click()
            self.assertEqual(page.table.item(0, 0).text(), "Трещина")
            self.assertEqual(page.relation_filter.currentData(), PROJECT["id"])
            self.assertTrue(page.create_btn.isEnabled())
            page.inactive.setChecked(True)
            self.assertEqual(page.table.rowCount(), 1)
            self.assertGreaterEqual(len(requests), 4)
            page.reset()
            self.assertEqual(page.table.rowCount(), 0)
            self.assertFalse(page.create_btn.isEnabled())
            self.assertFalse(page.refresh_btn.isEnabled())
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
