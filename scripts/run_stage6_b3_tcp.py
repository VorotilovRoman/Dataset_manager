"""Twelve physical TCP cuts in activated v2 dataset publication; never use developer S3."""
from __future__ import annotations

import hashlib
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import boto3
from botocore.config import Config
from PIL import Image

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_stage3_postgres_acceptance as pg
import run_stage3_minio_acceptance as silo
from run_stage3_h_provider_load import configure_provider_env, start_container, verify_empty_provider
from run_stage3_i_s3_tcp_live import s3_key_count, assert_s3_failure
from run_stage3_load import PREFIX, clean_test_directory, git_sha, json_request, upload_png, print_sanitized_backend_tail
from run_stage3_react_e2e import BACKEND, _ready, _spawn, _stop, free_port
from stage3_h_resources import python_process_invocation
from stage3_i_s3_tcp_proxy import s3_fault_proxy

PHASES = [
    ("payload", "PUT", "/versions/", 1, 0),
    ("intent", "PUT", "system/datasets/transactions-v2/", 1, 0),
    ("locator", "PUT", "/version-heads/", 1, 1),
    ("head", "PUT", "/heads/", 1, 1),
    ("audit", "PUT", "records/audit/", 1, 1),
    ("delete", "DELETE", "system/datasets/transactions-v2/", 0, 1),
]


def raw_request(base, token, route, value=None, method=None):
    """Read expected error status without the success-only Stage3 helper."""
    headers = {"Authorization": "Bearer " + token}
    data = None
    if value is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(value).encode()
    req = Request(base + route, data=data, method=method or ("POST" if data is not None else "GET"), headers=headers)
    try:
        response = urlopen(req, timeout=60)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read(2*1024*1024+1)
        if len(raw) > 2*1024*1024:
            raise RuntimeError("Unexpected response size")
        return response.status, raw


def main():
    docker = shutil.which("docker")
    if not docker:
        return 1
    access = "idm5_" + secrets.token_hex(8)
    secret = secrets.token_hex(24)
    token = "idm-stage5-s3-" + secrets.token_urlsafe(24)
    name = "idm-stage3-h-silo-" + uuid4().hex[:12]
    prefix = "idm/stage3h/" + uuid4().hex
    cid = backend = direct = None
    evidence = []
    passed = False
    phase = "setup"
    with tempfile.TemporaryDirectory(prefix=PREFIX, ignore_cleanup_errors=True) as folder:
        root = Path(folder).resolve()
        log = root / "backend.log"
        try:
            pg._ensure_docker(docker)
            cid = start_container(docker, "s3", name, "unused", access, secret)
            upstream = silo._port(docker, cid)
            silo._await_ready(docker, cid, upstream)
            direct = boto3.client("s3", endpoint_url=f"http://127.0.0.1:{upstream}",
                                  aws_access_key_id=access, aws_secret_access_key=secret,
                                  config=Config(signature_version="s3v4", s3={"addressing_style":"path"}))
            with s3_fault_proxy(upstream) as (proxy_port, gate):
                port = free_port()
                base = f"http://127.0.0.1:{port}"
                env = configure_provider_env("s3", db=root / "forbidden.sqlite3", token=token,
                    api_port=port, store_port=proxy_port, password="unused", access=access,
                    secret=secret, bucket=name, prefix=prefix)
                env.update(AWS_MAX_ATTEMPTS="1", AWS_RETRY_MODE="standard")
                def start():
                    nonlocal backend
                    exe, child_env = python_process_invocation(env)
                    backend = _spawn([exe, "-m", "uvicorn", "app.main:app", "--host",
                        "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                        cwd=BACKEND, env=child_env, log=log)
                    _ready(base + "/api/v1/health/ready", process=backend, name="dataset S3 backend")
                def post(path, value):
                    return json_request(base, token, path, method="POST", payload=json.dumps(value).encode())
                def raw_post(path, value):
                    status, raw = raw_request(base, token, path, value)
                    return status, json.loads(raw)
                start()
                verify_empty_provider(base, token, "s3", bucket=name, prefix=prefix)
                if not _stop(backend):
                    raise RuntimeError("Backend did not stop before activation")
                backend = None
                exe, child_env = python_process_invocation(env)
                activated = subprocess.run([exe, "-m", "app.cli", "activate-empty-dataset-v2",
                    "--offline", "--confirm-bucket", name, "--confirm-prefix", prefix],
                    cwd=BACKEND, env=child_env, capture_output=True, timeout=60)
                if activated.returncode != 0:
                    raise RuntimeError("Explicit v2 activation CLI failed")
                marker_obj = direct.get_object(Bucket=name, Key=prefix+"/system/datasets/layout.json")
                with marker_obj["Body"] as body:
                    marker = json.loads(body.read())
                assert marker["schema_version"] == 2
                start()
                pid = post("/api/v1/projects", {"name":"Physical dataset faults","slug":"dataset-faults"})["id"]
                with Image.new("RGB", (64, 48), (13, 45, 77)) as image, BytesIO() as stream:
                    image.save(stream, format="PNG")
                    original = stream.getvalue()
                aid = upload_png(base, token, pid, 0, original)["asset"]["id"]
                journal_prefix = prefix + "/system/datasets/transactions-v2/"
                audit_prefix = prefix + "/records/audit/"
                cases = [(phase, method, target, cutoff, pending, False) for phase, method, target, cutoff, pending in PHASES]
                cases += [(phase + "_response", method, target, 0, 0 if method == "DELETE" or phase == "payload" else 1, True)
                          for phase, method, target, _, _ in PHASES]
                for phase, method, target, cutoff, pending, after_commit in cases:
                    print("[STAGE6 B3 TCP] Starting "+phase, flush=True)
                    dataset = post(f"/api/v1/projects/{pid}/datasets", {"name":phase})
                    dpath = f"/api/v1/datasets/{dataset['id']}"
                    draft = post(dpath+"/versions", {"expected_revision":dataset["revision"]})
                    vpath = f"/api/v1/dataset-versions/{draft['id']}"
                    status, raw = raw_request(base, token, vpath+"/items", {
                        "expected_revision":draft["revision"],"items":[{"asset_id":aid,"annotation_revision_id":None,"split":"train"}]},
                        method="PUT")
                    assert status == 200, status
                    before = json.loads(raw)
                    before_items = json_request(base,token,vpath+"/items")
                    before_parent = json_request(base,token,dpath)
                    path = vpath+"/publish"
                    command = {"expected_revision":before["revision"],"operation_id":str(uuid4()),"allow_unannotated":True}
                    audits = s3_key_count(direct, name, audit_prefix)
                    assert s3_key_count(direct, name, journal_prefix) == 0
                    if after_commit:
                        gate.arm_after_commit(method, path_contains=target)
                    else:
                        gate.arm(method, after_bytes=cutoff, path_contains=target)
                    expected_retry = 200
                    try:
                        status, doc = raw_post(path, command)
                        assert gate.fired.is_set(), "No real TCP cut"
                        cut = gate.snapshot()
                        assert_s3_failure(status, doc, code="DATASET_WRITE_UNCERTAIN")
                    finally:
                        gate.disarm()
                    assert s3_key_count(direct, name, journal_prefix) == pending
                    for route in ("/api/v1/health/ready", "/api/v1/storage/status",
                                  "/api/v1/projects", "/api/v1/assets", vpath, vpath+"/stats"):
                        status, _ = raw_request(base, token, route)
                        assert status == 503, (route, status)
                    if not _stop(backend):
                        raise RuntimeError("Dirty backend did not stop")
                    backend = None
                    start()
                    assert s3_key_count(direct, name, journal_prefix) == 0
                    recovered = json_request(base,token,vpath)
                    if pending or (after_commit and phase != "payload_response"):
                        assert recovered["state"] == "published"
                        assert recovered["publication"]["operation_id"] == command["operation_id"]
                    else:
                        assert recovered == before
                    status, revision = raw_post(path, command)
                    assert status == expected_retry, (phase, status)
                    assert revision["state"] == "published" and revision["revision"] == before["revision"]+1
                    assert revision["publication"]["operation_id"] == command["operation_id"]
                    assert raw_post(path, command) == (200, revision)
                    assert json_request(base,token,dpath)["revision"] == before_parent["revision"]+1
                    history = json_request(base, token, dpath+"/versions")
                    assert history["total"] == 1 and history["items"][0] == revision
                    actual_items = json_request(base,token,vpath+"/items")
                    assert actual_items["items"] == before_items["items"]
                    assert actual_items["revision"] == revision["revision"]
                    assert json_request(base,token,vpath+"/stats")["totals"]["images"] == 1
                    assert s3_key_count(direct, name, audit_prefix) == audits + 1
                    assert s3_key_count(direct, name, prefix + "/records/datasets/") == 0
                    assert s3_key_count(direct, name, prefix + "/datasets-v2/" + marker["generation"] + "/heads/") > 0
                    status, data = raw_request(base, token, f"/api/v1/assets/{aid}/file")
                    assert status == 200 and hashlib.sha256(data).digest() == hashlib.sha256(original).digest()
                    row = {"phase":phase,"cuts":cut.cut_count,"body_bytes":cut.cut_bytes,
                           "pending_before":pending,"pending_after":0,"retry_http":expected_retry,
                           "after_success_response":after_commit}
                    evidence.append(row)
                    print("STAGE6 B3 PHYSICAL S3 CASE PASS", json.dumps(row), flush=True)
                assert len(evidence) == 2 * len(PHASES)
                passed = True
        except Exception as exc:
            msg = str(exc)
            for private in (token, access, secret, str(root)):
                msg = msg.replace(private, "[REDACTED]")
            print(f"STAGE6 B3 S3 TCP FAIL phase={phase}: {type(exc).__name__}: {msg[:300]}", file=sys.stderr)
        finally:
            stopped = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(log, token, root, extra_secrets=(access, secret))
            if direct is not None:
                direct.close()
            try:
                container = cid is None or pg._docker(docker, "stop", "--time", "10", cid, timeout=35).returncode == 0
            except Exception:
                container = False
            cleaned = stopped and clean_test_directory(root)
    if passed and stopped and container and cleaned:
        print(json.dumps({"git_sha":git_sha(),"phases":evidence,"cleanup":True,"target_certified":False}))
        print("STAGE6 B3 S3 PHYSICAL PRE/POST-COMMIT TCP 12/12 PASS", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
