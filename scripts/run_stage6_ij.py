"""Mandatory Stage6-IJ React and PySide6 jobs and diagnostics gate."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from stage6_gate import (ROOT, Log, environment_facts, guarded_sha, make_log_dir,
                         run_groups, utc, write_summary)

LOCAL_NAMES = [
    "test_storage_status_and_diagnostic_button",
    "test_worker_callbacks_run_on_gui_thread_and_release",
    "test_page_utf8_filter_and_protected_thumbnail",
    "test_stream_original_integrity_and_no_partial_file",
    "test_stream_single_and_multiple_multipart_utf8_filename",
    "test_optional_asset_filters_are_omitted_unless_selected",
    "test_transfer_deadline_and_cancel_have_distinct_codes",
    "test_cancel_during_real_delayed_http_download_preserves_destination",
    "test_timeout_during_real_delayed_http_download_removes_partial",
    "test_cancel_during_real_delayed_http_upload",
    "test_reading_body_signal_only_after_transport_entered_consume_phase",
    "test_large_original_read1_streams_full_sha_and_atomic_destination",
    "test_select_poll_cancelled_without_stalled_recv",
    "test_select_poll_responds_to_socket_readability",
    "test_select_poll_enforces_idle_timeout_before_long_total_deadline",
    "test_http11_original_connection_close_multi_megabyte_integrity",
    "test_cancel_get_before_response_headers_is_bounded",
    "test_get_before_headers_honors_absolute_deadline",
    "test_server_content_length_mismatch_preserves_previous_file",
    "test_http11_stalled_body_cancel_without_socket_timeout",
    "test_cancel_stalled_http10_original_without_waiting_for_socket_timeout",
    "test_total_deadline_interrupts_stalled_http10_body_without_long_client_timeout",
    "test_watchdog_enforces_absolute_deadline_on_slow_drip_http10",
    "test_cancel_stalled_upload_response_without_long_client_timeout",
    "test_input_validation_no_upload_unsafe_filename",
    "test_read_status_and_post_self_test",
    "test_one_client_handles_all_storage_providers",
    "test_rejected_credentials_do_not_appear_in_error",
    "test_http_errors_close_the_underlying_response",
    "test_bad_api_url_rejected",
    "test_invalid_json_structure",
    "test_error_on_unavailable_port",
    "test_local_env_token_only_explicitly_requested",
    "test_windows_existing_system_fonts_are_used",
    "test_explicit_override_and_non_windows_are_untouched",
    "test_invalid_windows_font_location_is_not_used",
]


def main():
    if len(sys.argv) != 1:
        print("Stage6-IJ does not support partial or skip modes")
        return 2
    directory = make_log_dir()
    env = {**os.environ, "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1",
           "PYTHONIOENCODING": "utf-8", "QT_QPA_PLATFORM": "offscreen"}
    # Do not accidentally enable live provider tests in local pytest.
    for name in list(env):
        if name.startswith(("IDM_STAGE2_PG_", "IDM_STAGE3_MINIO_", "IDM_TEST_POSTGRES_")):
            env.pop(name)
    env.pop("PYTEST_ADDOPTS", None)
    log = Log(directory / "stage6_ij.log", os.environ)
    summary = {"gate": "6-IJ", "start_utc": utc(), "environment": environment_facts(),
               "sha": None, "groups": {}, "passed": False}
    print("Full redacted log:", directory / "stage6_ij.log", flush=True)
    try:
        sha = guarded_sha(ROOT)
        summary["sha"] = sha
        log.write("STAGE6 IJ SHA=" + sha)
        py = sys.executable
        with tempfile.TemporaryDirectory(prefix="idm-stage6-ij-junit-", dir=directory) as folder:
            report = Path(folder) / "local.xml"
            groups = [
                dict(name="dependencies", command=[py, "scripts/check_test_dependencies.py"], timeout=180),
                dict(name="docker preflight", command=[py, "-m", "scripts.stage3_docker_preflight"], timeout=180),
                dict(name="React production build", requires=["dependencies"],
                     command=["cmd.exe", "/d", "/c", "scripts\\test_stage3_react.cmd"],
                     timeout=600, marker="STAGE 3-F REACT STATIC BUILD PASSED"),
                dict(name="Qt local transport and UI regression", requires=["dependencies"],
                     command=[py, "-m", "pytest", "-q", "-s", "-rs",
                              "frontend_2/tests/test_ui.py", "frontend_2/tests/test_assets_api.py",
                              "frontend_2/tests/test_api_client.py", "frontend_2/tests/test_qt_runtime.py",
                              "--junitxml", str(report)], timeout=600, junit=report, required=LOCAL_NAMES),
                dict(name="React SQLite", requires=["React production build"],
                     command=[py, "scripts/run_stage3_react_e2e.py", "--jobs"],
                     timeout=600, marker="STAGE 6 REACT SQLITE JOBS E2E PASSED"),
                dict(name="React PostgreSQL17", requires=["React production build","docker preflight"],
                     command=[py, "scripts/run_stage3_react_provider_e2e.py", "--provider", "postgres", "--jobs"],
                     timeout=600, marker="STAGE 6 REACT POSTGRESQL17 JOBS E2E PASSED"),
                dict(name="React SILO v2", requires=["React production build","docker preflight"],
                     command=[py, "scripts/run_stage3_react_provider_e2e.py", "--provider", "s3", "--jobs"],
                     timeout=600, marker="STAGE 6 REACT REAL SILO/S3 JOBS E2E PASSED"),
                dict(name="PySide6 SQLite", requires=["dependencies","Qt local transport and UI regression"],
                     command=[py, "scripts/run_stage3_qt_provider_e2e.py", "--provider", "sqlite", "--jobs"],
                     timeout=600, marker="STAGE 6 PYSIDE6 SQLITE JOBS E2E PASSED"),
                dict(name="PySide6 PostgreSQL17", requires=["dependencies","docker preflight","Qt local transport and UI regression"],
                     command=[py, "scripts/run_stage3_qt_provider_e2e.py", "--provider", "postgres", "--jobs"],
                     timeout=600, marker="STAGE 6 PYSIDE6 POSTGRESQL17 JOBS E2E PASSED"),
                dict(name="PySide6 SILO v2", requires=["dependencies","docker preflight","Qt local transport and UI regression"],
                     command=[py, "scripts/run_stage3_qt_provider_e2e.py", "--provider", "s3", "--jobs"],
                     timeout=600, marker="STAGE 6 PYSIDE6 REAL SILO/S3 JOBS E2E PASSED"),
                dict(name="Git history audit", command=[py, "scripts/audit_git_history.py"], timeout=600),
            ]
            summary["groups"] = run_groups(groups, log, env=env, cwd=ROOT)
        guarded_sha(ROOT, sha)
        summary["verified_sha"] = sha
        passed = sum(group["passed"] for group in summary["groups"].values())
        summary["passed"] = passed == len(groups)
        log.write(f"STAGE6 IJ GROUPS PASS={passed} FAIL_OR_BLOCKED={len(groups)-passed} EXPECTED={len(groups)}")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        log.write("STAGE6 IJ FAIL - " + type(exc).__name__)
        # Guard errors contain fixed safe messages; no raw process command/DSN.
        if isinstance(exc, RuntimeError):
            log.write(str(exc))
    finally:
        summary["finish_utc"] = utc()
        write_summary(directory / "summary.json", summary)
        if summary["passed"]:
            log.write("STAGE6 IJ GATE PASS - OWNER LOG REVIEW REQUIRED")
        else:
            log.write("STAGE6 IJ GATE FAIL")
        log.write("LOG DIRECTORY=" + str(directory))
        log.write("REQUIRED FILES: " + str(directory / "stage6_ij.log") + " ; " + str(directory / "summary.json"))
        log.close()
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
