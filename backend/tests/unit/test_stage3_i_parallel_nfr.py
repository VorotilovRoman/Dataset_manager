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
