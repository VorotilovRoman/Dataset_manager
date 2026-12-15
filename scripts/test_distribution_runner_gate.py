"""Tests of runner reporting and failed-only admission, no real full suite."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_distribution_full as runner


class DistributionRunnerTests(unittest.TestCase):
    def test_failed_only_identity_and_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "summary.json"
            identity = {"fixture": "same"}
            results = {name: {"status": "PASS"} for name in runner.GROUPS}
            first = next(iter(results))
            results[first]["status"] = "FAIL"
            report = {"identity": identity, "complete": True, "results": results}
            path.write_text(json.dumps(report))
            self.assertNotIn(first, runner.prior_passes(path, identity))
            self.assertEqual(len(runner.prior_passes(path, identity)), len(results) - 1)
            with self.assertRaises(ValueError):
                runner.prior_passes(path, {"fixture": "different"})
            report["complete"] = False
            path.write_text(json.dumps(report))
            with self.assertRaises(ValueError):
                runner.prior_passes(path, identity)

    def test_group_real_exit_and_log(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            result = runner.run_group("fixture", ("-c", "print('fixture'); raise SystemExit(3)"), root, 5)
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(result["returncode"], 3)
            self.assertIn("fixture", Path(result["log"]).read_text())

    def test_zero_discovered_tests_are_not_a_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            result = runner.run_group("empty", ("-m", "unittest", "discover", "-s", folder),
                                      Path(folder), 5)
            self.assertNotEqual(result["status"], "PASS")
            # Older Python releases report an empty suite with exit code zero.
            def empty_suite(*args, **kwargs):
                kwargs["stdout"].write(b"Ran 0 tests in 0.000s\nOK\n")
                return type("Result", (), {"returncode": 0})()

            with patch.object(runner.subprocess, "run", side_effect=empty_suite):
                result = runner.run_group("legacy-empty", ("-m", "unittest", "discover"),
                                          Path(folder), 5)
            self.assertEqual(result["status"], "ERROR")

    def test_group_timeout(self):
        with tempfile.TemporaryDirectory() as folder:
            result = runner.run_group("timeout", ("-c", "import time; time.sleep(2)"), Path(folder), 1)
            self.assertEqual(result["status"], "TIMEOUT")

    def test_report_never_claims_windows_acceptance(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "results"
            with patch.object(runner, "identity", return_value={"fixture": "same"}), \
                    patch.object(runner, "run_group", return_value={"status": "PASS", "returncode": 0}):
                self.assertEqual(runner.run(output, 5), 0)
            doc = json.loads((output / "summary.json").read_text())
            self.assertEqual(doc["portable_status"], "PASS")
            self.assertEqual(doc["windows_acceptance"]["status"], "NOT_RUN")
            self.assertTrue(doc["complete"])


if __name__ == "__main__":
    unittest.main()
