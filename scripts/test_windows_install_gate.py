"""Offline tests of the Windows installation boundary; no real pip or database."""
import json
import os
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

import install_windows as installer
import release_idm as release


class WindowsInstallTests(unittest.TestCase):
    def setUp(self):
        # Unit fixture installations must not leave real HKCU entries behind.
        registration = patch("installed_registration.register")
        registration.start()
        self.addCleanup(registration.stop)

    def test_install_environment_ignores_libpq_overrides(self):
        overrides = {"PGHOSTADDR": "192.0.2.10", "pgservice": "other", "PGSSLROOTCERT": "other.pem",
                     "PGOPTIONS": "-c search_path=other", "PATH": "fixture-path", "KEEP": "fixture"}
        with patch.dict(os.environ, overrides, clear=True):
            for state in (None, Path("fixture-state")):
                env = installer.clean_environment(state)
                self.assertFalse(any(key.upper().startswith("PG") for key in env))
                self.assertEqual(env["PATH"], "fixture-path")
                self.assertEqual(env["KEEP"], "fixture")
            self.assertEqual(os.environ["PGHOSTADDR"], "192.0.2.10")

    def test_storage_runtime_ignores_ambient_aws_and_proxy_but_pip_keeps_them(self):
        overrides = {"aws_ca_bundle": "other.pem", "AWS_PROFILE": "other",
                     "AWS_CONFIG_FILE": "other-config", "AWS_SHARED_CREDENTIALS_FILE": "other-credentials",
                     "AWS_DATA_PATH": "other-models", "HTTPS_PROXY": "http://proxy.invalid",
                     "http_proxy": "http://proxy.invalid", "no_proxy": "other", "KEEP": "fixture"}
        with patch.dict(os.environ, overrides, clear=True):
            download = installer.clean_environment()
            self.assertEqual(download["HTTPS_PROXY"], overrides["HTTPS_PROXY"])
            self.assertEqual({k.upper(): v for k, v in download.items()}["AWS_CA_BUNDLE"], "other.pem")
            runtime = installer.clean_environment(Path("fixture-state"))
            self.assertEqual(runtime["AWS_CONFIG_FILE"], os.devnull)
            self.assertEqual(runtime["AWS_SHARED_CREDENTIALS_FILE"], os.devnull)
            self.assertEqual(runtime["AWS_EC2_METADATA_DISABLED"], "true")
            self.assertEqual(runtime["NO_PROXY"], "127.0.0.1,localhost")
            self.assertEqual(runtime["KEEP"], "fixture")
            for key in ("AWS_CA_BUNDLE", "AWS_PROFILE", "AWS_DATA_PATH", "HTTPS_PROXY", "HTTP_PROXY"):
                self.assertNotIn(key, {k.upper() for k in runtime})
            self.assertEqual(os.environ["HTTPS_PROXY"], overrides["HTTPS_PROXY"])

    def make_package(self, root):
        archive = root / "Dataset_manager-v1.2.3.zip"
        sha = "a" * 40
        files = dict.fromkeys(release.REQUIRED | {
            "backend/app/production_web.py", "scripts/installed_smoke.py",
            "backend/idm_lifecycle.py", "backend/managed_server.py", "scripts/installed_manager.py",
            "scripts/installed_shortcuts.py", "scripts/installed_profiles.py",
            "backend/app/storage/installed_attach.py", "scripts/installed_permissions.py",
            "backend/idm_launch_ticket.py", "backend/app/local_launch.py",
            "scripts/installed_dispatch.py", "scripts/installed_maintenance.py",
            "scripts/installed_upgrade_smoke.py", "scripts/installed_sqlite_backup.py",
            "scripts/installed_uninstall.py", "scripts/installed_registration.py", "scripts/uninstall_windows.ps1",
            "scripts/installed_state.py", "scripts/installed_components.py", "scripts/managed_provider.py"
        }, b"fixture")
        manifest = {"commit": sha, "version": "v1.2.3", "schema": "0010_history_compat",
                    "files": {k: release.digest(v) for k, v in files.items()}}
        with ZipFile(archive, "w") as z:
            for name, value in {**files, "manifest.json": json.dumps(manifest).encode()}.items():
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                z.writestr(info, value)
        archive.with_suffix(".zip.sha256").write_text(
            release.digest(archive.read_bytes()) + "  " + archive.name)
        return archive, sha

    def test_install_layout_and_commands(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, sha = self.make_package(root)
            target = root / "Постоянный каталог"
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step") as step:
                installer.install(archive, target, sha)
            state = target / "state"
            version = target / "versions" / "v1.2.3"
            config = (state / ".env").read_text(encoding="utf-8")
            self.assertIn("DATABASE_URL=sqlite:///./data/idm.sqlite3", config)
            self.assertRegex(config, r"API_TOKEN=[a-f0-9]{64}")
            self.assertTrue((version / "manifest.json").is_file())
            self.assertTrue((state / "data").is_dir())
            self.assertIn("installed_dispatch.py", (target / "start.cmd").read_text())
            self.assertIn(" update", (target / "update.cmd").read_text())
            self.assertIn(" backup", (target / "backup.cmd").read_text())
            self.assertTrue((target / "uninstall.cmd").is_file())
            self.assertTrue((target / "uninstall_windows.ps1").is_file())
            self.assertIn(" desktop", (target / "start_desktop.cmd").read_text())
            self.assertIn(" stop", (target / "stop.cmd").read_text())
            self.assertIn(" both", (target / "start_both.cmd").read_text())
            self.assertIn(" shortcuts", (target / "shortcuts.cmd").read_text())
            self.assertEqual(json.loads((target / "installation.json").read_text())["commit"], sha)
            self.assertEqual(step.call_count, 5)
            self.assertEqual(step.call_args.args[1], state)
            self.assertEqual(step.call_args.args[2]["IDM_STATE_ROOT"], str(state))
            report = json.loads((target / "install-report.json").read_text())
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["commit"], sha)
            self.assertTrue(all(item["status"] == "PASS" for item in report["stages"]))
            self.assertNotIn("API_TOKEN", json.dumps(report))
            self.assertNotIn("npm", " ".join(str(call.args[0]) for call in step.call_args_list))

    def test_web_only_omits_qt_and_desktop_launchers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            archive, sha = self.make_package(root)
            target = root / "web"
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step") as step:
                installer.install(archive, target, sha, clients="web", expected_storage="sqlite")
            calls = [call.args[0] for call in step.call_args_list]
            self.assertIn("--web-only", calls[-1])
            self.assertNotIn("frontend_2", " ".join(calls[2]))
            self.assertTrue((target / "start_web.cmd").is_file())
            for name in ("start_desktop.cmd", "start_both.cmd"):
                self.assertFalse((target / name).exists())
            for name in ("installation.json", "install-report.json"):
                self.assertEqual(json.loads((target / name).read_text())["client_mode"], "web")

    def test_storage_selection_and_invalid_clients_fail_before_writes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            archive, sha = self.make_package(root)
            target = root / "installed"
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step") as step:
                for kwargs in ({"expected_storage": "postgres"}, {"expected_storage": "s3"},
                               {"expected_storage": "unknown"}, {"clients": "desktop"}):
                    with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                        installer.install(archive, target, sha, **kwargs)
                profile = root / "private.json"
                profile.write_text(json.dumps({
                    "storage": "postgres", "host": "127.0.0.1", "port": 5432,
                    "database": "fixture", "username": "fixture", "password": "fixture",
                    "sslmode": "disable",
                }))
                with self.assertRaisesRegex(ValueError, "does not match"):
                    installer.install(archive, target, sha, storage_profile=profile,
                                      expected_storage="s3", confirm_exclusive_storage=True)
                step.assert_not_called()
            self.assertFalse(target.exists())

    def test_managed_selection_rejects_mixed_or_unconfirmed_before_writes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            archive, sha = self.make_package(root)
            target = root / "installed"
            registry = root / "provider"
            base = dict(expected_storage="postgres", managed_registry=registry,
                        managed_port=15432, confirm_create_managed=True)
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step") as step:
                for extra in ({"confirm_create_managed": False}, {"managed_port": 0},
                              {"expected_storage": "sqlite"}, {"storage_profile": root / "private.json"},
                              {"confirm_exclusive_storage": True}, {"recover_from": root / "backup"},
                              {"managed_registry": target / "provider"}):
                    with self.subTest(extra=extra), self.assertRaises(ValueError):
                        installer.install(archive, target, sha, **(base | extra))
                step.assert_not_called()
            self.assertFalse(target.exists())
            self.assertFalse(registry.exists())

    def test_managed_provisions_after_dependencies_before_smoke(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            archive, sha = self.make_package(root)
            target, registry = root / "installed", root / "provider"
            calls = []

            def step(args, cwd, env):
                calls.append(args)
                if "create" in args and "--registry" in args:
                    self.assertEqual(calls[-2][1:], ["-m", "pip", "check"])
                    self.assertFalse((target / "state").exists())
                    registry.mkdir()
                    (registry / "profile.json").write_text(json.dumps({
                        "storage": "postgres", "host": "127.0.0.1", "port": 15432,
                        "database": "idm", "username": "idm", "password": "fixture",
                        "sslmode": "disable"}))
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step", side_effect=step):
                installer.install(archive, target, sha, clients="web", expected_storage="postgres",
                                  managed_registry=registry, managed_port=15432, confirm_create_managed=True)
            doc = json.loads((target / "installation.json").read_text())
            self.assertEqual(doc["managed_registry"], str(registry))
            self.assertEqual(doc["storage"], "postgres")
            self.assertIn("AUTO_MIGRATE=false", (target / "state" / ".env").read_text())
            self.assertIn("--web-only", calls[-1])
            self.assertIn("postgres", calls[-1])

    def test_managed_failure_preserves_resources_and_no_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            archive, sha = self.make_package(root)
            target, registry = root / "installed", root / "provider"

            def step(args, cwd, env):
                if "--registry" in args:
                    registry.mkdir()
                    (registry / "fixture").touch()
                    raise RuntimeError("fixture provision failure")
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step", side_effect=step):
                with self.assertRaises(RuntimeError):
                    installer.install(archive, target, sha, expected_storage="s3",
                                      managed_registry=registry, managed_port=19000, confirm_create_managed=True)
            self.assertTrue((registry / "fixture").is_file())
            self.assertFalse((target / "installation.json").exists())
            self.assertEqual(json.loads((target / "install-report.json").read_text())["status"], "FAIL")

    def test_bundled_runtime_is_permanent_and_pip_is_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, sha = self.make_package(root)
            runtime = root / "setup-temp" / "runtime"
            runtime.mkdir(parents=True)
            (runtime / "python.exe").write_bytes(b"runtime fixture")
            wheels = root / "setup-temp" / "wheels"
            wheels.mkdir()
            target = root / "installed"
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step") as step:
                installer.install(archive, target, sha, bundled_runtime=runtime, wheelhouse=wheels)
            app = target / "versions" / "v1.2.3"
            python = str(app / "python" / "python.exe")
            self.assertEqual((app / "python" / "python.exe").read_bytes(), b"runtime fixture")
            calls = [call.args[0] for call in step.call_args_list]
            self.assertEqual(len(calls), 6)
            self.assertEqual(calls[0][0], python)
            self.assertEqual(calls[1], [python, "-m", "venv", str(app / ".venv")])
            for command in calls[2:4]:
                self.assertIn("--no-index", command)
                self.assertIn("--only-binary=:all:", command)
                self.assertEqual(command[command.index("--find-links") + 1], str(wheels))
            receipt = json.loads((target / "installation.json").read_text())
            self.assertEqual(receipt["runtime"], "bundled")

    def test_incomplete_offline_runtime_refused_before_target(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, sha = self.make_package(root)
            target = root / "installed"
            with patch.object(installer, "check_platform"):
                with self.assertRaisesRegex(ValueError, "supplied together"):
                    installer.install(archive, target, sha, bundled_runtime=root)
            self.assertFalse(target.exists())

    def make_backup(self, root):
        from installed_sqlite_backup import SCHEMA, atomic_json, sha256

        backup = root / "verified-backup"
        backup.mkdir()
        db = backup / "idm.sqlite3"
        with closing(sqlite3.connect(db)) as conn:
            conn.executescript("CREATE TABLE schema_migrations(version_num TEXT);"
                               "CREATE TABLE images(id INTEGER PRIMARY KEY, payload BLOB);")
            conn.execute("INSERT INTO schema_migrations VALUES (?)", (SCHEMA,))
            conn.execute("INSERT INTO images VALUES (1, ?)", (b"fixture-image",))
            conn.commit()
        (backup / "configuration.env").write_text("API_TOKEN=old-fixture-token\n")
        atomic_json(backup / "backup.json", {"format": 1, "schema": SCHEMA,
                    "version": "v1.0.0", "commit": "b" * 40,
                    "files": {name: sha256(backup / name)
                              for name in ("idm.sqlite3", "configuration.env")}})
        return backup

    def test_reinstall_from_verified_backup_into_new_root(self):
        from installed_sqlite_backup import sha256

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, sha = self.make_package(root)
            backup = self.make_backup(root)
            before = sha256(backup / "idm.sqlite3")
            target = root / "new install"
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step") as step:
                installer.install(archive, target, sha, recover_from=backup)
            db = target / "state" / "data" / "idm.sqlite3"
            self.assertEqual(sha256(db), before)
            self.assertEqual(sha256(backup / "idm.sqlite3"), before)
            self.assertNotIn("old-fixture-token", (target / "state" / ".env").read_text())
            self.assertIn("--recover-sqlite", step.call_args.args[0])
            self.assertTrue((target / "installation.json").is_file())

    def test_corrupt_recovery_refused_before_install(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, sha = self.make_package(root)
            backup = self.make_backup(root)
            (backup / "configuration.env").write_text("changed")
            target = root / "new install"
            with patch.object(installer, "check_platform"):
                with self.assertRaisesRegex(ValueError, "integrity"):
                    installer.install(archive, target, sha, recover_from=backup)
            self.assertFalse(target.exists())

    def test_existing_target_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, sha = self.make_package(root)
            target = root / "installed"
            target.mkdir()
            marker = target / "user-data"
            marker.write_bytes(b"do not change")
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step") as step:
                with self.assertRaisesRegex(ValueError, "new installation"):
                    installer.install(archive, target, sha)
                step.assert_not_called()
            self.assertEqual(marker.read_bytes(), b"do not change")

    def test_corruption_and_wrong_commit_fail_before_target(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, sha = self.make_package(root)
            target = root / "installed"
            with patch.object(installer, "check_platform"):
                with self.assertRaisesRegex(ValueError, "commit mismatch"):
                    installer.install(archive, target, "b" * 40)
                self.assertFalse(target.exists())
                archive.write_bytes(archive.read_bytes() + b"x")
                with self.assertRaisesRegex(ValueError, "checksum"):
                    installer.install(archive, target, sha)
                self.assertFalse(target.exists())

    def test_failed_dependency_step_is_not_reported_as_installed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, sha = self.make_package(root)
            target = root / "installed"
            with patch.object(installer, "check_platform"), patch.object(
                installer, "run_step", side_effect=RuntimeError("fixture-private-secret")
            ):
                with self.assertRaises(RuntimeError):
                    installer.install(archive, target, sha)
            self.assertFalse((target / "installation.json").exists())
            self.assertTrue((target / "state" / ".env").exists())
            report = json.loads((target / "install-report.json").read_text())
            self.assertEqual(report["status"], "FAIL")
            self.assertEqual(report["stages"][-1]["name"], "create-venv")
            self.assertEqual(report["stages"][-1]["status"], "FAIL")
            self.assertEqual(report["error_type"], "RuntimeError")
            self.assertNotIn("fixture-private-secret", json.dumps(report))

    def test_separate_state_install_and_owner(self):
        from installed_state import OWNER, resolve_state

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            archive, sha = self.make_package(root)
            target, state = root / "Program", root / "Данные IDM"
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step") as step:
                installer.install(archive, target, sha, data_dir=state)
            receipt = json.loads((target / "installation.json").read_text())
            self.assertEqual(receipt["format"], 2)
            self.assertEqual(resolve_state(target, receipt), state)
            self.assertFalse((target / "state").exists())
            self.assertTrue((state / OWNER).is_file())
            self.assertEqual(step.call_args.args[1], state)
            self.assertEqual(step.call_args.args[2]["IDM_STATE_ROOT"], str(state))

    def test_separate_state_refuses_existing_or_overlapping_before_writes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            archive, sha = self.make_package(root)
            target, existing = root / "Program", root / "Data"
            existing.mkdir()
            (existing / "keep.txt").write_text("fixture")
            for state in (existing, target, target / "versions" / "foreign", root):
                with self.subTest(state=state), patch.object(installer, "check_platform"), \
                        patch.object(installer, "run_step") as step:
                    with self.assertRaises(ValueError):
                        installer.install(archive, target, sha, data_dir=state)
                    step.assert_not_called()
                    self.assertFalse(target.exists())
            self.assertEqual((existing / "keep.txt").read_text(), "fixture")

    def test_overlong_root_rejected_before_writes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            archive, sha = self.make_package(root)
            target = root / ("a" * 100)
            with patch.object(installer, "check_platform"), patch.object(installer, "run_step") as step:
                with self.assertRaisesRegex(ValueError, "Installation path too long"):
                    installer.install(archive, target, sha)
                self.assertFalse(target.exists())
                step.assert_not_called()

    def test_archive_member_path_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            archive = root / "fixture.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("a/" + ("b" * 110) + "/" + ("c" * 110), b"fixture")
            with self.assertRaisesRegex(ValueError, "Archive member exceeds"):
                installer.check_install_path(root / "IDM", "v1.2.3", archive)
            self.assertFalse((root / "IDM").exists())

    def test_unsafe_root_and_utf16_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            with self.assertRaisesRegex(ValueError, "Unsafe installation path"):
                installer.check_install_path(root / "bad%name", "v1.2.3")
            self.assertEqual(installer.path_units(Path("тест😀")), 6)
            target = root / "IDM test"
            self.assertEqual(installer.check_install_path(target, "v1.2.3"),
                             target / "versions" / "v1.2.3")
            self.assertFalse(target.exists())

    def test_unique_tokens_and_windows_path_rejection(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            installer.create_state(root / "a")
            installer.create_state(root / "b")
            self.assertNotEqual((root / "a" / ".env").read_bytes(), (root / "b" / ".env").read_bytes())
        for name in ("backend/CON.txt", "backend/NUL", "a/trailing.", "a/trailing ", "a/x?"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                release.validate(name, b"fixture")


if __name__ == "__main__":
    unittest.main()
