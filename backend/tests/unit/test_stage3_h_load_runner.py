"""Unit safeguards for Stage 3-H isolated load generator (no live DB)."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest
from PIL import Image
from io import BytesIO

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from run_stage3_load import clean_test_directory, image_bytes, parse_args, percentile


def test_percentile_nearest_rank_and_empty_rejected():
    assert percentile([50, 10, 30, 20, 40], 50) == 30
    assert percentile([50, 10, 30, 20, 40], 95) == 50
    with pytest.raises(ValueError):
        percentile([], 95)


def test_reproducible_unique_real_png_in_size_band():
    one = image_bytes(42, 0, 1)
    assert one == image_bytes(42, 0, 1)
    assert one != image_bytes(42, 1, 1)
    assert 1024 * 1024 <= len(one) <= 10 * 1024 * 1024
    with Image.open(BytesIO(one)) as image:
        image.verify()
    with pytest.raises(ValueError):
        image_bytes(42, 0, 11)


def test_full_workload_opt_in_and_minimum_measures():
    smoke = parse_args([])
    assert smoke.count == smoke.iterations == 5 and not smoke.full
    full = parse_args(["--full"])
    assert full.count == 1000 and full.iterations == 30
    with pytest.raises(SystemExit):
        parse_args(["--count", "1000"])
    with pytest.raises(SystemExit):
        parse_args(["--full", "--iterations", "29"])


def test_cleanup_only_own_disposable_temp_directory(tmp_path):
    other = tmp_path / "idm-stage3-h-load-not-in-system-temp"
    other.mkdir()
    with pytest.raises(ValueError):
        clean_test_directory(other)
    assert other.exists()
    with tempfile.TemporaryDirectory(prefix="idm-stage3-h-load-", ignore_cleanup_errors=True) as p:
        ours = Path(p).resolve()
        (ours / "dummy").write_text("test")
        assert clean_test_directory(ours, attempts=1)
        assert not ours.exists()
