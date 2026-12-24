"""Exact JUnit case names for the master regression. A missing or skipped case fails the group."""

UNIT_NAMES = [
    "test_launch_error_identifies_tool_without_arguments",
    "test_redacts_known_values_and_credentials",
    "test_process_stdout_stderr_and_nonzero",
    "test_missing_marker_fails",
    "test_timeout_fails",
    "test_junit_exact_nodes",
    "test_groups_continue_and_block",
    "test_summary_atomic",
]

NAMES_A = UNIT_NAMES + ["test_stage6_sqlite_golden", "test_stage6_fake_s3_golden"]

NAMES_B1 = [
    "test_v2_bounded_and_immutable",
    "test_v2_all_sdk_faults",
    "test_v2_invalid_json_and_bounds",
    "test_v2_recovery_corruption_and_order",
    "test_v2_validation_hook_refusal",
]

NAMES_B2 = [
    "test_v2_rest_parity",
    "test_v2_history_io",
    "test_v2_rest_recovery",
    "test_v2_rejects_corrupt_payload",
    "test_v2_refuses_legacy_without_upgrade",
    "test_stage6_fake_s3_golden",
    "test_s3_dataset_catalog_parity_restart_and_races",
]

NAMES_B3 = [
    "test_v2_explicit_layout_and_corruption",
    "test_v2_activation_refuses_populated_legacy",
    "test_v2_activation_requires_initialized_storage",
    "test_stage6_sqlite_golden",
    "test_s3_dataset_catalog_parity_restart_and_races",
]

NAMES_C1 = [
    "test_legacy_upgrade_read_only_preflight",
    "test_legacy_upgrade_refuses_activated_v2",
    "test_legacy_upgrade_refuses_missing_source",
]

NAMES_C2 = [
    "test_legacy_backup_and_resumable_stage",
    "test_legacy_backup_disk_failure_is_not_complete",
    "test_legacy_upgrade_read_only_preflight",
    "test_legacy_upgrade_refuses_activated_v2",
    "test_legacy_upgrade_refuses_missing_source",
]

NAMES_C3 = [
    "test_legacy_cutover_and_prewrite_rollback",
    "test_legacy_cutover_refuses_rollback_after_v2_write",
    "test_v2_explicit_layout_and_corruption",
    "test_v2_activation_refuses_populated_legacy",
    "test_v2_activation_requires_initialized_storage",
    "test_v2_rest_parity",
    "test_v2_refuses_legacy_without_upgrade",
    "test_legacy_backup_and_resumable_stage",
    "test_legacy_backup_disk_failure_is_not_complete",
    "test_legacy_upgrade_read_only_preflight",
    "test_legacy_upgrade_refuses_activated_v2",
    "test_legacy_upgrade_refuses_missing_source",
]

EMPTY_EXPORT_CASES = [
    "test_empty_export_persists_specific_reason[None-JOB_NO_PINNED_ANNOTATIONS]",
    "test_empty_export_persists_specific_reason[classification-JOB_NO_DETECTION_ANNOTATIONS]",
    "test_empty_export_persists_specific_reason[detection-JOB_NO_SUPPORTED_IMAGES]",
]

NAMES_D2 = [
    *EMPTY_EXPORT_CASES,
    "test_job_complete_and_cas",
    "test_job_cancel_queue_and_running_race",
    "test_job_restart_and_retry_frozen_input",
    "test_job_idempotency_normalized_request",
    "test_job_progress_and_invalid_persisted_record",
    "test_stage6_sqlite_jobs",
    "test_stage6_fake_s3_jobs",
    "test_stage6_s3_job_corruption_and_cross_domain_guard",
    "test_stage6_s3_jobs_lifespan_recovery",
    "test_frozen_migration_matches_original_sqlite_schema",
    "test_existing_v1_sqlite_database_is_not_recreated",
    "test_schema_compiles_for_sqlite_and_postgresql",
    "test_migration_0002_to_0003_retains_assets_links_and_binary",
    "test_sqlite_stage5_populated_upgrade",
    "test_populated_stage3_upgrade_preserves_original",
    "test_legacy_annotation_rows_refused_before_ddl",
    "test_stage6_fake_s3_golden",
]

NAMES_D3_1 = [
    *EMPTY_EXPORT_CASES,
    "test_stage6_sqlite_job_blobs",
    "test_stage6_fake_s3_job_blobs",
    "test_job_complete_and_cas",
    "test_job_cancel_queue_and_running_race",
    "test_job_restart_and_retry_frozen_input",
    "test_job_idempotency_normalized_request",
    "test_job_progress_and_invalid_persisted_record",
    "test_stage6_sqlite_jobs",
    "test_stage6_fake_s3_jobs",
    "test_stage6_s3_job_corruption_and_cross_domain_guard",
    "test_stage6_s3_jobs_lifespan_recovery",
    "test_frozen_migration_matches_original_sqlite_schema",
    "test_existing_v1_sqlite_database_is_not_recreated",
    "test_schema_compiles_for_sqlite_and_postgresql",
    "test_migration_0002_to_0003_retains_assets_links_and_binary",
    "test_sqlite_stage5_populated_upgrade",
    "test_populated_stage3_upgrade_preserves_original",
    "test_legacy_annotation_rows_refused_before_ddl",
    "test_stage6_fake_s3_golden",
]

NAMES_D3_2 = [
    "test_stage6_sqlite_executor",
    "test_stage6_fake_s3_executor",
]

NAMES_D4 = [
    "test_stage6_sqlite_jobs_api",
    "test_stage6_fake_s3_jobs_api",
]

NAMES_D4_E = [
    "test_stage6_sqlite_export_and_completion",
    "test_stage6_fake_s3_export",
]

NAMES_FG = [
    "test_stage6_sqlite_fg",
    "test_stage6_fake_s3_fg",
]

NAMES_H = [
    "test_stage6_sqlite_h",
    "test_stage6_fake_s3_h",
]

NAMES_H2 = [
    "test_stage6_h2_sqlite",
]

NAMES_H22 = [
    "test_stage6_h22_local",
    "test_schema_compiles_for_sqlite_and_postgresql",
    "test_frozen_migration_matches_original_sqlite_schema",
    "test_existing_v1_sqlite_database_is_not_recreated",
    "test_stage6_h2_sqlite",
    "test_populated_stage3_upgrade_preserves_original",
    "test_legacy_annotation_rows_refused_before_ddl",
]

NAMES_IJ = [
    "test_export_eligibility_and_failed_job_display",
    "test_all_pages_and_legacy_response",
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
