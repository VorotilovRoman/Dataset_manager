"""Safety and concurrency contracts for real PostgreSQL17 same-SHA race."""

from __future__ import annotations

from pathlib import Path
from threading import Barrier, Lock

import pytest

from scripts import run_stage3_i_pg_sha_race as runner


def _results(sha: str, n: int, *, same_project: bool):
    # HTTP 201 signals a newly created PROJECT LINK, not necessarily a
    # newly created global SHA Asset.
    results = []
    for i in range(n):
        linked = i == 0 or not same_project
        results.append((201 if linked else 200, {
            "asset": {"id": "only-one-asset", "sha256": sha},
            "asset_created": i == 0,
            "link_created": linked,
        }))
    return results


def test_pg_race_full_requires_explicit_flag_and_limits_client_count():
    smoke = runner.parse_args([])
    full = runner.parse_args(["--full"])
    assert (smoke.workers, smoke.size_mib, smoke.full) == (4, 1, False)
    assert (full.workers, full.size_mib, full.full) == (8, 4, True)
    for argv in (["--workers", "1"], ["--workers", "5"],
                 ["--full", "--workers", "9"], ["--workers", "-1"]):
        with pytest.raises(SystemExit):
            runner.parse_args(argv)


def test_pg_race_same_project_winner_and_idempotent_losers():
    assert runner.assert_one_global_sha(
        _results("sha", 8, same_project=True), expected_sha="sha",
        workers=8, same_project=True,
    ) == "only-one-asset"


def test_pg_race_cross_project_unique_sha_winner_multiple_links():
    outcomes = _results("sha2", 4, same_project=False)
    assert all(status == 201 for status, _ in outcomes)
    assert sum(int(result["asset_created"]) for _, result in outcomes) == 1
    assert runner.assert_one_global_sha(
        outcomes, expected_sha="sha2", workers=4, same_project=False,
    ) == "only-one-asset"


def test_pg_race_rejects_status_link_mismatch_across_projects():
    valid = _results("sha", 4, same_project=False)
    # The duplicate Asset still creates a fresh cross-project link => 201.
    # Returning 200 for such a request violates the published endpoint contract.
    mutated = [valid[0], (200, valid[1][1]), *valid[2:]]
    with pytest.raises(RuntimeError, match="status disagrees"):
        runner.assert_one_global_sha(
            mutated, expected_sha="sha", workers=4, same_project=False)


def test_pg_race_rejects_global_asset_without_initial_link():
    valid = _results("sha", 4, same_project=True)
    bad = [(
        200, {**valid[0][1], "link_created": False},
    ), *valid[1:]]
    with pytest.raises(RuntimeError, match="initial project link"):
        runner.assert_one_global_sha(
            bad, expected_sha="sha", workers=4, same_project=True)


def test_pg_race_asserts_same_project_duplicate_is_http_200():
    valid = _results("sha", 4, same_project=True)
    assert [status for status, _ in valid] == [201, 200, 200, 200]
    bad = [valid[0], (201, valid[1][1]), *valid[2:]]
    with pytest.raises(RuntimeError, match="status disagrees"):
        runner.assert_one_global_sha(
            bad, expected_sha="sha", workers=4, same_project=True)


def test_pg_race_fail_closed_on_status_sha_and_link_conflicts():
    ok = _results("sha", 4, same_project=True)
    corrupt = [
        [(500, ok[0][1]), *ok[1:]],
        [(409, ok[0][1]), *ok[1:]],
        [(200, {**ok[0][1], "asset_created": True}), *ok[1:]],
        [(201, {**ok[0][1], "asset": {"sha256": "bad", "id": "only-one-asset"}}),
         *ok[1:]],
        [ok[0], (200, {**ok[1][1], "asset": {
            "id": "other-id", "sha256": "sha"}}), *ok[2:]],
        [ok[0], (200, {**ok[1][1], "link_created": True}), *ok[2:]],
        ok[:3],
    ]
    for actual in corrupt:
        with pytest.raises(RuntimeError):
            runner.assert_one_global_sha(
                actual, expected_sha="sha", workers=4, same_project=True)


def test_pg_race_link_wave_one_winner_all_losers_idempotent():
    runner.assert_link_wave([200, 201, 200, 200], workers=4, unlink=False)
    for statuses in ([201, 201, 200, 200], [200] * 4,
                     [500, 201, 200, 200], [201, 200]):
        with pytest.raises(RuntimeError, match="one committed winner"):
            runner.assert_link_wave(statuses, workers=4, unlink=False)


def test_pg_race_unlink_wave_one_winner_remainder_not_found():
    runner.assert_link_wave([404, 204, 404, 404], workers=4, unlink=True)
    for statuses in ([204, 204, 404, 404], [404] * 4,
                     [409, 204, 404, 404], [204, 404]):
        with pytest.raises(RuntimeError, match="one committed winner"):
            runner.assert_link_wave(statuses, workers=4, unlink=True)


def test_pg_race_concurrent_link_actions_start_together(monkeypatch):
    observed = []
    lock = Lock()

    def fake_action(base, token, project_id, asset_id, *, unlink=False):
        with lock:
            observed.append((project_id, asset_id, unlink))
        return 404 if unlink else 200

    monkeypatch.setattr(runner, "link_action", fake_action)
    result = runner.concurrent_link_actions(
        "http://127.0.0.1:1", "token", "project-A", "asset-B",
        workers=4, unlink=True)
    assert result == [404] * 4
    assert len(observed) == 4
    assert all(value == ("project-A", "asset-B", True) for value in observed)


def test_pg_race_link_action_rejects_inconsistent_response(monkeypatch):
    class FakeResponse:
        status = 201
        def read(self, limit):
            return b'{"asset":{"id":"asset-B"},"project_id":"project-A","asset_created":false,"link_created":false}'
    class FakeConnection:
        def request(self, *args, **kwargs):
            return None
        def getresponse(self):
            return FakeResponse()
        def close(self):
            return None
    monkeypatch.setattr(runner, "_connection",
                        lambda *args, **kwargs: FakeConnection())
    with pytest.raises(RuntimeError, match="link REST contract"):
        runner.link_action("http://127.0.0.1:1", "unit", "project-A", "asset-B")


def test_pg_race_sql_counts_are_exact_not_minimum():
    # Five projects were created (1 original + 4 concurrent contenders);
    # every project create adds its own audit. Asset A adds 2 audits,
    # Asset B adds 2, and the 3 additional links add another 3 -> 12.
    runner.assert_exact_sql_counts((2, 2, 2, 5, 12), (2, 2, 2, 5, 12))
    for actual in ((2, 2, 3, 5, 12), (2, 2, 2, 6, 12),
                   (2, 2, 2, 5, 13), (2, 2, 2, 5, 7)):
        with pytest.raises(RuntimeError):
            runner.assert_exact_sql_counts(actual, (2, 2, 2, 5, 12))


def test_pg_race_concurrent_clients_use_real_barrier(monkeypatch):
    gate = Barrier(3)
    lock = Lock()
    observed = []

    def fake_post(base, token, pid, image):
        gate.wait(timeout=3)
        with lock:
            observed.append(pid)
        return 200, {"asset": {"id": "shared"}}

    monkeypatch.setattr(runner, "post_file", fake_post)
    result, seconds = runner.concurrent_uploads(
        "http://127.0.0.1:1", "unit", Path("real.tif"),
        ["project-A", "project-B", "project-C"],
    )
    assert seconds >= 0
    assert len(result) == 3
    assert set(observed) == {"project-A", "project-B", "project-C"}


def test_pg_race_full_report_requires_cleanup_and_disposable_container():
    script = (Path(__file__).resolve().parents[3] /
              "scripts/run_stage3_i_pg_sha_race.py").read_text(encoding="utf-8")
    assert "cleanup_ok = passed and backend_stopped and container_stopped and temp_cleaned" in script
    assert "start_container(docker, \"postgres\"" in script
    assert "verify_empty_provider(base, token, \"postgres\")" in script
    assert "if cleanup_ok:" in script
    assert '"target_4vcpu_8gib_ssd_attested": False' in script


def test_pg_race_explain_rejects_unsafe_sha_before_docker(monkeypatch):
    monkeypatch.setattr(runner.pg, "_docker", lambda *a, **k: pytest.fail("Docker used"))
    for invalid in ("", "x" * 64, "' OR 1=1 --", "A" * 64):
        with pytest.raises(ValueError, match="SHA"):
            runner.postgres_explain_and_index("docker", "testcid", invalid)


def test_pg_race_explain_reads_plan_and_sha_indexes_without_forced_index_scan(monkeypatch):
    from types import SimpleNamespace
    queries = []

    def fake_docker(docker, *args, **kwargs):
        assert args[0:3] == ("exec", "testcid", "psql")
        sql = args[-1]
        queries.append(sql)
        if sql.startswith("EXPLAIN"):
            return SimpleNamespace(returncode=0, stdout=(
                '[{"Plan":{"Node Type":"Seq Scan"},'
                '"Planning Time":0.1,"Execution Time":0.2}]'))
        return SimpleNamespace(returncode=0, stdout="ix_assets_sha256\n")

    monkeypatch.setattr(runner.pg, "_docker", fake_docker)
    result = runner.postgres_explain_and_index("docker", "testcid", "a" * 64)
    assert result["plan_node_type"] == "Seq Scan"
    assert result["index_names"] == ["ix_assets_sha256"]
    assert len(queries) == 2
    assert "ANALYZE, BUFFERS" in queries[0]
    assert "pg_indexes" in queries[1]


def test_pg_race_explain_fails_closed_on_missing_index_or_invalid_json(monkeypatch):
    from types import SimpleNamespace
    for explain_stdout, index_stdout in (
        ('[{"Plan":{"Node Type":"Seq Scan"}}]', ""),
        ("not JSON", "ix_sha"),
        ('[{"other":"invalid"}]', "ix_sha"),
    ):
        def fake_docker(docker, *args, **kwargs):
            sql = args[-1]
            return SimpleNamespace(
                returncode=0, stdout=(
                    explain_stdout if sql.startswith("EXPLAIN")
                    else index_stdout))
        monkeypatch.setattr(runner.pg, "_docker", fake_docker)
        with pytest.raises((RuntimeError, ValueError)):
            runner.postgres_explain_and_index("docker", "testcid", "b" * 64)
