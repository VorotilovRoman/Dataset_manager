import json
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import release_candidate as candidate


class ReleaseCandidateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.qa = self.base / "qa"
        self.out = self.base / "candidate"
        self.review = self.base / "review.json"
        self.evidence = self.base / "evidence"
        self.evidence.mkdir()
        self.commit = "a" * 40
        self.names = candidate.artifact_names(self.commit)
        paths = (self.qa / "zip-current" / self.names[0],
                 self.qa / "setup-build" / "dist" / self.names[1],
                 self.qa / "setup-build" / "dist" / self.names[2])
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(path.name.encode())
        self.inputs = paths
        for path in paths[:2]:
            path.with_suffix(path.suffix + ".sha256").write_text(
                f"{candidate.digest(path)}  {path.name}\n", encoding="ascii")
        self.report = {
            "passed_steps": 35, "license_review": "NOT_REVIEWED", "publication_authorized": False,
            "full_windows_acceptance": "NOT_RUN", "node_toolchain": {"policy": "exact"},
            "previous_commit": "b" * 40, "previous_zip_sha256": "c" * 64,
            "runtime_archive_sha256": "d" * 64, "iscc_sha256": "e" * 64,
            "bundle_manifest_sha256": "f" * 64,
            **dict(zip(("zip_sha256", "setup_sha256", "license_inventory_sha256"),
                       map(candidate.digest, paths))),
        }
        self.verifier = patch.object(candidate, "verify", return_value=self.report).start()
        self.addCleanup(patch.stopall)

    def prepare(self):
        self.manifest_sha = candidate.prepare(self.qa, self.commit, self.out)["manifest_sha256"]
        return candidate.check_candidate(self.out, self.commit, self.manifest_sha)

    def template(self):
        candidate.review_template(self.out, self.commit, self.manifest_sha, self.review)
        return candidate.read_json(self.review)

    def complete_review(self):
        doc = self.template()
        doc["reviewer"] = "Disposable QA fixture"
        evidence = self.evidence / "protocol.txt"
        evidence.write_text("fixture evidence", encoding="utf-8")
        for item in doc["checks"].values():
            item.update(status="PASS", file=evidence.name, sha256=candidate.digest(evidence))
        self.review.write_text(json.dumps(doc), encoding="utf-8")
        return doc

    def assess(self):
        return candidate.assess(self.qa, self.out, self.commit,
                                self.manifest_sha, self.review, self.evidence)

    def test_prepare_exact_artifacts_no_raw_data(self):
        (self.qa / "private.log").write_text("not for transfer")
        manifest = self.prepare()
        self.verifier.assert_called_once_with(self.qa.resolve(), self.commit, require_recovery=True)
        self.assertEqual(set(p.name for p in self.out.iterdir()), {*self.names, candidate.MANIFEST})
        for source in self.inputs:
            self.assertEqual(source.read_bytes(), (self.out / source.name).read_bytes())
        self.assertEqual(manifest["full_windows_acceptance"], "NOT_RUN")
        self.assertFalse(manifest["publication_authorized"])

    def test_failed_local_gate_no_output(self):
        self.verifier.side_effect = ValueError("QA failed")
        with self.assertRaisesRegex(ValueError, "QA failed"):
            candidate.prepare(self.qa, self.commit, self.out)
        self.assertFalse(self.out.exists())

    def test_source_changed_no_output(self):
        self.inputs[1].write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Source artifact changed"):
            candidate.prepare(self.qa, self.commit, self.out)
        self.assertFalse(self.out.exists())

    def test_existing_or_nested_output_refused(self):
        self.out.mkdir()
        with self.assertRaisesRegex(ValueError, "new candidate"):
            candidate.prepare(self.qa, self.commit, self.out)
        with self.assertRaisesRegex(ValueError, "separate"):
            candidate.prepare(self.qa, self.commit, self.qa / "nested")

    def test_modified_exe_refused(self):
        self.prepare()
        (self.out / self.names[1]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "artifact digest mismatch"):
            candidate.check_candidate(self.out, self.commit, self.manifest_sha)

    def test_wrong_manifest_commit_extra_file_refused(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError, "manifest digest mismatch"):
            candidate.check_candidate(self.out, self.commit, "0" * 64)
        with self.assertRaises(ValueError):
            candidate.check_candidate(self.out, "b" * 40, self.manifest_sha)
        (self.out / "unexpected.txt").touch()
        with self.assertRaisesRegex(ValueError, "file set"):
            candidate.check_candidate(self.out, self.commit, self.manifest_sha)

    def test_symlink_artifact_refused(self):
        self.prepare()
        path = self.out / self.names[0]
        path.unlink()
        try:
            path.symlink_to(self.inputs[0])
        except OSError:
            self.skipTest("Symlink creation unavailable")
        with self.assertRaisesRegex(ValueError, "ordinary"):
            candidate.check_candidate(self.out, self.commit, self.manifest_sha)

    def test_template_not_pass_and_no_overwrite(self):
        self.prepare()
        doc = self.template()
        self.assertEqual(set(doc["checks"]), set(candidate.REVIEW_CHECKS))
        self.assertTrue(all(item["status"] == "NOT_RUN" for item in doc["checks"].values()))
        with self.assertRaises(FileExistsError):
            self.template()
        with self.assertRaises(ValueError):
            self.assess()

    def test_complete_review_never_authorizes_release(self):
        self.prepare()
        self.complete_review()
        result = self.assess()
        self.assertEqual(result["status"], "READY_FOR_OWNER_REVIEW")
        self.assertFalse(result["publication_authorized"])
        self.assertEqual(result["recorded_review_checks"], len(candidate.REVIEW_CHECKS))

    def test_review_is_bound_and_all_checks_required(self):
        self.prepare()
        doc = self.complete_review()
        doc["manifest_sha256"] = "0" * 64
        self.review.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, "review identity"):
            self.assess()
        doc["manifest_sha256"] = self.manifest_sha
        del doc["checks"]["license-redistribution-review"]
        self.review.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, "review incomplete"):
            self.assess()

    def test_review_failed_or_changed_evidence_refused(self):
        self.prepare()
        doc = self.complete_review()
        doc["checks"]["W02-clean-offline-install"]["status"] = "NOT_RUN"
        self.review.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, "Review not passed"):
            self.assess()
        doc["checks"]["W02-clean-offline-install"]["status"] = "PASS"
        self.review.write_text(json.dumps(doc))
        (self.evidence / "protocol.txt").write_text("replaced")
        with self.assertRaisesRegex(ValueError, "evidence mismatch"):
            self.assess()

    def test_parent_path_in_review_refused(self):
        self.prepare()
        doc = self.complete_review()
        doc["checks"]["W02-clean-offline-install"]["file"] = "../review.json"
        self.review.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, "Invalid evidence reference"):
            self.assess()

    def test_manifest_rejects_incomplete_or_invalid_build_metadata(self):
        original = self.prepare()
        path = self.out / candidate.MANIFEST
        cases = ({"format": True}, {"node_policy": "unverified"},
                 {"previous_commit": self.commit}, {"previous_zip_sha256": "broken"},
                 {"bundle_manifest_sha256": None}, {"unexpected": "field"})
        for change in cases:
            with self.subTest(change=change):
                path.write_text(json.dumps(original | change), encoding="utf-8")
                with self.assertRaises(ValueError):
                    candidate.check_candidate(self.out, self.commit, candidate.digest(path))
        del original["iscc_sha256"]
        path.write_text(json.dumps(original), encoding="utf-8")
        with self.assertRaises(ValueError):
            candidate.check_candidate(self.out, self.commit, candidate.digest(path))

    def test_redirected_artifact_directory_refused_before_verification(self):
        folder = self.qa / "zip-current"
        outside = self.base / "outside"
        folder.rename(outside)
        try:
            folder.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlink creation unavailable")
        with self.assertRaisesRegex(ValueError, "ordinary"):
            candidate.prepare(self.qa, self.commit, self.out)
        self.verifier.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_windows_device_names_are_not_evidence_files(self):
        self.prepare()
        doc = self.complete_review()
        for name in ("CON", "nul.txt", "COM1.log", "lpt9.txt", "AUX", "PRN.dat"):
            with self.subTest(name=name):
                doc["checks"]["W02-clean-offline-install"]["file"] = name
                self.review.write_text(json.dumps(doc), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Invalid evidence reference"):
                    self.assess()

    def test_windows_checker_uses_process_only_remote_signed(self):
        root = self.base / "candidate with spaces"
        command = candidate.windows_checker_command(root, self.commit, "a" * 64, require_clean_offline=True)
        self.assertEqual(command[:8], ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                                      "-ExecutionPolicy", "RemoteSigned", "-File",
                                      str(Path(candidate.__file__).with_name("verify_candidate_windows.ps1"))])
        self.assertEqual(command[command.index("-Candidate") + 1], str(root))
        self.assertEqual(command[-1], "-RequireCleanOffline")
        self.assertNotIn("Bypass", command)

    def test_prepare_handoff_preserves_candidate_and_empty_review(self):
        verifier = self.base / "trusted-verifier.ps1"
        verifier.write_text("fixture")
        handoff, result = candidate.prepare_handoff(self.qa, self.commit, verifier)
        self.assertEqual(result["status"], "CANDIDATE_PREPARED")
        self.assertFalse(result["publication_authorized"])
        self.assertEqual(result["full_windows_acceptance"], "NOT_RUN")
        manifest = candidate.check_candidate(handoff / "candidate", self.commit, result["manifest_sha256"])
        self.assertEqual(manifest["commit"], self.commit)
        self.assertEqual(candidate.read_json(handoff / "handoff.json"), result)
        review = candidate.read_json(handoff / "review.json")
        self.assertTrue(all(item["status"] == "NOT_RUN" for item in review["checks"].values()))
        self.assertEqual(candidate.digest(handoff / "verify_candidate_windows.ps1"), candidate.digest(verifier))
        with self.assertRaises(FileExistsError):
            candidate.prepare_handoff(self.qa, self.commit, verifier)

    def test_cleanup_requires_matching_handoff(self):
        from qa_retention import verify_handoff

        verifier = self.base / "trusted-verifier.ps1"
        verifier.write_text("fixture")
        handoff, _ = candidate.prepare_handoff(self.qa, self.commit, verifier)
        verify_handoff(self.qa, self.commit)
        (handoff / "candidate" / self.names[1]).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            verify_handoff(self.qa, self.commit)

    def test_prepare_handoff_requires_exact_node_before_copying_candidate(self):
        verifier = self.base / "trusted-verifier.ps1"
        verifier.write_text("fixture")
        self.report["node_toolchain"]["policy"] = "allow-newer-same-major"
        with self.assertRaisesRegex(ValueError, "Strict Node"):
            candidate.prepare_handoff(self.qa, self.commit, verifier)
        handoff = self.qa.parent / ("handoff-" + self.qa.name)
        self.assertFalse((handoff / "candidate").exists())
        self.assertFalse((handoff / "handoff.json").exists())

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell 5.1 required")
    def test_windows_checker_accepts_exact_candidate_and_refuses_tampering(self):
        self.prepare()
        def invoke(expected, success):
            command = candidate.windows_checker_command(self.out, self.commit, expected)
            result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=60)
            if success:
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(json.loads(result.stdout)["status"], "CANDIDATE_IDENTITY_PASS")
                self.assertFalse(json.loads(result.stdout)["publication_authorized"])
            else:
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("[CANDIDATE FAIL]", result.stderr, result.stdout + result.stderr)

        invoke(self.manifest_sha, True)
        invoke("0" * 64, False)
        manifest = self.out / candidate.MANIFEST
        original = manifest.read_bytes()
        for change in ({"format": True}, {"node_policy": "unverified"},
                       {"previous_commit": self.commit}, {"unexpected": "field"}):
            with self.subTest(change=change):
                data = json.loads(original) | change
                manifest.write_text(json.dumps(data), encoding="utf-8")
                invoke(candidate.digest(manifest), False)
        manifest.write_bytes(original)
        (self.out / self.names[1]).write_bytes(b"changed")
        invoke(self.manifest_sha, False)

    def test_diagnostic_node_never_ready(self):
        self.report["node_toolchain"]["policy"] = "allow-newer-same-major"
        self.prepare()
        self.complete_review()
        with self.assertRaisesRegex(ValueError, "Strict Node"):
            self.assess()

    def test_changed_qa_report_never_ready(self):
        self.prepare()
        self.complete_review()
        self.report["bundle_manifest_sha256"] = "1" * 64
        with self.assertRaisesRegex(ValueError, "no longer matches"):
            self.assess()


if __name__ == "__main__":
    unittest.main()
