"""Offline tests. No network, containers or actual package installation."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import run_master_full as runner
import stage6_gate
import test_stage1_matrix as matrix


class InstallTests(unittest.TestCase):
    def test_branch_and_ancestry(self):
        with patch.object(stage6_gate, "git") as git:
            git.side_effect = ["master", "sha", "sha", "", "", ""]
            self.assertEqual(stage6_gate.guarded_sha(".", branch="master"), "sha")
            self.assertEqual(git.call_args_list[-2].args[1:3], ("merge-base", "--is-ancestor"))
            git.side_effect = ["feature"]
            with self.assertRaises(RuntimeError):
                stage6_gate.guarded_sha(".", branch="master")
            git.side_effect = ["master", "sha", "other"]
            with self.assertRaises(RuntimeError):
                stage6_gate.guarded_sha(".", branch="master")

    def test_live_head_contract(self):
        with patch.object(matrix, "run") as run:
            run.return_value.stdout = "17|0010_history_compat\n"
            matrix.verify_postgres_head(["docker", "compose"], {})
            self.assertIn("FROM schema_migrations", run.call_args.args[0][-1])
            for invalid in ("", "16|0010_history_compat", "17|0009_job_blobs",
                            "17|0010_history_compat\n17|0010_history_compat"):
                run.return_value.stdout = invalid
                with self.assertRaises(RuntimeError):
                    matrix.verify_postgres_head(["docker", "compose"], {})

    def simulate(self, install_only=True, missing=None):
        branch = "master"
        profiles = []
        clones = []

        def snapshot(root, path, env, log):
            path.write_text('{"packages":{"pkg":"1"}}', encoding="utf-8")
            return True

        def command(args, log, *, env, cwd, marker=None, **kwargs):
            if args[:2] == ["git", "clone"]:
                self.assertEqual(args[args.index("--branch") + 1], branch)
                clones.append(Path(args[-1]))
            if "scripts/run_stage6_full.py" in args:
                self.assertFalse(install_only)
                self.assertIn("--master", args)
            if "--profile" in args:
                self.assertTrue(install_only)
                profile = args[args.index("--profile") + 1]
                profiles.append(profile)
                self.assertEqual(cwd, clones[1])
                self.assertEqual(env["IDM_MASTER_CLEAN_BUILD"], "1")
                self.assertEqual(env["IDM_STAGE65_INSTALL"], "1")
                self.assertEqual(marker, f"[{profile}] CLEAN INSTALL PASS")
                self.assertIn("--with-seed", args)
                self.assertNotIn("--skip-browser", args)
                self.assertNotIn("--skip-desktop", args)
                return {"passed": profile != missing, "exit_code": 0}
            return {"passed": True}

        with (tempfile.TemporaryDirectory() as folder,
              patch.object(runner.tempfile, "gettempdir", return_value=folder),
              patch.object(runner, "os", wraps=os) as system,
              patch.object(runner.sys, "argv", ["runner"]),
              patch.object(runner, "git", return_value="false"),
              patch.object(runner, "guarded_sha", return_value="sha") as guard,
              patch.object(runner, "prepare_tools", return_value=True) as tools,
              patch.object(runner, "run_command", side_effect=command),
              patch.object(runner, "install_snapshot", side_effect=snapshot),
              patch.object(runner, "verify_full", return_value=True) as full,
              redirect_stdout(io.StringIO())):
            system.name = "nt"
            system.environ = {}
            system.devnull = os.devnull
            code = runner.run_gate(install_only=install_only)
            tools.assert_called_once()
            report = next(Path(folder).glob("idm-*/summary.json"))
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(len(set(clones)), 2)
            self.assertTrue(all(c.kwargs["branch"] == branch for c in guard.call_args_list))
            self.assertEqual(profiles, ["sqlite", "postgres", "s3"] if install_only else [])
            self.assertEqual(full.call_count, int(not install_only))
            self.assertEqual(data["verified_sha"], "sha")
            self.assertEqual(data["passed"], code == 0)
            self.assertEqual(len(data["groups"]), 11 if install_only else 9)
            return data

    def test_install_only(self):
        data = self.simulate()
        self.assertEqual(data["gate"], "6.5-B")
        self.assertTrue(data["passed"])

    def test_missing_marker_still_checks_s3(self):
        self.assertFalse(self.simulate(missing="postgres")["passed"])

    def test_master_still_requires_full(self):
        self.assertEqual(self.simulate(False)["gate"], "master-baseline")


class LockTests(unittest.TestCase):
    def test_python_pins(self):
        import re
        root = runner.ROOT
        pins = {}
        for line in (root / "backend/constraints.txt").read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#"):
                continue
            self.assertRegex(line, r"^[a-z0-9.-]+==[0-9][a-zA-Z0-9.+-]*$")
            name, version = line.split("==")
            self.assertNotIn(name, pins)
            pins[name] = version
        for path in ("backend/requirements.txt", "backend/requirements-dev.txt",
                     "frontend_2/requirements.txt"):
            lines = (root / path).read_text(encoding="utf-8").splitlines()
            for line in lines:
                if line and not line.startswith(("#", "-r ", "-c ")):
                    self.assertIn(re.split(r"[<=>!~\[]", line)[0].lower(), pins)
        setup = (root / "scripts/setup_windows.ps1").read_text(encoding="utf-8")
        self.assertIn('"pip==' + pins["pip"] + '"', setup)

    def test_node_lock(self):
        root = runner.ROOT / "frontend"
        manifest = json.loads((root / "package.json").read_text(encoding="utf-8"))
        lock = json.loads((root / "package-lock.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["lockfileVersion"], 3)
        packages = lock["packages"]
        for key in ("dependencies", "devDependencies"):
            self.assertEqual(packages[""][key], manifest[key])
            for name in manifest[key]:
                self.assertIn("node_modules/" + name, packages)
        for path, item in packages.items():
            if path:
                self.assertTrue(item["version"])
                self.assertRegex(item["integrity"], r"^sha512-[A-Za-z0-9+/]{86}==$")

    def test_docker_pins(self):
        for path, directive in (("backend/Dockerfile", "FROM"), ("frontend/Dockerfile", "FROM"),
                                ("infra/minio-check/Dockerfile", "FROM"), ("infra/compose.yml", "image:")):
            lines = (runner.ROOT / path).read_text(encoding="utf-8").splitlines()
            images = [line.split()[1] for line in lines if line.strip().startswith(directive + " ")]
            self.assertTrue(images)
            for image in images:
                self.assertRegex(image, r"@sha256:[0-9a-f]{64}$")


class StartupTests(unittest.TestCase):
    def test_clean_runs_directly(self):
        import run_stage65_install as start
        with (patch.object(start, "git", side_effect=["master", "sha", "sha", "false", ""]),
              patch.object(start, "run_gate", return_value=0) as gate):
            self.assertEqual(start.launch(Path(".")), 0)
            gate.assert_called_once_with(install_only=True)

    def test_reject_wrong_branch_or_divergence(self):
        import run_stage65_install as start
        for responses in (["feature"], ["master", "a", "b"]):
            with (patch.object(start, "git", side_effect=responses),
                  patch.object(start, "run_gate") as gate,
                  self.assertRaises(RuntimeError)):
                start.launch(Path("."))
            gate.assert_not_called()

    def test_isolated_checkout(self):
        import run_stage65_install as start
        for shallow in (False, True):
            answers = ["master", "sha", "sha", "true" if shallow else "false",
                       "" if shallow else "?? local.txt"]
            if shallow:
                answers.append("origin-url")
            answers.append("false")
            with (tempfile.TemporaryDirectory() as folder,
                  patch.object(start, "git", side_effect=answers),
                  patch.object(start, "guarded_sha") as guard,
                  patch.object(start.subprocess, "run") as run):
                run.return_value.returncode = 0
                self.assertEqual(start.launch(Path(folder)), 0)
                clone_cmd = run.call_args_list[0].args[0]
                self.assertEqual(clone_cmd[-2], "origin-url" if shallow else folder)
                guard.assert_called_once_with(Path(clone_cmd[-1]), "sha", branch="master")
                self.assertEqual(run.call_args.kwargs["cwd"], Path(clone_cmd[-1]) / "scripts")

    def test_moving_tip_never_executed(self):
        import run_stage65_install as start
        with (tempfile.TemporaryDirectory() as folder,
              patch.object(start, "git", side_effect=["master", "sha", "sha", "false", "?? x"]),
              patch.object(start, "guarded_sha", side_effect=RuntimeError("HEAD changed")),
              patch.object(start.subprocess, "run") as run):
            run.return_value.returncode = 0
            with self.assertRaisesRegex(RuntimeError, "HEAD changed"):
                start.launch(Path(folder))
            self.assertEqual(run.call_count, 2)
            self.assertIn("restore", run.call_args.args[0])
