"""Exercise history discovery and cleanup on disposable QA directories."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cleanup_qa_history as history
import qa_retention as retention


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.local = self.root / "Local"
        self.drive = self.root / "Disk"
        self.private = self.drive / "IDMQ-1234abcd"
        self.repo = self.root / "repo"
        self.repo.mkdir()

    def fixture(self, root, *, status="PASS", stage="windows-zip-lifecycle", marked=True):
        run = root / "IDM-QA/20261221-011819-459154"
        setup = stage == "setup-build"
        work = root / "IQ" / ("s12345678" if setup else "q12345678")
        evidence = run / ("setup-build" if setup else "zip-lifecycle")
        work.mkdir(parents=True)
        evidence.mkdir(parents=True)
        commit = "a" * 40
        report = dict(workspace=str(run), commit=commit, runner_commit=commit, previous_commit="b" * 40,
                      complete=True, requested_status=status, resumed_from=None,
                      artifacts={stage: str(evidence)}, windows_test_dirs={stage: str(work / "i")},
                      results={stage: {"status": "PASS"}, "windows-setup-lifecycle": {"status": "PASS"}})
        (run / "summary.json").write_text(json.dumps(report), encoding="utf-8")
        if marked:
            retention.mark_completed_workspace(run, commit)
        retention.mark_fixture(work, run, stage)
        data = json.dumps(dict(status="PASS", commit=commit, work_directory=str(work)))
        if setup:
            (work / "staging").mkdir()
            import setup_bundle as bundle
            payload = work / "payload"
            archive = "Dataset_manager-candidate-" + commit[:12] + ".zip"
            for name in ["runtime/python.exe", "release/" + archive, "release/" + archive + ".sha256",
                         "wheels/test.whl", *("bootstrap/" + f for f in bundle.BOOTSTRAP_FILES)]:
                target = payload / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(name.encode())
            bundle.write_manifest(payload, archive, commit)
            data = json.dumps(dict(status="PASS", commit=commit, work_directory=str(work),
                                   zip_sha256=bundle.digest(payload / "release" / archive),
                                   bundle_manifest_sha256=bundle.digest(payload / bundle.MANIFEST)))
            (evidence / "build-report.json").write_text(data)
        else:
            (work / "i").mkdir()
            (work / "i/summary.json").write_text(data)
            (evidence / "summary.json").write_text(data)
        return run, work

    def scan(self):
        return history.scan(self.local, [self.drive], self.repo)

    def test_scan_two_locations_and_repeat(self):
        run, work = self.fixture(self.local)
        other, setup = self.fixture(self.private, stage="setup-build")
        _, foreign = self.fixture(self.drive / "IDMQ-unrelated")
        with patch.object(history, "assert_private_acl") as acl, patch.object(retention, "verify_handoff"):
            result = self.scan()
            acl.assert_called_once_with(self.private, self.private / "IDM-QA")
            self.assertEqual(set(result), {str(run), str(other)})
            self.assertEqual(result[str(other)]["fixtures"]["setup-build"], "REMOVED")
            self.assertFalse(work.exists())
            self.assertFalse(setup.exists())
            self.assertEqual((other / "setup-build/payload/wheels/test.whl").read_bytes(), b"wheels/test.whl")
            self.assertTrue(foreign.exists())
            self.assertTrue((run / "zip-lifecycle/summary.json").exists())
            self.assertTrue((other / "setup-build/build-report.json").exists())
            self.assertFalse(any("REMOVED" in r["fixtures"].values() for r in self.scan().values()))

    def test_w06_tampering_blocks_removal(self):
        run, work = self.fixture(self.local, stage="setup-build")
        (work / "payload/runtime/python.exe").write_bytes(b"changed")
        with patch.object(retention, "verify_handoff"):
            self.scan()
        self.assertTrue((work / "payload").exists())
        self.assertFalse((run / "setup-build/payload").exists())

    def test_w06_never_overwrites_prior_payload(self):
        run, work = self.fixture(self.local, stage="setup-build")
        target = run / "setup-build/payload"
        target.mkdir()
        (target / "retain").touch()
        with patch.object(retention, "verify_handoff"):
            self.scan()
        self.assertTrue((work / "payload").exists())
        self.assertTrue((target / "retain").exists())

    def test_failed_and_untrusted_volume(self):
        _, work = self.fixture(self.local, status="FAIL")
        _, other = self.fixture(self.private)
        with patch.object(history, "assert_private_acl", side_effect=ValueError), patch.object(
                retention, "verify_handoff") as verify:
            self.scan()
            verify.assert_not_called()
        self.assertTrue(work.exists())
        self.assertTrue(other.exists())

    def test_legacy_requires_evidence_and_fixture_marker(self):
        run, work = self.fixture(self.local, marked=False)
        with patch("verify_local_setup_evidence.verify", side_effect=ValueError):
            self.assertEqual(self.scan()[str(run)]["workspace"], "RETAINED_UNVERIFIED_LEGACY")
        self.assertTrue(work.exists())
        with patch("verify_local_setup_evidence.verify") as verify:
            marker = work / retention.MARKER
            marker.unlink()
            self.scan()
            self.assertTrue(work.exists())
            retention.mark_fixture(work, run, "windows-zip-lifecycle")
            self.scan()
            verify.assert_called_with(run, "a" * 40, require_expanded=True)
            self.assertFalse(work.exists())

    def test_modified_or_extra_files_and_resume(self):
        run, work = self.fixture(self.local)
        with patch.object(retention, "verify_handoff"):
            unknown = work / "personal"
            unknown.touch()
            self.scan()
            self.assertTrue(unknown.exists())
            unknown.unlink()
            original = work / "i/summary.json"
            saved = original.read_bytes()
            original.write_text("{}")
            self.scan()
            self.assertTrue(work.exists())
            original.write_bytes(saved)
            (run / "resume-01").mkdir()
            self.scan()
            self.assertTrue(work.exists())

    def test_missing_modern_marker_never_downgrades_to_legacy(self):
        run, work = self.fixture(self.local, marked=False)
        (run.parent / ("handoff-" + run.name)).mkdir()
        with patch("verify_local_setup_evidence.verify") as verify:
            self.scan()
            verify.assert_not_called()
        self.assertTrue(work.exists())
