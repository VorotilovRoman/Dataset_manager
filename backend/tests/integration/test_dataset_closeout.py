"""Stage 5-K failure atomicity, populated migration and cross-operation CAS.

Shared helpers run on mandatory real PostgreSQL/SILO provider nodes and SQLite.
"""
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import event, func, inspect, select, update

from app.domain.datasets import MAX_DATASET_JSON_BYTES
from app.storage.sql import models
from app.storage.sql.backend import BACKEND_ROOT
from tests.integration.test_asset_api import API, AUTH, assert_error, make_client, make_image
from tests.integration.test_dataset_publication import _unannotated, _command, _publish
from tests.integration.test_dataset_items import _put


def get(client,path):
    response=client.get(path,headers=AUTH)
    assert response.status_code==200,response.text
    return response.json()


def exercise_body_boundary(client):
    _,_,_,url=_unannotated(client)
    before=get(client,url)
    page=get(client,url+"/items")
    body=json.dumps({"expected_revision":before["revision"],"items":page["items"]},separators=(",",":")).encode()
    padded=body+b" "*(MAX_DATASET_JSON_BYTES-len(body))
    headers={**AUTH,"Content-Type":"application/json"}
    result=client.put(url+"/items",headers=headers,content=padded)
    assert result.status_code==200,result.text
    saved=result.json()
    assert saved["revision"]==before["revision"]+1
    # Valid JSON at +1, not malformed JSON; middleware must refuse before CAS.
    next_body=json.dumps({"expected_revision":saved["revision"],"items":page["items"]},separators=(",",":")).encode()
    too_large=next_body+b" "*(MAX_DATASET_JSON_BYTES+1-len(next_body))
    assert_error(client.put(url+"/items",headers=headers,content=too_large),413,"REQUEST_TOO_LARGE")
    assert get(client,url)==saved
    assert get(client,url+"/items")["items"]==page["items"]


def exercise_sql_phases(client):
    engine=client.app.state.datasets.engine
    for target in ("update dataset_versions","update datasets","insert into audit_events"):
        _,aid,did,url=_unannotated(client)
        parent=f"{API}/datasets/{did}"
        before=get(client,url)
        items=get(client,url+"/items")
        before_parent=get(client,parent)
        with engine.connect() as conn:
            audits=conn.scalar(select(func.count()).select_from(models.audit_events))
        fired=[]
        def after(conn,cursor,statement,parameters,context,many):
            normalized=re.sub(r"\s+"," ",statement.strip().lower())
            if normalized.startswith(target):
                fired.append(target)
                raise RuntimeError("injected post-DML "+target)
        command_doc=_command(before["revision"],True)
        repo=client.app.state.datasets
        event.listen(engine,"after_cursor_execute",after)
        try:
            with pytest.raises(RuntimeError,match="injected post-DML"):
                repo.publish(UUID(before["id"]),before["revision"],True,UUID(command_doc["operation_id"]))
        finally:
            event.remove(engine,"after_cursor_execute",after)
        assert fired==[target]
        assert get(client,url)==before and get(client,parent)==before_parent and get(client,url+"/items")==items
        with engine.connect() as conn:
            assert conn.scalar(select(func.count()).select_from(models.audit_events))==audits
        original=client.get(f"{API}/assets/{aid}/file",headers=AUTH)
        assert original.status_code==200 and original.content==make_image()
        result=_publish(client,url,command_doc)
        assert result.status_code==200,result.text
        assert _publish(client,url,command_doc).json()==result.json()
        with engine.connect() as conn:
            assert conn.scalar(select(func.count()).select_from(models.audit_events))==audits+1


def exercise_populated_upgrade(client):
    # Start from a genuine unpublished draft with persisted automatic split.
    # Remove ONLY the newly added nullable column via its official downgrade,
    # yielding the exact 0006 schema with populated records.
    pid,aid,did,url=_unannotated(client)
    v=get(client,url)
    res=client.post(url+"/split",headers=AUTH,json={"expected_revision":v["revision"],
                    "train":100,"val":0,"test":0,"seed":"-9223372036854775808"})
    assert res.status_code==200,res.text
    before=res.json()
    parent=f"{API}/datasets/{did}"
    before_parent=get(client,parent)
    page=get(client,url+"/items")
    before_stats=get(client,url+"/stats")
    engine=client.app.state.datasets.engine
    def migrate(direction,target):
        cfg=Config(str(BACKEND_ROOT/"alembic.ini"))
        with engine.begin() as conn:
            cfg.attributes["connection"]=conn
            getattr(command,direction)(cfg,target)
    migrate("downgrade","0006_dataset_split")
    with engine.connect() as conn:
        assert "publication" not in {col["name"] for col in inspect(conn).get_columns("dataset_versions")}
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()=="0006_dataset_split"
    # Verify the old schema is not falsely reported ready.
    assert client.get(API+"/health/ready").status_code==503
    # Legacy published row must be refused without schema or data change.
    with engine.begin() as conn:
        conn.execute(update(models.dataset_versions).where(models.dataset_versions.c.id==before["id"]).values(state="published"))
    with pytest.raises(RuntimeError,match="Existing published versions"):
        migrate("upgrade","head")
    with engine.begin() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()=="0006_dataset_split"
        assert "publication" not in {col["name"] for col in inspect(conn).get_columns("dataset_versions")}
        assert conn.scalar(select(models.dataset_versions.c.state).where(models.dataset_versions.c.id==before["id"]))=="published"
        conn.execute(update(models.dataset_versions).where(models.dataset_versions.c.id==before["id"]).values(state="draft"))
    migrate("upgrade","head")
    assert get(client,url)==before and get(client,parent)==before_parent
    assert get(client,url+"/items")==page and get(client,url+"/stats")==before_stats
    original=client.get(f"{API}/assets/{aid}/file",headers=AUTH)
    assert original.status_code==200 and hashlib.sha256(original.content).digest()==hashlib.sha256(make_image()).digest()
    result=_publish(client,url,_command(before["revision"],True))
    assert result.status_code==200,result.text


def exercise_cross_races(client):
    def race(a,b):
        barrier=Barrier(2)
        def run(fn):
            barrier.wait(timeout=10)
            return fn()
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(run,fn) for fn in (a,b)]
            return [f.result(timeout=60) for f in futures]
    for kind in ("edit","archive","unlink"):
        pid,aid,did,url=_unannotated(client)
        before=get(client,url)
        parent=f"{API}/datasets/{did}"
        parent_before=get(client,parent)
        before_items=get(client,url+"/items")["items"]
        changed=[{**before_items[0],"split":"test"}]
        doc=_command(before["revision"],True)
        if kind=="edit":
            def other():
                return _put(client,url+"/items",before["revision"],changed)
        elif kind=="archive":
            def other():
                return client.delete(parent+f'?expected_revision={parent_before["revision"]}',headers=AUTH)
        else:
            def other():
                return client.delete(f"{API}/projects/{pid}/assets/{aid}",headers=AUTH)
        pub, competing=race(lambda:_publish(client,url,doc),other)
        state=get(client,url)
        page=get(client,url+"/items")
        if kind=="edit":
            assert sorted([pub.status_code,competing.status_code])==[200,409]
            assert page["items"]==(before_items if pub.status_code==200 else changed)
            assert state["revision"]==before["revision"]+1
        elif kind=="archive":
            assert (pub.status_code,competing.status_code) in ((200,409),(409,204))
            assert page["items"]==before_items
        else:
            assert competing.status_code==204 and pub.status_code in (200,422)
            assert page["items"]==before_items
        if pub.status_code==200:
            assert state==pub.json() and state["state"]=="published"
            assert _publish(client,url,doc).json()==state
        else:
            assert state["state"]=="draft"
        assert client.get(f"{API}/assets/{aid}/file",headers=AUTH).content==make_image()
    # A next draft may only be created once even with concurrent clients.
    _,_,did,url=_unannotated(client)
    v=get(client,url)
    assert _publish(client,url,_command(v["revision"],True)).status_code==200
    parent=f"{API}/datasets/{did}"
    d=get(client,parent)
    def create():
        return client.post(parent+"/versions",headers=AUTH,json={"expected_revision":d["revision"]})
    result=race(create,create)
    assert sorted(r.status_code for r in result)==[201,409]
    versions=get(client,parent+"/versions")
    assert versions["total"]==2 and sum(v["state"]=="draft" for v in versions["items"])==1


def test_sqlite_stage5_populated_upgrade(tmp_path):
    with make_client(tmp_path) as client:
        exercise_populated_upgrade(client)


def test_sqlite_stage5_publish_all_dml_phases(tmp_path):
    with make_client(tmp_path) as client:
        exercise_sql_phases(client)


def test_sqlite_stage5_cross_races(tmp_path):
    with make_client(tmp_path) as client:
        exercise_cross_races(client)


def test_sqlite_stage5_exact_body_limit(tmp_path):
    with make_client(tmp_path) as client:
        exercise_body_boundary(client)
