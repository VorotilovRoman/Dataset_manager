"""Stage 3-I real S3-store TCP cuts during upload/download of TIFF original.

Unlike client->backend socket abort or mocked boto3 EndpointConnectionError,
this routes EVERY backend->S3 request through a disposable loopback proxy.
It cuts the TCP connection mid-Object PUT and mid-Object GET, verifies
503/fail-closed, restarts uvicorn with the SAME isolated S3 bucket, and
verifies no phantom Asset, clean recovery and original SHA after retry.

Default: 4 MiB smoke; --full: real 128 MiB TIFF for each failure and retry.
Only a fresh --rm SILO container and unique test bucket/prefix are allowed.
This runner never points at existing S3 or Docker Compose resources.
"""
from __future__ import annotations

import argparse
import http.client
import json
import boto3
from botocore.config import Config
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import run_stage3_postgres_acceptance as pg
import run_stage3_minio_acceptance as silo
from run_stage3_h_provider_load import (
    configure_provider_env, start_container, verify_empty_provider,
    container_snapshot,
)
from run_stage3_h_s3_large import s3_counts
from run_stage3_large_upload import (
    _connection, check_original, post_file, write_rgb_tiff,
)
from run_stage3_load import (
    MIB, PREFIX, clean_test_directory, git_sha, json_request,
    print_sanitized_backend_tail,
)
from run_stage3_react_e2e import BACKEND, _ready, _spawn, _stop, free_port
from stage3_h_resources import python_process_invocation, read_process_resources
from stage3_i_s3_tcp_proxy import s3_fault_proxy


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true",
                        help="Real 128 MiB original and mid-body S3 network faults")
    parser.add_argument("--size-mib", type=int,
                        help="Smoke only 1..16 MiB; full always exact 128 MiB")
    parser.add_argument("--report-json", type=Path,
                        help="Optional .json in an existing directory")
    args = parser.parse_args(argv)
    if args.full and args.size_mib is not None:
        parser.error("--full is exactly 128MiB and cannot be resized")
    args.size_mib = 128 if args.full else (4 if args.size_mib is None else args.size_mib)
    if not 1 <= args.size_mib <= (128 if args.full else 16):
        parser.error("Only 1..16MiB smoke, or explicit --full=128MiB")
    return args


def get_status(base: str, token: str, route: str) -> tuple[int, dict]:
    """Inspect expected HTTP failure without swallowing integrity response."""
    connection = _connection(base, timeout=45)
    try:
        connection.request("GET", route, headers={
            "Authorization": f"Bearer {token}", "Connection": "close",
        })
        response = connection.getresponse()
        payload = response.read(128 * 1024 + 1)
        if len(payload) > 128 * 1024:
            raise RuntimeError("Unexpectedly large error response")
        doc = json.loads(payload)
        if not isinstance(doc, dict):
            raise RuntimeError("Malformed backend response")
        return response.status, doc
    finally:
        connection.close()


def link_status(base: str, token: str, project_id: str,
                asset_id: str) -> tuple[int, dict]:
    """Bounded REST POST to an existing global Asset."""
    connection = _connection(base, timeout=60)
    try:
        body = b'{"display_name":null}'
        connection.request("POST",
                           f"/api/v1/projects/{project_id}/assets/{asset_id}",
                           body=body, headers={
                               "Authorization": f"Bearer {token}",
                               "Content-Type": "application/json",
                               "Connection": "close",
                           })
        response = connection.getresponse()
        payload = response.read(128 * 1024 + 1)
        if len(payload) > 128 * 1024:
            raise RuntimeError("Unexpectedly large S3 link response")
        parsed = json.loads(payload)
        if not isinstance(parsed, dict):
            raise RuntimeError("Invalid S3 link response JSON")
        return response.status, parsed
    finally:
        connection.close()


def s3_key_count(client, bucket: str, prefix: str) -> int:
    """Count provider objects under one known, isolated test prefix."""
    count = 0
    marker = None
    while True:
        opts = {"Bucket": bucket, "Prefix": prefix}
        if marker is not None:
            opts["ContinuationToken"] = marker
        page = client.list_objects_v2(**opts)
        count += len(page.get("Contents", []))
        if not page.get("IsTruncated"):
            return count
        marker = page["NextContinuationToken"]


def assert_s3_failure(status: int, body: dict, *, code: str) -> None:
    """Only a controlled 503 with the correct code is a PASS fault outcome."""
    actual = body.get("error", {}).get("code")
    if status != 503 or actual != code:
        raise RuntimeError(f"Expected HTTP 503 {code}; got HTTP {status} / {str(actual)[:64]}")


def start_backend(env: dict, port: int, log: Path):
    executable, child_env = python_process_invocation(env)
    child = _spawn(
        [executable, "-m", "uvicorn", "app.main:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=BACKEND, env=child_env, log=log,
    )
    _ready(f"http://127.0.0.1:{port}/api/v1/health/ready",
           process=child, name="S3 TCP fault backend")
    return child


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    docker = shutil.which("docker")
    if docker is None:
        print("[STAGE3-I S3 TCP FAIL] Docker unavailable", file=sys.stderr)
        return 1
    access = "idm3_" + secrets.token_hex(8)
    secret = secrets.token_hex(24)
    token = "idm-stage3i-s3-tcp-" + secrets.token_urlsafe(24)
    name = "idm-stage3-h-silo-" + uuid4().hex[:12]
    prefix = "idm/stage3h/" + uuid4().hex
    cid = None
    backend = None
    phase = "initial"
    report = None
    passed = False
    container_stopped = backend_stopped = temp_cleaned = False

    with tempfile.TemporaryDirectory(prefix=PREFIX,
                                     ignore_cleanup_errors=True) as folder:
        root = Path(folder).resolve()
        log = root / "backend.log"
        image = root / "network-fault.tif"
        try:
            required = args.size_mib * MIB * 5 + 512 * MIB
            if shutil.disk_usage(root).free < required:
                raise RuntimeError("Insufficient host temporary disk")
            pg._ensure_docker(docker)
            phase = "generate exact size TIFF"
            sha, width, height = write_rgb_tiff(
                image, size_mib=args.size_mib, seed=41696)
            phase = "start disposable SILO"
            cid = start_container(docker, "s3", name, "unused", access, secret)
            upstream_port = silo._port(docker, cid)
            silo._await_ready(docker, cid, upstream_port)

            phase = "proxy/backend and real TCP fault phases"
            with s3_fault_proxy(upstream_port) as (proxy_port, gate):
                port = free_port()
                base = f"http://127.0.0.1:{port}"
                env = configure_provider_env(
                    "s3", db=root / "forbidden.sqlite3", token=token,
                    api_port=port, store_port=proxy_port, password="unused",
                    access=access, secret=secret, bucket=name, prefix=prefix,
                )
                # Lower boto3 retries only on this disposable backend: every
                # failed PUT attempt is also cut by the proxy until disarmed.
                env["AWS_MAX_ATTEMPTS"] = "1"
                env["AWS_RETRY_MODE"] = "standard"
                env["MAX_UPLOAD_BYTES"] = str(args.size_mib * MIB)

                backend = start_backend(env, port, log)
                verify_empty_provider(base, token, "s3", bucket=name,
                                      prefix=prefix)
                project = json_request(
                    base, token, "/api/v1/projects", method="POST",
                    payload=json.dumps({
                        "name": "Isolated S3 physical TCP fault test",
                        "slug": "stage3-i-s3-tcp-" + uuid4().hex[:10],
                    }).encode(),
                )
                phase = "PUT body: break backend->S3 during real original"
                cut_after = max(65536, min(args.size_mib * MIB // 4, 2 * MIB))
                gate.arm("PUT", after_bytes=cut_after)
                try:
                    failed_status, failed = post_file(
                        base, token, project["id"], image)
                    put_fault = gate.snapshot()
                    if not gate.fired.is_set():
                        raise RuntimeError("Real S3 PUT TCP cut was not exercised")
                    assert_s3_failure(failed_status, failed,
                                      code="ASSET_WRITE_UNCERTAIN")
                finally:
                    gate.disarm()

                phase = "failed write must block subsequent operations"
                dirty_status, dirty = get_status(base, token, "/api/v1/assets")
                assert_s3_failure(dirty_status, dirty,
                                  code="ASSET_RECOVERY_REQUIRED")

                phase = "restart same S3 bucket and attest orphan cleanup"
                if not _stop(backend):
                    raise RuntimeError("Failed to stop dirty test backend")
                backend = None
                backend = start_backend(env, port, root / "backend-restart.log")
                page = json_request(base, token, "/api/v1/assets?limit=100")
                if page.get("total") != 0:
                    raise RuntimeError("Aborted S3 PUT created phantom Asset")
                records_before, blobs_before = s3_counts(
                    base, token, name, prefix)
                if blobs_before != 0:
                    raise RuntimeError("Partial PUT left orphan binary in S3")
                if records_before < 1:
                    raise RuntimeError("Test project vanished after recovery")

                phase = "healthy 128MiB POST/GET after restart"
                initial = read_process_resources(backend.pid)
                valid_status, valid = post_file(base, token, project["id"], image)
                asset = valid.get("asset", {})
                if (valid_status != 201 or asset.get("sha256") != sha
                        or asset.get("byte_size") != image.stat().st_size
                        or not valid.get("asset_created")
                        or not valid.get("link_created")):
                    raise RuntimeError("Healthy S3 retry did not create verified Asset")
                aid = asset.get("id", "")
                check_original(base, token, aid, sha, image.stat().st_size)

                phase = "GET body: break S3->backend in real original"
                gate.arm("GET", after_bytes=cut_after)
                try:
                    got_status, got = get_status(
                        base, token, f"/api/v1/assets/{aid}/file")
                    get_fault = gate.snapshot()
                    if not gate.fired.is_set():
                        raise RuntimeError("Real S3 GET TCP cut was not exercised")
                    assert_s3_failure(got_status, got,
                                      code="ASSET_INTEGRITY_ERROR")
                finally:
                    gate.disarm()

                phase = "recovery GET must reproduce identical SHA"
                check_original(base, token, aid, sha, image.stat().st_size)
                page = json_request(base, token, "/api/v1/assets?limit=100")
                if page.get("total") != 1 or len(page.get("items", [])) != 1:
                    raise RuntimeError("S3 GET fault altered Asset index")
                # A second physical fault must target JSON metadata after
                # durable intent has already been stored by S3AssetRepository.
                phase = "create second project for physical journal fault"
                target_project = json_request(
                    base, token, "/api/v1/projects", method="POST",
                    payload=json.dumps({
                        "name": "S3 durable journal fault contender",
                        "slug": "stage3-i-journal-" + uuid4().hex[:10],
                    }).encode(),
                )["id"]
                direct = boto3.client(
                    "s3", endpoint_url=f"http://127.0.0.1:{upstream_port}",
                    aws_access_key_id=access, aws_secret_access_key=secret,
                    config=Config(signature_version="s3v4",
                                  s3={"addressing_style": "path"},
                                  retries={"max_attempts": 1}),
                )
                audit_prefix = prefix + "/records/audit/"
                intent_prefix = prefix + "/system/assets/transactions/"
                audit_before = s3_key_count(direct, name, audit_prefix)
                if s3_key_count(direct, name, intent_prefix):
                    raise RuntimeError("Unexpected pre-existing S3 Asset journal intent")

                phase = "cut link JSON PUT after durable journal intent"
                gate.arm("PUT", after_bytes=1,
                         path_contains="records/asset_links/")
                try:
                    failed_link_status, failed_link = link_status(
                        base, token, target_project, aid)
                    metadata_fault = gate.snapshot()
                    if not gate.fired.is_set():
                        raise RuntimeError("Targeted link metadata TCP cut did not fire")
                    assert_s3_failure(failed_link_status, failed_link,
                                      code="ASSET_WRITE_UNCERTAIN")
                finally:
                    gate.disarm()

                phase = "uncertain S3 metadata blocks further reads"
                blocked_status, blocked = get_status(
                    base, token, "/api/v1/assets?limit=100")
                assert_s3_failure(blocked_status, blocked,
                                  code="ASSET_RECOVERY_REQUIRED")
                if s3_key_count(direct, name, intent_prefix) != 1:
                    raise RuntimeError("Durable S3 intent missing after metadata fault")

                phase = "replay real durable S3 intent after backend restart"
                if not _stop(backend):
                    raise RuntimeError("Could not stop uncertain S3 backend")
                backend = None
                backend = start_backend(env, port, root / "backend-journal-restart.log")
                # Compare CPU measurements within the SAME backend process.
                # The preceding restart changes PID and resets CPU counters.
                initial = read_process_resources(backend.pid)
                if s3_key_count(direct, name, intent_prefix):
                    raise RuntimeError("Recovered S3 intent was not removed")
                if s3_key_count(direct, name, audit_prefix) != audit_before + 1:
                    raise RuntimeError("Journal recovery created wrong audit count")
                relink_status, relink = link_status(
                    base, token, target_project, aid)
                if (relink_status != 200 or relink.get("asset_created") is not False
                        or relink.get("link_created") is not False):
                    raise RuntimeError("Recovered Project-Asset link is not idempotent")
                if s3_key_count(direct, name, audit_prefix) != audit_before + 1:
                    raise RuntimeError("Idempotent link created duplicate S3 audit")
                check_original(base, token, aid, sha, image.stat().st_size)
                page = json_request(base, token, "/api/v1/assets?limit=100")
                if page.get("total") != 1:
                    raise RuntimeError("Journal recovery created phantom Asset")

                # Finish the S3 journal phase matrix with two additional
                # physical failures. Each test uses a fresh project and a
                # clean journal, never an existing/production provider.
                journal_followups = {}
                for fault_name, fault_method, target, cutoff in (
                    ("audit_put", "PUT", "records/audit/", 1),
                    ("intent_delete", "DELETE",
                     "system/assets/transactions/", 0),
                ):
                    phase = f"{fault_name}: create isolated linked-project contender"
                    extra_project = json_request(
                        base, token, "/api/v1/projects", method="POST",
                        payload=json.dumps({
                            "name": f"S3 journal {fault_name} fault contender",
                            "slug": "stage3-i-" + fault_name.replace("_", "-")
                                    + "-" + uuid4().hex[:10],
                        }).encode(),
                    )["id"]
                    audits_before = s3_key_count(direct, name, audit_prefix)
                    if s3_key_count(direct, name, intent_prefix):
                        raise RuntimeError(
                            f"{fault_name}: previous S3 intent not cleaned")

                    phase = f"{fault_name}: inject physical backend-to-SILO TCP failure"
                    gate.arm(fault_method, after_bytes=cutoff,
                             path_contains=target)
                    try:
                        failed_status, failed_doc = link_status(
                            base, token, extra_project, aid)
                        fault_snapshot = gate.snapshot()
                        if not gate.fired.is_set():
                            raise RuntimeError(f"{fault_name}: TCP gate did not fire")
                        assert_s3_failure(
                            failed_status, failed_doc,
                            code="ASSET_WRITE_UNCERTAIN")
                    finally:
                        gate.disarm()

                    phase = f"{fault_name}: assert fail-closed and persisted intent"
                    blocked_status, blocked_doc = get_status(
                        base, token, "/api/v1/assets?limit=100")
                    assert_s3_failure(
                        blocked_status, blocked_doc,
                        code="ASSET_RECOVERY_REQUIRED")
                    if s3_key_count(direct, name, intent_prefix) != 1:
                        raise RuntimeError(
                            f"{fault_name}: expected one durable intent")
                    audit_during = s3_key_count(direct, name, audit_prefix)
                    if fault_name == "audit_put" and audit_during != audits_before:
                        raise RuntimeError(
                            "Audit PUT fault unexpectedly committed audit")
                    if fault_name == "intent_delete" and audit_during != audits_before + 1:
                        raise RuntimeError(
                            "Intent DELETE fault did not reach committed audit phase")

                    phase = f"{fault_name}: restart and replay persisted intent"
                    if not _stop(backend):
                        raise RuntimeError(f"{fault_name}: could not stop backend")
                    backend = None
                    backend = start_backend(
                        env, port, root / f"backend-{fault_name}-restart.log")
                    initial = read_process_resources(backend.pid)
                    if s3_key_count(direct, name, intent_prefix) != 0:
                        raise RuntimeError(
                            f"{fault_name}: replay left pending S3 intent")
                    if s3_key_count(direct, name, audit_prefix) != audits_before + 1:
                        raise RuntimeError(
                            f"{fault_name}: audit replay missing or duplicated")
                    status_after, linked_after = link_status(
                        base, token, extra_project, aid)
                    if (status_after != 200
                            or linked_after.get("asset_created") is not False
                            or linked_after.get("link_created") is not False):
                        raise RuntimeError(
                            f"{fault_name}: replayed link not idempotent")
                    if s3_key_count(direct, name, audit_prefix) != audits_before + 1:
                        raise RuntimeError(
                            f"{fault_name}: retry duplicated immutable audit")
                    page = json_request(base, token, "/api/v1/assets?limit=100")
                    if page.get("total") != 1:
                        raise RuntimeError(
                            f"{fault_name}: replay created a phantom Asset")
                    check_original(base, token, aid, sha, image.stat().st_size)
                    journal_followups[fault_name] = {
                        "connections_cut": fault_snapshot.cut_count,
                        "forwarded_body_bytes_last_cut": fault_snapshot.cut_bytes,
                        "intent_before_restart": 1,
                        "intent_after_restart": 0,
                        "audit_count_added_after_replay": 1,
                        "link_retry_http_200": True,
                        "original_sha256_verified": True,
                    }

                # New-Asset metadata commit is a different durable
                # transaction from linking an already committed global Asset.
                # Stage a distinct 128MiB source, then cut ONLY the Asset
                # metadata JSON PUT; original and thumbnail were saved first.
                phase = "generate distinct original for new-Asset journal recovery"
                second_image = root / "new-asset-journal-fault.tif"
                second_sha, _, _ = write_rgb_tiff(
                    second_image, size_mib=args.size_mib, seed=41697)
                if second_sha == sha:
                    raise RuntimeError("Second S3 journal image SHA unexpectedly identical")
                second_project = json_request(
                    base, token, "/api/v1/projects", method="POST",
                    payload=json.dumps({
                        "name": "New S3 Asset journal fault contender",
                        "slug": "stage3-i-new-asset-" + uuid4().hex[:10],
                    }).encode(),
                )["id"]
                audit_before_new = s3_key_count(direct, name, audit_prefix)
                if s3_key_count(direct, name, intent_prefix):
                    raise RuntimeError("New Asset fault requires clean journal")

                phase = "new Asset record JSON PUT TCP fault after durable intent"
                gate.arm("PUT", after_bytes=1, path_contains="records/assets/")
                try:
                    new_status, new_response = post_file(
                        base, token, second_project, second_image)
                    new_asset_fault = gate.snapshot()
                    if not gate.fired.is_set():
                        raise RuntimeError("New Asset metadata TCP fault did not fire")
                    assert_s3_failure(
                        new_status, new_response, code="ASSET_WRITE_UNCERTAIN")
                finally:
                    gate.disarm()

                phase = "verify new Asset intent and staged blob before restart"
                blocked_status, blocked_response = get_status(
                    base, token, "/api/v1/assets?limit=100")
                assert_s3_failure(
                    blocked_status, blocked_response,
                    code="ASSET_RECOVERY_REQUIRED")
                pending = direct.list_objects_v2(
                    Bucket=name, Prefix=intent_prefix).get("Contents", [])
                if len(pending) != 1:
                    raise RuntimeError("New Asset journal must persist exactly one intent")
                intent_obj = direct.get_object(Bucket=name, Key=pending[0]["Key"])
                try:
                    intent_doc = json.loads(intent_obj["Body"].read())
                finally:
                    intent_obj["Body"].close()
                asset_after = intent_doc.get("asset_after")
                if (not isinstance(asset_after, dict)
                        or asset_after.get("facts", {}).get("sha256") != second_sha
                        or intent_doc.get("project_id") != second_project
                        or len(intent_doc.get("audits", [])) != 2):
                    raise RuntimeError("New Asset journal missing create+link intents")
                recovered_asset_id = intent_doc["asset_id"]
                if asset_after.get("id") != recovered_asset_id:
                    raise RuntimeError("New Asset journal Asset ID mismatch")
                # The original is immutable and already staged before the
                # metadata commit begins; verify it exists on real S3.
                if s3_key_count(
                        direct, name, prefix + "/blobs/assets/" + second_sha) != 1:
                    raise RuntimeError("New Asset staged original is missing")

                phase = "restart and recover new Asset metadata+link+two audits"
                if not _stop(backend):
                    raise RuntimeError("Could not stop new-Asset uncertain backend")
                backend = None
                backend = start_backend(
                    env, port, root / "backend-new-asset-restart.log")
                initial = read_process_resources(backend.pid)
                if s3_key_count(direct, name, intent_prefix):
                    raise RuntimeError("New Asset intent remains after recovery")
                if s3_key_count(direct, name, audit_prefix) != audit_before_new + 2:
                    raise RuntimeError("New Asset journal did not emit exactly two audits")
                recovered_status, recovered = get_status(
                    base, token, f"/api/v1/assets/{recovered_asset_id}")
                if (recovered_status != 200
                        or recovered.get("sha256") != second_sha
                        or recovered.get("byte_size") != second_image.stat().st_size):
                    raise RuntimeError("Recovered new Asset metadata is incorrect")
                check_original(
                    base, token, recovered_asset_id, second_sha,
                    second_image.stat().st_size)
                linked_status, linked_outcome = link_status(
                    base, token, second_project, recovered_asset_id)
                if (linked_status != 200
                        or linked_outcome.get("asset_created") is not False
                        or linked_outcome.get("link_created") is not False):
                    raise RuntimeError("Recovered new Asset/link not idempotent")
                if s3_key_count(direct, name, audit_prefix) != audit_before_new + 2:
                    raise RuntimeError("New Asset/link retry duplicated S3 audit")
                page = json_request(base, token, "/api/v1/assets?limit=100")
                if page.get("total") != 2:
                    raise RuntimeError("New Asset metadata recovery produced wrong Asset count")
                new_asset_journal = {
                    "cut_connections": new_asset_fault.cut_count,
                    "cut_body_bytes": new_asset_fault.cut_bytes,
                    "pending_intent_before_restart": 1,
                    "pending_intent_after_restart": 0,
                    "audits_after_replay": 2,
                    "asset_count": 2,
                    "sha256_preserved": True,
                    "replay_link_idempotent": True,
                }

                after = read_process_resources(backend.pid)
                if backend.poll() is not None:
                    raise RuntimeError("Backend crashed in real S3 fault test")
                measured = bool(initial is not None and after is not None
                                and after["peak_working_set_bytes"] > 0
                                and after["cpu_seconds"] > initial["cpu_seconds"])
                if args.full and not measured:
                    raise RuntimeError("Full S3 TCP test requires measured backend CPU/RSS")

                report = {
                    "stage": "3-I real backend-to-SILO TCP PUT/GET faults",
                    "status": "S3_TCP_FAULT_AND_RECOVERY_PASS_OBSERVED_HOST"
                              if args.full else "S3_TCP_FAULT_SMOKE_PASS",
                    "git_sha": git_sha(),
                    "provider": "s3-compatible",
                    "original_bytes": image.stat().st_size,
                    "original_sha256": sha,
                    "put_cut": {"connections_cut": put_fault.cut_count,
                                "forwarded_bytes_last_cut": put_fault.cut_bytes},
                    "get_cut": {"connections_cut": get_fault.cut_count,
                                "forwarded_bytes_last_cut": get_fault.cut_bytes},
                    "post_fault_restart_no_phantom": True,
                    "post_fault_orphan_blob_count": blobs_before,
                    "verified_original_after_get_retry": True,
                    "journal_link_tcp_fault": {
                        "connections_cut": metadata_fault.cut_count,
                        "forwarded_body_bytes_last_cut": metadata_fault.cut_bytes,
                        "durable_intent_before_restart": 1,
                        "durable_intent_after_restart": 0,
                        "audit_count_added_after_replay": 1,
                        "idempotent_link_after_replay": True,
                        "sha256_preserved": True,
                    },
                    "journal_followup_tcp_faults": journal_followups,
                    "journal_new_asset_metadata_tcp_fault": new_asset_journal,
                    "backend_resources": ({
                        "available": True,
                        "peak_working_set_mib":
                            round(after["peak_working_set_bytes"] / MIB, 2),
                        "cpu_seconds_delta":
                            round(after["cpu_seconds"] - initial["cpu_seconds"], 3),
                    } if measured else {"available": False}),
                    "hardware": {"os": platform.platform(),
                                 "reported_logical_cpu_count": os.cpu_count()},
                    "target_4vcpu_8gib_ssd_attested": False,
                    "note": "Actual TCP fault between uvicorn and the isolated S3 "
                            "server, not mocked boto3 exceptions or a client GET "
                            "abort. No target CPU/RAM/disk cgroup limits.",
                }
                passed = True
        except (RuntimeError, ValueError, OSError, KeyError, TypeError,
                json.JSONDecodeError, subprocess.TimeoutExpired,
                TimeoutError, http.client.HTTPException) as exc:
            msg = str(exc)
            for private in (token, access, secret, str(root)):
                if private:
                    msg = msg.replace(private, "[REDACTED]")
            print(f"[STAGE3-I S3 TCP FAIL] phase={phase}: "
                  f"{type(exc).__name__}: {msg[:500]}",
                  file=sys.stderr, flush=True)
        finally:
            backend_stopped = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(
                    log, token, root, extra_secrets=(access, secret))
            if cid is not None:
                try:
                    result = pg._docker(docker, "stop", "--time", "10",
                                        cid, timeout=35)
                    container_stopped = result.returncode == 0
                except (OSError, subprocess.TimeoutExpired):
                    container_stopped = False
                if not container_stopped:
                    print("[STAGE3-I S3 TCP FAIL] Check disposable container "
                          f"docker ps -a --filter name={name}",
                          file=sys.stderr, flush=True)
            else:
                container_stopped = True
            temp_cleaned = backend_stopped and clean_test_directory(root)

    cleanup_ok = passed and backend_stopped and container_stopped and temp_cleaned
    if cleanup_ok and report is not None:
        report["cleanup"] = {
            "backend_stopped": backend_stopped,
            "provider_stopped": container_stopped,
            "owned_temp_cleaned": temp_cleaned,
        }
        print("[STAGE3-I S3 TCP] " + json.dumps(report, ensure_ascii=False),
              flush=True)
    if args.report_json is not None and cleanup_ok and report is not None:
        destination = args.report_json.resolve()
        if destination.suffix.lower() != ".json" or not destination.parent.is_dir():
            print("[STAGE3-I S3 TCP FAIL] Report requires existing .json parent",
                  file=sys.stderr)
            return 1
        destination.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
    if cleanup_ok:
        print("STAGE 3-I REAL SILO S3 TCP "
              + ("128MIB PUT GET FAULT AND RECOVERY" if args.full
                 else "SMOKE") + " PASSED", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
