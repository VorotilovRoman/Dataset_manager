"""Real SQLite backup/receipt tests; candidate dependency and startup steps mocked."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from installed_sqlite_backup import SCHEMA, check_db, snapshot, sha256, verify_snapshot
from installed_dispatch import active_app

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from idm_lifecycle import runtime_dir  # noqa: E402
import installed_maintenance as maintenance  # noqa: E402


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.app = self.root / "versions" / "v1.0.0"
        self.candidate = self.root / "versions" / "v1.0.1"
        for app, commit in ((self.app, "a" * 40), (self.candidate, "b" * 40)):
            (app / "scripts").mkdir(parents=True)
            (app / "scripts" / "installed_dispatch.py").touch()
            migration = app / "backend" / "alembic.ini"
            migration.parent.mkdir()
            migration.write_text("fixture")
            (app / "manifest.json").write_text(json.dumps({
                "version": app.name, "commit": commit, "schema": SCHEMA,
                "files": {"backend/alembic.ini": sha256(migration)},
            }))
        self.receipt = {"format": 1, "state": "state", "storage": "sqlite",
                        "version": self.app.name, "commit": "a" * 40,
                        "launcher_version": self.app.name, "runtime": "system"}
        self.receipt_path = self.root / "installation.json"
        self.receipt_path.write_text(json.dumps(self.receipt))
        self.state = self.root / "state"
        self.runtime = runtime_dir(self.state)
        (self.state / ".env").write_text("STORAGE_MODE=sql\nDATABASE_URL=sqlite:///./data/idm.sqlite3\n")
        self.db = self.state / "data" / "idm.sqlite3"
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("CREATE TABLE schema_migrations(version_num TEXT);"
                             "CREATE TABLE images(id INTEGER PRIMARY KEY, payload BLOB);")
            db.execute("INSERT INTO schema_migrations VALUES (?)", (SCHEMA,))
            db.execute("INSERT INTO images VALUES (1, ?)", (b"image bytes",))
            db.commit()

    def rows(self, path):
        with closing(sqlite3.connect(path)) as db:
            return db.execute("SELECT * FROM images ORDER BY id").fetchall()

    def test_external_state_backup_and_update_preserve_identity(self):
        from installed_state import OWNER, owner_document

        external = self.root.parent / ("state-" + self.root.name)
        import shutil
        shutil.copytree(self.state, external)
        self.addCleanup(shutil.rmtree, external)
        self.state = external
        self.runtime = runtime_dir(external)
        self.db = external / "data" / "idm.sqlite3"
        self.receipt.update(format=2, state=str(external), state_id="c" * 32)
        self.receipt_path.write_text(json.dumps(self.receipt))
        (external / OWNER).write_text(json.dumps(owner_document(self.root, "c" * 32)))
        before = sha256(self.db)
        with patch.object(maintenance, "prepare_candidate", return_value=self.candidate_result()), \
                patch.object(maintenance, "run_step"):
            backup = maintenance.upgrade(self.app, self.state, self.runtime, self.root / "candidate.zip", "b" * 40)
        active = json.loads(self.receipt_path.read_text())
        self.assertEqual(active["state_id"], "c" * 32)
        self.assertEqual(active["state"], str(external))
        self.assertEqual(active_app(self.root), self.candidate)
        self.assertEqual(backup.parent, external / "backups")
        self.assertEqual(sha256(self.db), before)

    @unittest.skipUnless(os.name == "nt", "actual retained backup DACL gate")
    def test_backup_directories_have_exact_private_dacl(self):
        from installed_permissions import assert_private_acl

        backup = maintenance.make_backup(self.app, self.state, self.runtime)
        second = maintenance.make_backup(self.app, self.state, self.runtime)
        self.assertEqual(assert_private_acl(backup.parent, backup, backup / "configuration.env",
                                           backup / "idm.sqlite3", backup / "backup.json",
                                           second, second / "configuration.env"), 7)
        self.assertEqual(verify_snapshot(backup)["commit"], "a" * 40)

    def test_snapshot_includes_committed_wal(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA wal_autocheckpoint=0")
            db.execute("INSERT INTO images VALUES (2, ?)", (b"wal bytes",))
            db.commit()
            self.assertTrue(Path(str(self.db) + "-wal").exists())
            dest = self.root / "copy.sqlite3"
            snapshot(self.db, dest)
            self.assertEqual(self.rows(dest), [(1, b"image bytes"), (2, b"wal bytes")])
            with self.assertRaises(ValueError):
                snapshot(self.db, dest)

    def test_backup_contains_hashes_and_config(self):
        before = sha256(self.db)
        result = maintenance.make_backup(self.app, self.state, self.runtime)
        metadata = json.loads((result / "backup.json").read_text())
        self.assertEqual(metadata["files"]["idm.sqlite3"], sha256(result / "idm.sqlite3"))
        self.assertEqual(metadata["files"]["configuration.env"], sha256(result / "configuration.env"))
        self.assertEqual(self.rows(result / "idm.sqlite3"), self.rows(self.db))
        self.assertEqual(sha256(self.db), before)

    def test_verified_recovery_copy_is_separate(self):
        backup = maintenance.make_backup(self.app, self.state, self.runtime)
        before = sha256(self.db)
        dest = self.root / "recovery"
        maintenance.restore_copy(backup, dest)
        self.assertEqual(verify_snapshot(dest), verify_snapshot(backup))
        self.assertEqual(self.rows(dest / "idm.sqlite3"), self.rows(self.db))
        self.assertEqual(sha256(self.db), before)
        with self.assertRaisesRegex(RuntimeError, "must be new"):
            maintenance.restore_copy(backup, dest)

    def test_corrupted_backup_refused_before_destination(self):
        backup = maintenance.make_backup(self.app, self.state, self.runtime)
        (backup / "configuration.env").write_text("changed")
        dest = self.root / "recovery"
        with self.assertRaisesRegex(ValueError, "integrity"):
            maintenance.restore_copy(backup, dest)
        self.assertFalse(dest.exists())

    def test_backup_sidecar_refused(self):
        backup = maintenance.make_backup(self.app, self.state, self.runtime)
        (backup / "idm.sqlite3-wal").touch()
        with self.assertRaisesRegex(ValueError, "sidecar"):
            verify_snapshot(backup)

    def test_ambiguous_configuration_refused(self):
        env = self.state / ".env"
        env.write_text(env.read_text() + "database_url=sqlite:///other.db\n")
        with self.assertRaisesRegex(RuntimeError, "Ambiguous"):
            maintenance.make_backup(self.app, self.state, self.runtime)
        self.assertFalse((self.state / "backups").exists())

    def test_invalid_revision_refused(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE schema_migrations SET version_num='old'")
            db.commit()
        with self.assertRaisesRegex(ValueError, "revision"):
            check_db(self.db)

    def test_external_or_cutover_refused(self):
        (self.runtime / "storage-cutover.json").write_text("{}")
        with self.assertRaisesRegex(RuntimeError, "cutover"):
            maintenance.make_backup(self.app, self.state, self.runtime)
        self.assertFalse((self.state / "backups").exists())

    def test_migration_inventory_change_refused(self):
        maintenance.same_migrations(self.app, self.candidate)
        (self.candidate / "backend" / "alembic.ini").write_text("different")
        with self.assertRaisesRegex(RuntimeError, "manifest"):
            maintenance.same_migrations(self.app, self.candidate)

    def candidate_result(self):
        return self.candidate, dict(self.receipt, version=self.candidate.name, commit="b" * 40)

    def test_update_with_foreign_port_preserves_database_and_backup(self):
        import errno
        import update_installed
        from idm_lifecycle import bind_listener

        archive = self.root / "candidate.zip"
        archive.touch()
        before = sha256(self.db), sha256(self.state / ".env")
        calls = []

        def bind(port):
            calls.append(port)
            if port == 8000:
                raise PermissionError(errno.EACCES, "Windows exclusive listener")
            return bind_listener(0)

        with patch.object(maintenance, "bind_listener", side_effect=bind), \
                patch.object(maintenance, "prepare_candidate", return_value=self.candidate_result()), \
                patch.object(maintenance, "run_step") as trial, patch.object(update_installed, "register"):
            update_installed.apply_update(self.root, self.app, self.state, self.runtime, archive, "b" * 40)
        trial.assert_called_once()
        self.assertEqual(calls, [8000, 8001])
        self.assertEqual(active_app(self.root), self.candidate)
        self.assertEqual(before, (sha256(self.db), sha256(self.state / ".env")))
        backup, = (self.state / "backups").glob("snapshot-*")
        self.assertEqual(verify_snapshot(backup)["commit"], "a" * 40)

    def test_update_stops_before_changes_if_busy_or_ports_exhausted(self):
        import errno
        import update_installed
        from idm_lifecycle import Busy, LifecycleError, exclusive

        def attempt():
            update_installed.apply_update(self.root, self.app, self.state, self.runtime,
                                          self.root / "candidate.zip", "b" * 40)

        for name in ("installed-command.lock", "installed-backend.lock", "storage-maintenance.lock"):
            with exclusive(self.runtime / name), self.assertRaises(Busy):
                attempt()
        with patch.object(maintenance, "bind_listener", side_effect=OSError(errno.EADDRINUSE, "busy")), \
                self.assertRaisesRegex(LifecycleError, "No local port"):
            attempt()
        self.assertEqual(active_app(self.root), self.app)
        self.assertFalse((self.state / "backups").exists())

    def test_candidate_preparation_failure_leaves_state_and_no_backup(self):
        before = sha256(self.db)
        config = sha256(self.state / ".env")
        with patch.object(maintenance, "prepare_candidate", side_effect=ValueError("Installation path too long")):
            with self.assertRaisesRegex(ValueError, "Installation path too long"):
                maintenance.upgrade(self.app, self.state, self.runtime, self.root / "candidate.zip", "b" * 40)
        self.assertEqual(active_app(self.root), self.app)
        self.assertEqual(sha256(self.db), before)
        self.assertEqual(sha256(self.state / ".env"), config)
        self.assertFalse((self.state / "backups").exists())

    def test_perform_forwards_offline_bundle_identity(self):
        archive = self.root / "candidate.zip"
        archive.touch()
        bundle = self.root / "bundle"
        manifest_sha = "d" * 64
        with patch.object(maintenance, "exclusive"), patch.object(maintenance, "bind_listener"), \
                patch.object(maintenance, "upgrade", return_value=self.root) as upgrade:
            result = maintenance.perform(self.app, self.state, self.runtime, "update", archive, "b" * 40,
                                         offline_bundle=bundle, offline_bundle_sha256=manifest_sha)
        self.assertEqual(result, self.root)
        upgrade.assert_called_once_with(self.app, self.state, self.runtime, archive, "b" * 40,
                                        offline_bundle=bundle, offline_bundle_sha256=manifest_sha)

    def test_rollback_snapshot_fingerprint_includes_committed_wal_and_cleans_scratch(self):
        backup = maintenance.make_backup(self.app, self.state, self.runtime)
        self.assertEqual(maintenance.snapshot_fingerprint(self.db, self.runtime),
                         sha256(backup / "idm.sqlite3"))
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA wal_autocheckpoint=0")
            conn.execute("INSERT INTO images VALUES (2, ?)", (b"new bytes",))
            conn.commit()
            self.assertNotEqual(maintenance.snapshot_fingerprint(self.db, self.runtime),
                                sha256(backup / "idm.sqlite3"))
        self.assertFalse(list(self.runtime.glob("rollback-check-*")))

    def test_rollback_refuses_live_write(self):
        backup = maintenance.make_backup(self.app, self.state, self.runtime)
        self.receipt_path.write_text(json.dumps(self.candidate_result()[1]))
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("INSERT INTO images VALUES (2, ?)", (b"new bytes",))
            db.commit()
        before = self.rows(self.db)
        with patch.object(maintenance, "retained_version", return_value=self.app), \
                patch.object(maintenance, "run_step") as step:
            with self.assertRaisesRegex(RuntimeError, "changed"):
                maintenance.rollback(self.candidate, self.state, self.runtime, backup, "a" * 40, confirm=True)
            step.assert_not_called()
        self.assertEqual(active_app(self.root), self.candidate)
        self.assertEqual(self.rows(self.db), before)

    def test_rollback_trial_failure_and_success_preserve_live(self):
        backup = maintenance.make_backup(self.app, self.state, self.runtime)
        self.receipt_path.write_text(json.dumps(self.candidate_result()[1]))
        before = sha256(self.db)
        with patch.object(maintenance, "retained_version", return_value=self.app), \
                patch.object(maintenance, "run_step", side_effect=RuntimeError("trial")):
            with self.assertRaisesRegex(RuntimeError, "trial"):
                maintenance.rollback(self.candidate, self.state, self.runtime, backup, "a" * 40, confirm=True)
        self.assertEqual(active_app(self.root), self.candidate)
        with patch.object(maintenance, "retained_version", return_value=self.app), \
                patch.object(maintenance, "run_step"):
            recovery = maintenance.rollback(self.candidate, self.state, self.runtime, backup, "a" * 40, confirm=True)
        self.assertEqual(active_app(self.root), self.app)
        self.assertEqual(sha256(self.db), before)
        self.assertEqual(verify_snapshot(recovery)["commit"], "b" * 40)
        self.assertTrue(self.candidate.is_dir())

    def test_rollback_requires_confirmation_and_matching_snapshot(self):
        backup = maintenance.make_backup(self.app, self.state, self.runtime)
        self.receipt_path.write_text(json.dumps(self.candidate_result()[1]))
        with self.assertRaisesRegex(RuntimeError, "confirmation"):
            maintenance.rollback(self.candidate, self.state, self.runtime, backup, "a" * 40)
        with self.assertRaisesRegex(RuntimeError, "snapshot"):
            maintenance.rollback(self.candidate, self.state, self.runtime, backup, "c" * 40, confirm=True)
        self.assertEqual(active_app(self.root), self.candidate)

    def test_offline_bundle_binds_candidate_and_disables_index(self):
        bundle = self.root / "bundle"
        release = bundle / "release"
        release.mkdir(parents=True)
        archive = self.root / "candidate.zip"
        archive.write_bytes(b"candidate")
        (release / archive.name).write_bytes(archive.read_bytes())
        (bundle / "bundle-manifest.json").write_text("fixture")
        manifest_sha = sha256(bundle / "bundle-manifest.json")
        with patch("setup_bundle.verify_bundle", return_value={"archive": archive.name, "commit": "b" * 40}):
            options = maintenance.offline_wheel_args(bundle, archive, "b" * 40, manifest_sha)
            with self.assertRaisesRegex(RuntimeError, "manifest digest"):
                maintenance.offline_wheel_args(bundle, archive, "b" * 40, "c" * 64)
            self.assertEqual(options, ["--no-index", "--find-links", str(bundle / "wheels"), "--only-binary=:all:"])
            with self.assertRaisesRegex(RuntimeError, "does not match"):
                maintenance.offline_wheel_args(bundle, archive, "c" * 40, manifest_sha)
            (release / archive.name).write_bytes(b"tampered")
            with self.assertRaisesRegex(RuntimeError, "does not match"):
                maintenance.offline_wheel_args(bundle, archive, "b" * 40, manifest_sha)

    def test_candidate_path_preflight_before_extraction(self):
        with patch.object(maintenance, "archive_identity", return_value=("v1.0.2", "b" * 40)), \
                patch.object(maintenance, "check_install_path", side_effect=maintenance.InstallPathError("Installation path too long")), \
                patch.object(maintenance, "verify") as verify:
            with self.assertRaisesRegex(RuntimeError, "Installation path too long"):
                maintenance.prepare_candidate(self.app, self.root / "candidate.zip", "b" * 40, self.receipt)
            verify.assert_not_called()

    def test_failed_trial_leaves_old_receipt_and_live_db(self):
        before = sha256(self.db)
        with patch.object(maintenance, "prepare_candidate", return_value=self.candidate_result()), \
                patch.object(maintenance, "run_step", side_effect=RuntimeError("trial failed")):
            with self.assertRaisesRegex(RuntimeError, "trial failed"):
                maintenance.upgrade(self.app, self.state, self.runtime, self.root / "candidate.zip", "b" * 40)
        self.assertEqual(active_app(self.root), self.app)
        self.assertEqual(sha256(self.db), before)
        self.assertEqual(len(list((self.state / "backups").glob("*/backup.json"))), 1)

    def test_web_only_upgrade_preserves_mode_and_trials_without_qt(self):
        self.receipt["client_mode"] = "web"
        self.receipt_path.write_text(json.dumps(self.receipt))
        with patch.object(maintenance, "prepare_candidate", return_value=self.candidate_result()), \
                patch.object(maintenance, "run_step") as step:
            maintenance.upgrade(self.app, self.state, self.runtime, self.root / "candidate.zip", "b" * 40)
        self.assertIn("--web-only", step.call_args.args[0])
        self.assertEqual(json.loads(self.receipt_path.read_text())["client_mode"], "web")

    def test_successful_trial_switches_only_receipt(self):
        before = sha256(self.db)
        before_env = sha256(self.state / ".env")

        def trial(args, cwd, env):
            self.assertEqual(cwd.name, "trial-state")
            self.assertEqual(env["IDM_STATE_ROOT"], str(cwd))
            self.assertEqual(self.rows(cwd / "data" / "idm.sqlite3"), self.rows(self.db))
            with closing(sqlite3.connect(cwd / "data" / "idm.sqlite3")) as db:
                db.execute("INSERT INTO images VALUES (2, ?)", (b"trial only",))
                db.commit()

        with patch.object(maintenance, "prepare_candidate", return_value=self.candidate_result()), \
                patch.object(maintenance, "run_step", side_effect=trial):
            result = maintenance.upgrade(self.app, self.state, self.runtime, self.root / "candidate.zip", "b" * 40)
        self.assertEqual(active_app(self.root), self.candidate)
        self.assertEqual(sha256(self.db), before)
        self.assertEqual(sha256(self.state / ".env"), before_env)
        self.assertEqual(self.rows(result / "idm.sqlite3"), [(1, b"image bytes")])
        self.assertEqual(json.loads(self.receipt_path.read_text())["launcher_version"], self.app.name)

    def test_receipt_publish_failure_preserves_previous_version(self):
        before = sha256(self.db)
        original = maintenance.atomic_json

        def fail_publish(path, doc):
            if path == self.receipt_path:
                raise OSError("receipt publish failed")
            original(path, doc)

        with patch.object(maintenance, "prepare_candidate", return_value=self.candidate_result()), \
                patch.object(maintenance, "run_step"), \
                patch.object(maintenance, "atomic_json", side_effect=fail_publish):
            with self.assertRaisesRegex(OSError, "publish"):
                maintenance.upgrade(self.app, self.state, self.runtime, self.root / "candidate.zip", "b" * 40)
        self.assertEqual(active_app(self.root), self.app)
        self.assertEqual(sha256(self.db), before)


if __name__ == "__main__":
    unittest.main()
