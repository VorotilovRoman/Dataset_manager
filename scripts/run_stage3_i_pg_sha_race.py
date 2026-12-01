"""Stage 3-I: real PostgreSQL17 concurrent identical-SHA uploads and links.

Unlike 2 distinct 128MiB originals, this exercises the UNIQUE(sha256)
winner/loser path and the UNIQUE(project_id,asset_id) race on actual SQL.
The backend is a fresh loopback uvicorn; PostgreSQL17 is docker run --rm,
random loopback port, empty database, random credentials, no named volume.

Safe smoke: 4 concurrent clients / 1MiB TIFF. --full: 8 clients / 4MiB TIFF.
Full NFR-05 2x128MiB is separately accepted and not repeated here.
"""
from __future__ import annotations

import argparse
import http.client
import re
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from uuid import uuid4

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import run_stage3_postgres_acceptance as pg
from run_stage3_h_provider_load import (
    configure_provider_env, start_container, verify_empty_provider, container_snapshot,
)
from run_stage3_h_postgres_large import sql_counts
from run_stage3_large_upload import _connection, post_file, write_rgb_tiff, check_original
from run_stage3_load import (
    MIB, PREFIX, clean_test_directory, git_sha, json_request,
    print_sanitized_backend_tail,
)
from run_stage3_react_e2e import BACKEND, _ready, _spawn, _stop, free_port
from stage3_h_resources import python_process_invocation, read_process_resources


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true",
                        help="Eight real simultaneous SHA/link contenders at 4MiB")
    parser.add_argument("--workers", type=int,
                        help="Default: 4 smoke, 8 full; no >8")
    parser.add_argument("--report-json", type=Path)
    args = parser.parse_args(argv)
    args.workers = 8 if args.full and args.workers is None else (
        4 if args.workers is None else args.workers)
    if not 2 <= args.workers <= (8 if args.full else 4):
        parser.error("2..4 smoke; --full permits 2..8 real clients")
    args.size_mib = 4 if args.full else 1
    return args


def assert_one_global_sha(responses: list[tuple[int, dict]], *,
                          expected_sha: str, workers: int,
                          same_project: bool) -> str:
    if len(responses) != workers:
        raise RuntimeError("Missing concurrent upload outcomes")
    ids = []
    created = 0
    linked = 0
    for status, result in responses:
        item = result.get("asset", {})
        if status not in (200, 201) or item.get("sha256") != expected_sha:
            raise RuntimeError("Concurrent duplicate SHA returned invalid HTTP/asset")
        if not isinstance(item.get("id"), str) or not item["id"]:
            raise RuntimeError("Missing committed Asset ID")
        new = result.get("asset_created")
        link = result.get("link_created")
        if type(new) is not bool or type(link) is not bool:
            raise RuntimeError("Concurrent Asset/link flags are not boolean")
        # API responds 201 when a NEW project link is created, even if
        # the global SHA Asset already exists (cross-project dedup).
        if status != (201 if link else 200):
            raise RuntimeError("HTTP status disagrees with project link creation")
        if new and not link:
            raise RuntimeError("New global Asset has no initial project link")
        created += int(new)
        linked += int(link)
        ids.append(item["id"])
    if len(set(ids)) != 1 or created != 1:
        raise RuntimeError("Concurrent dedup created multiple/fewer global Assets")
    if linked != (1 if same_project else workers):
        raise RuntimeError("Concurrent project link idempotence violated")
    return ids[0]


def concurrent_uploads(base: str, token: str, image: Path,
                       projects: list[str]) -> tuple[list[tuple[int, dict]], float]:
    gate = threading.Barrier(len(projects) + 1)

    def client(pid: str) -> tuple[int, dict]:
        gate.wait(timeout=30)
        return post_file(base, token, pid, image)

    begin = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(projects)) as pool:
        jobs = [pool.submit(client, pid) for pid in projects]
        gate.wait(timeout=30)
        outcomes = [job.result(timeout=240) for job in jobs]
    return outcomes, time.perf_counter() - begin


def link_action(base: str, token: str, project_id: str, asset_id: str,
                *, unlink: bool = False) -> int:
    """Exercise real authenticated link and unlink REST endpoints."""
    conn = _connection(base, timeout=60)
    try:
        route = f"/api/v1/projects/{project_id}/assets/{asset_id}"
        headers = {"Authorization": f"Bearer {token}", "Connection": "close"}
        if unlink:
            conn.request("DELETE", route, headers=headers)
        else:
            body = b'{"display_name":null}'
            conn.request("POST", route, body=body, headers={
                **headers, "Content-Type": "application/json",
            })
        response = conn.getresponse()
        raw = response.read(128 * 1024 + 1)
        if len(raw) > 128 * 1024:
            raise RuntimeError("Unexpectedly large link/unlink response")
        if not unlink and response.status in (200, 201):
            parsed = json.loads(raw)
            if (parsed.get("asset", {}).get("id") != asset_id
                    or parsed.get("project_id") != project_id
                    or parsed.get("asset_created") is not False
                    or parsed.get("link_created") is not (response.status == 201)):
                raise RuntimeError("Invalid Project-Asset link REST contract")
        return response.status
    finally:
        conn.close()


def concurrent_link_actions(base: str, token: str, project_id: str,
                            asset_id: str, *, workers: int,
                            unlink: bool = False) -> list[int]:
    """Start all requests together; assess committed outcomes afterward."""
    gate = threading.Barrier(workers + 1)

    def client() -> int:
        gate.wait(timeout=30)
        return link_action(base, token, project_id, asset_id, unlink=unlink)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(client) for _ in range(workers)]
        gate.wait(timeout=30)
        return [job.result(timeout=120) for job in jobs]


def assert_link_wave(statuses: list[int], *, workers: int, unlink: bool) -> None:
    """Exactly one winner; loser statuses must match the REST contract."""
    winning, losing = (204, 404) if unlink else (201, 200)
    if (len(statuses) != workers or statuses.count(winning) != 1
            or statuses.count(losing) != workers - 1):
        raise RuntimeError(
            "Concurrent unlink/link must have exactly one committed winner; "
            f"unlink={unlink} statuses={statuses}")


def assert_exact_sql_counts(actual: tuple[int, ...], wanted: tuple[int, ...]) -> None:
    if actual != wanted:
        raise RuntimeError(
            "PostgreSQL dedup/link/audit counts mismatch; "
            f"expected {wanted}, got {actual}")


def get_api_result(base: str, token: str, route: str) -> tuple[int, dict]:
    """Bounded local REST read for negative authorization and query gates."""
    conn = _connection(base, timeout=30)
    try:
        conn.request("GET", route, headers={
            "Authorization": f"Bearer {token}",
            "Connection": "close",
        })
        response = conn.getresponse()
        raw = response.read(128 * 1024 + 1)
        if len(raw) > 128 * 1024:
            raise RuntimeError("Oversized SQL negative-gate response")
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise RuntimeError("Invalid SQL negative-gate JSON")
        return response.status, parsed
    finally:
        conn.close()


def postgres_explain_and_index(docker: str, cid: str, sha: str) -> dict:
    """Read-only EXPLAIN/pg_indexes on the OWN disposable PG17 instance."""
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ValueError("Only known generated lowercase SHA can be inspected")
    sql = ("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "
           f"SELECT id FROM assets WHERE sha256 = '{sha}';")
    result = pg._docker(
        docker, "exec", cid, "psql", "-X", "-U", "idm_ci",
        "-d", "idm_stage1_ci", "-A", "-t", "-c", sql, timeout=30)
    if result.returncode:
        raise RuntimeError("PostgreSQL EXPLAIN failed on disposable DB")
    explain = json.loads(result.stdout.strip())
    if (not isinstance(explain, list) or len(explain) != 1
            or not isinstance(explain[0], dict)
            or not isinstance(explain[0].get("Plan"), dict)):
        raise RuntimeError("Invalid PG EXPLAIN JSON")
    index_sql = (
        "SELECT indexname FROM pg_indexes WHERE schemaname='public' "
        "AND tablename='assets' AND indexdef ILIKE '%sha256%';"
    )
    indexed = pg._docker(
        docker, "exec", cid, "psql", "-X", "-U", "idm_ci",
        "-d", "idm_stage1_ci", "-A", "-t", "-c", index_sql, timeout=30)
    indexes = [x.strip() for x in indexed.stdout.splitlines() if x.strip()]
    if indexed.returncode or not indexes:
        raise RuntimeError("PostgreSQL SHA unique index not present")
    return {
        "plan_node_type": explain[0]["Plan"].get("Node Type"),
        "planning_ms": explain[0].get("Planning Time"),
        "execution_ms": explain[0].get("Execution Time"),
        "index_names": indexes,
        "note": "Seq Scan is allowed on a tiny two-row test table; "
                "this proves valid EXPLAIN, not target-scale index use.",
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    docker = shutil.which("docker")
    if docker is None:
        print("[STAGE3-I PG RACE FAIL] Docker CLI unavailable", file=sys.stderr)
        return 1
    token = "idm-stage3i-pg-race-" + secrets.token_urlsafe(24)
    password = secrets.token_hex(24)
    name = "idm-stage3-h-pg-" + uuid4().hex[:12]
    prefix = "idm/stage3h/" + uuid4().hex
    cid = None
    backend = None
    phase = "preflight"
    passed = False
    report = None
    backend_stopped = container_stopped = temp_cleaned = False
    with tempfile.TemporaryDirectory(prefix=PREFIX,
                                     ignore_cleanup_errors=True) as folder:
        root = Path(folder).resolve()
        log = root / "backend.log"
        first, second = root / "shared-sha-a.tif", root / "shared-sha-b.tif"
        try:
            if shutil.disk_usage(root).free < (args.size_mib * 8 + 512) * MIB:
                raise RuntimeError("Insufficient temp disk for SQL race")
            pg._ensure_docker(docker)
            phase = "generate two distinct real TIFF originals"
            sha_a, _, _ = write_rgb_tiff(first, size_mib=args.size_mib, seed=20261)
            sha_b, _, _ = write_rgb_tiff(second, size_mib=args.size_mib, seed=20262)
            if sha_a == sha_b:
                raise RuntimeError("Incorrect generated SQL race input: equal SHA")
            phase = "start fresh disposable PostgreSQL17"
            cid = start_container(docker, "postgres", name, password,
                                  "unused", "unused")
            port_db = pg._published_port(docker, cid)
            pg._await_ready(docker, cid)
            api_port = free_port()
            base = f"http://127.0.0.1:{api_port}"
            env = configure_provider_env(
                "postgres", db=root / "forbidden.sqlite3", token=token,
                api_port=api_port, store_port=port_db, password=password,
                access="unused", secret="unused", bucket="", prefix=prefix)
            env["MAX_UPLOAD_BYTES"] = str(args.size_mib * MIB)
            executable, child_env = python_process_invocation(env)
            backend = _spawn(
                [executable, "-m", "uvicorn", "app.main:app", "--host",
                 "127.0.0.1", "--port", str(api_port), "--log-level", "warning"],
                cwd=BACKEND, env=child_env, log=log)
            _ready(base + "/api/v1/health/ready", process=backend,
                   name="PG17 SHA race backend")
            verify_empty_provider(base, token, "postgres")
            if sql_counts(docker, cid) != (0, 0, 0, 0, 0):
                raise RuntimeError("Refusing nonempty SQL Asset tables")
            project = json_request(
                base, token, "/api/v1/projects", method="POST",
                payload=json.dumps({
                    "name": "PG17 simultaneous same project SHA",
                    "slug": "pg-race-" + uuid4().hex[:10],
                }).encode())
            pid = project["id"]
            start_resources = read_process_resources(backend.pid)

            phase = "same SHA/same project simultaneous POST"
            outcomes_same, wall_same = concurrent_uploads(
                base, token, first, [pid] * args.workers)
            aid_a = assert_one_global_sha(
                outcomes_same, expected_sha=sha_a,
                workers=args.workers, same_project=True)
            # Project creation writes its own audit row. One new Asset
            # additionally writes CREATE and LINK: 1 + 2 = 3.
            assert_exact_sql_counts(sql_counts(docker, cid), (1, 1, 1, 1, 3))
            check_original(base, token, aid_a, sha_a, first.stat().st_size)

            phase = "different SHA, same content all contenders across projects"
            projects = [
                json_request(
                    base, token, "/api/v1/projects", method="POST",
                    payload=json.dumps({
                        "name": f"PG17 cross-project contender {i}",
                        "slug": f"pg-race-{i}-" + uuid4().hex[:10],
                    }).encode())["id"]
                for i in range(args.workers)
            ]
            outcomes_cross, wall_cross = concurrent_uploads(
                base, token, second, projects)
            aid_b = assert_one_global_sha(
                outcomes_cross, expected_sha=sha_b, workers=args.workers,
                same_project=False)
            if aid_a == aid_b:
                raise RuntimeError("Two genuinely different SHA reused one Asset")
            assert_exact_sql_counts(sql_counts(docker, cid),
                                    (2, 2, 2, 1 + args.workers, 4 + 2 * args.workers))
            check_original(base, token, aid_b, sha_b, second.stat().st_size)
            page = json_request(base, token, "/api/v1/assets?limit=100")
            if page.get("total") != 2:
                raise RuntimeError("Concurrent PG race produced phantom Asset")

            phase = "negative auth, parameterized search and EXPLAIN"
            before_security = sql_counts(docker, cid)
            unauth_status, unauth = get_api_result(
                base, "wrong-" + token, "/api/v1/assets?limit=100")
            if unauth_status != 401 or unauth.get("error", {}).get("code") is None:
                raise RuntimeError("PG17 negative authorization gate failed")
            query = urlencode({"q": "' OR 1=1 --"})
            safe_status, safe = get_api_result(
                base, token, "/api/v1/assets?" + query)
            if safe_status != 200 or safe.get("total") != 0:
                raise RuntimeError("SQL search query was not treated as data")
            explain = postgres_explain_and_index(docker, cid, sha_a)
            assert_exact_sql_counts(sql_counts(docker, cid), before_security)

            phase = "repeated uploads are idempotent"
            again, _ = concurrent_uploads(base, token, first,
                                          [pid] * args.workers)
            for status, result in again:
                if (status != 200 or result.get("asset", {}).get("id") != aid_a
                        or result.get("asset_created") is not False
                        or result.get("link_created") is not False):
                    raise RuntimeError("Repeated concurrent SQL link created duplicate")
            assert_exact_sql_counts(sql_counts(docker, cid),
                                    (2, 2, 2, 1 + args.workers, 4 + 2 * args.workers))

            # A fourth wave replays the cross-project link creation against
            # already committed links. All requests must now return 200 and
            # must not produce additional links, metadata or audit entries.
            phase = "cross-project replay must be entirely idempotent"
            cross_replay, wall_cross_replay = concurrent_uploads(
                base, token, second, projects)
            for status, result in cross_replay:
                if (status != 200 or result.get("asset", {}).get("id") != aid_b
                        or result.get("asset_created") is not False
                        or result.get("link_created") is not False):
                    raise RuntimeError("Cross-project replay mutated existing Asset/link")
            assert_exact_sql_counts(sql_counts(docker, cid),
                                    (2, 2, 2, 1 + args.workers, 4 + 2 * args.workers))

            phase = "unlink one cross-project link before concurrent relink"
            chosen_project = projects[0]
            if link_action(base, token, chosen_project, aid_b, unlink=True) != 204:
                raise RuntimeError("Initial cross-project unlink failed")
            assert_exact_sql_counts(sql_counts(docker, cid),
                                    (2, 2, 2, args.workers, 5 + 2 * args.workers))

            phase = "concurrent relink single project: one 201, other 200"
            linked_statuses = concurrent_link_actions(
                base, token, chosen_project, aid_b, workers=args.workers)
            assert_link_wave(linked_statuses, workers=args.workers, unlink=False)
            assert_exact_sql_counts(sql_counts(docker, cid),
                                    (2, 2, 2, 1 + args.workers, 6 + 2 * args.workers))

            phase = "concurrent unlink single project: one 204, other 404"
            unlinked_statuses = concurrent_link_actions(
                base, token, chosen_project, aid_b,
                workers=args.workers, unlink=True)
            assert_link_wave(unlinked_statuses, workers=args.workers, unlink=True)
            assert_exact_sql_counts(sql_counts(docker, cid),
                                    (2, 2, 2, args.workers, 7 + 2 * args.workers))

            phase = "relink after concurrent unlink, verify original SHA"
            if link_action(base, token, chosen_project, aid_b) != 201:
                raise RuntimeError("Relink after concurrent unlink failed")
            assert_exact_sql_counts(sql_counts(docker, cid),
                                    (2, 2, 2, 1 + args.workers, 8 + 2 * args.workers))
            check_original(base, token, aid_a, sha_a, first.stat().st_size)
            check_original(base, token, aid_b, sha_b, second.stat().st_size)

            phase = "collect resource evidence"
            after = read_process_resources(backend.pid)
            measured = bool(start_resources is not None and after is not None
                            and after["peak_working_set_bytes"] > 0
                            and after["cpu_seconds"] > start_resources["cpu_seconds"])
            if args.full and not measured:
                raise RuntimeError("Full PG race requires actual uvicorn RSS/CPU")
            if backend.poll() is not None:
                raise RuntimeError("PG17 backend crashed during concurrent SHA race")
            report = {
                "stage": "3-I PG17 same-SHA and cross-project live SQL race",
                "status": "PG17_SHA_RACE_PASS_OBSERVED_HOST"
                          if args.full else "PG17_SHA_RACE_SMOKE_PASS",
                "git_sha": git_sha(),
                "workers": args.workers,
                "bytes_each": args.size_mib * MIB,
                "same_project_wall_seconds": round(wall_same, 3),
                "cross_project_wall_seconds": round(wall_cross, 3),
                "cross_project_replay_wall_seconds": round(wall_cross_replay, 3),
                "exactly_one_asset_per_sha": True,
                "same_project_one_link": True,
                "cross_project_one_link_per_project": True,
                "repeat_dedup_no_new_audit": True,
                "cross_project_replay_no_new_link_or_audit": True,
                "concurrent_link_winner_201": linked_statuses.count(201),
                "concurrent_unlink_winner_204": unlinked_statuses.count(204),
                "unlink_relink_original_sha_intact": True,
                "postgres_asset_blob_preview_link_audit_counts":
                    list(sql_counts(docker, cid)),
                "original_sha256_verified": [sha_a, sha_b],
                "negative_auth_401_and_sql_filter_pass": True,
                "explain_sha_query": explain,
                "backend_resources": ({
                    "available": True,
                    "peak_working_set_mib":
                        round(after["peak_working_set_bytes"] / MIB, 2),
                    "cpu_seconds_delta":
                        round(after["cpu_seconds"] - start_resources["cpu_seconds"], 3),
                } if measured else {"available": False}),
                "provider_container": container_snapshot(docker, cid, "postgres"),
                "hardware": {"os": platform.platform(),
                             "reported_logical_cpu_count": os.cpu_count()},
                "target_4vcpu_8gib_ssd_attested": False,
                "note": "Real PostgreSQL17 unique SHA/project-link contention on "
                        "disposable SQL. Separate auth negative/EXPLAIN, 128MiB "
                        "network cut and target profile remain OPEN.",
            }
            passed = True
        except (RuntimeError, ValueError, OSError, KeyError, TypeError,
                json.JSONDecodeError, subprocess.TimeoutExpired, TimeoutError,
                threading.BrokenBarrierError) as exc:
            msg = str(exc)
            for private in (token, password, str(root)):
                if private:
                    msg = msg.replace(private, "[REDACTED]")
            print(f"[STAGE3-I PG RACE FAIL] phase={phase}: "
                  f"{type(exc).__name__}: {msg[:500]}",
                  file=sys.stderr, flush=True)
        finally:
            backend_stopped = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(
                    log, token, root, extra_secrets=(password,))
            if cid is not None:
                try:
                    result = pg._docker(docker, "stop", "--time", "10", cid,
                                        timeout=35)
                    container_stopped = result.returncode == 0
                except (OSError, subprocess.TimeoutExpired):
                    container_stopped = False
                if not container_stopped:
                    print("[STAGE3-I PG RACE FAIL] Inspect disposable container: "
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
        print("[STAGE3-I PG RACE] " + json.dumps(report, ensure_ascii=False),
              flush=True)
    if args.report_json is not None and cleanup_ok and report is not None:
        path = args.report_json.resolve()
        if path.suffix.lower() != ".json" or not path.parent.is_dir():
            print("[STAGE3-I PG RACE FAIL] Report requires existing .json parent",
                  file=sys.stderr)
            return 1
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    if cleanup_ok:
        print("STAGE 3-I POSTGRESQL17 CONCURRENT SAME SHA "
              + ("8-CLIENT LIVE RACE" if args.full else "SMOKE")
              + " PASSED", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
