"""Portable runner tests without Windows setup, Git worktrees or package downloads."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from run_local_distribution import Gate, checked_sha, clean_env


class LocalDistributionTests(unittest.TestCase):
    def test_environment_excludes_production_configuration(self):
        with patch.dict(os.environ, {"API_TOKEN": "fixture", "IDM_STATE_ROOT": "fixture",
                                    "DATABASE_URL": "fixture", "AWS_ACCESS_KEY_ID": "fixture",
                                    "S3_ENDPOINT_URL": "fixture", "PYTHONPATH": "fixture",
                                    "IDM_TEST_POSTGRES_URL": "fixture"}):
            env = clean_env(Path("fixture"))
        for key in ("API_TOKEN", "IDM_STATE_ROOT", "DATABASE_URL", "AWS_ACCESS_KEY_ID",
                    "S3_ENDPOINT_URL", "PYTHONPATH", "IDM_TEST_POSTGRES_URL"):
            self.assertNotIn(key, env)
        self.assertEqual(env["PYTHONNOUSERSITE"], "1")

    def test_failed_dependency_does_not_block_independent_step(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            gate = Gate(out, "a" * 40, "b" * 40)
            self.assertFalse(gate.step("bad", [sys.executable, "-c", "raise SystemExit(3)"], out))
            self.assertFalse(gate.step("blocked", [sys.executable, "-c", "raise SystemExit(0)"], out,
                                       requires=("bad",)))
            self.assertTrue(gate.step("independent", [sys.executable, "-c", "print('ok')"], out))
            self.assertEqual(gate.finish(), 1)
            report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(report["results"]["blocked"]["status"], "BLOCKED")
            self.assertEqual(report["results"]["bad"]["returncode"], 3)
            self.assertEqual(report["full_windows_acceptance"], "NOT_RUN")
            self.assertIn("ok", (out / "independent.log").read_text())

    def test_timeout_and_optional_status(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            gate = Gate(out, "a" * 40, "b" * 40)
            self.assertFalse(gate.step("timeout", [sys.executable, "-c", "import time; time.sleep(5)"],
                                       out, timeout=1))
            self.assertEqual(gate.report["results"]["timeout"]["status"], "TIMEOUT")
            gate.skip("setup", "Not supplied")
            self.assertEqual(gate.report["results"]["setup"]["status"], "NOT_REQUESTED")

    def test_empty_discovery_does_not_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            gate = Gate(out, "a" * 40, "b" * 40)

            def empty(*args, **kwargs):
                kwargs["stdout"].write(b"Ran 0 tests in 0.000s\nOK\n")
                return type("Result", (), {"returncode": 0})()

            with patch("run_local_distribution.subprocess.run", side_effect=empty):
                self.assertFalse(gate.step("empty", [sys.executable, "-m", "unittest", "discover"], out))
            self.assertEqual(gate.report["results"]["empty"]["status"], "ERROR")

    def test_full_sha_required(self):
        self.assertEqual(checked_sha("a" * 40), "a" * 40)
        for value in ("master", "a" * 12, "../x"):
            with self.assertRaises(ValueError):
                checked_sha(value)


if __name__ == "__main__":
    unittest.main()
