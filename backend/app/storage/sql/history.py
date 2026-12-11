"""Compatibility with explicit historical-schema clients used in migration tests."""
from sqlalchemy import inspect


def history_enabled(conn):
    inspector=inspect(conn)
    if inspector.has_table("catalog_history"):
        return True
    if inspector.has_table("schema_migrations"):
        head=conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()
        if head=="0010_history_compat":
            raise RuntimeError("Historical catalog table missing at current schema head")
        if head not in ("0001_initial","0002_stage2_catalog","0003_asset_search",
                        "0004_annotation_revisions","0005_dataset_catalog",
                        "0006_dataset_split","0007_dataset_publication",
                        "0008_durable_jobs","0009_job_blobs"):
            raise RuntimeError("Unknown SQL schema head")
    return False
