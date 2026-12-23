"""Offline contracts for the master regression."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from run_master_full import isolated_env, snapshots_match, verify_full
from stage6_gate import guarded_sha


class MasterGateTests(unittest.TestCase):
    def test_master_entry_points_and_full_matrix(self):
        import run_local_distribution
        import run_stage65_install
        from run_stage6_full import plan
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(run_local_distribution.FULL_BRANCH, "master")
        self.assertEqual(run_stage65_install.BRANCH, "master")
        launcher = (root / "scripts/Start-IDMTests.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("$branch = 'master'", launcher.splitlines())
        groups = plan("python", Path("reports"))
        self.assertEqual(len(groups), 71)
        self.assertEqual(sum(len(g.get("required", [])) for g in groups), 137)
        for group in groups:
            for arg in group["command"]:
                path = str(arg).replace(chr(92), "/").split("::")[0]
                if path.startswith(("backend/", "scripts/", "frontend_2/")) and path.endswith((".cmd", ".py")):
                    self.assertTrue((root / path).is_file(), path)

    def test_equal_but_unpinned_environments_are_rejected(self):
        from run_master_full import matches_windows_lock
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "constraints.txt"
            path.write_text("pkg==1.0\nuvloop==0.24.0\n", encoding="utf-8")
            self.assertTrue(matches_windows_lock({"pkg": "1.0"}, path))
            self.assertFalse(matches_windows_lock({"pkg": "2.0"}, path))
            self.assertFalse(matches_windows_lock({"pkg": "1.0", "other": "3"}, path))
            self.assertFalse(matches_windows_lock({}, path))

    def test_prepare_tools_without_path_uses_verified_node_and_docker_desktop(self):
        import hashlib
        from zipfile import ZipFile
        import test_pc
        from run_master_full import prepare_tools

        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            docker = base / "Docker/Docker/resources/bin"
            docker.mkdir(parents=True)
            (docker / "docker.exe").touch()
            cache = base / "IDM-Tools"
            cache.mkdir()
            archive = cache / (test_pc.NODE + ".zip")
            with ZipFile(archive, "w") as z:
                for name in ("node.exe", "npm.cmd"):
                    z.writestr(test_pc.NODE + "/" + name, b"fixture")
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            with (patch.dict(os.environ, {"LOCALAPPDATA": folder, "ProgramFiles": folder,
                                         "PATH": "unused"}, clear=True),
                  patch.object(test_pc.shutil, "which", return_value=None),
                  patch.object(test_pc, "NODE_SHA256", digest),
                  patch.object(test_pc, "urlopen") as download,
                  patch.object(test_pc.subprocess, "check_output", return_value="v24.19.0")):
                envs = [{"PATH": "first"}, {"PATH": "second"}]
                self.assertTrue(prepare_tools(base / "work", envs, Mock()))
                download.assert_not_called()
                for env in [os.environ, *envs]:
                    self.assertEqual(env["PATH"].split(os.pathsep)[:2],
                                     [str(base / "work" / test_pc.NODE), str(docker)])
                archive.write_bytes(b"invalid")
                with self.assertRaisesRegex(RuntimeError, "SHA256|Invalid cached Node"):
                    prepare_tools(base / "other", envs, Mock())
                self.assertEqual(archive.read_bytes(), b"invalid")

    def test_desktop_start_is_opt_in_and_local_only(self):
        from run_master_full import desktop_mode
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(desktop_mode(), "--wait-desktop")
            os.environ["IDM_MASTER_START_DOCKER"] = "1"
            self.assertEqual(desktop_mode(), "--start-desktop")
            for key in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY"):
                with patch.dict(os.environ, {key: "override"}), self.assertRaises(RuntimeError):
                    desktop_mode()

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

    def test_inventory_crlf_and_real_whitespace_errors(self):
        root = Path(__file__).resolve().parents[1]
        if not (root / ".git").exists() and (root / "manifest.json").is_file():
            self.skipTest("Distribution excludes Git attributes")
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

            def run(*args):
                return subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True)

            self.assertEqual(run("init", "--template=").returncode, 0)
            rules = (root / ".gitattributes").read_text(encoding="utf-8")
            relative = "installers/windows/license-inventory.json"
            target = repo / relative
            target.parent.mkdir(parents=True)
            # Simulate both checkout styles. Only the inventory is under test:
            # staging the rules themselves would also check their line endings.
            for newline in ("\n", "\r\n"):
                (repo / ".gitattributes").write_text(rules, encoding="utf-8", newline=newline)
                for data, expected in [(b"{}\r\n", 0), (b"{}\n", 0), (b"{} \r\n", 2), (b"{} \n", 2)]:
                    with self.subTest(newline=newline, data=data):
                        target.write_bytes(data)
                        added = run("add", "--", relative)
                        self.assertEqual(added.returncode, 0, added.stderr)
                        self.assertEqual(run("show", ":" + relative).stdout, data)
                        diff = run("diff", "--cached", "--check")
                        self.assertEqual(diff.returncode, expected, diff.stdout + diff.stderr)
                        if expected:
                            self.assertIn(relative.encode() + b":1:", diff.stdout)

    def test_diff_error_reports_location_without_source(self):
        failure = subprocess.CalledProcessError(2, ["git", "diff", "--check"],
                                                output="example.json:17: trailing whitespace.\n+secret \n")
        with patch("stage6_gate.git", side_effect=["master", "sha", "sha", "", "", failure]):
            with self.assertRaisesRegex(RuntimeError, r"git diff --check .*exit 2.*example.json:17") as caught:
                guarded_sha(Path("."))
            self.assertNotIn("secret", str(caught.exception))

    def test_branch_guard_requires_synced_master(self):
        with patch("stage6_gate.git") as git:
            def answer(root, *args):
                if args[0] == "branch":
                    return "master"
                if args[0] in ("status", "diff", "merge-base"):
                    return ""
                if args == ("rev-parse", "--verify", "refs/remotes/origin/master"):
                    return "sha"
                if args == ("rev-parse", "HEAD"):
                    return "sha"
                raise AssertionError(args)
            git.side_effect = answer
            self.assertEqual(guarded_sha(Path("."), branch="master"), "sha")
            self.assertEqual(guarded_sha(Path(".")), "sha")
            with self.assertRaises(RuntimeError):
                guarded_sha(Path("."), branch="feature")
            with self.assertRaises(RuntimeError):
                guarded_sha(Path("."), "other", branch="master")


if __name__ == "__main__":
    unittest.main()
