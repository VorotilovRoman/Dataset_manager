"""Managed provider contract tests; no real Docker commands or data deletion."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import managed_provider as provider


class ManagedProviderTests(unittest.TestCase):
    def test_pinned_images_loopback_and_persistent_volume(self):
        for mode, (image, internal, mount) in provider.SPECS.items():
            args, env, profile = provider.provider_spec(mode, "a" * 32, 15432, "test-secret")
            self.assertIn(image, args)
            self.assertIn("127.0.0.1:15432:" + str(internal), args)
            self.assertIn("unless-stopped", args)
            self.assertNotIn("--rm", args)
            self.assertNotIn("test-secret", " ".join(args))
            self.assertIn("test-secret", env.values())
            self.assertEqual(profile["storage"], mode)
            self.assertTrue(any("target=" + mount in item for item in args))

    def test_refuses_invalid_identity_and_port(self):
        for port in (0, 80, 65536, True):
            with self.assertRaises(ValueError):
                provider.provider_spec("postgres", "a" * 32, port, "test")
        with self.assertRaises(ValueError):
            provider.names("postgres", "foreign")

    def test_no_docker_before_confirmation_or_existing_registry(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(provider, "local_docker") as docker:
            with self.assertRaises(ValueError):
                provider.provision(Path(tmp) / "new", "postgres", 15432)
            with self.assertRaises(ValueError):
                provider.provision(Path(tmp), "postgres", 15432, confirm=True)
            with self.assertRaises(ValueError):
                provider.manage(Path(tmp), "stop")
            docker.assert_not_called()

    def test_foreign_volume_rejected(self):
        doc = {"mode": "s3", "identity": "a" * 32}
        _, name = provider.names("s3", doc["identity"])
        for labels, options in [({}, None), ({provider.LABEL: doc["identity"]}, {"device": "/foreign"})]:
            value = {"Name": name, "Driver": "local", "Labels": labels, "Options": options}
            with patch.object(provider, "docker_call", return_value=json.dumps(value)):
                with self.assertRaisesRegex(RuntimeError, "ownership"):
                    provider.owned_volume(["docker"], doc)

    def test_foreign_container_rejected_before_mutation(self):
        doc = {"mode": "postgres", "identity": "a" * 32, "container_id": "b" * 64, "port": 15432}
        with patch.object(provider, "docker_call", return_value="foreign") as call:
            with self.assertRaisesRegex(RuntimeError, "ownership"):
                provider.owned_container(["docker"], doc)
            self.assertEqual(call.call_count, 1)
            self.assertEqual(call.call_args.args[1], "inspect")

    def test_creation_failure_retains_registry_without_destructive_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "new"
            with patch.object(provider, "local_docker", return_value=(["docker"], "local", "engine")), \
                    patch.object(provider, "protect_state"), \
                    patch.object(provider.secrets, "token_hex", return_value="a" * 32), \
                    patch.object(provider, "docker_call", side_effect=["", "", "unexpected"]) as call:
                with self.assertRaises(RuntimeError):
                    provider.provision(root, "postgres", 15432, confirm=True)
                receipt = json.loads((root / provider.RECEIPT).read_text())
                self.assertEqual(receipt["status"], "FAIL")
                self.assertTrue((root / "pending-profile.json").is_file())
                self.assertFalse((root / "profile.json").exists())
                self.assertEqual([c.args[1:3] for c in call.call_args_list],
                                 [("volume", "ls"), ("ps", "-a"), ("volume", "create")])

    def test_publish_only_after_initialization(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "new"
            name, volume = provider.names("postgres", "a" * 32)
            calls = ["", "", volume, "b" * 64]

            def initialized(registry, mode):
                self.assertEqual(mode, "postgres")
                self.assertEqual(registry, root)
                self.assertTrue((root / "pending-profile.json").is_file())
                self.assertFalse((root / "profile.json").exists())
                pending = root / "pending-profile.json"
                profile = json.loads(pending.read_text(encoding="utf-8"))
                profile.update(username="idm_runtime", password="fixture-runtime")
                pending.write_text(json.dumps(profile), encoding="utf-8")

            with patch.object(provider, "local_docker", return_value=(["docker"], "local", "engine")), \
                    patch.object(provider, "protect_state"), \
                    patch.object(provider.secrets, "token_hex", return_value="a" * 32), \
                    patch.object(provider, "docker_call", side_effect=calls), \
                    patch.object(provider, "owned_volume"), \
                    patch.object(provider, "wait_ready"), \
                    patch.object(provider, "initialize", side_effect=initialized):
                result = provider.provision(root, "postgres", 15432, confirm=True)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["phase"], "ready")
            self.assertTrue((root / "profile.json").is_file())
            self.assertFalse((root / "pending-profile.json").exists())
            self.assertTrue(name.startswith("idm-managed-"))

    def test_wrong_port_binding_refuses_container(self):
        identity = "a" * 32
        doc = {"mode": "postgres", "identity": identity, "container_id": "b" * 64, "port": 15432}
        name, volume = provider.names("postgres", identity)
        mounts = [{"Type": "volume", "Name": volume, "Destination": "/var/lib/postgresql/data", "RW": True}]
        results = [doc["container_id"], "/" + name, identity, provider.PG_IMAGE,
                   json.dumps(mounts), json.dumps({"5432/tcp": [{"HostIp": "0.0.0.0", "HostPort": "15432"}]})]
        with patch.object(provider, "docker_call", side_effect=results), patch.object(provider, "owned_volume"):
            with self.assertRaisesRegex(RuntimeError, "port binding"):
                provider.owned_container(["docker"], doc)

    def test_initialization_uses_non_migrating_private_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, _, profile = provider.provider_spec("postgres", "a" * 32, 15432, "test-secret")
            (root / "pending-profile.json").write_text(json.dumps(profile))
            with patch.object(provider, "create_state") as create, \
                    patch.object(provider.subprocess, "run") as run:
                run.return_value.returncode = 0
                provider.initialize(root, "postgres")
            self.assertEqual(create.call_args.args[1]["AUTO_MIGRATE"], "false")
            self.assertEqual(create.call_args.args[1]["S3_ALLOW_INITIALIZE"], "false")

    def test_postgres_runtime_role_rejects_wrong_identity_before_connect(self):
        with patch.object(provider, "pg_connection") as connect:
            with self.assertRaisesRegex(RuntimeError, "identity"):
                provider.verify_postgres_runtime({"storage": "postgres", "username": "idm"})
            connect.assert_not_called()

    def test_postgres_runtime_role_privileges_must_all_pass(self):
        with patch.object(provider, "pg_connection") as connect:
            cursor = connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
            profile = {"storage": "postgres", "username": "idm_runtime"}
            cursor.fetchone.return_value = (True,) * 8
            self.assertTrue(provider.verify_postgres_runtime(profile))
            cursor.fetchone.return_value = (False,) + (True,) * 7
            with self.assertRaisesRegex(RuntimeError, "too broad"):
                provider.verify_postgres_runtime(profile)

    def test_silo_policy_is_bucket_and_prefix_scoped(self):
        identity = "a" * 32
        policy = provider.s3_runtime_policy(identity)
        bucket, objects = policy["Statement"]
        self.assertEqual(set(bucket["Action"]), {"s3:ListBucket", "s3:GetBucketLocation"})
        self.assertEqual(bucket["Resource"], ["arn:aws:s3:::idm-" + identity])
        self.assertEqual(set(objects["Action"]), {"s3:GetObject", "s3:PutObject", "s3:DeleteObject"})
        self.assertEqual(objects["Resource"], [bucket["Resource"][0] + "/idm/v1/*"])
        self.assertNotIn("admin:", json.dumps(policy))

    def test_silo_admin_secret_only_via_stdin(self):
        doc = {"container_id": "b" * 64}
        with patch.object(provider, "docker_call") as call:
            provider.silo_admin(["docker"], doc, "admin", "user", "add", "idm", "runtime",
                                stdin="fixture-secret\n")
        self.assertNotIn("fixture-secret", " ".join(call.call_args.args[1:]))
        self.assertEqual(call.call_args.kwargs["stdin"], "fixture-secret\n")
        self.assertEqual(call.call_args.args[1:4], ("exec", "-i", doc["container_id"]))

    def test_silo_runtime_policy_verification_rejects_drift(self):
        doc = {"mode": "s3", "identity": "a" * 32, "port": 19000}
        profile = provider.s3_runtime_profile(doc["identity"], doc["port"], "fixture-secret")
        user = {"status": "success", "accessKey": profile["access_key"],
                "userStatus": "enabled", "policyName": "idm-runtime"}
        policy = {"status": "success", "policy": "idm-runtime",
                  "policyInfo": {"PolicyName": "idm-runtime",
                                 "Policy": provider.s3_runtime_policy(doc["identity"])}}
        def verify(u, p):
            with patch.object(provider, "owned_container", return_value="running"), \
                    patch.object(provider, "silo_admin", side_effect=[json.dumps(u), json.dumps(p)]):
                return provider.verify_s3_runtime_policy(["docker"], doc, profile)
        self.assertTrue(verify(user, policy))
        policy["policyInfo"]["Policy"]["Statement"].reverse()
        self.assertTrue(verify(user, policy))
        for extra in ({"policyName": "readwrite"}, {"memberOf": [{"name": "admin"}]},
                      {"userStatus": "disabled"}, {"accessKey": "root"}):
            with self.assertRaisesRegex(RuntimeError, "policy verification"):
                verify(user | extra, policy)
        policy["policyInfo"]["Policy"]["Statement"][0]["Action"].append("s3:*")
        with self.assertRaisesRegex(RuntimeError, "policy verification"):
            verify(user, policy)

    def test_silo_recovery_refuses_root_and_policy_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = self.recovery_fixture(root, mode="s3")
            path = root / "pending-profile.json"
            runtime = json.loads(path.read_text())
            before = (root / provider.RECEIPT).read_bytes()
            with patch.object(provider, "local_docker", return_value=(["docker"], "local", "original")), \
                    patch.object(provider, "owned_container", return_value="running"), \
                    patch.object(provider, "verify_s3_runtime_policy", side_effect=RuntimeError("policy")) as verify, \
                    patch.object(provider, "verify_recovery") as attach:
                path.write_text(json.dumps(runtime | {"access_key": "idm_" + doc["identity"]}))
                with self.assertRaisesRegex(ValueError, "runtime identity"):
                    provider.recover(root, doc["identity"], confirm=True)
                verify.assert_not_called()
                path.write_text(json.dumps(runtime))
                with self.assertRaisesRegex(RuntimeError, "policy"):
                    provider.recover(root, doc["identity"], confirm=True)
                attach.assert_not_called()
            self.assertEqual((root / provider.RECEIPT).read_bytes(), before)
            self.assertFalse((root / "profile.json").exists())

    def test_silo_publication_refuses_initialization_root_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "new"
            _, volume = provider.names("s3", "a" * 32)
            with patch.object(provider, "local_docker", return_value=(["docker"], "local", "engine")), \
                    patch.object(provider, "protect_state"), \
                    patch.object(provider.secrets, "token_hex", return_value="a" * 32), \
                    patch.object(provider, "owned_volume"), patch.object(provider, "wait_ready"), \
                    patch.object(provider, "initialize"), \
                    patch.object(provider, "docker_call", side_effect=["", "", volume, "b" * 64]):
                with self.assertRaisesRegex(RuntimeError, "Restricted SILO"):
                    provider.provision(root, "s3", 19000, confirm=True)
            self.assertFalse((root / "profile.json").exists())
            self.assertEqual(json.loads((root / provider.RECEIPT).read_text())["status"], "FAIL")

    def recovery_fixture(self, root, mode="postgres", phase="initialized", published=False):
        doc = {"format": 1, "identity": "a" * 32, "mode": mode, "port": 15432,
               "context": "local", "engine": "original", "container_id": "b" * 64,
               "phase": phase, "status": "FAIL"}
        _, _, profile = provider.provider_spec(mode, doc["identity"], doc["port"], "fixture-secret")
        if mode == "postgres":
            profile["username"] = "idm_runtime"
        else:
            profile = provider.s3_runtime_profile(doc["identity"], doc["port"], "fixture-secret")
        (root / provider.RECEIPT).write_text(json.dumps(doc), encoding="utf-8")
        (root / ("profile.json" if published else "pending-profile.json")).write_text(
            json.dumps(profile), encoding="utf-8")
        return doc

    def test_recover_pending_and_already_renamed_profiles(self):
        for published in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                doc = self.recovery_fixture(root, published=published)
                with patch.object(provider, "local_docker", return_value=(["docker"], "local", "original")), \
                        patch.object(provider, "owned_container", return_value="running"), \
                        patch.object(provider, "verify_recovery") as verify, \
                        patch.object(provider, "docker_call") as docker, \
                        patch.object(provider, "initialize") as initialize:
                    actual = provider.recover(root, doc["identity"], confirm=True)
                self.assertEqual(actual["phase"], "ready")
                self.assertEqual(actual["status"], "PASS")
                self.assertTrue((root / "profile.json").is_file())
                self.assertFalse((root / "pending-profile.json").exists())
                verify.assert_called_once()
                docker.assert_not_called()
                initialize.assert_not_called()

    def test_recovery_checks_run_inside_clean_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = self.recovery_fixture(root)
            _, _, profile, settings = provider.recovery_profile(root, doc)
            with patch.dict(os.environ, {"PGHOSTADDR": "192.0.2.10", "PGSERVICE": "other"}), \
                    patch.object(provider, "create_state"), \
                    patch.object(provider, "verify_postgres_runtime") as parent_check, \
                    patch.object(provider.subprocess, "run") as run:
                run.return_value.returncode = 0
                provider.verify_recovery(root, profile, settings)
            env = run.call_args.kwargs["env"]
            self.assertFalse(any(key.upper().startswith("PG") for key in env))
            parent_check.assert_not_called()
            self.assertIn("verify_postgres_runtime", run.call_args.args[0][2])

    def test_recovery_refuses_early_phase_and_wrong_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = self.recovery_fixture(root, phase="volume-created")
            with patch.object(provider, "local_docker") as docker:
                for identity, confirm in ((doc["identity"], False), ("c" * 32, True), (doc["identity"], True)):
                    with self.assertRaises(ValueError):
                        provider.recover(root, identity, confirm=confirm)
                docker.assert_not_called()

    def test_recovery_refuses_admin_and_failed_readonly_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = self.recovery_fixture(root)
            path = root / "pending-profile.json"
            profile = json.loads(path.read_text())
            before = (root / provider.RECEIPT).read_bytes()
            with patch.object(provider, "local_docker", return_value=(["docker"], "local", "original")), \
                    patch.object(provider, "owned_container", return_value="running"), \
                    patch.object(provider, "verify_recovery", side_effect=RuntimeError("schema missing")) as verify:
                path.write_text(json.dumps(dict(profile, username="idm")))
                with self.assertRaisesRegex(ValueError, "runtime identity"):
                    provider.recover(root, doc["identity"], confirm=True)
                verify.assert_not_called()
                path.write_text(json.dumps(profile))
                with self.assertRaisesRegex(RuntimeError, "schema missing"):
                    provider.recover(root, doc["identity"], confirm=True)
            self.assertEqual((root / provider.RECEIPT).read_bytes(), before)
            self.assertFalse((root / "profile.json").exists())

    def test_inspect_partial_registry_does_not_adopt_or_leak(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = self.recovery_fixture(root)
            _, volume = provider.names(doc["mode"], doc["identity"])
            before = (root / provider.RECEIPT).read_bytes()
            with patch.object(provider, "local_docker", return_value=(["docker"], "local", "original")), \
                    patch.object(provider, "docker_call", return_value=volume) as docker, \
                    patch.object(provider, "owned_volume"), \
                    patch.object(provider, "owned_container", return_value="running"), \
                    patch.object(provider, "verify_recovery") as verify:
                report = provider.inspect_registry(root)
            self.assertEqual(report["recovery"], "REQUIRES_READ_ONLY_VALIDATION")
            self.assertEqual(report["volume"], "OWNED")
            self.assertNotIn("fixture-secret", json.dumps(report))
            self.assertEqual((root / provider.RECEIPT).read_bytes(), before)
            self.assertEqual(docker.call_args.args[1:3], ("volume", "ls"))
            verify.assert_not_called()

    def test_inspect_foreign_engine_never_contacts_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self.recovery_fixture(root)
            with patch.object(provider, "local_docker", return_value=(["docker"], "local", "foreign")), \
                    patch.object(provider, "docker_call") as docker:
                report = provider.inspect_registry(root)
            self.assertEqual(report["engine"], "MISMATCH")
            self.assertEqual(report["recovery"], "MANUAL_REQUIRED")
            docker.assert_not_called()

    def test_no_cross_engine_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = {"format": 1, "phase": "ready", "status": "PASS", "mode": "postgres",
                   "identity": "a" * 32, "container_id": "b" * 64, "port": 15432,
                   "context": "local", "engine": "original"}
            (root / provider.RECEIPT).write_text(json.dumps(doc))
            with patch.object(provider, "local_docker", return_value=(["docker"], "local", "foreign")), \
                    patch.object(provider, "docker_call") as call:
                with self.assertRaisesRegex(RuntimeError, "identity"):
                    provider.manage(root, "stop", confirm_stop=True)
                call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
