"""Disposable GUI-only server. Production imports never use these hooks."""
from pathlib import Path
from urllib.parse import urlsplit
import os
import re
import tempfile
import time

from app.core.config import Settings


def create():
    from sqlalchemy.engine import make_url
    root=Path(os.environ["IDM_GUI_TEST_ROOT"]).resolve()
    if not root.is_dir() or root.parent!=Path(tempfile.gettempdir()).resolve() or not root.name.startswith("idm-stage3-"):
        raise RuntimeError("Refusing non-disposable GUI root")
    settings=Settings(_env_file=None)
    token=settings.api_token.get_secret_value()
    if not token.startswith("idm-stage3-") and not token.startswith("idm-stage3i-"):
        raise RuntimeError("Refusing non-test API token")
    if settings.local_docker_autostart or settings.local_docker_autocreate:
        raise RuntimeError("Refusing managed Docker")
    if settings.storage_mode=="sql":
        url=make_url(settings.database_url)
        if url.get_backend_name()=="sqlite":
            db=Path(url.database).resolve()
            if db.parent!=root or db.exists():
                raise RuntimeError("Refusing non-fresh GUI database")
        elif (url.get_backend_name()!="postgresql" or url.host!="127.0.0.1" or not url.port
              or url.username!="idm_ci" or url.database!="idm_stage1_ci"):
            raise RuntimeError("Refusing non-test PostgreSQL")
    else:
        endpoint=urlsplit(settings.s3_endpoint_url)
        if (endpoint.scheme!="http" or endpoint.hostname!="127.0.0.1" or not endpoint.port
                or not re.fullmatch(r"idm-stage3-h-silo-[0-9a-f]{12}",settings.s3_bucket)
                or not re.fullmatch(r"idm/stage3h/[0-9a-f]{32}",settings.s3_prefix)):
            raise RuntimeError("Refusing non-test S3")
        from app.storage.s3.backend import S3Backend
        from app.storage.s3.dataset_layout import activate_empty
        storage=S3Backend(settings)
        try:
            storage.initialize()
            activate_empty(storage)
        finally:
            storage.close()
    from app.jobs.yolo_export import YoloExport
    from app.domain.jobs import JobError
    real=YoloExport.run
    failed=set()
    def controlled(self,plan,output,checkpoint):
        doc,digest=plan
        policy=doc["policy"]
        if policy["allow_draft"]:
            if policy["allow_unannotated"]:
                if digest not in failed:
                    failed.add(digest)
                    raise JobError(503,"JOB_INTERRUPTED","Disposable GUI retry fixture")
            else:
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    checkpoint()
                    time.sleep(.05)
        return real(self,plan,output,checkpoint)
    YoloExport.run=controlled
    from app.main import create_app
    # Explicit settings and isolated root: never select a real local receipt.
    return create_app(settings,managed_root=root)
