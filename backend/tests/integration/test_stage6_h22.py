"""Mandatory H.2.2 compatibility gate: local SQL and fake S3."""
from app.storage.sql.backend import SQLBackend
from app.storage.s3.backend import S3Backend
from app.storage.canonical_restore import restore_backup
from tests.contract.test_s3_storage import MemoryS3Client,s3_settings
from tests.support.stage6_h import fresh_sqlite,compare,s3_target
from tests.support.stage6_h22 import sqlite_source,historical_roundtrip,repeated_cutover,verify_visibility


def test_stage6_h22_local(tmp_path_factory,monkeypatch):
    # Keep UUID/SHA256 snapshot paths below MAX_PATH in nested Windows runs.
    tmp_path = tmp_path_factory.mktemp("h22")
    settings,package=sqlite_source(tmp_path)
    source=SQLBackend(settings)
    try:
        verify_visibility(settings,package)
        compare(source,package)
        with fresh_sqlite(tmp_path/"target.sqlite3") as (ts,target):
            restore_backup(target,package,offline_confirmed=True)
            compare(target,package)
            repeated_cutover(tmp_path,settings,ts,package,monkeypatch)
            compare(target,package)
        fake=MemoryS3Client()
        fs=s3_target(s3_settings())
        fake.create_bucket(Bucket=fs.s3_bucket)
        def factory(current):
            return S3Backend(current,client=fake) if current.storage_mode=="s3" else SQLBackend(current)
        monkeypatch.setattr("app.main.make_storage_backend",factory)
        dest=factory(fs)
        folder=tmp_path/"fake"
        folder.mkdir()
        try:
            historical_roundtrip(fs,dest,package,folder,"SQLite->FakeS3->SQLite")
        finally:
            dest.close()
        compare(source,package)
    finally:
        source.close()
