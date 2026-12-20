import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import verify_local_setup_evidence as evidence


class LocalSetupEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.commit = "a" * 40
        self.previous = "b" * 40
        version = "candidate-" + self.commit[:12]
        previous_version = "candidate-" + self.previous[:12]
        current = self.root / "zip-current" / ("Dataset_manager-" + version + ".zip")
        repeated = self.root / "zip-repeat" / current.name
        old = self.root / "zip-previous" / ("Dataset_manager-" + previous_version + ".zip")
        for path, commit, label in ((current, self.commit, version), (old, self.previous, previous_version)):
            path.parent.mkdir()
            with ZipFile(path, "w") as package:
                package.writestr("manifest.json", json.dumps({"commit": commit, "version": label}))
        repeated.parent.mkdir()
        repeated.write_bytes(current.read_bytes())
        for path in (current, repeated, old):
            self.sidecar(path)
        self.setup = self.root / "setup-build" / "dist" / ("DatasetManager-" + version + "-Setup.exe")
        self.setup.parent.mkdir(parents=True)
        self.setup.write_bytes(b"setup fixture")
        self.sidecar(self.setup)
        runtime_sha = "c" * 64
        licenses = self.setup.parent / "license-inventory.json"
        self.write(licenses, {"runtime_archive_sha256": runtime_sha, "runtime_license_files": ["LICENSE"],
                              "wheels": [{"file": "fixture.whl"}]})
        self.build = self.root / "setup-build" / "build-report.json"
        self.write(self.build, {"format": 1, "status": "PASS", "stage": "complete", "commit": self.commit,
                                "version": version, "zip_sha256": evidence.digest(current),
                                "setup": self.setup.name, "setup_sha256": evidence.digest(self.setup),
                                "runtime_archive_sha256": runtime_sha, "iscc_sha256": "d" * 64,
                                "bundle_manifest_sha256": "e" * 64, "license_inventory_sha256": evidence.digest(licenses),
                                "license_review": "NOT_REVIEWED"})
        self.main = self.root / "summary.json"
        self.write(self.main, {"commit": self.commit, "runner_commit": self.commit, "previous_commit": self.previous,
                               "complete": True, "requested_status": "PASS", "resumed_from": None,
                               "full_windows_acceptance": "NOT_RUN", "node_toolchain": {"policy": "fixture"},
                               "results": {name: {"status": "PASS", "returncode": 0, "log": name + ".log"}
                                           for name in evidence.STEPS}})
        for name in evidence.STEPS:
            (self.root / (name + ".log")).write_text("fixture")
        self.smoke = self.root / "setup-lifecycle" / "summary.json"
        self.write(self.smoke, {"status": "PASS", "commit": self.commit, "setup_sha256": evidence.digest(self.setup),
                                "zip_sha256": evidence.digest(current), "full_windows_acceptance": "NOT_RUN",
                                "checks": sorted(evidence.SETUP_CHECKS)})
        self.write(self.root / "zip-lifecycle" / "summary.json", {"status": "PASS", "commit": self.commit,
                   "previous_commit": self.previous, "checks": sorted(evidence.ZIP_CHECKS)})
        self.write(self.root / "client-e2e" / "summary.json", {"status": "PASS", "commit": self.commit,
                   "checks": {name: "PASS" for name in evidence.CLIENT_CHECKS}})

    @staticmethod
    def write(path, doc):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc), encoding="utf-8")

    @staticmethod
    def sidecar(path):
        path.with_suffix(path.suffix + ".sha256").write_text(
            f"{evidence.digest(path)}  {path.name}\n", encoding="ascii")

    def test_retry_inputs_recheck_old_payload_and_archive(self):
        import shutil
        from unittest.mock import patch
        import retry_docker_qa as retry
        import setup_bundle
        import qa_retention

        # Place the entire fixture below a disposable volume root.
        base = self.root / "IDMQ-abcdefgh"
        run = base / "IDM-QA" / "20261220-212129-069869"
        run.mkdir(parents=True)
        for name in ("zip-current", "zip-repeat", "zip-previous", "setup-build"):
            shutil.copytree(self.root / name, run / name)
        doc = evidence.read_json(self.main)
        doc.update(workspace=str(run), requested_status="FAIL")
        for stage in retry.STAGES:
            doc["results"][stage] = {"status": "FAIL"}
        self.write(run / "summary.json", doc)
        work = base / "IQ" / "sabcdefgh"
        work.mkdir(parents=True)
        qa_retention.mark_fixture(work, run, "setup-build")
        payload = work / "payload"
        current = next((run / "zip-current").glob("*.zip"))
        shutil.copytree(current.parent, payload / "release")
        for name in ["runtime/python.exe", "wheels/test.whl",
                     *("bootstrap/" + f for f in setup_bundle.BOOTSTRAP_FILES)]:
            self.write(payload / name, {})
        setup_bundle.write_manifest(payload, current.name, self.commit)
        build = evidence.read_json(self.build)
        build.update(work_directory=str(work), bundle_manifest_sha256=evidence.digest(payload / setup_bundle.MANIFEST))
        self.write(run / "setup-build/build-report.json", build)
        with patch.object(retry, "FULL_PREVIOUS", self.previous), patch.object(retry, "git", return_value=self.commit):
            self.assertEqual(retry.verify_inputs(run)[0], self.commit)
            (payload / "wheels/test.whl").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "integrity mismatch"):
                retry.verify_inputs(run)
            current.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Checksum"):
                retry.verify_inputs(run)

    def test_retry_engine_timeout_is_bounded(self):
        from unittest.mock import patch
        import retry_docker_qa as retry
        with patch.object(retry, "engine_probe", return_value="engine-os-TimeoutExpired") as probe, \
                patch.object(retry.time, "sleep") as sleep:
            with self.assertRaisesRegex(ValueError, "Docker not ready"):
                retry.check_engine({})
            self.assertEqual((probe.call_count, sleep.call_count), (3, 2))
        with patch.object(retry, "engine_probe", return_value="endpoint-not-local-pipe") as probe:
            with self.assertRaises(ValueError):
                retry.check_engine({})
            probe.assert_called_once()

    def test_retry_engine_recovers_before_attempt_three(self):
        from unittest.mock import patch
        import retry_docker_qa as retry
        with patch.object(retry, "engine_probe", side_effect=["engine-os-TimeoutExpired", "local-linux-ready"]), \
                patch.object(retry.time, "sleep") as sleep:
            retry.check_engine({})
            sleep.assert_called_once_with(5)

    def test_consistent_evidence_does_not_authorize_release(self):
        report = evidence.verify(self.root, self.commit)
        self.assertEqual(report["passed_steps"], 34)
        self.assertEqual(report["setup_sha256"], evidence.digest(self.setup))
        self.assertFalse(report["publication_authorized"])
        self.assertEqual(report["full_windows_acceptance"], "NOT_RUN")

    def test_modified_setup_even_with_new_sidecar_rejected(self):
        self.setup.write_bytes(b"modified fixture")
        self.sidecar(self.setup)
        with self.assertRaisesRegex(ValueError, "Setup build identity mismatch"):
            evidence.verify(self.root, self.commit)

    def test_wrong_source_and_incomplete_stage_set(self):
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            evidence.verify(self.root, "f" * 40)
        doc = evidence.read_json(self.main)
        del doc["results"]["windows-setup-lifecycle"]
        self.write(self.main, doc)
        with self.assertRaisesRegex(ValueError, "stage set"):
            evidence.verify(self.root, self.commit)

    def test_wrong_smoke_hash_rejected(self):
        doc = evidence.read_json(self.smoke)
        doc["setup_sha256"] = "0" * 64
        self.write(self.smoke, doc)
        with self.assertRaisesRegex(ValueError, "Setup smoke identity mismatch"):
            evidence.verify(self.root, self.commit)

    def test_missing_smoke_check_rejected(self):
        doc = evidence.read_json(self.smoke)
        doc["checks"].pop()
        self.write(self.smoke, doc)
        with self.assertRaisesRegex(ValueError, "lifecycle checks"):
            evidence.verify(self.root, self.commit)

    def test_expanded_gate_refuses_historical_evidence(self):
        with self.assertRaisesRegex(ValueError, "Expanded provider stage"):
            evidence.verify(self.root, self.commit, require_expanded=True)

    def test_expanded_gate_requires_both_modes_and_provider_checks(self):
        doc = evidence.read_json(self.main)
        name = "windows-installed-providers"
        doc["results"][name] = {"status": "PASS", "returncode": 0, "log": name + ".log"}
        self.write(self.main, doc)
        (self.root / (name + ".log")).write_text("fixture")
        smoke = evidence.read_json(self.smoke)
        smoke["component_checks"] = {"both": "PASS", "web": "PASS"}
        self.write(self.smoke, smoke)
        lifecycle_path = self.root / "zip-lifecycle" / "summary.json"
        lifecycle = evidence.read_json(lifecycle_path)
        lifecycle["web_only_recovery"] = "PASS"
        self.write(lifecycle_path, lifecycle)
        provider_path = self.root / "installed-providers" / "summary.json"
        checks = {mode: {check: "PASS" for check in
                         ("initialized", "installed-attach", "catalog-restart", "uninstall-preserves-provider")}
                  for mode in ("postgres", "s3")}
        self.write(provider_path, {"commit": self.commit, "status": "PASS", "checks": checks})
        report = evidence.verify(self.root, self.commit, require_expanded=True)
        self.assertEqual(report["passed_steps"], 35)
        self.assertEqual(report["provider_checks"], checks)
        with self.assertRaisesRegex(ValueError, "Managed provider checks incomplete"):
            evidence.verify(self.root, self.commit, require_managed=True)
        managed = {mode: {check: "PASS" for check in evidence.MANAGED_CHECKS} for mode in ("postgres", "s3")}
        self.write(provider_path, {"commit": self.commit, "status": "PASS", "checks": checks,
                                   "managed_checks": managed})
        self.assertEqual(evidence.verify(self.root, self.commit, require_managed=True)["managed_checks"], managed)
        with self.assertRaisesRegex(ValueError, "Managed Setup checks incomplete"):
            evidence.verify(self.root, self.commit, require_managed_setup=True)
        smoke["managed_setup_checks"] = {"postgres": "PASS", "s3": "PASS"}
        self.write(self.smoke, smoke)
        self.assertEqual(evidence.verify(self.root, self.commit, require_managed_setup=True)["managed_setup_checks"],
                         smoke["managed_setup_checks"])
        with self.assertRaisesRegex(ValueError, "Canonical graph checks incomplete"):
            evidence.verify(self.root, self.commit, require_canonical=True)

        def canonical_result(native=False):
            names = evidence.CANONICAL_CHECKS | evidence.CANONICAL_NATIVE if native else evidence.CANONICAL_CHECKS
            counts = {k: 2 for k in evidence.CANONICAL_COUNTS}
            return {"status": "PASS", "graph_sha256": "1" * 64, "counts": counts,
                    "checks": {k: "PASS" for k in names}}

        smoke["canonical_sqlite"] = canonical_result()
        self.write(self.smoke, smoke)
        canonical = {mode: canonical_result(True) for mode in ("postgres", "s3")}
        self.write(provider_path, {"commit": self.commit, "status": "PASS", "checks": checks,
                                   "managed_checks": managed, "canonical_checks": canonical})
        self.assertEqual(evidence.verify(self.root, self.commit, require_canonical=True)["canonical_checks"], canonical)
        with self.assertRaisesRegex(ValueError, "Offline update/rollback evidence incomplete"):
            evidence.verify(self.root, self.commit, require_offline_upgrade=True)
        verified = evidence.verify(self.root, self.commit, require_canonical=True)
        smoke["offline_upgrade"] = {"status": "PASS", "commit": self.commit,
                                    "previous_commit": verified["previous_commit"],
                                    "bundle_manifest_sha256": verified["bundle_manifest_sha256"],
                                    "zip_sha256": verified["zip_sha256"], "network_isolation": "NOT_RUN",
                                    "checks": {k: "PASS" for k in (
                                        "wrong-bundle-digest-refused", "offline-wheelhouse-update",
                                        "unconfirmed-rollback-refused", "receipt-only-rollback",
                                        "rollback-start-and-uninstall")}}
        self.write(self.smoke, smoke)
        with self.assertRaisesRegex(ValueError, "Rollback after writes evidence incomplete"):
            evidence.verify(self.root, self.commit, require_offline_upgrade=True)
        lifecycle["rollback_after_writes"] = "PASS"
        self.write(lifecycle_path, lifecycle)
        with self.assertRaisesRegex(ValueError, "privilege checks incomplete"):
            evidence.verify(self.root, self.commit, require_offline_upgrade=True)
        self.write(provider_path, {"commit": self.commit, "status": "PASS", "checks": checks,
                                   "managed_checks": managed, "canonical_checks": canonical,
                                   "privilege_checks": {"managed-postgres-restricted-role": "PASS"}})
        self.assertEqual(evidence.verify(self.root, self.commit, require_offline_upgrade=True)["offline_upgrade"],
                         smoke["offline_upgrade"])
        with self.assertRaisesRegex(ValueError, "Private DACL evidence incomplete"):
            evidence.verify(self.root, self.commit, require_recovery=True)
        smoke["private_acl_checks"] = {name: "PASS" for name in (
            "separate-state", "retained-backup", "recovered-state")}
        self.write(self.smoke, smoke)
        with self.assertRaisesRegex(ValueError, "privilege checks incomplete"):
            evidence.verify(self.root, self.commit, require_recovery=True)
        current = {"commit": self.commit, "status": "PASS", "checks": checks,
                   "managed_checks": managed, "canonical_checks": canonical,
                   "privilege_checks": {"managed-postgres-restricted-role": "PASS",
                                        "managed-silo-restricted-policy": "PASS"}}
        self.write(provider_path, current)
        with self.assertRaisesRegex(ValueError, "recovery checks incomplete"):
            evidence.verify(self.root, self.commit, require_recovery=True)
        self.write(provider_path, current | {"recovery_checks": {"postgres": "PASS", "s3": "PASS"}})
        self.assertEqual(evidence.verify(self.root, self.commit, require_recovery=True)["recovery_checks"],
                         {"postgres": "PASS", "s3": "PASS"})
        # Exercise the new handoff with the actual verifier, not a mocked report.
        import release_candidate

        doc = evidence.read_json(self.main)
        doc["node_toolchain"]["policy"] = "exact"
        self.write(self.main, doc)
        with tempfile.TemporaryDirectory() as handoff:
            candidate = Path(handoff) / "candidate"
            prepared = release_candidate.prepare(self.root, self.commit, candidate)
            manifest = release_candidate.check_candidate(candidate, self.commit, prepared["manifest_sha256"])
            self.assertEqual(manifest["passed_steps"], 35)
            self.assertEqual(manifest["artifacts"][self.setup.name], evidence.digest(self.setup))
            self.assertFalse(manifest["publication_authorized"])
        canonical["s3"]["counts"]["annotation_revisions"] = 1
        self.write(provider_path, {"commit": self.commit, "status": "PASS", "checks": checks,
                                   "managed_checks": managed, "canonical_checks": canonical})
        with self.assertRaisesRegex(ValueError, "Canonical graph checks incomplete"):
            evidence.verify(self.root, self.commit, require_canonical=True)
        managed["s3"]["container-restart-preserves-data"] = "FAIL"
        self.write(provider_path, {"commit": self.commit, "status": "PASS", "checks": checks,
                                   "managed_checks": managed})
        with self.assertRaisesRegex(ValueError, "Managed provider checks incomplete"):
            evidence.verify(self.root, self.commit, require_managed=True)
        del checks["s3"]["catalog-restart"]
        self.write(provider_path, {"commit": self.commit, "status": "PASS", "checks": checks})
        with self.assertRaisesRegex(ValueError, "provider checks incomplete"):
            evidence.verify(self.root, self.commit, require_expanded=True)
