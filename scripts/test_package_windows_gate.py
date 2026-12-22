"""Offline checks for Windows installer publication."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import build_windows_setup as setup
import package_windows as package
import reinstall_from_master as isolated
from release_idm import INPUTS


class PackageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "src"
        self.repo.mkdir()
        git = package.git
        git(self.repo, "init", "-b", "master")
        git(self.repo, "config", "user.name", "Test")
        git(self.repo, "config", "user.email", "test@example.org")
        shutil.copyfile(package.ROOT / ".gitattributes", self.repo / ".gitattributes")
        git(self.repo, "add", ".gitattributes")
        git(self.repo, "commit", "-m", "source")
        self.sha = git(self.repo, "rev-parse", "HEAD")
        dist = self.root / "setup/dist"
        dist.mkdir(parents=True)
        self.exe = dist / f"DatasetManager-candidate-{self.sha[:12]}-Setup.exe"
        self.exe.write_bytes(b"MZ fixture")
        self.inventory = dist / "license-inventory.json"
        self.inventory.write_bytes(b"{}\r\n")
        checksum = package.digest(self.exe)
        self.exe.with_suffix(".exe.sha256").write_text(f"{checksum}  {self.exe.name}\n")
        report = dict(commit=self.sha, setup=self.exe.name, status="PASS", stage="complete",
                      setup_sha256=checksum, zip_sha256=checksum, iscc_sha256=checksum,
                      license_inventory_sha256=package.digest(self.inventory),
                      runtime_archive_sha256=package.FULL_RUNTIME_SHA256)
        (self.root / "setup/build-report.json").write_text(json.dumps(report))

    def verified(self):
        return package.verify(self.root, self.sha, self.exe, self.exe)

    def test_setup_command_uses_isolated_sibling(self):
        work = self.root.resolve()
        repo = work / "src"
        budget = len(str(work / "w/s12345678").encode("utf-16-le")) // 2
        self.enterContext(patch.object(setup, "MAX_BUILD_WORK_UNITS", budget))
        with patch.object(package, "ensure_node"), patch.object(shutil, "which", return_value="npm.cmd"), \
                patch.object(subprocess, "run") as run:
            package.build(repo, work, work / "out", self.sha, "ISCC.exe", "python.tar.gz")
        command = run.call_args.args[0]
        self.assertEqual(command[1], "scripts/build_windows_setup.py")
        base = command[command.index("--work-root") + 1]
        with patch.object(setup, "ROOT", repo):
            with self.assertRaisesRegex(ValueError, "outside"):
                setup.setup_workspace(work)
            scratch = setup.setup_workspace(base)
        self.assertEqual(scratch.parent.parent, work)
        self.assertTrue(scratch.is_dir())

    def test_changed_setup(self):
        self.exe.write_bytes(b"MZ changed")
        with self.assertRaisesRegex(ValueError, "report mismatch"):
            self.verified()

    def test_wrong_sidecar(self):
        self.exe.with_suffix(".exe.sha256").write_text("wrong")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.verified()

    @unittest.skipUnless(shutil.which("git-lfs"), "requires Git LFS")
    def test_isolated_reinstall_preserves_failed_pull(self):
        git = package.git
        remote = self.root / "origin.git"
        git(self.root, "init", "--bare", "-b", "master", str(remote))
        scripts = self.repo / "scripts"
        scripts.mkdir()
        runner = scripts / "reinstall_windows.py"
        marker = self.root / "invoked"
        runner.write_text("from pathlib import Path\nimport sys\n"
                          "if len(sys.argv) == 1: sys.exit(2)\n"
                          f"Path({str(marker)!r}).write_text(sys.argv[1])\n", encoding="utf-8")
        (scripts / "open_installed.py").write_text("from pathlib import Path\nimport sys\n"
                                                  f"Path({str(marker)!r}).write_text(' '.join(sys.argv[1:]))\n")
        git(self.repo, "add", "scripts")
        git(self.repo, "commit", "-m", "runner")
        git(self.repo, "push", str(remote), "master")
        # HEAD advanced while the index and working files still refer to the old checkout.
        git(self.repo, "read-tree", self.sha)
        runner.write_text("local untracked work", encoding="utf-8")
        (self.repo / ".gitattributes").write_text("local edit", encoding="utf-8")
        before = git(self.repo, "status", "--porcelain")
        with patch.object(isolated, "ORIGIN", str(remote)), patch.object(Path, "home", return_value=self.root), \
                patch.object(Path, "cwd", return_value=self.repo):
            isolated.reinstall(True)
            self.assertEqual(marker.read_text(), "--push")
            isolated.reinstall(check=self.sha)
            self.assertEqual(marker.read_text(), "--check")
            isolated.reinstall(update=True)
            self.assertEqual(marker.read_text(), "web --update")
            isolated.reinstall(desktop=True)
            self.assertEqual(marker.read_text(), "desktop --update")
            self.assertEqual(git(self.repo, "status", "--porcelain"), before)
            self.assertEqual(runner.read_text(), "local untracked work")
            self.assertEqual((self.repo / ".gitattributes").read_text(), "local edit")
            self.assertFalse(list((self.root / ".idm-iq").iterdir()))
            with self.assertRaises(subprocess.CalledProcessError):
                isolated.reinstall(False)
            self.assertFalse(list((self.root / ".idm-iq").iterdir()))

    def test_lfs_round_trip(self):
        self.assertNotIn("installers", INPUTS)
        git = package.git
        remote = self.root / "remote.git"
        git(self.root, "init", "--bare", "-b", "master", str(remote))
        git(self.repo, "remote", "add", "origin", str(remote))
        package.publish(self.repo, str(remote), *self.verified())
        self.assertEqual(git(remote, "rev-parse", "master^"), self.sha)
        path = package.DEST + "/Setup.exe"
        self.assertIn("oid sha256:" + package.digest(self.exe), git(remote, "show", "master:" + path))
        checkout = self.root / "checkout"
        template = self.root / "template"
        hook = template / "hooks/post-checkout"
        hook.parent.mkdir(parents=True)
        hook.write_bytes(b"#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        config = self.root / "gitconfig"
        git(self.root, "config", "--file", str(config), "filter.lfs.process", "git-lfs filter-process")
        with patch.dict(os.environ, GIT_TEMPLATE_DIR=str(template), GIT_CONFIG_GLOBAL=str(config)):
            package.clone_sources(remote, checkout, "master", cwd=self.root)
        self.assertEqual(git(checkout, "status", "--porcelain"), "")
        self.assertEqual((checkout / path).read_text().strip(), git(remote, "show", "master:" + path))
        # Repeat publication from a checkout containing only the previous pointer.
        git(checkout, "config", "user.name", "Test")
        git(checkout, "config", "user.email", "test@example.org")
        _, inventory, hashes = self.verified()
        self.exe.write_bytes(b"MZ second fixture")
        hashes.update(commit=git(checkout, "rev-parse", "HEAD"), setup_sha256=package.digest(self.exe))
        package.publish(checkout, str(remote), self.exe, inventory, hashes)
        checkout = self.root / "download"
        package.clone_sources(remote, checkout, "master", cwd=self.root)
        git(checkout, "lfs", "install", "--local")
        git(checkout, "lfs", "pull")
        self.assertEqual((checkout / path).read_bytes(), self.exe.read_bytes())
        self.assertEqual((checkout / package.DEST / self.inventory.name).read_bytes(), self.inventory.read_bytes())
