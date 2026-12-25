"""Installed REST graph and canonical recovery acceptance on disposable fixtures only."""
from hashlib import sha256
from http.client import HTTPConnection
from io import BytesIO
import json
from pathlib import Path
import subprocess
import socket
import time
from uuid import uuid4
from zipfile import ZipFile

from PIL import Image

from install_windows import clean_environment, create_state
from installed_dispatch import active_app
from installed_sqlite_backup import atomic_json
from qa_port import verified_instance
from test_windows_distribution import database, manager, token

API = "/api/v1"
CHECKS = ("rest-graph", "check-export-verify", "sqlite-dry-run-restore-resume",
          "source-unchanged", "target-not-empty-refused", "source-target-alias-refused")
NATIVE_CHECKS = ("native-target-restore", "native-target-resume", "native-source-unchanged",
                 "wrong-credentials-refused", "unavailable-refused", "missing-schema-refused")


def request(root, method, route, *, payload=None, body=None, extra=None, expected=200):
    headers = {"Authorization": "Bearer " + token(root), **(extra or {})}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn = HTTPConnection("127.0.0.1", verified_instance(root)["port"], timeout=30)
    try:
        conn.request(method, API + route, body=body, headers=headers)
        response = conn.getresponse()
        raw = response.read(8 * 1024 * 1024 + 1)
        if response.status != expected or len(raw) > 8 * 1024 * 1024:
            raise RuntimeError("Installed REST graph request failed: " + method + " " + route.split("/")[1])
        return raw, dict(response.getheaders())
    finally:
        conn.close()


def seed_graph(root):
    manager(root, "server")
    try:
        def post(route, value, expected=201, extra=None):
            return json.loads(request(root, "POST", route, payload=value, expected=expected, extra=extra)[0])

        domain = post("/domains", {"name": "Canonical fixture", "slug": "canonical-" + uuid4().hex})
        project = post("/projects", {"name": "Canonical project", "slug": "graph-" + uuid4().hex,
                                    "domain_id": domain["id"]})
        pid = project["id"]
        category = post(f"/projects/{pid}/classes",
                        {"name": "Defect", "code": "DEFECT", "kind": "object", "color_hex": "#123456"})
        with Image.new("RGB", (12, 9), (91, 40, 80)) as img, BytesIO() as stream:
            img.save(stream, format="PNG")
            original = stream.getvalue()
        boundary = "idm-" + uuid4().hex
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"fixture.png\"\r\n"
                "Content-Type: image/png\r\n\r\n").encode() + original + f"\r\n--{boundary}--\r\n".encode()
        uploaded = json.loads(request(root, "POST", f"/projects/{pid}/assets", body=body,
                                      extra={"Content-Type": "multipart/form-data; boundary=" + boundary},
                                      expected=201)[0])
        aid = uploaded["asset"]["id"]
        annotation = post("/annotation-sets", {"project_id": pid, "asset_id": aid,
                                              "name": "Historical", "task_kind": "detection"})
        route = f"/annotation-sets/{annotation['id']}/revisions"
        first = post(route, {"base_revision_id": None, "operation_id": str(uuid4()), "image_labels": [],
                             "objects": [{"id": str(uuid4()), "class_id": category["id"], "kind": "bbox",
                                          "geometry": {"x": 2, "y": 1, "width": 4, "height": 3}}]})
        post(route, {"base_revision_id": first["id"], "operation_id": str(uuid4()),
                     "image_labels": [], "objects": []})
        dataset = post(f"/projects/{pid}/datasets", {"name": "Canonical dataset"})
        version = post(f"/datasets/{dataset['id']}/versions", {"expected_revision": dataset["revision"]})
        route = f"/dataset-versions/{version['id']}"
        version = json.loads(request(root, "PUT", route + "/items",
                                     payload={"expected_revision": version["revision"], "items": [
                                         {"asset_id": aid, "annotation_revision_id": first["id"], "split": "train"}]})[0])
        version = post(route + "/publish", {"expected_revision": version["revision"],
                                             "operation_id": str(uuid4()), "allow_unannotated": False}, expected=200)
        job = post(route + "/exports", {"expected_revision": version["revision"], "allow_unannotated": False},
                   expected=202, extra={"Idempotency-Key": uuid4().hex})
        deadline = time.monotonic() + 120
        while True:
            actual = json.loads(request(root, "GET", f"/jobs/{job['id']}")[0])
            if actual["state"] == "completed":
                break
            if actual["state"] in {"failed", "cancelled"} or time.monotonic() >= deadline:
                raise RuntimeError("Installed YOLO export did not complete")
            time.sleep(.5)
        raw, headers = request(root, "GET", f"/jobs/{job['id']}/download")
        if sha256(raw).hexdigest() != {k.lower(): v for k, v in headers.items()}.get("x-content-sha256"):
            raise RuntimeError("Installed export digest mismatch")
        with ZipFile(BytesIO(raw)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            item = next(row for row in manifest["items"] if row["asset_id"] == aid)
            if (archive.testzip() is not None or archive.read(item["image_path"]) != original
                    or item["annotation_revision_id"] != first["id"] or not archive.read(item["label_path"])):
                raise RuntimeError("Export does not preserve the pinned historical annotation/image")
    finally:
        manager(root, "stop")


def dispatch_json(root, *args, success=True):
    app = active_app(root)
    result = subprocess.run([str(app / ".venv" / "Scripts" / "python.exe"),
                             str(app / "scripts" / "installed_manager.py"), *map(str, args)],
                            cwd=root, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", check=False, timeout=600)
    docs = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    if (result.returncode == 0) != success or len(docs) != 1 or (
            docs[0].get("status") == "pass") != success:
        raise RuntimeError("Unexpected installed canonical command result: " + args[0])
    return docs[0]


def restore_roundtrip(root, package, flags, digest):
    common = ["storage-restore", "--backup", package, "--offline-confirmed", *flags]
    dry = dispatch_json(root, *common, "--dry-run")
    result = dispatch_json(root, *common)
    if dry.get("mode") != "dry_run" or result.get("mode") != "restored":
        raise RuntimeError("Unexpected canonical restore mode")
    for doc in (dry, result):
        if doc["graph_sha256"] != digest or doc["activated"] is not False:
            raise RuntimeError("Canonical target graph/activation mismatch")
    refused = dispatch_json(root, *common, success=False)
    if refused.get("code") != "TARGET_NOT_EMPTY":
        raise RuntimeError("Nonempty target did not fail closed")
    resumed = dispatch_json(root, *common, "--resume")
    if resumed.get("mode") != "already_restored" or resumed["graph_sha256"] != digest:
        raise RuntimeError("Canonical resume graph mismatch")


def reject_attach(root, private, profile, name, codes):
    from installed_profiles import load_profile

    path = private / (name + ".json")
    atomic_json(path, profile)
    mode, settings = load_profile(path)
    state = private / (name + "-state")
    create_state(state, settings)
    app = active_app(root)
    result = subprocess.run([str(app / ".venv" / "Scripts" / "python.exe"),
                             str(app / "scripts" / "installed_smoke.py"),
                             "--storage", mode, "--web-only"], cwd=state, env=clean_environment(state),
                            capture_output=True, text=True, errors="replace", check=False, timeout=90)
    if result.returncode != 2 or not any("[ATTACH FAIL] " + code in result.stderr for code in codes):
        raise RuntimeError("Unsafe or unexpected attachment diagnosis: " + name)
    secret = profile.get("password", profile.get("secret_key"))
    if secret and secret in result.stdout + result.stderr:
        raise RuntimeError("Attachment diagnostic leaked credential")


def negative_provider_checks(root, private, mode, registry):
    if registry is None:
        raise RuntimeError("Missing disposable provider registry")
    profile = json.loads((registry / "profile.json").read_text(encoding="utf-8"))
    wrong = dict(profile)
    if mode == "postgres":
        wrong["password"] = uuid4().hex
        codes = ("PG_AUTH_REJECTED", "PG_CONNECTION_OR_TLS_FAILED")
    else:
        wrong["secret_key"] = uuid4().hex
        codes = ("S3_AUTH_REJECTED", "S3_PERMISSION_OR_AUTH_REJECTED")
    reject_attach(root, private, wrong, "wrong-credentials", codes)
    # Reserve a loopback port without listening so another local service cannot
    # be contacted by this negative test.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as reservation:
        reservation.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
        unavailable = dict(profile)
        if mode == "postgres":
            unavailable["port"] = port
            codes = ("PG_CONNECTION_OR_TLS_FAILED",)
        else:
            unavailable["endpoint"] = f"http://127.0.0.1:{port}"
            codes = ("S3_CONNECTION_FAILED", "S3_TIMEOUT")
        reject_attach(root, private, unavailable, "unavailable", codes)


def run_canonical_graph(root: Path, private: Path, mode: str, *, registry=None):
    from test_windows_installed_providers import (fixture_check, local_docker, provider,
                                                   load_profile, managed)
    from installed_permissions import protect_state
    private.mkdir(mode=0o700, exist_ok=False)
    protect_state(private)
    seed_graph(root)
    before = dispatch_json(root, "storage-check", "--offline-confirmed")["source_sha256"]
    output = private / "export"
    exported = dispatch_json(root, "storage-export", "--output", output, "--offline-confirmed")
    package = output / "package"
    verified = dispatch_json(root, "storage-verify", "--backup", package)
    counts = verified["counts"]
    required = {"domains", "projects", "classes", "assets", "annotation_sets", "annotation_revisions",
                "datasets", "dataset_versions", "jobs", "original", "preview", "snapshot", "artifact"}
    if (before != exported["graph_sha256"] or before != verified["graph_sha256"]
            or not all(counts.get(k, 0) > 0 for k in required)
            or counts["annotation_revisions"] < 2):
        raise RuntimeError("Incomplete installed canonical graph")
    # Reject the active source itself before attempting any restoration.
    if mode == "sqlite":
        flags, code = ["--target-sqlite", database(root)], "SAME_STORAGE"
    elif mode == "postgres":
        flags, code = ["--target-profile", registry / "profile.json"], "SAME_OR_AMBIGUOUS_STORAGE"
    else:
        flags, code = ["--target-profile", registry / "profile.json"], "OVERLAPPING_STORAGE"
    rejected = dispatch_json(root, "storage-restore", "--backup", package, "--offline-confirmed",
                             *flags, success=False)
    if rejected.get("code") != code:
        raise RuntimeError("Active source restore was not refused")
    sqlite = private / "sqlite-target"
    create_state(sqlite)
    fixture_check(sqlite)
    restore_roundtrip(root, package, ["--target-sqlite", sqlite / "data" / "idm.sqlite3"], before)
    checks = {name: "PASS" for name in CHECKS}
    if mode in ("postgres", "s3"):
        negative_provider_checks(root, private, mode, registry)
    if mode == "postgres":
        # Different fresh disposable container/database; never alter the source.
        docker = local_docker()
        with provider(docker, mode) as (profile, _, _):
            reject_attach(root, private, profile, "missing-schema", ("PG_SCHEMA_INCOMPATIBLE",))
            path = private / "native-target.json"
            atomic_json(path, profile)
            _, settings = load_profile(path)
            settings.update(AUTO_MIGRATE="true", S3_ALLOW_INITIALIZE="false")
            fixture = private / "native-init"
            create_state(fixture, settings)
            fixture_check(fixture)
            restore_roundtrip(root, package, ["--target-profile", path], before)
        checks.update({name: "PASS" for name in NATIVE_CHECKS})
    elif mode == "s3":
        # Do not broaden the source runtime policy for restoration. Prepare
        # a separate disposable provider/bucket with its own target credentials.
        if registry is None or managed.manage(registry, "status")["state"] != "running":
            raise RuntimeError("Managed test source ownership unavailable")
        docker = local_docker()
        with provider(docker, mode) as (profile, _, _):
            path = private / "native-target.json"
            atomic_json(path, profile)
            _, settings = load_profile(path)
            settings.update(AUTO_MIGRATE="false", S3_ALLOW_INITIALIZE="true")
            fixture = private / "native-init"
            create_state(fixture, settings)
            fixture_check(fixture)
            profile["prefix"] = "idm/restore-" + uuid4().hex
            reject_attach(root, private, profile, "missing-schema", ("S3_BUCKET_OR_SCHEMA_MISSING",
                                                                      "S3_SCHEMA_OR_RESTORE_PENDING"))
            atomic_json(path, profile)
            restore_roundtrip(root, package, ["--target-profile", path], before)
        checks.update({name: "PASS" for name in NATIVE_CHECKS})
    if dispatch_json(root, "storage-check", "--offline-confirmed")["source_sha256"] != before:
        raise RuntimeError("Canonical maintenance changed source graph")
    return {"status": "PASS", "graph_sha256": before, "counts": counts, "checks": checks}
