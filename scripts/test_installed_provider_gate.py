"""Portable provider gate configuration tests (no Docker commands executed)."""
import unittest
from unittest.mock import patch

import test_windows_installed_providers as providers


class InstalledProviderGateTests(unittest.TestCase):
    def test_port_only_loopback(self):
        self.assertEqual(providers.published_port("127.0.0.1:12345"), 12345)
        for value in ("0.0.0.0:5432", "[::]:9000", "127.0.0.1:0", "127.0.0.1:65536",
                      "127.0.0.1:1234\n0.0.0.0:1234"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                providers.published_port(value)

    def test_profiles_do_not_embed_password_in_docker_args(self):
        for mode in ("postgres", "s3"):
            args, env, profile, port = providers.provider_spec(mode, "a" * 24, "fixture-password")
            self.assertNotIn("fixture-password", " ".join(args))
            self.assertIn("fixture-password", env.values())
            self.assertEqual(profile["storage"], mode)
            self.assertIn("127.0.0.1::" + port.split("/")[0], args)
            self.assertTrue(any("@sha256:" in item for item in args))

    def test_ownership_must_be_confirmed(self):
        with patch.object(providers, "docker_call", return_value="foreign"):
            with self.assertRaisesRegex(RuntimeError, "ownership"):
                providers.owned(["docker"], "a" * 64, "fixture")
        with patch.object(providers, "docker_call") as call:
            with self.assertRaisesRegex(RuntimeError, "Invalid"):
                providers.owned(["docker"], "container-name", "fixture")
            call.assert_not_called()
