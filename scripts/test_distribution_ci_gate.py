"""Portable checks for exact artifact handoff and disabled release workflow."""
import hashlib
from io import BytesIO
from zipfile import ZipFile
import json
import os
import shutil
import subprocess
import sys
import textwrap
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
        self.assertIn("-Encoding utf8 -Append", build)

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash") and shutil.which("sha256sum"),
                         "Requires the Linux delivery shell")
    def test_master_delivery(self):
        path = ROOT / ".github/workflows/stage1.yml"
        if not path.parent.is_dir() and (ROOT / "manifest.json").is_file():
            self.skipTest("Distribution excludes workflows")
        workflow = path.read_text(encoding="utf-8")
        self.assertIn("  push:\n  pull_request:", workflow)
        job = workflow.split("\n  deliver:\n")[1].split("\n  release:")[0]
        for condition in ("needs: [required, package]", "github.event_name == 'push'",
                          "github.ref == 'refs/heads/master'", "needs.required.result == 'success'",
                          "needs.package.result == 'success'", "needs.package.outputs.digest",
                          "contents: read", "path: verified/", "if-no-files-found: error"):
            self.assertIn(condition, job)
        shell = textwrap.dedent(job.split("        run: |\n")[1].split("      - uses:")[0])
        sha = "a" * 40
        name = f"Dataset_manager-candidate-{sha[:12]}.zip"
        buffer = BytesIO()
        with ZipFile(buffer, "w") as z:
            z.writestr("RELEASE.md", b"notes")
        payload = buffer.getvalue()
        digest = hashlib.sha256(payload).hexdigest()
        for case in ("ok", "tampered", "sidecar", "different-commit", "missing-digest", "notes", "missing-notes"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as root:
                cwd = Path(root) / "package"
                cwd.mkdir()
                (cwd / name).write_bytes(b"modified" if case == "tampered" else payload)
                if case != "missing-notes":
                    (cwd / "RELEASE.md").write_bytes(b"other" if case == "notes" else b"notes")
                sidecar = "0" * 64 if case == "sidecar" else digest
                (cwd / (name + ".sha256")).write_text(f"{sidecar}  {name}\n")
                (cwd / "extra").write_text("must not be published")
                result = subprocess.run(["bash", "-c", shell], cwd=cwd, capture_output=True, timeout=10,
                                        env=os.environ | {"GITHUB_SHA": "b" * 40 if case == "different-commit" else sha,
                                                          "DIGEST": "" if case == "missing-digest" else digest})
                self.assertEqual(result.returncode == 0, case == "ok", result.stderr)
                files = {f.name for f in (Path(root) / "verified").glob("*")}
                self.assertEqual(files, {name, name + ".sha256", "RELEASE.md"} if case == "ok" else set())

    def test_required_gate_actual_python_block(self):
        workflow = ROOT / ".github" / "workflows" / "stage1.yml.disabled"
        if not workflow.parent.is_dir() and (ROOT / "manifest.json").is_file():
            self.skipTest("Distribution excludes workflows")
        if not workflow.exists():
            workflow = workflow.with_suffix("")
        source = workflow.read_text(encoding="utf-8").split("\n  required:\n", 1)[1]
        block = textwrap.dedent(source.split("          python3 - <<'PY'\n", 1)[1].split("          PY\n", 1)[0])
        for windows, fast in ((False, True), (False, False), (True, False)):
            baseline = {name: {"result": "success"} for name in
                        ("quality", "test", "postgres", "compose", "upstream", "package",
                         "install", "windows_setup", "windows_install")}
            if fast:
                for name in ("compose", "upstream"):
                    baseline[name]["result"] = "skipped"
            if not windows:
                for name in ("windows_setup", "windows_install"):
                    baseline[name]["result"] = "skipped"
            missing = json.loads(json.dumps(baseline))
            del missing["windows_install"]
            unexpected = dict(baseline, foreign_job={"result": "success"})
            cases = [(baseline, True), (missing, False), (unexpected, False)]
            for name in baseline:
                invalid = json.loads(json.dumps(baseline))
                invalid[name]["result"] = "failure"
                cases.append((invalid, False))
            if windows:
                invalid = json.loads(json.dumps(baseline))
                invalid["windows_install"]["result"] = "skipped"
                cases.append((invalid, False))
            for results, expected in cases:
                env = os.environ | {"RESULTS": json.dumps(results),
                                    "WINDOWS": str(windows).lower(), "FAST": str(fast).lower()}
                process = subprocess.run([sys.executable, "-c", block], env=env, timeout=10,
                                         capture_output=True, text=True, check=False)
                self.assertEqual(process.returncode == 0, expected, process.stderr)


if __name__ == "__main__":
    unittest.main()
