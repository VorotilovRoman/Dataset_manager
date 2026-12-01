"""Safety and concurrency contracts for real PostgreSQL17 same-SHA race."""

from __future__ import annotations

from pathlib import Path
from threading import Barrier, Lock

import pytest

from scripts import run_stage3_i_pg_sha_race as runner


def _results(sha: str, n: int, *, same_project: bool):
    return [(201 if i == 0 else 200, {
        "asset": {"id": "only-one-asset", "sha256": sha},
        "asset_created": i == 0,
        "link_created": (i == 0 or not same_project),
    }) for i in range(n)]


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
    assert runner.assert_one_global_sha(
        _results("sha2", 4, same_project=False), expected_sha="sha2",
        workers=4, same_project=False,
    ) == "only-one-asset"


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


def test_pg_race_sql_counts_are_exact_not_minimum():
    runner.assert_exact_sql_counts((2, 2, 2, 5, 7), (2, 2, 2, 5, 7))
    for actual in ((2, 2, 3, 5, 7), (2, 2, 2, 6, 7),
                   (2, 2, 2, 5, 8)):
        with pytest.raises(RuntimeError):
            runner.assert_exact_sql_counts(actual, (2, 2, 2, 5, 7))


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
