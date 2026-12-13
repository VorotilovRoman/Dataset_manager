"""Exercise the actual publication shell block with a local GitHub CLI substitute."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUB = r"""
import os, pathlib, shutil, sys
args = sys.argv[1:]
log = pathlib.Path("calls")
previous = log.read_text() if log.exists() else ""
with log.open("a") as out:
    out.write(" ".join(args) + "\n")
case = os.environ["CASE"]
sha = os.environ["GITHUB_SHA"]
if args[:1] == ["api"]:
    if "/matching-refs/" in args[1]:
        print(int(case == "tag_exists"))
    elif args[1].endswith("/heads/master"):
        moved = case == "stale_head" or (
            case == "moved_during_draft" and "/heads/master" in previous)
        print("0" * 40 if moved else sha)
    elif "/ref/tags/" in args[1]:
        print("0" * 40 if case == "wrong_tag" else sha)
    else:
        sys.exit(91)
elif args[:2] == ["release", "download"]:
    folder = pathlib.Path(args[args.index("--dir") + 1])
    folder.mkdir()
    for item in pathlib.Path.cwd().glob("Dataset_manager-*.zip*"):
        shutil.copyfile(item, folder / item.name)
    if case == "draft_mismatch" and folder.name == "draft":
        next(folder.glob("*.zip")).write_bytes(b"changed")
    if case == "published_mismatch" and folder.name == "published":
        next(folder.glob("*.zip")).write_bytes(b"changed")
elif args[:2] == ["release", "create"]:
    assert "--draft" in args and args[args.index("--target") + 1] == sha
elif args[:2] == ["release", "edit"]:
    assert "--draft=false" in args and "release create " in previous
elif args[:2] == ["release", "view"]:
    print("https://example.invalid/releases/v1.2.3")
else:
    sys.exit(91)
"""


@unittest.skipUnless(os.name == "posix" and shutil.which("bash") and shutil.which("sha256sum"),
                     "Requires the Linux publication shell and SHA-256 utility")
class ReleaseWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = ROOT / ".github" / "workflows"
        workflow = directory / "stage1.yml.disabled"
        if not workflow.is_file():
            workflow = workflow.with_suffix("")
        if not directory.is_dir() and (ROOT / "manifest.json").is_file():
            raise unittest.SkipTest("Source distribution excludes GitHub workflows")
        text = workflow.read_text(encoding="utf-8")
        _, release = text.split("\n  release:\n", 1)
        cls.command = textwrap.dedent(release.split("        run: |\n", 1)[1])

    def test_publish_and_stop_conditions(self):
        cases = {
            "success": (True, True, True),
            "bad_version": (False, False, False),
            "bad_approval": (False, False, False),
            "bad_digest": (False, False, False),
            "bad_sidecar": (False, False, False),
            "stale_head": (False, False, False),
            "tag_exists": (False, False, False),
            "draft_mismatch": (False, True, False),
            "moved_during_draft": (False, True, False),
            "wrong_tag": (False, True, True),
            "published_mismatch": (False, True, True),
        }
        for case, (success, draft, published) in cases.items():
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                cwd = Path(folder)
                cli = cwd / "gh"
                cli.write_text(f"#!{sys.executable}\n" + STUB, encoding="utf-8")
                cli.chmod(0o700)
                filename = "Dataset_manager-v1.2.3.zip"
                archive = b"test archive"
                checksum = hashlib.sha256(archive).hexdigest()
                (cwd / filename).write_bytes(archive)
                (cwd / f"{filename}.sha256").write_text(
                    f"{'0' * 64 if case == 'bad_sidecar' else checksum}  {filename}\n")
                (cwd / "RELEASE.md").write_text("Release notes\n")
                sha = "a" * 40
                env = {
                    "PATH": folder + os.pathsep + os.defpath,
                    "CASE": case, "GITHUB_SHA": sha, "GH_REPO": "fixture/example",
                    "VERSION": "../v1.2.3" if case == "bad_version" else "v1.2.3",
                    "APPROVAL": "" if case == "bad_approval" else f"v1.2.3@{sha}",
                    "DIGEST": "0" * 64 if case == "bad_digest" else checksum,
                    "GITHUB_STEP_SUMMARY": str(cwd / "summary"),
                }
                run = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-o", "pipefail",
                                      "-c", self.command], cwd=cwd, env=env,
                                     capture_output=True, text=True, timeout=10)
                calls = (cwd / "calls").read_text() if (cwd / "calls").exists() else ""
                self.assertEqual(run.returncode == 0, success, run.stderr)
                self.assertEqual("release create " in calls, draft)
                self.assertEqual("release edit " in calls, published)
                self.assertEqual((cwd / "summary").exists(), success)
