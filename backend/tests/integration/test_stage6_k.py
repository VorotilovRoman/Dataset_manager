from app.storage.sql.backend import SQLBackend
from tests.support.stage6_h import sqlite_settings, fresh_sqlite
from tests.support.stage6_k import exercise_large_export, ambiguous_commit


def test_stage6_k_sqlite(tmp_path,monkeypatch):
    import os
    import pytest
    if os.environ.get("IDM_STAGE6_K_WORKLOAD")!="1":
        pytest.skip("K large workload requires explicit full gate; dedicated group verifies execution")
    settings=sqlite_settings(tmp_path/"source.sqlite3")
    exercise_large_export(settings,lambda:SQLBackend(settings),tmp_path,monkeypatch)
    with fresh_sqlite(tmp_path/"target.sqlite3") as (_,target):
        ambiguous_commit(target,tmp_path/"large-backup",monkeypatch)
