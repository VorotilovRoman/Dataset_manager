"""Mandatory browser result check, rejecting skipped/missing/failed tests."""
import xml.etree.ElementTree as ET

ANNOTATION_SPEC = "tests/e2e/annotations.spec.ts"
ANNOTATION_NAME = "Stage 4 embedded annotation workspace"


def mandatory_browser_pass(report, name=ANNOTATION_NAME):
    try:
        cases = list(ET.parse(report).getroot().iter("testcase"))
    except (OSError, ET.ParseError):
        return False
    return (len(cases) == 1 and cases[0].get("name", "").endswith(name)
            and not any(c.tag in ("failure", "error", "skipped") for c in cases[0]))
