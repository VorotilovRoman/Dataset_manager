"""Build a Windows candidate from master and optionally push it via Git LFS."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from build_checkout import clone_sources
from build_windows_setup import validate_setup_root
from run_local_distribution import (
    FULL_RUNTIME_SHA256, check_windows_host, checked_sha, digest, full_iscc, full_runtime, git,
)
from test_pc import ensure_node

ROOT = Path(__file__).resolve().parents[1]
DEST = "installers/windows"
REF = "refs/heads/master"


def source(push):
    if git(ROOT, "branch", "--show-current") != "master" or git(ROOT, "status", "--porcelain"):
        raise ValueError("Expected a clean master checkout")
    sha = checked_sha(git(ROOT, "rev-parse", "HEAD"))
    if not push:
        return sha, None
    git(ROOT, "lfs", "version")
    url = git(ROOT, "remote", "get-url", "--push", "origin")
    if not re.fullmatch(r"(?:https://github\.com/|(?:ssh://git@github\.com/|git@github\.com:))"
                        r"VorotilovRoman/Dataset_manager(?:\.git)?/?", url, re.I):
        raise ValueError("Unexpected origin push URL")
    if git(ROOT, "ls-remote", url, REF).split() != [sha, REF]:
        raise ValueError("Remote master differs. Update master and rebuild.")
    return sha, url


def build_archive(repo, work, out, sha, py):
    def run(*args):
        subprocess.run(args, cwd=repo, check=True)

    ensure_node(work)
    npm = shutil.which("npm.cmd")
    if not npm:
        raise ValueError("npm.cmd missing")
    run(npm, "--prefix", "frontend", "ci", "--no-audit", "--no-fund")
    run(npm, "--prefix", "frontend", "run", "build")
    run(py, "scripts/release_idm.py", "build", out / "zip")
    return out / "zip" / f"Dataset_manager-candidate-{sha[:12]}.zip"


def build(repo, work, out, sha, compiler, runtime):
    def run(*args):
        subprocess.run(args, cwd=repo, check=True)

    setup_root = (work / "w").resolve()
    validate_setup_root(setup_root, repo.resolve())
    py = work / "v/Scripts/python.exe"
    run(sys.executable, "-m", "venv", work / "v")
    pip = (py, "-m", "pip", "--isolated")
    run(*pip, "install", "pip==26.3.1")
    run(*pip, "install", "-r", "backend/requirements-dev.txt", "-r", "frontend_2/requirements.txt")
    run(*pip, "check")
    archive = build_archive(repo, work, out, sha, py)
    run(py, "scripts/build_windows_setup.py", "--archive", archive, "--commit", sha,
        "--out", out / "setup", "--work-root", setup_root, "--iscc", compiler,
        "--runtime", runtime, "--runtime-sha256", FULL_RUNTIME_SHA256)
    return archive


def verify(out, sha, archive, compiler):
    report = json.loads((out / "setup/build-report.json").read_text(encoding="utf-8"))
    dist = out / "setup/dist"
    exe = dist / f"DatasetManager-candidate-{sha[:12]}-Setup.exe"
    inventory = dist / "license-inventory.json"
    hashes = dict(commit=sha, setup_sha256=digest(exe), zip_sha256=digest(archive),
                  license_inventory_sha256=digest(inventory), iscc_sha256=digest(compiler),
                  runtime_archive_sha256=FULL_RUNTIME_SHA256)
    expected = dict(hashes, status="PASS", stage="complete", setup=exe.name)
    if any(report.get(k) != v for k, v in expected.items()):
        raise ValueError("Setup build report mismatch")
    with exe.open("rb") as stream:
        if stream.read(2) != b"MZ":
            raise ValueError("Invalid Setup executable")
    if exe.with_suffix(".exe.sha256").read_text().split() != [hashes["setup_sha256"], exe.name]:
        raise ValueError("Setup checksum mismatch")
    return exe, inventory, hashes


def publish(repo, url, exe, inventory, hashes):
    if git(repo, "rev-parse", "HEAD") != hashes["commit"] or git(repo, "status", "--porcelain"):
        raise ValueError("Build checkout changed")
    git(repo, "remote", "set-url", "origin", url)
    git(repo, "lfs", "install", "--local")
    target = repo / DEST
    target.mkdir(parents=True, exist_ok=True)
    checksum = hashes["setup_sha256"]
    shutil.copyfile(exe, target / "Setup.exe")
    shutil.copyfile(inventory, target / inventory.name)
    if digest(target / inventory.name) != hashes["license_inventory_sha256"]:
        raise ValueError("License inventory changed")
    (target / "Setup.exe.sha256").write_text(f"{checksum}  Setup.exe\n", encoding="ascii", newline="\n")
    (target / "source.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="ascii", newline="\n")
    paths = [f"{DEST}/{name}" for name in ("Setup.exe", "Setup.exe.sha256", inventory.name, "source.json")]
    subprocess.run(["git", "add", "--", *paths], cwd=repo, check=True)
    pointer = git(repo, "show", ":" + paths[0]).splitlines()
    if pointer != ["version https://git-lfs.github.com/spec/v1", f"oid sha256:{checksum}",
                   f"size {exe.stat().st_size}"]:
        raise ValueError("Invalid Git LFS pointer")
    git(repo, "commit", "-m", f"Windows Setup for {hashes['commit'][:12]} [skip ci]")
    subprocess.run(["git", "push", "origin", "HEAD:" + REF], cwd=repo, check=True)
    head = git(repo, "rev-parse", "HEAD")
    if git(repo, "ls-remote", "origin", REF).split() != [head, REF]:
        raise RuntimeError("Cannot confirm remote master")
    print("Pushed", head)


def package(push=False):
    check_windows_host()
    sha, url = source(push)
    compiler = full_iscc()
    local = Path(os.environ["LOCALAPPDATA"])
    runtime = full_runtime(local / "IDM-Tools", Path.home() / "Downloads")
    builds = local / "IDM-Builds"
    builds.mkdir(exist_ok=True)
    base = Path.home() / ".idm-iq"
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base, prefix="b") as folder:
        work = Path(folder)
        repo = work / "src"
        clone_sources(ROOT, repo, "master", cwd=ROOT)
        if git(repo, "rev-parse", "HEAD") != sha:
            raise ValueError("Source changed during clone")
        if url:
            for key in ("user.name", "user.email"):
                git(repo, "config", "--local", key, git(ROOT, "config", "--get", key))
        out = Path(tempfile.mkdtemp(prefix=sha[:12] + "-", dir=builds))
        print("Build output:", out, flush=True)
        archive = build(repo, work, out, sha, compiler, runtime)
        files = verify(out, sha, archive, compiler)
        print("Verified:", files[0], flush=True)
        if url:
            if source(True) != (sha, url):
                raise ValueError("Source changed during build")
            publish(repo, url, *files)
        return archive, files[0], files[2]["setup_sha256"], sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--push", action="store_true", help="Commit Setup and push to origin/master")
    args = parser.parse_args()
    package(args.push)


if __name__ == "__main__":
    main()
