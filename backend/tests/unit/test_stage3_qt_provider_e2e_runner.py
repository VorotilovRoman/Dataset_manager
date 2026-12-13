"""Stage 3-I native Qt real-provider runner safety units (Docker-free)."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from run_stage3_qt_provider_e2e import (
    assert_empty_store, parse_args, CHILD, CHILD_MODULE, qt_child_command,
)
from stage3_qt_e2e_diagnostics import format_gallery_gate

ROOT = Path(__file__).resolve().parents[3]


def test_qt_three_provider_names_only():
    for p in ("sqlite", "postgres", "s3"):
        assert parse_args(["--provider", p]).provider == p
    for args in ([], ["--provider", "production"], ["--provider", "sqlite", "--full"]):
        with pytest.raises(SystemExit):
            parse_args(args)


def test_qt_sqlite_attestation_fails_closed():
    doc = dict(mode="sql", provider="sqlite", state="ready",
               records_count=0, blobs_count=0)
    assert_empty_store(doc, "sqlite")
    for bad in (
        {**doc, "provider": "postgresql"},
        {**doc, "state": "degraded"},
        {**doc, "records_count": 1},
        {**doc, "blobs_count": True},
    ):
        with pytest.raises(RuntimeError):
            assert_empty_store(bad, "sqlite")


def test_qt_pg_attestation_fails_closed():
    doc = dict(mode="sql", provider="postgresql", state="ready",
               records_count=0, blobs_count=0)
    assert_empty_store(doc, "postgres")
    for bad in (
        {**doc, "provider": "sqlite"},
        {**doc, "mode": "s3"},
        {**doc, "blobs_count": 1},
        {**doc, "records_count": "0"},
    ):
        with pytest.raises(RuntimeError):
            assert_empty_store(bad, "postgres")


def test_qt_s3_attestation_requires_exact_test_bucket():
    bucket = "idm-stage3-h-silo-123456789abc"
    prefix = "idm/stage3h/" + "a" * 32
    doc = dict(mode="s3", provider="s3-compatible", state="ready",
               records_count=0, blobs_count=0,
               details=dict(bucket=bucket, prefix=prefix))
    assert_empty_store(doc, "s3", bucket=bucket, prefix=prefix)
    for bad in (
        {**doc, "details": {"bucket": "production", "prefix": prefix}},
        {**doc, "details": {"bucket": bucket, "prefix": "wrong"}},
        {**doc, "details": None},
        {**doc, "records_count": 1},
    ):
        with pytest.raises(RuntimeError):
            assert_empty_store(bad, "s3", bucket=bucket, prefix=prefix)


def test_qt_windows_runner_paths_and_each_provider():
    assert CHILD.is_file()
    cmd = ROOT / "scripts" / "test_stage3_qt_three_providers.cmd"
    assert cmd.is_file()
    body = cmd.read_text(encoding="utf-8")
    assert 'if not exist "scripts\\run_stage3_qt_provider_e2e.py"' in body
    assert "call scripts\\test_stage3_qt.cmd" in body
    for p in ("sqlite", "postgres", "s3"):
        assert f"run_stage3_qt_provider_e2e.py --provider {p}" in body
    assert body.count("if errorlevel 1 exit /b 1") >= 5


def test_qt_subprocess_entrypoint_importable_from_project_root():
    """Regression: absolute scripts/*.py child fails 'import frontend_2'."""
    import subprocess

    assert qt_child_command(sys.executable) == [
        sys.executable, "-m", "scripts.run_stage3_qt_gui_case",
    ]
    assert CHILD_MODULE == "scripts.run_stage3_qt_gui_case"
    # This does not import Qt or contact Docker: just proves Python can
    # resolve the namespaced entrypoint when cwd is the project root.
    result = subprocess.run(
        [sys.executable, "-c",
         "import importlib.util; "
         "assert importlib.util.find_spec('scripts.run_stage3_qt_gui_case')"],
        cwd=ROOT, capture_output=True, text=True, check=False, timeout=15,
    )
    assert result.returncode == 0, result.stderr



def test_qt_gallery_gate_diagnostics_distinguish_sql_from_ui_and_redact_secrets():
    report = format_gallery_gate(
        "PNG upload", busy=False, connected=True, list_count=0,
        row_count=0, selected_project=True, active_workers=0,
        backend_asset_total=1,
        ui_status="Ошибка: bad-token and C:/test-only/temporary/debug",
        secrets=("bad-token", "C:/test-only/temporary"),
    )
    assert "backend_asset_total=1" in report
    assert "list=0 rows=0" in report
    assert "project_matches=True" in report
    assert "[REDACTED]" in report
    assert "bad-token" not in report
    assert "C:/test-only/temporary" not in report


def test_qt_gallery_gate_status_is_bounded_and_single_line():
    report = format_gallery_gate(
        "PNG upload", busy=True, connected=True, list_count=0,
        row_count=0, selected_project=True, active_workers=2,
        backend_asset_total="HTTP_503", ui_status="err\n" + "a" * 1500,
    )
    assert "backend_asset_total=HTTP_503" in report
    assert "workers=2" in report
    assert "\n" not in report
    assert len(report) < 400


def test_qt_live_gallery_tests_real_tcp_cancel_and_byte_exact_recovery():
    """Guard against replacing physical HTTP cancellation with a stub."""
    body = CHILD.read_text(encoding="utf-8")
    assert "from scripts.run_stage3_tcp_abort_sqlite import start_proxy" in body
    assert "proxy.download_started.is_set()" in body
    assert "page._transfer.wait_until_reading_body(timeout=0)" in body
    assert "page.cancel_transfer_btn.click()" in body
    assert "not window._threads" in body
    assert 'root.glob(".idm-asset-*.part")' in body
    assert "recovered_after_cancel.read_bytes() == original" in body
    assert "window._client = client" in body


def test_qt_asset_api_omits_blank_optional_mime_and_query():
    """Stop regressions where initial gallery GET returns 422 INVALID_MIME_FILTER."""
    from frontend_2.app.api.assets import list_assets

    class ClientProbe:
        requests = []

        def _request(self, path):
            self.requests.append(path)
            return {"items": [], "total": 0, "offset": 0, "limit": 20}

        def _page(self, payload):
            return payload

    client = ClientProbe()
    list_assets(client)
    initial = client.requests[-1]
    assert initial.startswith("/assets?")
    assert "mime_type=" not in initial and "q=" not in initial
    list_assets(client, mime_type="image/png", q="ПЛАТА")
    selected = client.requests[-1]
    assert "mime_type=image%2Fpng" in selected
    assert "q=%D0%9F%D0%9B%D0%90%D0%A2%D0%90" in selected
