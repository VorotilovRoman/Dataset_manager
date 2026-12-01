"""Non-destructive unit guards for Stage 3-I simultaneous real TIFF transfers.

These tests exercise CLI semantics, disposable identity, exact Asset/link
invariants and forbid replacing the concurrent run with sequential uploads.
"""
from __future__ import annotations

import inspect

import pytest

from scripts.run_stage3_i_parallel_nfr import (
    assert_safe_target, attest_distinct_results, parse_args, run_parallel,
)


def test_parallel_nfr_requires_explicit_128mib_full_flag() -> None:
    for provider in ("sqlite", "postgres", "s3"):
        smoke = parse_args(["--provider", provider])
        assert smoke.size_mib == 4 and smoke.workers == 2
        assert smoke.full is False
        full = parse_args(["--provider", provider, "--full"])
        assert full.size_mib == 128 and full.workers == 2
        assert full.full is True


def test_parallel_nfr_rejects_unsafe_sizes_workers_and_provider() -> None:
    invalid = [
        ["--provider", "other"], ["--provider", "sqlite", "--workers", "1"],
        ["--provider", "s3", "--workers", "5"],
        ["--provider", "postgres", "--size-mib", "128"],
        ["--provider", "s3", "--full", "--size-mib", "128"],
        ["--provider", "sqlite", "--size-mib", "17"],
        ["--provider", "sqlite", "--size-mib", "0"],
    ]
    for values in invalid:
        with pytest.raises(SystemExit):
            parse_args(values)


def test_parallel_nfr_only_accepts_disposable_pg_and_silo_targets() -> None:
    assert_safe_target("postgres", "idm-stage3-h-pg-" + "a"*12,
                       "", "idm/stage3h/" + "b"*32)
    assert_safe_target("s3", "idm-stage3-h-silo-" + "c"*12,
                       "idm-stage3-h-silo-" + "c"*12,
                       "idm/stage3h/" + "d"*32)
    assert_safe_target("sqlite", "", "", "")
    unsafe = [
        ("postgres", "postgres", "", "idm/stage3h/" + "b"*32),
        ("postgres", "idm-stage3-h-pg-" + "a"*12, "prod", "idm/stage3h/" + "b"*32),
        ("s3", "idm-stage3-h-silo-" + "c"*12, "real-bucket",
         "idm/stage3h/" + "d"*32),
        ("s3", "idm-stage3-h-silo-" + "c"*12,
         "idm-stage3-h-silo-" + "c"*12, "../../store"),
        ("sqlite", "wrong", "", ""),
    ]
    for provider, name, bucket, prefix in unsafe:
        with pytest.raises(ValueError, match="Refusing|SQLite"):
            assert_safe_target(provider, name, bucket, prefix)


def test_parallel_nfr_requires_distinct_assets_original_sha_and_links() -> None:
    expected = [("a"*64, 128*1024*1024), ("b"*64, 128*1024*1024)]
    ok = [
        {"status": 201, "payload": {
            "asset": {"sha256": expected[0][0], "byte_size": expected[0][1],
                      "id": "asset-one"},
            "asset_created": True, "link_created": True}},
        {"status": 201, "payload": {
            "asset": {"sha256": expected[1][0], "byte_size": expected[1][1],
                      "id": "asset-two"},
            "asset_created": True, "link_created": True}},
    ]
    assert attest_distinct_results(ok, expected, workers=2) == [
        "asset-one", "asset-two",
    ]
    for bad in (
        [ok[0]],
        [ok[0], {**ok[1], "status": 200}],
        [ok[0], {**ok[1], "payload": {
            **ok[1]["payload"], "link_created": False}}],
        [ok[0], {**ok[1], "payload": {
            **ok[1]["payload"], "asset": {
                **ok[1]["payload"]["asset"], "id": "asset-one"}}}],
        [ok[0], {**ok[1], "payload": {
            **ok[1]["payload"], "asset": {
                **ok[1]["payload"]["asset"], "sha256": "wrong"}}}],
    ):
        with pytest.raises(RuntimeError):
            attest_distinct_results(bad, expected, workers=2)


def test_parallel_nfr_uses_real_barriers_and_chunked_io() -> None:
    source = inspect.getsource(run_parallel)
    assert "threading.Barrier(workers + 1)" in source
    assert "ThreadPoolExecutor(max_workers=workers)" in source
    assert "post_file(" in source and "check_original(" in source
    assert "attest_distinct_results" in source
    assert "deduplicated" in source.lower() or "duplicate" in source.lower()


def test_parallel_nfr_orchestrates_genuinely_overlapping_posts_and_gets(monkeypatch):
    """Both uploads/downloads must overlap, rather than execute serially."""
    from pathlib import Path
    from threading import Barrier, Lock
    from scripts import run_stage3_i_parallel_nfr as runner
    upload_gate, get_gate = Barrier(2), Barrier(2)
    guard = Lock()
    state = {"uploads": 0, "gets": 0}

    def fake_post(base, token, project, source):
        with guard:
            state["uploads"] += 1
            count = state["uploads"]
        if count <= 2:
            upload_gate.wait(timeout=3)
            i = int(source.stem.split("-")[-1])
            return 201, {"asset": {"id": f"id-{i}", "sha256": f"sha-{i}",
                                   "byte_size": 42},
                         "asset_created": True, "link_created": True}
        return 200, {"asset": {"id": "id-0"}, "asset_created": False,
                     "link_created": False}

    def fake_get(base, token, asset_id, digest, size):
        with guard:
            state["gets"] += 1
        get_gate.wait(timeout=3)
        assert asset_id == f"id-{digest[-1]}" and size == 42

    monkeypatch.setattr(runner, "post_file", fake_post)
    monkeypatch.setattr(runner, "check_original", fake_get)
    monkeypatch.setattr(runner, "json_request", lambda *a, **kw: {
        "total": 2,
        "items": [{"asset": {"id": "id-0"}}, {"asset": {"id": "id-1"}}],
    })
    result = run_parallel(
        "http://127.0.0.1:1", "unit", "project",
        [Path("parallel-0.tif"), Path("parallel-1.tif")],
        [("sha-0", 42), ("sha-1", 42)],
    )
    assert result["catalog_assets"] == 2
    assert result["all_original_sha256_verified"]
    assert result["deduplicated_retry_verified"]
    assert state == {"uploads": 3, "gets": 2}


def test_parallel_nfr_fails_closed_on_one_bad_upload_sha(monkeypatch):
    from pathlib import Path
    from threading import Barrier
    from scripts import run_stage3_i_parallel_nfr as runner
    gate = Barrier(2)

    def bad_upload(base, token, project, source):
        gate.wait(timeout=3)
        i = int(source.stem.split("-")[-1])
        return 201, {"asset": {"id": f"id-{i}", "sha256": "incorrect",
                               "byte_size": 128},
                     "asset_created": True, "link_created": True}

    monkeypatch.setattr(runner, "post_file", bad_upload)
    with pytest.raises(RuntimeError, match="SHA"):
        run_parallel(
            "http://127.0.0.1:1", "unit", "project",
            [Path("parallel-0.tif"), Path("parallel-1.tif")],
            [("sha-0", 128), ("sha-1", 128)],
        )
