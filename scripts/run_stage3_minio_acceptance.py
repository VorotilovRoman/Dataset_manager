"""Real S3 Asset acceptance in a disposable pgsty/SILO (MinIO-compatible) Docker container.

Never uses Compose, existing bucket, named volume, fixed port or credentials.
Starts its own localhost-only container with an ephemeral identity, runs three
real boto3+FastAPI tests, then stops ONLY the container it created.

Docker Desktop must be running. A downloaded image is cached by Docker; this
script never prunes Docker images or mutates other running services.
"""
from __future__ import annotations

import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "pgsty/silo:RELEASE.2026-11-12T00-00-00Z@sha256:c20d112390b9a9ce8c11b8af95ad35bcaa62f4759663c09c936cd8d2b511f329"  # same image as infra/compose.yml
TEST_FILE = "backend/tests/integration/test_real_minio_asset.py"
READY_TIMEOUT_SECONDS = 120


def _docker(docker: str, *args: str, timeout: int = 25) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [docker, *args], text=True, cwd=ROOT, capture_output=True,
        check=False, timeout=timeout,
    )


def _ensure_docker(docker: str) -> None:
    info = _docker(docker, "info", "--format", "{{.ServerVersion}}", timeout=15)
    if info.returncode != 0:
        raise RuntimeError("Docker Engine is unavailable. Start Docker Desktop.")


def _port(docker: str, container_id: str) -> int:
    result = _docker(docker, "port", container_id, "9000/tcp")
    if result.returncode != 0:
        raise RuntimeError("Cannot read disposable S3 host port")
    for line in result.stdout.splitlines():
        match = re.fullmatch(r"127\.0\.0\.1:(\d+)", line.strip())
        if match:
            number = int(match.group(1))
            if 1 <= number <= 65535:
                return number
    raise RuntimeError("Refusing any S3 acceptance port not bound to 127.0.0.1")


UPSTREAM_CASES = (
    "test_real_minio_original_preview_cross_project_and_restart",
    "test_real_minio_integrity_detection_on_missing_original",
    "test_real_minio_link_failure_fails_closed_and_replays",
    "test_real_minio_stage3_asset_rest_parity",
    "test_real_minio_stage6_d4_e",
)


def _upstream_image(docker):
    import tempfile
    with tempfile.TemporaryDirectory(prefix="idm-minio-build-") as folder:
        iid = Path(folder) / "image.id"
        build = subprocess.run([docker, "build", "--pull", "--progress=plain", "--iidfile", str(iid),
                                "infra/minio-check"], cwd=ROOT, timeout=3600, check=False)
        image = iid.read_text(encoding="ascii").strip() if iid.is_file() else ""
    if build.returncode or not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise RuntimeError("Cannot build pinned upstream MinIO")
    print("[UPSTREAM MINIO] 7aac2a2c5b7c " + image, flush=True)
    return image


def _upstream_report(report):
    import xml.etree.ElementTree as ET
    try:
        cases = list(ET.parse(report).getroot().iter("testcase"))
        return (sorted(c.get("name", "") for c in cases) == sorted(UPSTREAM_CASES)
                and not any(el.tag in {"skipped", "failure", "error"} for c in cases for el in c))
    except (OSError, ET.ParseError):
        return False


def _await_ready(docker: str, container_id: str, port: int, *, upstream=False) -> None:
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        alive = _docker(docker, "inspect", "-f", "{{.State.Running}}", container_id)
        if alive.returncode or alive.stdout.strip() != "true":
            raise RuntimeError("Disposable S3 server exited before readiness")
        if upstream or _docker(
            docker, "exec", container_id, "silo", "healthcheck", "ready", timeout=8,
        ).returncode == 0:
            try:
                with urlopen(
                    f"http://127.0.0.1:{port}/minio/health/ready", timeout=3,
                ) as response:
                    if response.status == 200:
                        return
            except (URLError, OSError, TimeoutError):
                pass
        time.sleep(1)
    raise RuntimeError("Disposable S3 server failed readiness in 120 seconds")


def main(argv=None) -> int:
    import argparse
    import tempfile
    import xml.etree.ElementTree as ET

    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--upstream", action="store_true", help="Unmodified MinIO instead of SILO")
    modes.add_argument("--stage4-annotations", action="store_true")
    modes.add_argument("--stage5-datasets", action="store_true")
    modes.add_argument("--stage6-baseline", action="store_true")
    modes.add_argument("--stage6-v2-documents", action="store_true")
    modes.add_argument("--stage6-v2-repository", action="store_true")
    modes.add_argument("--stage6-v2-layout", action="store_true")
    modes.add_argument("--stage6-legacy-preflight", action="store_true")
    modes.add_argument("--stage6-legacy-copy", action="store_true")
    modes.add_argument("--stage6-legacy-cutover", action="store_true")
    modes.add_argument("--stage6-jobs", action="store_true")
    modes.add_argument("--stage6-job-blobs", action="store_true")
    modes.add_argument("--stage6-executor", action="store_true")
    modes.add_argument("--stage6-jobs-api", action="store_true")
    modes.add_argument("--stage6-d4-e", action="store_true")
    modes.add_argument("--stage6-fg", action="store_true")
    modes.add_argument("--stage6-h", action="store_true")
    modes.add_argument("--stage6-h2", action="store_true")
    modes.add_argument("--stage6-h22", action="store_true")
    modes.add_argument("--stage6-k", action="store_true")
    args = parser.parse_args([] if argv is None else argv)
    docker = shutil.which("docker")
    if not docker:
        print("[STAGE3 MINIO FAIL] Docker CLI missing", file=sys.stderr)
        return 1
    name = "idm-stage3-minio-" + uuid4().hex[:12]
    bucket = name
    access = "idm3_" + secrets.token_hex(8)
    secret = secrets.token_hex(24)
    cid = None
    status = 1
    cleaned = True

    try:
        _ensure_docker(docker)
        image = _upstream_image(docker) if args.upstream else IMAGE
        print(
            "[STAGE3 MINIO] Starting isolated " + ("upstream MinIO" if args.upstream else "SILO"),
            flush=True,
        )
        result = _docker(
            docker, "run", "--rm", "-d",
            "--name", name, "--label", "idm.stage3.minio.acceptance=true",
            "-e", "MINIO_ROOT_USER=" + access,
            "-e", "MINIO_ROOT_PASSWORD=" + secret,
            "-p", "127.0.0.1::9000",
            image, "server", "/tmp/data" if args.upstream else "/data", "--console-address", ":9001",
            timeout=240,
        )
        if result.returncode:
            if __package__:
                from .distribution_diagnostics import docker_failure_labels
            else:
                from distribution_diagnostics import docker_failure_labels
            print("Docker start:", docker_failure_labels(result.stderr or ""), file=sys.stderr)
            raise RuntimeError(
                "Cannot start disposable S3 image; verify Docker Desktop and disk space"
            )
        candidate = result.stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{12,64}", candidate):
            raise RuntimeError("Docker returned an invalid container ID")
        cid = candidate
        port = _port(docker, cid)
        if args.upstream:
            _await_ready(docker, cid, port, upstream=True)
        else:
            _await_ready(docker, cid, port)
        print(f"[STAGE3 MINIO] Ready at 127.0.0.1:{port}", flush=True)
        env = os.environ.copy()
        env.update({
            "PYTHONNOUSERSITE": "1",
            "IDM_STAGE3_MINIO_ACCEPTANCE": "1",
            "IDM_STAGE3_MINIO_ENDPOINT": f"http://127.0.0.1:{port}",
            "IDM_STAGE3_MINIO_BUCKET": bucket,
            "IDM_STAGE3_MINIO_ACCESS": access,
            "IDM_STAGE3_MINIO_SECRET": secret,
        })
        print("[STAGE3 MINIO] Running real boto3/S3 Asset HTTP acceptance.", flush=True)
        if args.upstream:
            with tempfile.TemporaryDirectory(prefix="idm-upstream-") as directory:
                report = Path(directory) / "minio.xml"
                run = subprocess.run(
                    [sys.executable, "-m", "pytest", *(f"{TEST_FILE}::{case}" for case in UPSTREAM_CASES),
                     "-v", "-s", "--junitxml", str(report)], env=env, cwd=ROOT, check=False, timeout=1800)
                status = 0 if run.returncode == 0 and _upstream_report(report) else 1
        elif args.stage4_annotations or args.stage5_datasets or args.stage6_baseline or args.stage6_v2_documents or args.stage6_v2_repository or args.stage6_v2_layout or args.stage6_legacy_preflight or args.stage6_legacy_copy or args.stage6_legacy_cutover or args.stage6_jobs or args.stage6_job_blobs or args.stage6_executor or args.stage6_jobs_api or args.stage6_d4_e or args.stage6_fg or args.stage6_h or args.stage6_h2 or args.stage6_h22 or args.stage6_k:
            required = ("test_real_minio_stage6_k" if args.stage6_k
                        else "test_real_minio_stage6_h22" if args.stage6_h22
                        else "test_real_minio_stage6_h2" if args.stage6_h2
                        else "test_real_minio_stage6_h" if args.stage6_h
                        else "test_real_minio_stage6_fg" if args.stage6_fg
                        else "test_real_minio_stage6_d4_e" if args.stage6_d4_e
                        else "test_real_minio_stage6_jobs_api" if args.stage6_jobs_api
                        else "test_real_minio_stage6_executor" if args.stage6_executor
                        else "test_real_minio_stage6_job_blobs" if args.stage6_job_blobs
                        else "test_real_minio_stage6_jobs" if args.stage6_jobs
                        else "test_real_minio_stage6_legacy_cutover" if args.stage6_legacy_cutover
                        else "test_real_minio_stage6_legacy_copy" if args.stage6_legacy_copy
                        else "test_real_minio_stage6_legacy_preflight" if args.stage6_legacy_preflight
                        else "test_real_minio_stage6_v2_layout" if args.stage6_v2_layout
                        else "test_real_minio_stage6_v2_repository" if args.stage6_v2_repository
                        else "test_real_minio_stage6_v2_documents" if args.stage6_v2_documents
                        else "test_real_minio_stage6_golden" if args.stage6_baseline
                        else "test_real_minio_stage5_datasets" if args.stage5_datasets
                        else "test_real_minio_stage4_annotations")
            with tempfile.TemporaryDirectory(prefix="idm-stage4-s3-") as directory:
                report = Path(directory) / "annotations.xml"
                status = subprocess.run(
                    [sys.executable, "-m", "pytest", f"{TEST_FILE}::{required}", "-v", "-s",
                     "--junitxml", str(report)], env=env, cwd=ROOT, check=False,
                ).returncode
                if status == 0:
                    try:
                        cases = list(ET.parse(report).getroot().iter("testcase"))
                        if (len(cases) != 1 or cases[0].get("name") != required
                                or any(child.tag in ("skipped", "failure", "error") for child in cases[0])):
                            status = 1
                    except (OSError, ET.ParseError):
                        status = 1
        else:
            status = subprocess.run(
                [sys.executable, "-m", "pytest", TEST_FILE, "-v", "-s"],
                env=env, cwd=ROOT, check=False,
            ).returncode
    except subprocess.TimeoutExpired:
        # TimeoutExpired.__str__ includes the complete command with credentials.
        print("[FAIL] IDM Docker command timed out or acceptance timed out", file=sys.stderr, flush=True)
    except (RuntimeError, OSError) as exc:
        # Do not print generated access/secret keys or Docker command.
        print(f"[STAGE3 MINIO FAIL] {exc}", file=sys.stderr, flush=True)
    finally:
        if cid:
            print("[STAGE3 MINIO] Stopping ONLY the disposable test server.", flush=True)
            try:
                stopped = _docker(docker, "stop", "--time", "5", cid, timeout=30)
                if stopped.returncode:
                    cleaned = False
            except (OSError, subprocess.TimeoutExpired):
                cleaned = False
            if not cleaned:
                print(
                    f"[STAGE3 MINIO WARNING] Check cleanup: "
                    f"docker ps -a --filter name={name}",
                    file=sys.stderr,
                    flush=True,
                )
    if status == 0 and cleaned:
        print("UPSTREAM MINIO 5/5 PASS" if args.upstream
              else "STAGE6 REAL SILO K PASS" if args.stage6_k
              else "STAGE6 REAL SILO H22 PASS" if args.stage6_h22
              else "STAGE6 REAL SILO H2 PASS" if args.stage6_h2
              else "STAGE6 REAL SILO H PASS" if args.stage6_h
              else "STAGE6 REAL SILO F-G PASS" if args.stage6_fg
              else "STAGE6 REAL SILO D4-E PASS" if args.stage6_d4_e
              else "STAGE6 REAL SILO JOBS API PASS" if args.stage6_jobs_api
              else "STAGE6 REAL SILO EXECUTOR PASS" if args.stage6_executor
              else "STAGE6 REAL SILO JOB BLOBS PASS" if args.stage6_job_blobs
              else "STAGE6 REAL SILO JOBS PASS" if args.stage6_jobs
              else "STAGE6 REAL SILO LEGACY CUTOVER PASS" if args.stage6_legacy_cutover
              else "STAGE6 REAL SILO LEGACY COPY PASS" if args.stage6_legacy_copy
              else "STAGE6 REAL SILO LEGACY PREFLIGHT PASS" if args.stage6_legacy_preflight
              else "STAGE6 REAL SILO V2 LAYOUT PASS" if args.stage6_v2_layout
              else "STAGE6 REAL SILO V2 REPOSITORY PASS" if args.stage6_v2_repository
              else "STAGE6 REAL SILO V2 DOCUMENTS PASS" if args.stage6_v2_documents
              else "STAGE6 REAL SILO GOLDEN PASS" if args.stage6_baseline
              else "STAGE 5 REAL S3 DATASET ACCEPTANCE PASSED" if args.stage5_datasets
              else "STAGE 4 REAL S3 ANNOTATION ACCEPTANCE PASSED" if args.stage4_annotations
              else "STAGE 3-D REAL MINIO ASSET ACCEPTANCE PASSED", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
