"""Local mandatory H gate; no network or production profiles."""
from app.storage.sql.backend import SQLBackend
from app.storage.s3.backend import S3Backend
from tests.contract.test_s3_storage import MemoryS3Client,s3_settings
from tests.support.stage6_h import (
    seed, export, restore, compare, sqlite_settings, fresh_sqlite, transfer_dir,
    s3_target, sql_rollback, s3_resume, graph_negatives, source_corruption, bounded_issues,
)


def test_stage6_sqlite_h(tmp_path,monkeypatch):
    settings=sqlite_settings(tmp_path/"source.sqlite3")
    seed(settings,tmp_path,large=True)
    source=SQLBackend(settings)
    try:
        root=transfer_dir(tmp_path)/"sqlite-backup"
        export(source,root)
        bounded_issues()
        source_corruption(source,root)
        from app.storage.canonical_restore import migrate
        from app.storage.canonical_backup import BackupError
        import pytest
        with pytest.raises(BackupError,match="SAME_STORAGE"):
            migrate(source,source,tmp_path/"forbidden",offline_confirmed=True)
        assert not (tmp_path/"forbidden").exists()
        with fresh_sqlite(tmp_path/"target.sqlite3") as (ts,target):
            graph_negatives(root,target)
            sql_rollback(target,root,monkeypatch)
            restore(ts,target,root,"SQLite->SQLite")
        compare(source,root)
    finally:
        source.close()


def test_stage6_fake_s3_h(tmp_path,monkeypatch):
    settings=s3_settings()
    fake=MemoryS3Client()
    def factory(current):
        return S3Backend(current,client=fake) if current.storage_mode=="s3" else SQLBackend(current)
    monkeypatch.setattr("app.main.make_storage_backend",factory)
    seed(settings,tmp_path)
    source=factory(settings)
    try:
        root=tmp_path/"fake-backup"
        export(source,root)
        source_corruption(source,root)
        with fresh_sqlite(tmp_path/"fake-to-sql.sqlite3") as (ts,target):
            from app.storage.canonical_restore import migrate
            from tests.support.stage6_h import smoke
            result=migrate(source,target,tmp_path/"coordinated-backup",offline_confirmed=True)
            assert result["mode"]=="restored"
            compare(target,root)
            smoke(ts,root)
            compare(target,root)
            print("STAGE6 H MIGRATION COORDINATOR PASS",flush=True)
            sql_root=tmp_path/"sql-backup"
            export(target,sql_root)
        target_settings=s3_target(settings)
        target=factory(target_settings)
        try:
            s3_resume(target_settings,target,sql_root,monkeypatch)
            compare(source,root)
        finally:
            target.close()
    finally:
        source.close()
