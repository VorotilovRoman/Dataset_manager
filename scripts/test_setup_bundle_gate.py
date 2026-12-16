"""Portable offline payload gates; no Windows compiler or real pip invocation."""
import io
import subprocess
import tempfile
import tarfile
import unittest
from unittest.mock import patch
from pathlib import Path

from build_windows_setup import compile_preflight, extract_runtime, setup_workspace
from setup_bundle import BOOTSTRAP_FILES, digest, safe_name, verify_bundle, write_manifest


class SetupBundleTests(unittest.TestCase):
    def fixture(self, root):
        root.mkdir()
        names = ["runtime/python.exe", "release/Dataset_manager-v1.2.3.zip",
                 "release/Dataset_manager-v1.2.3.zip.sha256", "wheels/fixture.whl"]
        names += ["bootstrap/" + name for name in BOOTSTRAP_FILES]
        for name in names:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
        write_manifest(root, "Dataset_manager-v1.2.3.zip", "a" * 40)

    def test_verified_payload(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "bundle"
            self.fixture(root)
            self.assertEqual(verify_bundle(root)["commit"], "a" * 40)

    def test_tampered_runtime_and_wheel(self):
        for name in ("runtime/python.exe", "wheels/fixture.whl"):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder) / "bundle"
                self.fixture(root)
                (root / name).write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "integrity"):
                    verify_bundle(root)

    def test_unexpected_file_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "bundle"
            self.fixture(root)
            (root / "bootstrap" / "extra.py").touch()
            with self.assertRaisesRegex(ValueError, "integrity"):
                verify_bundle(root)

    def test_missing_wheel_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "bundle"
            self.fixture(root)
            (root / "wheels" / "fixture.whl").unlink()
            with self.assertRaises(ValueError):
                verify_bundle(root)

    def test_invalid_paths(self):
        for name in ("../x", "a/../x", "/x", "C:/x", "a/NUL.txt", "a/x.", "a/x ", "a\\x"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                safe_name(name)

    def archive(self, path, names):
        with tarfile.open(path, "w:gz") as tar:
            for name, kind in names:
                info = tarfile.TarInfo(name)
                if kind == "link":
                    info.type = tarfile.SYMTYPE
                    info.linkname = "../outside"
                    tar.addfile(info)
                else:
                    data = b"fixture"
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))

    def test_setup_workspace_short_and_unique(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            base = root / "IQ"
            budget = len(str(base / "s12345678").encode("utf-16-le")) // 2
            with patch("build_windows_setup.MAX_BUILD_WORK_UNITS", budget):
                first = setup_workspace(base)
                second = setup_workspace(base)
                self.assertTrue(first.is_dir())
                self.assertEqual(first.parent, base)
                self.assertNotEqual(first, second)
                long_base = base / ("x" * 80)
                with self.assertRaisesRegex(ValueError, "too long"):
                    setup_workspace(long_base)
                self.assertFalse(long_base.exists())

    def test_compile_preflight_exact_script_and_disposable_payload(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            script = work / "verified.iss"
            script.write_text("[Setup]", encoding="ascii")
            iscc = work / "ISCC.exe"

            def compiler(args, cwd):
                self.assertEqual(args[0], str(iscc))
                self.assertEqual(args[-1], str(script))
                self.assertEqual(args[2], "/DIDMVersion=candidate-test")
                probe = work / "compiler-probe"
                self.assertEqual(cwd, probe)
                self.assertEqual(args[1], "/DIDMPayload=" + str(probe / "payload"))
                self.assertEqual(args[3], "/DIDMOutput=" + str(probe / "dist"))
                self.assertTrue((probe / "payload" / "COMPILE-ONLY.txt").is_file())
                (probe / "dist" / "probe.exe").write_bytes(b"fixture")

            with patch("build_windows_setup.run", side_effect=compiler) as run:
                compile_preflight(iscc, script, work, "candidate-test")
                run.assert_called_once()
            self.assertFalse((work / "compiler-probe").exists())
            self.assertTrue(script.is_file())

    def test_compile_preflight_failure_stops_and_removes_probe(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            error = subprocess.CalledProcessError(2, ["ISCC.exe"])
            with patch("build_windows_setup.run", side_effect=error), self.assertRaises(subprocess.CalledProcessError):
                compile_preflight(work / "ISCC.exe", work / "verified.iss", work, "candidate-test")
            self.assertFalse((work / "compiler-probe").exists())

    def test_runtime_sha_checked_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "python.tar.gz"
            self.archive(archive, [("python/python.exe", "file")])
            out = root / "out"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                extract_runtime(archive, out, "0" * 64)
            self.assertFalse(out.exists())
            extract_runtime(archive, out, digest(archive))
            self.assertEqual((out / "python/python.exe").read_bytes(), b"fixture")

    def test_runtime_tar_unsafe_paths_and_links(self):
        for entries in ([("python/../outside", "file")], [("python/link", "link")],
                        [("python/python.exe", "file"), ("python/PYTHON.EXE", "file")]):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                archive = root / "python.tar.gz"
                self.archive(archive, entries)
                with self.assertRaises(ValueError):
                    extract_runtime(archive, root / "out", digest(archive))
                self.assertFalse((root / "out").exists())


if __name__ == "__main__":
    unittest.main()
