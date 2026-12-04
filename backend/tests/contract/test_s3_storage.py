import io

from botocore.exceptions import ClientError

from app.core.config import Settings
from app.services.storage_diagnostics import run_storage_self_test
from app.storage.factory import make_storage_backend
from app.storage.s3.backend import S3Backend


class MemoryS3Client:
    """Small S3 API fake for deterministic contract tests (not a MinIO substitute)."""
    def __init__(self):
        self.bucket_exists = False
        self.objects = {}

    @staticmethod
    def not_found(operation):
        return ClientError({"Error": {"Code": "404", "Message": "Not found"}}, operation)

    def head_bucket(self, *, Bucket):
        if not self.bucket_exists:
            raise self.not_found("HeadBucket")

    def create_bucket(self, *, Bucket, **kwargs):
        self.bucket_exists = True

    def put_object(self, *, Bucket, Key, Body, **kwargs):
        if kwargs.get("IfNoneMatch") == "*" and Key in self.objects:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.objects[Key] = Body if isinstance(Body, bytes) else Body.read()

    def get_object(self, *, Bucket, Key):
        if Key not in self.objects:
            raise self.not_found("GetObject")
        return {"Body": io.BytesIO(self.objects[Key])}

    def delete_object(self, *, Bucket, Key):
        self.objects.pop(Key, None)

    def list_objects_v2(self, *, Bucket, Prefix, **kwargs):
        return {"Contents": [{"Key": k} for k in self.objects if k.startswith(Prefix)], "IsTruncated": False}

    def close(self):
        pass


def s3_settings():
    return Settings(
        _env_file=None, storage_mode="s3", database_url="postgresql+psycopg://unreachable:invalid@127.0.0.1:1/not_used",
        s3_access_key="local", s3_secret_key="local-test-secret", s3_endpoint_url="http://127.0.0.1:9000",
        api_token="test-token-change-me-123",
    )


def test_s3_bootstrap_and_storage_contract_without_sql():
    fake = MemoryS3Client()
    storage = S3Backend(s3_settings(), client=fake)
    storage.initialize()
    assert "idm/v1/system/schema.json" in fake.objects
    assert storage.status().mode == "s3"
    assert storage.status().records_count == 0
    result = run_storage_self_test(storage)
    assert result["ok"]
    assert set(fake.objects) == {"idm/v1/system/schema.json"}
    storage.close()


def test_storage_factory_s3_does_not_construct_sql_engine(monkeypatch):
    from app.storage.sql import backend as sql_module
    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (_ for _ in ()).throw(AssertionError("SQL mode accessed")))
    storage = make_storage_backend(s3_settings())
    assert isinstance(storage, S3Backend)
    storage.close()
