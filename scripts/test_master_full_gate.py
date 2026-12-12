"""Offline contracts for the pre-6.5 master baseline wrapper."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from run_master_full import isolated_env, snapshots_match, verify_full
from stage6_gate import guarded_sha


class MasterGateTests(unittest.TestCase):
    def test_equal_but_unpinned_environments_are_rejected(self):
        from run_master_full import matches_windows_lock
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "constraints.txt"
            path.write_text("pkg==1.0\nuvloop==0.24.0\n", encoding="utf-8")
            self.assertTrue(matches_windows_lock({"pkg": "1.0"}, path))
            self.assertFalse(matches_windows_lock({"pkg": "2.0"}, path))
            self.assertFalse(matches_windows_lock({"pkg": "1.0", "other": "3"}, path))
            self.assertFalse(matches_windows_lock({}, path))

    def test_environment_isolation(self):
        with patch.dict(os.environ, {"PATH": "test", "API_TOKEN": "secret",
                                    "DATABASE_URL": "production", "PYTEST_ADDOPTS": "-k x",
                                    "COMPOSE_PROJECT_NAME": "production", "PYTHONPATH": "bad",
                                    "IDM_STAGE6_K_WORKLOAD": "1"}, clear=True):
            with tempfile.TemporaryDirectory() as folder:
                env = isolated_env(Path(folder))
        for key in ("API_TOKEN", "DATABASE_URL", "PYTEST_ADDOPTS", "COMPOSE_PROJECT_NAME",
                    "PYTHONPATH", "IDM_STAGE6_K_WORKLOAD"):
            self.assertNotIn(key, env)
        self.assertEqual(env["LOCAL_DOCKER_AUTOSTART"], "false")
        self.assertEqual(env["PYTHONNOUSERSITE"], "1")

    def test_snapshot_comparison(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = (Path(folder) / n for n in ("a.json", "b.json"))
            data = {"python": "3.12.10", "packages": {"pytest": "9.0"}}
            for p in (a, b):
                p.write_text(json.dumps(data), encoding="utf-8")
            self.assertTrue(snapshots_match(a, b))
            data["packages"]["pytest"] = "9.1"
            b.write_text(json.dumps(data), encoding="utf-8")
            self.assertFalse(snapshots_match(a, b))

    def test_nested_evidence_mandatory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = root / "idm-stage6-fixture" / "summary.json"
            report.parent.mkdir()
            self.assertFalse(verify_full(root, "sha"))
            data = {"gate": "6-K", "branch": "master", "sha": "sha",
                    "verified_sha": "sha", "expected_groups": 71, "passed": True,
                    "groups": {str(i): {"passed": True} for i in range(71)}}
            def write():
                report.write_text(json.dumps(data), encoding="utf-8")
            write()
            self.assertFalse(verify_full(root, "sha"))
            report.with_name("stage6_full.log").write_text(
                "\n".join(f"[{profile}] CLEAN BUILD PASS" for profile in ("sqlite", "postgres", "s3")),
                encoding="utf-8")
            self.assertTrue(verify_full(root, "sha"))
            self.assertFalse(verify_full(root, "other-sha"))
            data["groups"]["0"]["timed_out"] = True
            write()
            self.assertFalse(verify_full(root, "sha"))
            data["groups"].pop("0")
            write()
            self.assertFalse(verify_full(root, "sha"))

    def test_branch_guard_keeps_stage6_default_and_requires_sync(self):
        with patch("stage6_gate.git") as git:
            def answer(root, *args):
                if args[0] == "branch":
                    return "master"
                if args[0] == "status" or args[0] == "diff":
                    return ""
                if args == ("rev-parse", "--verify", "refs/remotes/origin/master"):
                    return "sha"
                if args == ("rev-parse", "HEAD"):
                    return "sha"
                raise AssertionError(args)
            git.side_effect = answer
            self.assertEqual(guarded_sha(Path("."), branch="master"), "sha")
            with self.assertRaises(RuntimeError):
                guarded_sha(Path("."))
            with self.assertRaises(RuntimeError):
                guarded_sha(Path("."), "other", branch="master")


if __name__ == "__main__":
    unittest.main()
