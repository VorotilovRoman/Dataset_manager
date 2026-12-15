"""Portable checks for exact artifact handoff and disabled release workflow."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from test_windows_distribution import verify_setup

ROOT = Path(__file__).resolve().parents[1]


class DistributionCITests(unittest.TestCase):
    def test_setup_digest_and_sidecar(self):
        with tempfile.TemporaryDirectory() as folder:
            setup = Path(folder) / "DatasetManager-v1.2.3-Setup.exe"
            setup.write_bytes(b"fixture")
            expected = hashlib.sha256(b"fixture").hexdigest()
            sidecar = setup.with_suffix(".exe.sha256")
            sidecar.write_text(expected + "  " + setup.name + "\n", encoding="ascii")
            verify_setup(setup, expected)
            with self.assertRaisesRegex(ValueError, "digest"):
                verify_setup(setup, "0" * 64)
            sidecar.write_text(expected + "  other.exe\n")
            with self.assertRaisesRegex(ValueError, "sidecar"):
                verify_setup(setup, expected)

    def test_modified_exe_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            setup = Path(folder) / "test.exe"
            setup.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "digest"):
                verify_setup(setup, hashlib.sha256(b"original").hexdigest())

    def test_workflow_handoff_and_publication_hold(self):
        directory = ROOT / ".github" / "workflows"
        if not directory.is_dir() and (ROOT / "manifest.json").is_file():
            self.skipTest("Distribution excludes workflows")
        path = directory / "stage1.yml.disabled"
        if not path.exists():
            path = path.with_suffix("")
        text = path.read_text(encoding="utf-8")
        build = text.split("\n  windows_setup:\n", 1)[1].split("\n  windows_install:\n", 1)[0]
        install = text.split("\n  windows_install:\n", 1)[1].split("\n  required:\n", 1)[0]
        required = text.split("\n  required:\n", 1)[1].split("\n  release:\n", 1)[0]
        release = text.split("\n  release:\n", 1)[1]
        self.assertIn("needs: [package, test]", build)
        self.assertIn("inputs.commit == github.sha", build)
        self.assertIn("idm-setup-builder", build)
        self.assertIn("idm-setup-test", install)
        self.assertIn("needs.windows_setup.outputs.digest", install)
        self.assertIn("needs.package.outputs.digest", install)
        artifact = "idm-setup-${{ github.sha }}-${{ github.run_id }}-${{ github.run_attempt }}"
        self.assertIn(artifact, build)
        self.assertIn(artifact, install)
        self.assertIn('expected = "success" if os.environ["WINDOWS"] == "true" else "skipped"', required)
        self.assertLess(release.index("run: exit 1"), release.index("gh release create"))


if __name__ == "__main__":
    unittest.main()
