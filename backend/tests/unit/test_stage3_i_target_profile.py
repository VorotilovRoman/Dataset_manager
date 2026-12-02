"""Fail-closed Stage 3-I target hardware evidence contracts."""
from __future__ import annotations

from scripts.stage3_i_target_profile import GIB, evaluate_profile


def test_target_profile_4_cpu_8gib_ssd_is_host_only_not_full_attestation():
    data = evaluate_profile(4, 8 * GIB, "SSD")
    assert data["host_profile_pass"]
    assert data["full_nfr_attested"] is False
    assert data["cpu_exactly_4"] and data["ram_7_to_9_gib"]
    assert data["temp_drive_proven_ssd"]


def test_target_profile_rejects_large_workstation_even_if_ram_and_ssd_match():
    data = evaluate_profile(24, 8 * GIB, "SSD")
    assert not data["host_profile_pass"]
    assert not data["cpu_exactly_4"]


def test_target_profile_fails_closed_for_unknown_virtual_disk_or_missing_ram():
    for media in (None, "", "Unknown", "HDD", "Unspecified", "Virtual"):
        assert not evaluate_profile(4, 8 * GIB, media)["host_profile_pass"]
    for memory in (None, 0, 4 * GIB, 16 * GIB):
        assert not evaluate_profile(4, memory, "SSD")["host_profile_pass"]


def test_target_profile_requires_exact_cpu_not_bool_or_affinity_proxies():
    for count in (None, 0, 2, 8, 24, True, "4"):
        assert not evaluate_profile(count, 8 * GIB, "SSD")["host_profile_pass"]
