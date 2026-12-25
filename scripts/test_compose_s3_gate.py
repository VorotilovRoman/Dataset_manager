"""Compose S3 regression and redaction contracts."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import qa_triage
import recheck_s3


class ComposeDiagnostics(unittest.TestCase):
    def report(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            summary = json.dumps({"commit": "a" * 40, "results": {"compose-s3": {"status": "FAIL"}}})
            (root / "summary.json").write_text(summary)
            (root / "compose-s3.log").write_text(text, encoding="utf-8")
            result = qa_triage.summarize(root)["failures"]["compose-s3"]
            self.assertNotIn("PRIVATE", json.dumps(result))
            self.assertEqual((root / "summary.json").read_text(), summary)
            return result

    def test_legacy_start_error_after_build(self):
        result = self.report("[s3] clean Docker build\n[s3] CLEAN BUILD PASS\n"
                             "[command failed] exit=1: docker compose PRIVATE\n"
                             "STAGE 1 MATRIX FAILED: Command '['docker', 'compose', 'PRIVATE', 'up', '-d', '--build']'")
        self.assertEqual(result["log_checkpoint"], "start-services")
        self.assertTrue(result["up_attempted"])
        self.assertEqual(result["docker_exit"], 1)

    def test_component_failure(self):
        result = self.report("[s3] clean Docker build\n[s3] building backend-s3\n"
                             "[s3] building frontend-s3\nPRIVATE failed to solve: exit code: 1")
        self.assertEqual(result["log_checkpoint"], "build-frontend")

    def test_build_failure(self):
        result = self.report("[s3] clean Docker build\n#6 npm error code ECONNRESET PRIVATE\n"
                             "failed to solve: exit code: 17\n[s3] Compose up was not attempted\n")
        self.assertEqual(result["log_checkpoint"], "clean-build")
        self.assertEqual(result["build_exit"], 17)
        self.assertEqual(result["npm_code"], "ECONNRESET")
        self.assertFalse(result["up_attempted"])
        self.assertIn("docker-build", result["hints"])

    def test_focus_uses_full_profile_without_skipping_clients(self):
        gate = Mock(env={"PATH": "fixture"})
        gate.finish.return_value = 0
        root = Path("test")
        self.assertEqual(recheck_s3.exercise(gate, root, root, "node", "npm"), 0)
        last = gate.step.call_args
        self.assertEqual(last.args[0], "compose-s3")
        self.assertEqual(last.args[1][1:], ["scripts/test_stage1_matrix.py", "--profile", "s3",
                                            "--skip-unit", "--with-seed"])
        self.assertEqual(last.kwargs["env"]["IDM_MASTER_CLEAN_BUILD"], "1")
        self.assertEqual(last.kwargs["env"]["IDM_STAGE65_INSTALL"], "1")

    def test_failed_prerequisite_stops_focus(self):
        gate = Mock(env={"PATH": "fixture"})
        gate.step.return_value = False
        gate.finish.return_value = 1
        root = Path("test")
        self.assertEqual(recheck_s3.exercise(gate, root, root, "node", "npm"), 1)
        gate.step.assert_called_once()
