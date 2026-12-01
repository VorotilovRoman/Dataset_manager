from pathlib import Path
import sys
import subprocess

import pytest

from scripts.stage3_i_host_resources import capture, summarize, workload_commands


def point(t=0, idle=0, total=0, available=800, free=1000):
    return dict(t=t, cpu_idle=idle, cpu_total=total, ram_total=1000,
                ram_available=available, commit_bytes=300, commit_limit=2000,
                handles=20, processes=3, threads=8, temp_free=free, repo_free=free)


def test_peak_and_weighted_cpu():
    result = summarize([point(), point(1, 20, 100, 500, 900),
                        point(3, 220, 400, 700, 950)])
    assert result["cpu_peak_sample_percent"] == 80
    assert result["cpu_weighted_mean_percent"] == 45
    assert result["ram_peak_used_bytes"] == 500
    assert result["ram_peak_above_baseline_bytes"] == 300
    assert result["ram_min_available_bytes"] == 500
    assert result["temp_max_drop_bytes"] == 100
    assert result["max_sample_gap_seconds"] == 2


@pytest.mark.parametrize("bad", [
    point(1, 101, 100), point(1, 0, 0), point(0, 0, 100),
    point(1, 0, 100, -1), point(1, 0, 100, 1001),
])
def test_invalid_samples_fail_closed(bad):
    with pytest.raises(ValueError):
        summarize([point(), bad])


def test_one_sample_rejected():
    with pytest.raises(ValueError):
        summarize([point()])


@pytest.mark.parametrize("full", [False, True])
def test_six_isolated_commands(full):
    commands = list(workload_commands(full, Path("reports")))
    assert len(commands) == 6
    assert len({path for _, _, path, _ in commands}) == 6
    for provider, kind, path, cmd in commands:
        assert ("--full" in cmd) is full
        assert cmd[-2:] == ["--report-json", str(path)]
        assert ("--provider" in cmd) == (provider != "sqlite" or kind == "parallel")


@pytest.mark.parametrize("exit_code", [0, 7])
def test_child_exit_propagation(exit_code):
    n = 0

    def read():
        nonlocal n
        n += 1
        return point(n, n * 20, n * 100)

    result = capture([sys.executable, "-c", f"raise SystemExit({exit_code})"],
                     read=read, interval=0.01)
    assert result["exit_code"] == exit_code
    assert result["pass"] is (exit_code == 0)


def test_counter_failure_cannot_pass():
    n = 0

    def read():
        nonlocal n
        n += 1
        if n == 2:
            raise OSError("unavailable")
        return point(n, n * 20, n * 100)

    result = capture([sys.executable, "-c", "import time; time.sleep(.1)"],
                     read=read, interval=0.01)
    assert not result["pass"]
    assert result["sampling_errors"]


def test_all_runner_entrypoints_import_and_parse_help(tmp_path):
    from scripts.stage3_i_host_resources import ROOT

    for _, kind, _, cmd in workload_commands(True, tmp_path):
        entrypoint = cmd[:3] if kind == "parallel" else cmd[:2]
        result = subprocess.run(entrypoint + ["--help"], cwd=ROOT,
                                capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr
        assert "--report-json" in result.stdout
