"""Live Stage 2.4 seed acceptance inside isolated Docker Compose storage.

Called only by test_stage1_matrix.py after its own API/UI checks. This code
never selects a developer storage profile or reads a local .env file.
"""
from __future__ import annotations

import json
import uuid
from typing import Any


def _json_from_cli(output: str) -> dict[str, Any]:
    """Docker may print notices before Python CLI output."""
    decoder = json.JSONDecoder()
    result = None
    for line in output.splitlines(keepends=True):
        if not line.lstrip().startswith("{"):
            continue
        candidate = output[output.find(line):]
        try:
            document, _ = decoder.raw_decode(candidate.lstrip())
        except (ValueError, json.JSONDecodeError):
            continue
        if isinstance(document, dict) and ("namespace" in document or "records_count" in document):
            result = document
    if result is None:
        raise RuntimeError("Seed CLI did not return the expected JSON: " + output[-1600:])
    return result


def verify_seed_report(report: dict[str, Any], *, provider: str, mode: str,
                       status: str, create: dict[str, int],
                       skip: dict[str, int]) -> None:
    for key, value in (
        ("provider", provider),
        ("mode", mode),
        ("status", status),
        ("create", create),
        ("skip", skip),
        ("conflict_count", 0),
    ):
        if report.get(key) != value:
            raise RuntimeError(
                f"Incorrect seed report field {key}: expected {value!r}; "
                f"actual {report.get(key)!r}"
            )


def verify_seed_compose(matrix: Any, base: list[str], env: dict[str, str],
                        profile: str, provider: str, backend_url: str,
                        frontend_url: str, token: str, identity: dict[str, str],
                        timeout: int, project: str) -> None:
    """Exercise one real disposable storage, stopping API before CLI writes."""
    service = {
        "sqlite": "backend-sqlite",
        "postgres": "backend-postgres",
        "s3": "backend-s3",
    }[profile]
    namespace = "stage2-test-" + uuid.uuid4().hex[:8]
    collision_ns = "stage2-other-" + uuid.uuid4().hex[:8]
    expected = {"domains": 3, "projects": 10, "classes": 30}
    empty = {key: 0 for key in expected}

    def request(method: str, path: str, payload: dict | None = None) -> dict:
        code, body, _etag = matrix.catalog_live_request(
            backend_url, token, method, path, payload,
        )
        if code not in (200, 201):
            raise RuntimeError(f"Unexpected REST {code} for {method} {path}: {body}")
        return body

    def cli(command: str, options: list[str], *,
            expected_exit: int = 0, json_output: bool = True) -> dict:
        argv = base + [
            "run", "--rm", "--no-deps", "-T", service,
            "python", "-m", "app.cli", command, *options,
        ]
        result = matrix.run(argv, env=env, check=False)
        if result.returncode != expected_exit:
            raise RuntimeError(
                f"Seed {command} exit {result.returncode} != {expected_exit}: "
                + result.stdout[-3000:]
            )
        if not json_output:
            return {}
        return _json_from_cli(result.stdout)

    def seed(ns: str, *flags: str, exit_code: int = 0,
             json_output: bool = True) -> dict:
        return cli("seed", ["--namespace", ns, "--projects", "10", *flags],
                   expected_exit=exit_code, json_output=json_output)

    foreign = request("POST", "/api/v1/domains", {
        "slug": collision_ns + "-weld",
        "name": "Пользовательская запись",
        "description": "FOREIGN_RECORD_NOT_OWNED_BY_SEED",
    })
    before = request("GET", "/api/v1/storage/status")["records_count"]

    print(f"[{profile}] seed: stop disposable API writer", flush=True)
    matrix.run(base + ["stop", service], env=env)
    if service in matrix.compose_services(project):
        raise RuntimeError("API writer is still running: refusing seed CLI")

    # No user content is present: only the random disposable project is used.
    preview = seed(namespace, "--dry-run")
    verify_seed_report(preview, provider=provider, mode="dry-run",
                       status="ok", create=expected, skip=empty)
    if cli("status", [])["records_count"] != before:
        raise RuntimeError("dry-run changed persistent records")

    # Fail-closed checks before any legitimate apply.
    other_provider = "sqlite" if provider != "sqlite" else "postgresql"
    seed(namespace, "--apply", "--confirm-provider", other_provider,
         exit_code=1, json_output=False)
    seed(namespace, "--projects", "0", "--dry-run",
         exit_code=1, json_output=False)
    collision = seed(collision_ns, "--dry-run", exit_code=2)
    if collision.get("status") != "conflict" or collision.get("conflict_count", 0) == 0:
        raise RuntimeError("foreign slug collision was not detected")
    blocked = seed(collision_ns, "--apply", "--confirm-provider", provider, exit_code=2)
    if blocked.get("status") != "conflict":
        raise RuntimeError("foreign slug conflict was not blocked on apply")
    if cli("status", [])["records_count"] != before:
        raise RuntimeError("negative seed cases changed persistent records")

    first = seed(namespace, "--apply", "--confirm-provider", provider)
    verify_seed_report(first, provider=provider, mode="apply",
                       status="applied", create=expected, skip=empty)
    if first.get("created") != expected:
        raise RuntimeError("first apply did not create 3/10/30")

    after_first = cli("status", [])["records_count"]
    # 43 entity records plus 43 append-only audit events.
    if after_first != before + 86:
        raise RuntimeError(f"seed should add 86 records, got {after_first-before}")

    second = seed(namespace, "--apply", "--confirm-provider", provider)
    verify_seed_report(second, provider=provider, mode="apply",
                       status="applied", create=empty, skip=expected)
    if second.get("created") != empty:
        raise RuntimeError("second apply duplicated records")
    again = seed(namespace, "--dry-run")
    verify_seed_report(again, provider=provider, mode="dry-run",
                       status="ok", create=empty, skip=expected)
    if cli("status", [])["records_count"] != after_first:
        raise RuntimeError("repeat seed changed records or audit events")

    print(f"[{profile}] seed: recreate disposable API, verify persistence", flush=True)
    matrix.run(base + [
        "up", "-d", "--no-deps", "--force-recreate", service,
    ], env=env)
    matrix.wait_for_api(backend_url, identity, frontend_url, timeout)
    matrix.check_services(matrix.compose_services(project), profile)

    if request("GET", "/api/v1/storage/status")["records_count"] != after_first:
        raise RuntimeError("restart lost seed or audit records")
    if request("GET", f'/api/v1/domains/{foreign["id"]}') != foreign:
        raise RuntimeError("foreign record was modified")

    domains = request("GET", f"/api/v1/domains?limit=100&sort=slug&q={namespace}")
    projects = request("GET", f"/api/v1/projects?limit=100&sort=slug&q={namespace}")
    if domains.get("total") != 3 or projects.get("total") != 10:
        raise RuntimeError("seed items lost after restarting the backend")
    found_domains = {entry["slug"]: entry for entry in domains["items"]}
    if (found_domains[namespace + "-mechanics"]["parent_id"] !=
            found_domains[namespace + "-electronics"]["id"]):
        raise RuntimeError("Domain hierarchy did not persist")

    without_domain = 0
    expected_codes = {
        namespace.replace("-", "_").upper() + "_" + suffix
        for suffix in ("IMAGE", "DEFECT", "MIXED")
    }
    for project_doc in projects["items"]:
        if project_doc["domain_id"] is None:
            without_domain += 1
        classes = request(
            "GET", f'/api/v1/projects/{project_doc["id"]}/classes?limit=100&sort=code',
        )
        if classes.get("total") != 3:
            raise RuntimeError("project is missing seeded classes")
        if {row["code"] for row in classes["items"]} != expected_codes:
            raise RuntimeError("seed class codes differ between storage providers")
        if {row["kind"] for row in classes["items"]} != {"image", "object", "both"}:
            raise RuntimeError("seed class kinds differ between providers")
        if any(row["revision"] != 1 for row in classes["items"]):
            raise RuntimeError("unexpected seed class revision")
    if without_domain != 2:
        raise RuntimeError(f"expected two projects without Domain; got {without_domain}")
    print(
        f"[{profile}] STAGE 2.4 SEED PASS: dry-run, 3/10/30 apply, "
        "idempotency, audit, foreign conflict, REST, restart", flush=True,
    )
