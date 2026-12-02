"""No success when the mandatory browser node is absent or skipped."""
from pathlib import Path
import importlib.util

import pytest

SPEC = importlib.util.spec_from_file_location("stage4_gui_gate", Path(__file__).resolve().parents[3] / "scripts" / "stage4_gui_gate.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


@pytest.mark.parametrize("name,child,expected", [
    (gate.ANNOTATION_NAME, "", True),
    (gate.ANNOTATION_NAME, "<skipped/>", False),
    (gate.ANNOTATION_NAME, "<failure/>", False),
    ("different test", "", False),
])
def test_exact_browser_gate(tmp_path, name, child, expected):
    report = tmp_path / "result.xml"
    report.write_text(f'<testsuites><testsuite><testcase name="{name}">{child}</testcase></testsuite></testsuites>', encoding="utf-8")
    assert gate.mandatory_browser_pass(report) == expected


def test_missing_browser_report(tmp_path):
    assert not gate.mandatory_browser_pass(tmp_path / "missing.xml")
