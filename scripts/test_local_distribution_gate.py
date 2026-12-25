"""Portable runner tests without Windows setup, Git worktrees or package downloads."""
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import qa_port
import run_local_distribution as runner

from run_local_distribution import (
    Gate, checked_sha, clean_env, short_test_directory, node_tools, node_environment,
    check_smoke_path_budget, MAX_SMOKE_ROOT_UNITS,
)
from local_distribution_resume import PREPARATION, load_resume, node_allowed, reusable, workspace_lock


class PortTests(unittest.TestCase):
    def test_exclusive_loopback_probe(self):
        with patch.object(qa_port.socket, "SO_EXCLUSIVEADDRUSE", 42, create=True), \
             patch.object(qa_port.socket, "socket") as socket:
            qa_port.probe(8000)
            listener = socket.return_value.__enter__.return_value
            listener.setsockopt.assert_called_once_with(qa_port.socket.SOL_SOCKET, 42, 1)
            listener.bind.assert_called_once_with(("127.0.0.1", 8000))
            socket.return_value.__exit__.assert_called_once()

    def test_busy_and_reserved_ports_are_skipped(self):
        with patch.object(qa_port, "probe", side_effect=[OSError(10013, "busy"),
                                                       OSError(10048, "busy"), None]) as probe:
            self.assertEqual(qa_port.available_port(), 8002)
            self.assertEqual([call.args[0] for call in probe.call_args_list], [8000, 8001, 8002])

    def test_exhaustion_blocks_and_other_errors_propagate(self):
        with patch.object(qa_port, "probe", side_effect=OSError(10013, "reserved")) as probe:
            with self.assertRaisesRegex(ValueError, "8000-8010"):
                qa_port.available_port()
            self.assertEqual(probe.call_count, 11)
        with patch.object(qa_port, "probe", side_effect=OSError(10049, "address")), self.assertRaises(OSError):
            qa_port.available_port()

    def test_verified_endpoint_requires_owner_lock_range_and_nonce(self):
        import installed_manager as manager
        record = {"instance": "a" * 32, "port": 8003}
        with patch("installed_dispatch.active_app", return_value=Path("app")), \
                patch.object(manager, "installation_state"), patch.object(manager, "runtime_dir"), \
                patch.object(manager, "owned_record", return_value=record), \
                patch.object(manager, "backend_busy", return_value=True) as busy, \
                patch.object(manager, "ready", return_value=True) as ready:
            self.assertIs(qa_port.verified_instance(Path(".")), record)
            ready.assert_called_once_with(record["instance"], 8003)
            ready.return_value = False
            with self.assertRaises(RuntimeError):
                qa_port.verified_instance(Path("."))
            ready.reset_mock()
            busy.return_value = False
            with self.assertRaises(RuntimeError):
                qa_port.verified_instance(Path("."))
            busy.return_value = True
            record["port"] = 8011
            with self.assertRaises(RuntimeError):
                qa_port.verified_instance(Path("."))
            ready.assert_not_called()


class LocalDistributionTests(unittest.TestCase):
    def test_full_runtime_find_renamed_cache_without_network(self):
        body = b"trusted fixture"
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp) / "tools"
            cache.mkdir()
            path = cache / "renamed-install_only.tar.gz"
            path.write_bytes(body)
            with patch.multiple(runner, FULL_RUNTIME_SHA256=hashlib.sha256(body).hexdigest(),
                                FULL_RUNTIME_SIZE=len(body)), patch.object(runner, "urlopen") as download:
                self.assertEqual(runner.full_runtime(cache, Path(temp) / "Downloads"), path.resolve())
                download.assert_not_called()

    def test_full_runtime_download_preserves_invalid_existing_file(self):
        body = b"trusted fixture"
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp) / "tools"
            cache.mkdir()
            bad = cache / runner.FULL_RUNTIME_NAME
            bad.write_bytes(b"other")
            sha = hashlib.sha256(body).hexdigest()
            with patch.multiple(runner, FULL_RUNTIME_SHA256=sha, FULL_RUNTIME_SIZE=len(body)), \
                    patch.object(runner, "urlopen", return_value=io.BytesIO(body)) as download:
                path = runner.full_runtime(cache, Path(temp) / "Downloads")
                self.assertEqual(path.read_bytes(), body)
                self.assertEqual(bad.read_bytes(), b"other")
                self.assertEqual(runner.full_runtime(cache, Path(temp) / "Downloads"), path)
                download.assert_called_once_with(runner.FULL_RUNTIME_URL, timeout=60)

    def test_full_runtime_rejects_bad_download_and_removes_partial(self):
        body = b"trusted fixture"
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp) / "tools"
            with patch.multiple(runner, FULL_RUNTIME_SHA256=hashlib.sha256(body).hexdigest(),
                                FULL_RUNTIME_SIZE=len(body)), \
                    patch.object(runner, "urlopen", return_value=io.BytesIO(b"x" * len(body))):
                with self.assertRaisesRegex(ValueError, "SHA256"):
                    runner.full_runtime(cache, Path(temp) / "Downloads")
            self.assertEqual(list(cache.iterdir()), [])

    def test_manual_setup_preflight_fails_on_missing_archive_or_wrong_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runtime = root / "runtime.tar.gz"
            compiler = root / "ISCC.exe"
            args = SimpleNamespace(setup_runtime=runtime, runtime_sha256="a" * 64, iscc=compiler)
            with self.assertRaisesRegex(ValueError, "archive missing"):
                runner.validate_setup_inputs(args)
            runtime.write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError, "compiler missing"):
                runner.validate_setup_inputs(args)
            compiler.touch()
            with self.assertRaisesRegex(ValueError, "SHA256"):
                runner.validate_setup_inputs(args)
            args.runtime_sha256 = hashlib.sha256(b"fixture").hexdigest()
            runner.validate_setup_inputs(args)

    def test_full_rejects_manual_override_and_dirty_checkout(self):
        args = SimpleNamespace(resume="old", allow_newer_node=False, previous_commit=None,
                               previous_node_dir=None, setup_runtime=None, runtime_sha256=None, iscc=None)
        with self.assertRaisesRegex(ValueError, "fresh strict QA"):
            runner.full_arguments(args)
        args.resume = None
        with patch.object(runner, "check_windows_host"), \
                patch.object(runner, "git", side_effect=[runner.FULL_BRANCH, " M fixture"]):
            with self.assertRaisesRegex(ValueError, "clean"):
                runner.full_arguments(args)

    def test_full_automatically_selects_pinned_inputs_and_checks_origin(self):
        for port, baseline in [(8000, runner.FULL_PREVIOUS), (8001, runner.PORT_PREVIOUS)]:
            with self.subTest(port=port), patch.object(runner, "available_port", return_value=port):
                self.check_baseline(baseline)

    def check_baseline(self, baseline):
        args = SimpleNamespace(resume=None, allow_newer_node=False, previous_commit=None,
                               previous_node_dir=None, setup_runtime=None, runtime_sha256=None, iscc=None)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "frontend").mkdir()
            (root / "frontend/.nvmrc").write_text("24.19.0")
            runtime, compiler = root / "runtime.tar.gz", root / "ISCC.exe"
            head = "a" * 40
            with patch.object(runner, "ROOT", root), patch.object(runner, "check_windows_host"), \
                    patch.object(runner, "git", side_effect=[runner.FULL_BRANCH, "", head,
                        head + "\trefs/heads/" + runner.FULL_BRANCH, baseline, "24.19.0"]), \
                    patch.object(runner.subprocess, "run", return_value=SimpleNamespace(returncode=0)), \
                    patch.object(runner, "full_storage_preflight", return_value={"qa": 20}), \
                    patch.object(runner.shutil, "which", return_value="docker.exe"), \
                    patch.object(runner, "node_tools", return_value=("node.exe", "npm.cmd")), \
                    patch.object(runner.subprocess, "check_output", side_effect=["v24.19.0", "11.17.0", "linux"]), \
                    patch.dict(os.environ, {"LOCALAPPDATA": temp}), \
                    patch.object(runner, "full_runtime", return_value=runtime), \
                    patch.object(runner, "full_iscc", return_value=compiler):
                runner.full_arguments(args)
            self.assertEqual(args.full_commit, head)
            self.assertEqual(args.previous_commit, baseline)
            self.assertEqual(args.setup_runtime, runtime)
            self.assertEqual(args.iscc, compiler)
            self.assertEqual(args.runtime_sha256, runner.FULL_RUNTIME_SHA256)
            self.assertTrue(args.with_providers and args.with_offline_upgrade)
            self.assertFalse(args.allow_newer_node)

    def test_diagnostics_reports_only_test_ids_and_exception_types(self):
        import distribution_diagnostics as diagnosis

        with tempfile.TemporaryDirectory() as temp:
            qa = Path(temp) / "qa"
            qa.mkdir()
            commit = "a" * 40
            main = {"commit": commit, "complete": True, "requested_status": "FAIL",
                    "results": {"all-script-gates": {"status": "FAIL"},
                                "portable-regression": {"status": "FAIL"},
                                "setup-build": {"status": "PASS"}}}
            (qa / "summary.json").write_text(json.dumps(main))
            log = ("FAIL: test_correct (test_fixture.Tests.test_correct)\n"
                   "----------------------------------------------------------------------\n"
                   "Traceback (most recent call last):\n"
                   "AssertionError: password=SECRET\n"
                   "FAILED backend/tests/unit/test_x.py::test_value - PRIVATE\n")
            (qa / "all-script-gates.log").write_text(log)
            portable = qa / "portable"
            portable.mkdir()
            (portable / "summary.json").write_text(json.dumps({"identity": {"commit": commit},
                "results": {"local-runner": {"status": "FAIL"}, "installer": {"status": "PASS"}}}))
            (portable / "local-runner.log").write_text(log)
            report = diagnosis.failures(qa)
            self.assertEqual([item["name"] for item in report["failed_stages"]],
                             ["all-script-gates", "portable-regression"])
            self.assertEqual(report["failed_portable_groups"][0]["tests"][0],
                             {"test": "test_fixture.Tests.test_correct", "status": "FAIL",
                              "exception": "AssertionError"})
            self.assertNotIn("SECRET", json.dumps(report))
            self.assertNotIn("PRIVATE", json.dumps(report))
            self.assertEqual(diagnosis.latest_qa(qa.parent), qa)

    def test_backend_junit_and_blocked_evidence_in_triage(self):
        import qa_triage

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = {"commit": "a" * 40, "complete": True, "results": {
                "backend-regression": {"status": "FAIL", "returncode": 1},
                "backend-evidence": {"status": "BLOCKED", "requires": ["backend-regression"]}}}
            (root / "summary.json").write_text(json.dumps(report))
            (root / "backend.xml").write_text(
                '<testsuites><testsuite><testcase classname="backend.tests.unit.test_one" name="test_case[SECRET]">'
                '<failure message="SECRET">E    AssertionError: SECRET\nbackend\\tests\\unit\\test_one.py:42: AssertionError'
                '</failure></testcase><testcase name="test_setup"><error>SECRET</error></testcase>'
                '<testcase name="test_other"><skipped/></testcase></testsuite></testsuites>')
            summary = qa_triage.summarize(root)["failures"]
            backend = summary["backend-regression"]
            self.assertEqual(backend["counts"], {"cases": 3, "errors": 1, "failures": 1, "skipped": 1})
            self.assertEqual(backend["tests"][0], {"test": "test_case", "status": "FAIL",
                "module": "backend.tests.unit.test_one", "locations": ["backend/tests/unit/test_one.py:42"],
                "exception": "AssertionError"})
            self.assertEqual(backend["tests"][1], {"test": "test_setup", "status": "ERROR"})
            self.assertEqual(summary["backend-evidence"]["blocked_by"], ["backend-regression"])
            self.assertNotIn("SECRET", json.dumps(summary))

    def test_backend_nested_sqlite_and_http_diagnostics_are_redacted(self):
        from distribution_diagnostics import backend_failures

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "backend.xml").write_text(
                '<testsuite><testcase name="test_sql"><failure>'
                'E  sqlalchemy.exc.OperationalError: (sqlite3.OperationalError) database is locked\n'
                '[SQL: PRIVATE]\nE   app.domain.jobs.JobError: PRIVATE\n</failure></testcase>'
                '<testcase name="test_export"><failure>E  assert 503 == 422\nPRIVATE</failure></testcase></testsuite>')
            result = backend_failures(root)
            self.assertEqual(result["tests"][0]["sqlite_hint"], "busy")
            self.assertEqual(result["tests"][0]["exception"], "JobError")
            self.assertEqual(result["tests"][1]["observed_http_status"], 503)
            self.assertNotIn("PRIVATE", json.dumps(result))

    def test_backend_legacy_log_without_pytest_summary(self):
        import distribution_diagnostics as diagnosis

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "summary.json").write_text(json.dumps({"commit": "b" * 40,
                "results": {"backend-regression": {"status": "FAIL"}}}))
            (root / "backend-regression.log").write_text(
                "________ test_legacy[PRIVATE] _______\nE    TimeoutError: PRIVATE\nbackend\\tests\\test_x.py:8: TimeoutError\n")
            for state in ("missing", "unreadable"):
                entry = diagnosis.failures(root)["failed_stages"][0]
                self.assertEqual(entry["junit"], state)
                self.assertEqual(entry["tests"], [{"test": "test_legacy", "exception": "TimeoutError",
                                 "status": "FAIL", "locations": ["backend/tests/test_x.py:8"]}])
                self.assertNotIn("PRIVATE", json.dumps(entry))
                (root / "backend.xml").write_text("<testsuite>")

    def test_backend_xml_does_not_expand_entities_or_print_parameters(self):
        import distribution_diagnostics as diagnosis

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "backend.xml").write_text('<!DOCTYPE testsuite [<!ENTITY e "SECRET">]><testsuite/>')
            self.assertEqual(diagnosis.backend_failures(root)["junit"], "unreadable")
            log = root / "backend-regression.log"
            log.write_text("ERROR backend\\tests\\test_one.py::test_x[SECRET] - PRIVATE\n")
            self.assertEqual(diagnosis.read_tests(log), [{"test": "backend/tests/test_one.py::test_x", "status": "ERROR"}])

    def test_diagnostics_refuses_portable_report_from_other_commit(self):
        import distribution_diagnostics as diagnosis

        with tempfile.TemporaryDirectory() as temp:
            qa = Path(temp)
            (qa / "summary.json").write_text(json.dumps({"commit": "a" * 40, "results": {}}))
            portable = qa / "portable"
            portable.mkdir()
            (portable / "summary.json").write_text(json.dumps({"identity": {"commit": "b" * 40}}))
            with self.assertRaisesRegex(ValueError, "source differs"):
                diagnosis.failures(qa)

    def test_focused_retest_selects_failed_group_and_all_script_gate(self):
        import distribution_diagnostics as diagnosis

        groups = {"installer": ("test-a",), "local-runner": ("test-b",)}
        report = {"failed_stages": [{"name": "portable-regression"}, {"name": "all-script-gates"}],
                  "failed_portable_groups": [{"name": "local-runner"}]}
        self.assertEqual(set(diagnosis.retest_commands(report, groups)), {"local-runner", "all-script-gates"})
        report["failed_portable_groups"] = []
        self.assertEqual(set(diagnosis.retest_commands(report, groups)), set(groups) | {"all-script-gates"})
        report["failed_portable_groups"] = [{"name": "not-a-group"}]
        with self.assertRaisesRegex(ValueError, "Unknown portable"):
            diagnosis.retest_commands(report, groups)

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

    def test_node_policy_exact_or_newer_same_major(self):
        self.assertTrue(node_allowed("24.15.0", "24.15.0", False))
        self.assertFalse(node_allowed("24.19.0", "24.15.0", False))
        self.assertTrue(node_allowed("24.19.0", "24.15.0", True))
        self.assertFalse(node_allowed("25.0.0", "24.15.0", True))
        self.assertFalse(node_allowed("24.14.0", "24.15.0", True))
        with self.assertRaises(ValueError):
            node_allowed("24.19.0-rc.1", "24.15.0", True)

    def test_legacy_resume_keeps_python_pass_and_invalidates_node(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            results = {}
            for name in (*PREPARATION, "ruff", "upstream-minio", "node-version-current"):
                log = root / (name + ".log")
                log.write_text("fixture")
                results[name] = {"status": "PASS", "returncode": 0, "log": log.name}
            results["npm-current"] = {"status": "BLOCKED"}
            report = {"complete": True, "commit": "a" * 40, "previous_commit": "b" * 40,
                      "results": results}
            summary = root / "summary.json"
            summary.write_text(json.dumps(report))
            workspace, prior, previous_path = load_resume(root)
            self.assertEqual(workspace, root)
            self.assertEqual(previous_path, summary)
            passes = reusable(prior, {"node": "v24.19.0"}, setup_requested=False)
            self.assertIn("ruff", passes)
            self.assertIn("upstream-minio", passes)
            self.assertNotIn("node-version-current", passes)
            self.assertNotIn("npm-current", passes)
            self.assertEqual(passes["ruff"]["log"], str(root / "ruff.log"))
            self.assertEqual(json.loads(summary.read_text()), report)
            (root / "ruff.log").unlink()
            with self.assertRaises((OSError, ValueError)):
                load_resume(root)

    def test_reuse_and_dependency_invalidation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            attempt = root / "retry"
            attempt.mkdir()
            original = root / "old.log"
            original.write_text("original")
            previous_summary = root / "summary.json"
            previous_summary.write_text("old evidence")
            toolchain = {"node": "v24.19.0"}
            prior = {"node_toolchain": toolchain, "results": {
                name: {"status": "PASS", "returncode": 0, "log": str(original)}
                for name in ("python", "dependent", "cached")}}
            with patch("run_local_distribution.git", return_value="c" * 40):
                gate = Gate(attempt, "a" * 40, "b" * 40, workspace=root, prior=prior,
                            prior_path=previous_summary, toolchain=toolchain)
            with patch("run_local_distribution.subprocess.run") as child:
                self.assertTrue(gate.step("python", [], root))
                child.assert_not_called()
            self.assertEqual(gate.report["results"]["python"]["reused_from"], str(previous_summary))
            self.assertTrue(gate.step("new-input", [sys.executable, "-c", "pass"], root))
            self.assertFalse(gate.can_reuse("dependent", ("new-input",)))
            self.assertTrue(gate.step("dependent", [sys.executable, "-c", "print('new')"],
                                      root, requires=("new-input",)))
            (root / "cached").mkdir()
            self.assertEqual(gate.artifact("cached", "cached"), root / "cached")
            self.assertEqual(gate.artifact("new-output", "new-output"), attempt / "new-output")
            self.assertEqual(original.read_text(), "original")
            self.assertEqual(previous_summary.read_text(), "old evidence")

    def test_resume_workspace_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with workspace_lock(root):
                with self.assertRaises(ValueError):
                    with workspace_lock(root):
                        pass
            with workspace_lock(root):
                self.assertTrue((root / "resume.lock").is_file())

    def test_smoke_path_budget_windows_boundary(self):
        # Test actual release policy independently of the current user's TEMP.
        self.assertEqual(MAX_SMOKE_ROOT_UNITS, 55)
        base = PureWindowsPath("C:/") / ("a" * 40)
        self.assertEqual(len(str(base / "q12345678" / "i").encode("utf-16-le")) // 2, 55)
        check_smoke_path_budget(base)
        with self.assertRaisesRegex(ValueError, "too long"):
            check_smoke_path_budget(PureWindowsPath("C:/") / ("a" * 41))
        # Supplementary characters consume two UTF-16 units.
        with self.assertRaisesRegex(ValueError, "too long"):
            check_smoke_path_budget(PureWindowsPath("C:/") / ("a" * 39 + "😀"))

    def test_short_windows_install_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder) / "IQ"
            # No dependency wheels are installed by this fixture. Exercise
            # real allocation with an environment-relative test budget;
            # the production 55-unit boundary is tested separately above.
            budget = len(str(base.resolve() / "q12345678" / "i").encode("utf-16-le")) // 2
            with patch("run_local_distribution.MAX_SMOKE_ROOT_UNITS", budget):
                a, b = short_test_directory(base), short_test_directory(base)
            self.assertNotEqual(a, b)
            self.assertFalse(a.exists())
            self.assertTrue(a.parent.is_dir())
            self.assertEqual(a.parent.parent, base.resolve())
            too_long = base / ("x" * 80)
            with patch("run_local_distribution.MAX_SMOKE_ROOT_UNITS", budget), \
                    self.assertRaisesRegex(ValueError, "too long"):
                short_test_directory(too_long)
            self.assertFalse(too_long.exists())

    def test_windows_step_mirrors_summary_and_preserves_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            out = root / "reports" / "nested" / "attempt"
            out.mkdir(parents=True)
            gate = Gate(out, "a" * 40, "b" * 40)
            child = ("import json,sys; from pathlib import Path; "
                     "p=Path(sys.argv[-1]); p.mkdir(); "
                     "(p/'summary.json').write_text(json.dumps({'status':'PASS'})); "
                     "(p/'.env').write_text('fixture')")
            budget = len(str(root / "IQ" / "q12345678" / "i").encode("utf-16-le")) // 2
            with patch("run_local_distribution.MAX_SMOKE_ROOT_UNITS", budget):
                self.assertTrue(gate.windows_step("smoke", [sys.executable, "-c", child],
                                                 root, "smoke", root / "IQ"))
            target = Path(gate.report["windows_test_dirs"]["smoke"])
            self.assertFalse(target.is_relative_to(out))
            self.assertEqual(json.loads((out / "smoke" / "summary.json").read_text()), {"status": "PASS"})
            self.assertTrue((target / ".env").exists())
            self.assertFalse((out / "smoke" / ".env").exists())
            with patch("run_local_distribution.MAX_SMOKE_ROOT_UNITS", budget):
                self.assertFalse(gate.windows_step("missing", [sys.executable, "-c", "pass"],
                                                  root, "missing", root / "IQ"))
            self.assertEqual(gate.report["results"]["missing"]["status"], "ERROR")

    def test_historical_node_uses_paired_executables_and_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "node.exe").touch()
            with self.assertRaisesRegex(ValueError, "node.exe and npm.cmd"):
                node_tools(root)
            (root / "npm.cmd").touch()
            node, npm = node_tools(root)
            self.assertEqual(Path(node).parent, Path(npm).parent)
            env = node_environment({"PATH": "current"}, node)
            self.assertEqual(env["PATH"], str(root) + os.pathsep + "current")
            self.assertTrue(node_allowed("24.19.0", "24.19.0", False))
            self.assertFalse(node_allowed("24.19.0", "24.15.0", False))

    def test_full_sha_required(self):
        self.assertEqual(checked_sha("a" * 40), "a" * 40)
        for value in ("master", "a" * 12, "../x"):
            with self.assertRaises(ValueError):
                checked_sha(value)



class RetentionAndFailureTests(unittest.TestCase):
    def test_full_releases_only_verified_installations_before_next_stage(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            out = root / "reports"
            out.mkdir()
            gate = Gate(out, "a" * 40, "b" * 40)
            gate.full_run = True
            gate.storage_paths = {"qa": out}
            for name, summary, code, expected in (
                ("good", {"status": "PASS", "commit": "a" * 40}, 0, "PASS"),
                ("wrong", {"status": "PASS", "commit": "b" * 40}, 0, "ERROR"),
                ("malformed", [], 0, "ERROR"),
                ("disagreement", {"status": "FAIL", "commit": "a" * 40}, 0, "ERROR"),
                ("failed", {"status": "PASS", "commit": "a" * 40}, 1, "FAIL"),
            ):
                child = ("import sys; from pathlib import Path; "
                         "p=Path(sys.argv[-1]); p.mkdir(); "
                         f"(p/'summary.json').write_text({json.dumps(summary)!r}); "
                         f"sys.exit({code})")
                with patch.object(runner, "MAX_SMOKE_ROOT_UNITS", 500):
                    ok = gate.windows_step(name, [sys.executable, "-c", child], root, name, root / "IQ")
                self.assertEqual(ok, expected == "PASS")
                self.assertEqual(gate.report["results"][name]["status"], expected)
                target = Path(gate.report["windows_test_dirs"][name])
                self.assertEqual(target.parent.exists(), not ok)
                self.assertEqual(json.loads((out / name / "summary.json").read_text()), summary)
                self.assertTrue((out / (name + ".log")).is_file())
            self.assertEqual(gate.report["fixture_cleanup"], {"good": "REMOVED"})
            from distribution_diagnostics import failures
            row = failures(out)["failed_stages"][-1]
            self.assertEqual(set(row["free_gib"]), {"before", "after"})
            self.assertGreaterEqual(row["free_gib"]["after"]["qa"], 0)

    def test_disk_does_not_round_up_to_minimum(self):
        import qa_retention as retention
        usage = SimpleNamespace(free=retention.MIN_FREE_GIB * retention.GIB - 1)
        with patch.object(retention.shutil, "disk_usage", return_value=usage):
            with self.assertRaisesRegex(ValueError, "at least"):
                retention.require_space({"qa": Path.cwd()})

    def test_missing_volume_fails_at_root(self):
        import qa_retention as retention
        with patch.object(Path, "exists", side_effect=[False, AssertionError("loop")]):
            with self.assertRaisesRegex(ValueError, "volume unavailable"):
                retention.disk_space({"qa": Path(Path.cwd().anchor)})

    def test_docker_launch_failures_do_not_log_credentials(self):
        import subprocess
        import run_stage3_minio_acceptance as s3
        import run_stage3_postgres_acceptance as pg
        for module in (s3, pg):
            for failure, expected in (
                (subprocess.TimeoutExpired(["docker", "run", "SECRET_FIXTURE"], 30), "timed out"),
                (SimpleNamespace(returncode=1, stderr="SECRET_FIXTURE no space left on device"), "[disk-space]"),
            ):
                stderr = io.StringIO()
                with patch.object(module.shutil, "which", return_value="docker"), \
                        patch.object(module, "_ensure_docker"), \
                        patch.object(module, "_docker", side_effect=[failure]), \
                        patch.object(sys, "stderr", stderr):
                    self.assertNotEqual(module.main([]), 0)
                self.assertIn(expected, stderr.getvalue())
                self.assertNotIn("SECRET_FIXTURE", stderr.getvalue())

    def test_disk_preflight_rejects_low_space(self):
        import qa_retention as retention

        with patch.object(retention, "disk_space", return_value={"qa": 1.0}):
            with self.assertRaisesRegex(ValueError, "12 GiB"):
                retention.require_space({"qa": Path(".")})
        with patch.object(retention, "disk_space", return_value={"qa": 20.0}):
            self.assertEqual(retention.require_space({"qa": Path(".")}), {"qa": 20.0})

    def test_fixture_cleanup_only_owned_pass_with_evidence(self):
        import qa_retention as retention

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            owner, base = root / "qa", root / "IQ"
            owner.mkdir()
            base.mkdir()
            owned, artifacts, results = {}, {}, {}
            for index, (stage, status) in enumerate((("good", "PASS"), ("bad", "FAIL"),
                                                     ("unverified", "PASS"), ("foreign", "PASS"),
                                                     ("setup-build", "PASS"))):
                folder = base / f"q{index:08d}"
                folder.mkdir()
                (folder / "fixture").write_text("temporary")
                retention.mark_fixture(folder, root if stage == "foreign" else owner, stage)
                owned[stage] = folder
                evidence = owner / stage
                evidence.mkdir()
                artifacts[stage] = str(evidence)
                results[stage] = {"status": status}
                if stage != "unverified":
                    (evidence / "summary.json").write_text(json.dumps({"status": status}))
            report = {"results": results, "artifacts": artifacts}
            cleaned = retention.cleanup_fixtures(report, owned, base, owner)
            self.assertEqual(cleaned["good"], "REMOVED")
            self.assertFalse(owned["good"].exists())
            self.assertEqual(cleaned["bad"], "RETAINED")
            self.assertEqual(cleaned["setup-build"], "RETAINED")
            self.assertEqual(cleaned["unverified"], "RETAINED_UNSAFE_OR_BUSY")
            self.assertEqual(cleaned["foreign"], "RETAINED_UNSAFE_OR_BUSY")
            for stage in ("bad", "unverified", "foreign", "setup-build"):
                self.assertTrue((owned[stage] / "fixture").exists())
            self.assertTrue((owner / "good" / "summary.json").is_file())

    def test_cleanup_refuses_redirected_content(self):
        import qa_retention as retention

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            base = root / "IQ"
            base.mkdir()
            folder = base / "q12345678"
            folder.mkdir()
            retention.mark_fixture(folder, root, "stage")
            other = root / "user-data"
            other.mkdir()
            (other / "keep.txt").write_text("keep")
            try:
                (folder / "redirect").symlink_to(other, target_is_directory=True)
            except OSError as exc:
                if os.name != "nt" or getattr(exc, "winerror", None) != 1314:
                    raise
                # Standard Windows accounts can create a directory junction
                # without SeCreateSymbolicLinkPrivilege. Exercise a real reparse point.
                import _winapi
                link = folder / "redirect"
                _winapi.CreateJunction(str(other), str(link))
                self.assertTrue(link.is_junction())
                print("Windows junction used (symlink privilege unavailable)")
            with self.assertRaisesRegex(ValueError, "Redirected"):
                retention.remove_fixture(folder, base, root, "stage")
            self.assertTrue((other / "keep.txt").is_file())
            self.assertTrue(folder.is_dir())

    def test_compaction_preserves_latest_failed_legacy_and_resume(self):
        import qa_retention as retention

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            base = root / "IDM-QA"
            base.mkdir()
            folders = {}
            for i, (name, status, marked) in enumerate((
                    ("old", "PASS", True), ("legacy", "PASS", False),
                    ("failed", "FAIL", True), ("resumed", "PASS", True), ("new", "PASS", True))):
                folder = base / f"20261219-01000{i}-000000"
                folder.mkdir()
                folders[name] = folder
                (folder / "venv").mkdir()
                (folder / "venv" / "test").write_text("cached dependencies")
                report = {"commit": "a" * 40, "previous_commit": "b" * 40,
                          "runner_commit": "a" * 40, "workspace": str(folder),
                          "complete": True, "requested_status": status, "resumed_from": None}
                (folder / "summary.json").write_text(json.dumps(report))
                (folder / "test.log").write_text("evidence")
                if marked:
                    retention.mark_completed_workspace(folder, "a" * 40)
                if name == "resumed":
                    (folder / "resume-123").mkdir()
            result = retention.compact_old_successes(base, root)
            self.assertEqual(result, {folders["old"].name: "COMPACTED"})
            self.assertFalse((folders["old"] / "venv").exists())
            for name in ("legacy", "failed", "resumed", "new"):
                self.assertTrue((folders[name] / "venv").is_dir())
            self.assertEqual((folders["old"] / "test.log").read_text(), "evidence")
            self.assertTrue((folders["old"] / "summary.json").is_file())

    def test_integration_diagnostics_exposes_only_safe_labels(self):
        import distribution_diagnostics as diagnosis

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            commit = "a" * 40
            (root / "summary.json").write_text(json.dumps({
                "commit": commit, "complete": True, "results": {
                    "setup-build": {"status": "FAIL", "returncode": 1},
                    "compose-s3": {"status": "FAIL", "returncode": 1},
                    "windows-setup-lifecycle": {"status": "BLOCKED", "requires": ["setup-build"]}}}))
            setup = root / "setup-build"
            setup.mkdir()
            (setup / "build-report.json").write_text(json.dumps({
                "commit": commit, "status": "FAIL", "stage": "download-wheels",
                "error_type": "OSError", "error": "PRIVATE-PASSWORD"}))
            (root / "setup-build.log").write_bytes("Недостаточно места на диске PRIVATE-PASSWORD".encode("cp866"))
            (root / "compose-s3.log").write_text("SignatureDoesNotMatch private-token")
            report = diagnosis.failures(root)
            rows = {row["name"]: row for row in report["failed_stages"]}
            self.assertEqual(rows["setup-build"]["hints"], ["disk-space"])
            self.assertEqual(rows["setup-build"]["checkpoint"], "download-wheels")
            self.assertEqual(rows["setup-build"]["error_type"], "OSError")
            self.assertEqual(rows["compose-s3"]["hints"], ["s3-auth"])
            self.assertEqual(rows["windows-setup-lifecycle"]["blocked_by"], ["setup-build"])
            self.assertNotIn("PRIVATE-PASSWORD", json.dumps(report))
            self.assertNotIn("private-token", json.dumps(report))

    def test_compaction_uses_git_worktree_remove_without_force(self):
        import subprocess
        import qa_retention as retention

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            repo, base = root / "repo", root / "IDM-QA"
            repo.mkdir()
            base.mkdir()
            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args],
                                               stderr=subprocess.DEVNULL, text=True).strip()
            git("init")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "--allow-empty", "-m", "fixture")
            commit = git("rev-parse", "HEAD")
            for i in range(2):
                folder = base / f"20261219-01000{i}-000000"
                folder.mkdir()
                for name in ("src", "old"):
                    git("worktree", "add", "--detach", str(folder / name), commit)
                (folder / "venv").mkdir()
                (folder / "summary.json").write_text(json.dumps({
                    "commit": commit, "previous_commit": commit, "runner_commit": commit,
                    "workspace": str(folder), "complete": True, "requested_status": "PASS",
                    "resumed_from": None}))
                retention.mark_completed_workspace(folder, commit)
            first = base / "20261219-010000-000000"
            second = base / "20261219-010001-000000"
            # Even ignored files in the second checkout must protect both worktrees.
            (repo / ".git/info/exclude").write_text(".env\n")
            local = first / "old" / ".env"
            local.write_text("retain")
            self.assertEqual(retention.compact_old_successes(base, repo),
                             {first.name: "RETAINED_UNSAFE_OR_BUSY"})
            self.assertEqual(local.read_text(), "retain")
            self.assertTrue((first / "src").exists())
            local.unlink()
            self.assertEqual(retention.compact_old_successes(base, repo), {first.name: "COMPACTED"})
            self.assertFalse((first / "src").exists())
            self.assertFalse((first / "old").exists())
            self.assertTrue((second / "src").exists())
            listed = git("worktree", "list", "--porcelain")
            self.assertNotIn(first.name, listed)
            self.assertIn(second.name, listed)


    def test_targeted_cleanup_requires_marked_success_without_resume(self):
        import qa_retention as retention

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            folder = root / "IDM-QA/20261221-011819-459154"
            folder.mkdir(parents=True)
            (folder / "venv").mkdir()
            report = {"commit": "a" * 40, "previous_commit": "b" * 40, "runner_commit": "a" * 40,
                      "workspace": str(folder), "complete": True, "requested_status": "PASS"}
            summary = folder / "summary.json"
            summary.write_text(json.dumps(report))
            self.assertEqual(retention.cleanup_completed(folder, root), "RETAINED_NOT_ELIGIBLE")
            retention.mark_completed_workspace(folder, report["commit"])
            summary.write_text(json.dumps(dict(report, requested_status="FAIL")))
            self.assertEqual(retention.cleanup_completed(folder, root), "RETAINED_NOT_ELIGIBLE")
            summary.write_text(json.dumps(report))
            self.assertEqual(retention.cleanup_completed(folder, root), "RETAINED_UNVERIFIED_HANDOFF")
            (folder / "resume-001").mkdir()
            self.assertEqual(retention.cleanup_completed(folder, root), "RETAINED_NOT_ELIGIBLE")
            self.assertTrue((folder / "venv").is_dir())

    def test_targeted_cleanup_detached_worktrees_and_caches(self):
        import subprocess
        import qa_retention as retention
        from local_distribution_resume import workspace_lock

        with tempfile.TemporaryDirectory() as temp, patch.object(retention, "verify_handoff"):
            root = Path(temp).resolve()
            repo = root / "repo"
            repo.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args],
                                               stderr=subprocess.DEVNULL, text=True).strip()

            git("init")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "--allow-empty", "-m", "fixture")
            commit = git("rev-parse", "HEAD")
            folder = root / "IDM-QA/20261221-011819-459154"
            folder.mkdir(parents=True)
            for name in ("src", "old"):
                git("worktree", "add", "--detach", str(folder / name), commit)
            (folder / "venv/Scripts").mkdir(parents=True)
            (folder / "venv/Scripts/python.exe").touch()
            (folder / "venv/pyvenv.cfg").touch()
            (folder / "browsers/.links").mkdir(parents=True)
            (folder / "browsers/chromium-1234").mkdir()
            (folder / "summary.json").write_text(json.dumps({
                "commit": commit, "previous_commit": commit, "runner_commit": commit,
                "workspace": str(folder), "complete": True, "requested_status": "PASS"}))
            retention.mark_completed_workspace(folder, commit)
            (folder / "evidence.json").write_text("keep")
            unexpected = folder / "browsers/personal"
            unexpected.mkdir()
            self.assertEqual(retention.cleanup_completed(folder, repo), "RETAINED_UNSAFE_OR_BUSY")
            unexpected.rmdir()
            with workspace_lock(folder):
                self.assertEqual(retention.cleanup_completed(folder, repo), "RETAINED_UNSAFE_OR_BUSY")
            git("worktree", "lock", str(folder / "old"))
            self.assertEqual(retention.cleanup_completed(folder, repo), "RETAINED_UNSAFE_OR_BUSY")
            git("worktree", "unlock", str(folder / "old"))
            self.assertTrue((folder / "src").exists())
            self.assertEqual(retention.cleanup_completed(folder, repo), "COMPACTED")
            for name in ("src", "old", "venv", "browsers"):
                self.assertFalse((folder / name).exists())
            self.assertEqual((folder / "evidence.json").read_text(), "keep")
            self.assertEqual(retention.cleanup_completed(folder, repo), "ALREADY_CLEAN")


class PreflightRecoveryTests(unittest.TestCase):
    @patch.object(runner, "available_port", return_value=8000)
    def test_storage_preflight_occurs_before_docker_or_runtime(self, _port):
        args = SimpleNamespace(resume=None, allow_newer_node=False, previous_commit=None,
                               previous_node_dir=None, setup_runtime=None, runtime_sha256=None, iscc=None)
        head = "a" * 40
        with patch.object(runner, "check_windows_host"), \
                patch.object(runner, "git", side_effect=[runner.FULL_BRANCH, "", head,
                    head + "\trefs/heads/" + runner.FULL_BRANCH, runner.FULL_PREVIOUS]), \
                patch.object(runner.subprocess, "run", return_value=SimpleNamespace(returncode=0)), \
                patch.object(runner, "full_storage_preflight", side_effect=ValueError("low space")), \
                patch.object(runner, "docker_linux_ready") as docker, \
                patch.object(runner, "full_runtime") as runtime:
            with self.assertRaisesRegex(ValueError, "low space"):
                runner.full_arguments(args)
            docker.assert_not_called()
            runtime.assert_not_called()

    def test_docker_timeout_then_ready(self):
        import subprocess

        with patch.object(runner.shutil, "which", return_value="docker.exe"), \
                patch.object(runner.subprocess, "check_output", side_effect=[
                    subprocess.TimeoutExpired("docker", 20), "linux"]) as call, \
                patch.object(runner.time, "sleep") as sleep:
            runner.docker_linux_ready()
            self.assertEqual(call.call_count, 2)
            sleep.assert_called_once_with(5)
            self.assertTrue(all(c.kwargs["timeout"] == 20 for c in call.call_args_list))

    def test_docker_failure_bounded_and_not_restarted(self):
        import subprocess

        with patch.object(runner.shutil, "which", return_value="docker.exe"), \
                patch.object(runner.subprocess, "check_output",
                             side_effect=subprocess.TimeoutExpired("docker", 20)) as call, \
                patch.object(runner.time, "sleep"):
            with self.assertRaisesRegex(ValueError, "not responding"):
                runner.docker_linux_ready()
            self.assertEqual(call.call_count, 3)
            self.assertTrue(all(c.args[0][:2] == ["docker", "info"] for c in call.call_args_list))

    def test_docker_wrong_engine_and_missing_cli(self):
        with patch.object(runner.shutil, "which", return_value="docker.exe"), \
                patch.object(runner.subprocess, "check_output", return_value="windows") as call:
            with self.assertRaisesRegex(ValueError, "Windows container mode"):
                runner.docker_linux_ready()
            self.assertEqual(call.call_count, 1)
        with patch.object(runner.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "CLI missing"):
                runner.docker_linux_ready()

    def test_storage_inventory_sizes_and_bounds(self):
        import qa_retention as retention

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            qa = root / "IDM-QA"
            qa.mkdir()
            (qa / "file").write_bytes(b"x" * 1024)
            observed = retention.storage_inventory(root)
            self.assertEqual(observed["IDM-QA"]["files"], 1)
            self.assertFalse(observed["IDM-QA"]["partial"])
            self.assertEqual(observed["IQ"]["files"], 0)
            self.assertTrue(retention.inventory_size(qa, seconds=0)["partial"])
            self.assertNotIn(str(root), json.dumps(observed))

    def test_legacy_compaction_requires_explicit_opt_in_and_valid_evidence(self):
        import qa_retention as retention
        import verify_local_setup_evidence as verifier

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            base = root / "IDM-QA"
            base.mkdir()
            for index in range(2):
                folder = base / f"20261219-01000{index}-000000"
                folder.mkdir()
                (folder / "venv").mkdir()
                (folder / "summary.json").write_text(json.dumps({
                    "commit": "a" * 40, "previous_commit": "b" * 40,
                    "runner_commit": "a" * 40, "workspace": str(folder), "complete": True,
                    "requested_status": "PASS", "resumed_from": None}))
            first = base / "20261219-010000-000000"
            with patch.object(verifier, "verify", side_effect=ValueError("bad evidence")) as verify:
                self.assertEqual(retention.compact_old_successes(base, root), {})
                verify.assert_not_called()
                result = retention.compact_old_successes(base, root, reclaim_legacy=True)
                self.assertEqual(result, {first.name: "RETAINED_UNVERIFIED_LEGACY"})
                verify.assert_called_once_with(first, "a" * 40, require_expanded=True)
            self.assertTrue((first / "venv").exists())

    def test_legacy_compaction_with_verified_registered_worktrees(self):
        import subprocess
        import qa_retention as retention
        import verify_local_setup_evidence as verifier

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            repo, base = root / "repo", root / "IDM-QA"
            repo.mkdir()
            base.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args],
                                               stderr=subprocess.DEVNULL, text=True).strip()

            git("init")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "--allow-empty", "-m", "previous")
            previous = git("rev-parse", "HEAD")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "--allow-empty", "-m", "current")
            commit = git("rev-parse", "HEAD")
            for index in range(2):
                folder = base / f"20261219-01000{index}-000000"
                folder.mkdir()
                for name, sha in (("src", commit), ("old", previous)):
                    git("worktree", "add", "--detach", str(folder / name), sha)
                (folder / "venv").mkdir()
                (folder / "summary.json").write_text(json.dumps({
                    "commit": commit, "previous_commit": previous, "runner_commit": commit,
                    "workspace": str(folder), "complete": True, "requested_status": "PASS",
                    "resumed_from": None}))
                (folder / "test.log").write_text("keep")
            first = base / "20261219-010000-000000"
            second = base / "20261219-010001-000000"
            with patch.object(verifier, "verify", return_value={"passed_steps": 35}):
                self.assertEqual(retention.compact_old_successes(base, repo, reclaim_legacy=True),
                                 {first.name: "COMPACTED"})
            self.assertFalse((first / "src").exists())
            self.assertFalse((first / "venv").exists())
            self.assertTrue((first / "test.log").is_file())
            self.assertTrue((second / "src").exists())

    def test_setup_failure_numeric_codes_do_not_export_message(self):
        import distribution_diagnostics as diagnosis

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            setup = root / "setup-build"
            setup.mkdir()
            (setup / "build-report.json").write_text(json.dumps({
                "commit": "a" * 40, "status": "FAIL", "stage": "extract-runtime",
                "error_type": "OSError", "errno": 28, "winerror": 112, "message": "PRIVATE"}))
            details = diagnosis.stage_details(root, "setup-build", "a" * 40)
            self.assertEqual(details["errno"], 28)
            self.assertEqual(details["winerror"], 112)
            self.assertNotIn("PRIVATE", json.dumps(details))


    def test_old_integration_logs_recover_fixed_checkpoints_and_os_codes(self):
        import distribution_diagnostics as diagnosis

        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "log"
            log.write_text("[s3] start isolated Compose services...\n"
                           "[s3] FastAPI + React HTML + storage self-test...\n"
                           "OSError: [WinError 112] secret-value\n"
                           "[s3] command failed: secret-token\n", encoding="utf-8")
            details = diagnosis.log_stage_details(log, "compose-s3")
            self.assertEqual(details, {"log_checkpoint": "storage-self-test", "winerror_codes": [112]})
            self.assertNotIn("secret", json.dumps(details))
            log.write_text("[STAGE3 MINIO] Ready at 127.0.0.1:1234\n"
                           "[STAGE3 MINIO] Running real boto3/S3 Asset HTTP acceptance.\n"
                           "OSError: [Errno 28] private-path\n")
            self.assertEqual(diagnosis.log_stage_details(log, "upstream-minio"),
                             {"log_checkpoint": "api-acceptance", "errno_codes": [28]})


class TriageTests(unittest.TestCase):
    def test_secondary_drive_failed_run_and_redaction(self):
        import qa_triage
        from qa_retention import mark_fixture
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            local = root / "IDMQ-abcdefgh"
            run = local / "IDM-QA" / "20261220-212129-069869"
            run.mkdir(parents=True)
            stage = "windows-setup-lifecycle"
            failed = ("upstream-minio", "windows-installed-providers", stage)
            target = local / "IQ" / "q01234567" / "i"
            registry = target / "registry-postgres"
            registry.mkdir(parents=True)
            mark_fixture(target.parent, run, stage)
            (registry / "pending-profile.json").write_text("PRIVATE")
            doc = {"complete": True, "requested_status": "FAIL", "workspace": str(run),
                   "runner_commit": "a" * 40, "commit": "a" * 40,
                   "windows_test_dirs": {stage: str(target)},
                   "results": {name: {"status": "FAIL"} for name in failed}}
            summary = run / "summary.json"
            summary.write_text(json.dumps(doc))
            (run / "upstream-minio.log").write_text(
                "#6 1.22 go: downloading PRIVATE\nPRIVATE unexpected EOF\nexit code: 1\n")
            (run / "windows-installed-providers.log").write_text("[INSTALLED PROVIDERS FAIL] RuntimeError\n")
            (run / "setup-lifecycle").mkdir()
            (run / "setup-lifecycle/summary.json").write_text(json.dumps({
                "commit": doc["commit"], "managed_setup_checks": {"PRIVATE": "PASS"}, "setup_step": "install"}))
            self.assertEqual(qa_triage.find_failed(root / "missing", [root]), run)
            report = qa_triage.summarize(run)
            self.assertNotIn("PRIVATE", json.dumps(report))
            rows = report["failures"]
            self.assertEqual(rows[failed[0]]["build_exit"], 1)
            self.assertEqual(rows[failed[0]]["build_progress"], "go-dependencies")
            self.assertIn("docker-transport", rows[failed[0]]["hints"])
            self.assertEqual(rows[failed[1]]["launcher_exception"], "RuntimeError")
            self.assertEqual(rows[stage]["managed_passed"], [])
            self.assertEqual(rows[stage]["retained_markers"]["postgres"], ["registry", "pending"])
            self.assertEqual(json.loads(summary.read_text()), doc)
            doc["workspace"] = "foreign"
            summary.write_text(json.dumps(doc))
            with self.assertRaises(ValueError):
                qa_triage.find_failed(root, [root])

    def test_probe_refuses_nonlocal_docker_before_info(self):
        import qa_triage
        with patch.object(qa_triage.shutil, "which", return_value="docker.exe"), \
                patch.object(qa_triage.subprocess, "check_output", side_effect=[
                    b"desktop-linux", b'[{"Endpoints":{"docker":{"Host":"tcp://foreign"}}}]']) as call:
            self.assertEqual(qa_triage.engine_probe({}), "endpoint-not-local-pipe")
            self.assertEqual(call.call_count, 2)

    def test_probe_queries_only_context_and_info(self):
        import qa_triage
        with patch.object(qa_triage.shutil, "which", return_value="docker.exe"), \
                patch.object(qa_triage.subprocess, "check_output", side_effect=[
                    b"desktop-linux", b'[{"Endpoints":{"docker":{"Host":"npipe:////./pipe/dockerDesktopLinuxEngine"}}}]',
                    b"linux", b"local-id"]) as call:
            self.assertEqual(qa_triage.engine_probe({}), "local-linux-ready")
            self.assertTrue(all("context" in c.args[0] or "info" in c.args[0] for c in call.call_args_list))


class VolumeTests(unittest.TestCase):
    def test_windows_drive_filter(self):
        import ctypes
        import qa_volume

        def query(drive, buffer, length):
            buffer.value = "substitute" if drive == "F:" else r"\Device\HarddiskVolume2"
            return 1

        def filesystem(drive, *args):
            args[-2].value = "NTFS" if drive.startswith("D") else "exFAT"
            return 1

        api = SimpleNamespace(GetDriveTypeW=lambda name: 4 if name.startswith("Z") else 3,
                              QueryDosDeviceW=query, GetVolumeInformationW=filesystem)
        with patch.object(os, "listdrives", return_value=["D:/", "E:/", "F:/", "Z:/"], create=True), \
                patch.object(ctypes, "WinDLL", return_value=api, create=True), \
                patch.object(qa_volume, "Path", PureWindowsPath):
            self.assertEqual(list(qa_volume.fixed_ntfs_roots()), [PureWindowsPath("D:/")])

    def test_select_most_free_without_touching_existing_files(self):
        import qa_volume
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            first, second = root / "one", root / "two"
            first.mkdir()
            second.mkdir()
            keep = second / "IDMQ-existing"
            keep.mkdir()
            (keep / "data").write_text("preserve")
            with patch.object(qa_volume, "disk_space", side_effect=[{"drive": 15}, {"drive": 30}]), \
                    patch.object(qa_volume, "protect_state") as protect:
                workspace = qa_volume.new_workspace([first, second])
            protect.assert_called_once_with(workspace)
            self.assertEqual(workspace.parent, second)
            self.assertTrue((workspace / "Temp").is_dir())
            self.assertEqual((keep / "data").read_text(), "preserve")
            self.assertEqual(list(first.iterdir()), [])

    def test_low_disk_without_alternative_never_allocates(self):
        import qa_volume
        with patch.object(qa_volume, "disk_space", return_value={"drive": 9.26}), \
                patch.object(tempfile, "mkdtemp") as create:
            with self.assertRaisesRegex(ValueError, "at least 12 GiB"):
                qa_volume.new_workspace([Path.cwd()])
            create.assert_not_called()

    def test_no_use_of_unprotected_volume(self):
        import qa_volume
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(qa_volume, "disk_space", return_value={"drive": 40}), \
                    patch.object(qa_volume, "protect_state", side_effect=RuntimeError("ACL failed")):
                with self.assertRaisesRegex(ValueError, "private fixed NTFS"):
                    qa_volume.new_workspace([Path(folder)])
            self.assertFalse(list(Path(folder).glob("*/Temp")))

    def test_default_and_opt_in_low_disk(self):
        import qa_retention
        import qa_volume
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder), \
                patch.object(runner, "compact_old_successes", return_value={}), \
                patch.object(qa_retention, "disk_space", return_value={"qa": 9.26}), \
                patch.object(qa_volume, "relocate", return_value={"qa": 30}) as move:
            with self.assertRaisesRegex(ValueError, "2.74 GiB"):
                runner.full_storage_preflight(SimpleNamespace())
            move.assert_not_called()
            self.assertEqual(runner.full_storage_preflight(SimpleNamespace(auto_volume=True)), {"qa": 30})
            move.assert_called_once()
            move.reset_mock()
            with patch.object(qa_retention, "disk_space", return_value={"qa": 12}):
                self.assertEqual(runner.full_storage_preflight(SimpleNamespace(auto_volume=True)), {"qa": 12})
            move.assert_not_called()

    def test_all_qa_paths_move_together_and_recheck(self):
        import qa_volume
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ), \
                patch.object(tempfile, "tempdir", tempfile.tempdir):
            root = Path(folder).resolve()
            (root / "Temp").mkdir()
            args = SimpleNamespace()
            with patch.object(qa_volume, "new_workspace", return_value=root), \
                    patch.object(qa_volume, "require_space", return_value={"qa": 50}) as check:
                self.assertEqual(qa_volume.relocate(args), {"qa": 50})
            self.assertTrue(all(path.is_relative_to(root) for path in check.call_args.args[0].values()))
            self.assertEqual(args.windows_test_root, root / "IQ")
            self.assertEqual(Path(tempfile.gettempdir()), root / "Temp")
            self.assertEqual(Path(os.environ["LOCALAPPDATA"]), root)
            for name in ("TEMP", "TMP", "TMPDIR"):
                self.assertEqual(Path(os.environ[name]), root / "Temp")


class PcLaunchTests(unittest.TestCase):
    def test_long_profile_falls_back_without_expanding_install_budget(self):
        import test_pc
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp).resolve() / "Тест ПК"
            local = home / ("X" * 50)
            budget = len(str(home / ".idm-iq/q12345678/i").encode("utf-16-le")) // 2
            with patch.object(runner, "MAX_SMOKE_ROOT_UNITS", budget):
                self.assertEqual(test_pc.fixture_root(local, home), home / ".idm-iq")
                with self.assertRaises(ValueError):
                    test_pc.fixture_root(local, local)

    def test_wrong_node_archive_preserved(self):
        import test_pc
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp)
            archive = cache / (test_pc.NODE + ".zip")
            archive.write_bytes(b"unexpected")
            with patch.object(test_pc, "urlopen") as download, self.assertRaises(ValueError):
                test_pc.node_archive(cache)
            self.assertEqual(archive.read_bytes(), b"unexpected")
            download.assert_not_called()

    def test_verified_node_cache_offline(self):
        import test_pc
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp)
            data = b"stand-in"
            with patch.object(test_pc, "NODE_SHA256", hashlib.sha256(data).hexdigest()), patch.object(
                    test_pc, "urlopen", return_value=io.BytesIO(data)) as download:
                self.assertEqual(test_pc.node_archive(cache).read_bytes(), data)
                self.assertEqual(test_pc.node_archive(cache).read_bytes(), data)
                self.assertEqual(download.call_count, 1)

    def test_pc_guard_requires_disposable_confirmation(self):
        import test_pc
        with patch.object(test_pc, "run") as run, patch.object(sys, "stderr", io.StringIO()):
            for args in (["--full"], ["--reclaim-legacy-qa"], ["--confirm-disposable"]):
                with self.assertRaises(SystemExit):
                    test_pc.main(args)
            run.assert_not_called()

    def test_project_path_scan_covers_clients_and_backend(self):
        import check_portability
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for relative in ("scripts/tool.py", "backend/tests/api.py", "frontend/tests/app.spec.ts",
                             "frontend_2/tests/test_ui.py"):
                file = root / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("/".join(("D:", "Users", "sample", "tests")))
                self.assertTrue(any(str(Path(relative)) in error for error in check_portability.audit(root)))


if __name__ == "__main__":
    unittest.main()
