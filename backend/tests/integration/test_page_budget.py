from tests.support.page_budget import exercise_pages
from tests.support.stage6_h import sqlite_settings


def test_sqlite_page_budget(tmp_path):
    exercise_pages(sqlite_settings(tmp_path / "pages.db"))
