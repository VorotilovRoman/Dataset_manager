from app.storage.sql.backend import SQLBackend
from tests.support.stage6_h import fresh_sqlite, sqlite_settings, seed
from tests.support.stage6_h2 import exercise_cutover, kill_restore


def test_stage6_h2_sqlite(tmp_path,monkeypatch):
    source=sqlite_settings(tmp_path/"source.sqlite3")
    seed(source,tmp_path)
    with fresh_sqlite(tmp_path/"target.sqlite3") as (settings,target):
        exercise_cutover(tmp_path,source,settings,target,monkeypatch)
    with fresh_sqlite(tmp_path/"kill.sqlite3") as (settings,target):
        kill_restore(tmp_path,settings,target,tmp_path/"package")
