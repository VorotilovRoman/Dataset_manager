"""Offline failure cases for CI evidence and the distribution boundary."""
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import ci_checks
import release_idm as release


class ReportTests(unittest.TestCase):
    def test_release_notes_identify_source_and_point_to_packaged_guides(self):
        sha = "a" * 40
        version = "candidate-" + sha[:12]
        text = release.release_notes(version, sha).decode("utf-8")
        self.assertIn(version, text)
        self.assertIn(sha, text)
        for path in ("docs/distribution.md", "docs/README.md", "docs/extended/mvp_candidate.md"):
            self.assertIn(f"({path})", text)
            self.assertTrue((release.ROOT / path).is_file())
        self.assertNotIn("Recent commits", text)
        self.assertNotIn("DEVELOPMENT.log", text)

    def test_missing_skipped_and_failed_required_case(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.xml"
            for node in ('<skipped message="offline"/>', "<failure/>", "<error/>"):
                path.write_text(f'<testsuite><testcase name="test_postgres_x">{node}</testcase></testsuite>')
                with self.assertRaises(RuntimeError):
                    ci_checks.check_report(path, ["test_postgres_x"], "offline")
            path.write_text('<testsuite><testcase name="different"/></testsuite>')
            with self.assertRaises(RuntimeError):
                ci_checks.check_report(path, ["required"])
            ci_checks.check_report(path, ["different"])

    def test_skip_allowlist(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.xml"
            path.write_text('<testsuite><testcase name="ok"/><testcase name="test_postgres_stage6_h">'
                            '<skipped message="full gate"/></testcase></testsuite>')
            ci_checks.check_report(path, ["ok"], "postgres")
            with self.assertRaises(RuntimeError):
                ci_checks.check_report(path, ["ok"], "strict")

    def test_private_files_and_unsafe_paths(self):
        for name in ("../local", "/tmp/x", "/".join(("C:", "Users", "x")), "a\\b", "a/.env",
                     "data/backup", "config/storage-profiles.local.json", "db.sqlite3", "x.pem"):
            with self.assertRaises(ValueError):
                release.validate(name, b"")
        with self.assertRaises(ValueError):
            release.validate("valid.txt", b"ghp_" + b"a" * 36)

    def test_version(self):
        self.assertEqual(release.version_name("v1.2.3"), "v1.2.3")
        for value in ("", "latest", "v1.2.3/other", "v01.0.0", "v1.2.3\n"):
            with self.assertRaises(ValueError):
                release.version_name(value)

    def test_checksum_identity_and_manifest_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            out = root / "unpacked"
            archive = root / "Dataset_manager-v1.2.3.zip"
            sha = "a" * 40
            files = dict.fromkeys(release.REQUIRED, b"original")
            (root / "RELEASE.md").write_bytes(files["RELEASE.md"])
            manifest = {"commit": sha, "version": "v1.2.3", "schema": "0010_history_compat",
                        "files": {k: release.digest(v) for k, v in files.items()}}

            def write():
                with ZipFile(archive, "w") as z:
                    for name, value in {**files, "manifest.json": json.dumps(manifest).encode()}.items():
                        info = ZipInfo(name)
                        info.create_system = 3
                        info.external_attr = 0o100644 << 16
                        z.writestr(info, value)
                archive.with_suffix(".zip.sha256").write_text(release.digest(archive.read_bytes())
                                                             + "  " + archive.name)

            write()
            with self.assertRaisesRegex(ValueError, "Manifest"):
                release.verify(archive, "b" * 40, out)
            archive.write_bytes(archive.read_bytes() + b"x")
            with self.assertRaisesRegex(ValueError, "Checksum"):
                release.verify(archive, sha, out)
            files["openapi.json"] = b"tampered"
            write()
            with self.assertRaisesRegex(ValueError, "File mismatch"):
                release.verify(archive, sha, out)
            self.assertFalse(out.exists())
            files["openapi.json"] = b"original"
            write()
            release.verify(archive, sha, out)
            self.assertTrue((out / "manifest.json").is_file())
