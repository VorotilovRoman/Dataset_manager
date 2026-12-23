"""Safety and provider attestation for React Stage3-I runner. No Docker."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from run_stage3_react_provider_e2e import (
    assert_empty_provider_status, parse_args,
)

ROOT = Path(__file__).resolve().parents[3]


def test_provider_requires_explicit_known_type():
    assert parse_args(["--provider", "postgres"]).provider == "postgres"
    assert parse_args(["--provider", "s3"]).provider == "s3"
    for bad in ([], ["--provider", "sqlite"],
                ["--provider", "postgres", "--all"]):
        with pytest.raises(SystemExit):
            parse_args(bad)


def test_postgres_attestation_disallows_nonempty_and_wrong_provider():
    status = {
        "mode": "sql", "provider": "postgresql",
        "state": "ready", "records_count": 0, "blobs_count": 0,
    }
    assert_empty_provider_status(status, "postgres", bucket="", prefix="")
    with pytest.raises(RuntimeError):
        assert_empty_provider_status(
            {**status, "records_count": 1},
            "postgres", bucket="", prefix="")
    with pytest.raises(RuntimeError):
        assert_empty_provider_status(
            {**status, "provider": "sqlite"},
            "postgres", bucket="", prefix="")
    with pytest.raises(RuntimeError):
        assert_empty_provider_status(
            {**status, "records_count": False},
            "postgres", bucket="", prefix="")


def test_silo_attestation_requires_exact_unique_bucket_and_prefix():
    bucket = "idm-stage3-h-silo-123456789abc"
    prefix = "idm/stage3h/" + "a" * 32
    status = {
        "mode": "s3", "provider": "s3-compatible",
        "state": "ready", "records_count": 0, "blobs_count": 0,
        "details": {"bucket": bucket, "prefix": prefix},
    }
    assert_empty_provider_status(status, "s3",
                                 bucket=bucket, prefix=prefix)
    for wrong in (
        {**status, "details": {"bucket": "production", "prefix": prefix}},
        {**status, "details": {"bucket": bucket, "prefix": "other"}},
        {**status, "blobs_count": 2},
    ):
        with pytest.raises(RuntimeError):
            assert_empty_provider_status(
                wrong, "s3", bucket=bucket, prefix=prefix)


def test_windows_wrapper_calls_each_provider_after_existing_sqlite():
    cmd = ROOT / "scripts" / "test_stage3_react_three_providers.cmd"
    runner = ROOT / "scripts" / "run_stage3_react_provider_e2e.py"
    assert cmd.is_file() and runner.is_file()
    body = cmd.read_text(encoding="utf-8")
    assert 'if not exist "scripts\\run_stage3_react_provider_e2e.py"' in body
    assert "call scripts\\test_stage3_react_browser.cmd" in body
    assert "scripts\\run_stage3_react_provider_e2e.py --provider postgres" in body
    assert "scripts\\run_stage3_react_provider_e2e.py --provider s3" in body
    assert body.count("if errorlevel 1 exit /b 1") >= 4


def test_react_live_browser_download_cancel_has_real_network_body_gate():
    """Guard physical CDP telemetry; route.abort alone cannot satisfy I-2m."""
    spec = ROOT / "frontend" / "tests" / "e2e" / "assets.spec.ts"
    assert spec.is_file()
    text = spec.read_text(encoding="utf-8")
    # Earlier test steps search for a different filename. Without a
    # deliberate filter reset, the new PNG is correctly hidden by React
    # and the physical cancellation phase is never entered.
    reset = text.index("await page.getByRole('textbox', { name: 'Поиск изображений' }).fill('')")
    real_image = text.index("const largePng = physicalTransferPng(undefined, 1812, 2280)")
    assert reset < real_image
    assert "expect(largePage.items).toHaveLength(2)" in text
    assert "expect(page.locator('.gallery-grid .gallery-tile')).toHaveCount(2)" in text
    for marker in (
        "function physicalTransferPng(seed = 0x13579bdf, width = 512, height = 512)",
        "expect(largePng.length).toBeGreaterThan(700 * 1024)",
        "expect(image.height).toBeCloseTo(image.width * 2280 / 1812, 0)",
        "downloadThroughput: 32 * 1024",
        "Network.dataReceived",
        "Network.loadingFailed",
        "response.clone().body?.getReader()",
        "__stage3Progress",
        "browserProgress.requests",
        "browserProgress.headers",
        "browserProgress.bytes",
        "cdpBytes",
        "trackedRequest",
        "completedBeforeCancel",
        "Network.setCacheDisabled",
        "observedBodyBytes",
        "completedBeforeCancel",
        "networkAborted",
        "Скачивание отменено на клиенте",
        "expect(await readFile(recoveredPhysicalPath!)).toEqual(largePng)",
    ):
        assert marker in text, f"Real Chromium transport guard missing: {marker}"


def test_react_post_cancel_uses_live_network_and_reconciles_late_commit():
    """Physical POST tests must never regress to a route-only cancel mock."""
    spec = ROOT / "frontend" / "tests" / "e2e" / "assets.spec.ts"
    text = spec.read_text(encoding="utf-8")
    begin = text.index("const physicalPost = physicalTransferPng(0x2468ace1)")
    end = text.index("const uploadGate:", begin)
    live = text[begin:end]
    assert "await page.route(" not in live, "Live POST must not fulfill or abort a route"
    for marker in (
        "uploadThroughput: 16 * 1024",
        "Network.requestWillBeSentExtraInfo",
        "Network.requestWillBeSent",
        "Network.loadingFailed",
        "expect(uploadFinished).toBe(false)",
        "expect(uploadResponded).toBe(false)",
        "await page.getByRole('button', { name: 'Отменить загрузку' }).click()",
        "const reconcilePhysicalPost = async () =>",
        "expect(matching[0].asset.sha256).toBe(physicalPostHash)",
        "expect(matching[0].asset.byte_size).toBe(physicalPost.length)",
        "await reconcilePhysicalPost()",
        "await page.waitForTimeout(600)",
    ):
        assert marker in live, f"Live POST cancellation guard missing: {marker}"
