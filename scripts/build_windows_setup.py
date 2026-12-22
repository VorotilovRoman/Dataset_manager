"""Build an offline x64 Windows Setup candidate from a trusted release and runtime.

Run on a Windows x64 builder with Python 3.12, internet (wheel download), and
Inno Setup. Supply a trusted python-build-standalone install_only tar.gz and
its independently obtained SHA-256. No GitHub Actions are started.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
from zipfile import ZipFile

from install_windows import archive_identity, check_platform, clean_environment
from installed_sqlite_backup import atomic_json
from release_idm import verify
from qa_retention import mark_fixture
from setup_bundle import BOOTSTRAP_FILES, MANIFEST, digest, safe_name, write_manifest, verify_bundle

ROOT = Path(__file__).resolve().parents[1]
MAX_BUILD_WORK_UNITS = 55


def validate_setup_root(base: Path, repo: Path) -> None:
    """Check resolved paths before allocating the workspace."""
    if base.is_relative_to(repo) or repo.is_relative_to(base):
        raise ValueError("Setup work root must be outside the source repository")
    if any(char in str(base) for char in '%!&|<>^'):
        raise ValueError("Unsafe Setup work root")
    if len(str(base / 's12345678').encode('utf-16-le')) // 2 > MAX_BUILD_WORK_UNITS:
        raise ValueError("Setup work root too long; use --work-root with a short local directory")


def setup_workspace(base: Path) -> Path:
    base = base.resolve()
    validate_setup_root(base, ROOT)
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix='s', dir=base))


def extract_runtime(archive: Path, target: Path, expected: str) -> None:
    if not re.fullmatch(r"[a-f0-9]{64}", expected) or digest(archive) != expected:
        raise ValueError("Python runtime SHA-256 mismatch")
    seen = set()
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        for member in members:
            name = member.name.rstrip("/")
            safe_name(name)
            if (name != "python" and not name.startswith("python/")) or not (
                member.isdir() or member.isfile()
            ):
                raise ValueError("Unexpected standalone Python archive entry")
            if name.casefold() in seen:
                raise ValueError("Duplicate standalone Python archive entry")
            seen.add(name.casefold())
        target.mkdir(parents=True, exist_ok=False)
        tar.extractall(target, members=members, filter="data")
    if not (target / "python" / "python.exe").is_file():
        raise ValueError("Expected python/python.exe in standalone archive")


def license_inventory(bundle: Path, runtime_sha: str) -> None:
    from email.parser import BytesParser

    runtime = bundle / "runtime"
    licenses = [p.relative_to(bundle).as_posix() for p in runtime.rglob("*")
                if p.is_file() and p.name.lower().startswith(("license", "copying", "notice"))]
    if not licenses:
        raise ValueError("Python distribution is missing license documents")
    wheels = []
    for wheel in sorted((bundle / "wheels").glob("*.whl")):
        with ZipFile(wheel) as package:
            names = package.namelist()
            meta = [name for name in names if name.endswith(".dist-info/METADATA")]
            if len(meta) != 1:
                raise ValueError("Wheel metadata missing or ambiguous")
            doc = BytesParser().parsebytes(package.read(meta[0]))
            wheels.append({"file": wheel.name, "sha256": digest(wheel),
                           "name": doc.get("Name"), "version": doc.get("Version"),
                           "license": doc.get("License-Expression") or doc.get("License") or "NOASSERTION",
                           "license_files": [name for name in names if "/licenses/" in name
                                             or name.lower().split("/")[-1].startswith(("license", "copying", "notice"))]})
    (bundle / "license-inventory.json").write_text(json.dumps({
        "runtime_archive_sha256": runtime_sha, "runtime_license_files": licenses,
        "wheels": wheels, "review_status": "NOT REVIEWED FOR REDISTRIBUTION",
    }, indent=2, ensure_ascii=False), encoding="utf-8")


def run(args: list[str], cwd: Path) -> None:
    subprocess.run(args, cwd=cwd, env=clean_environment(), check=True)


def compile_preflight(iscc: Path, script: Path, work: Path, version: str) -> None:
    """Compile the exact script against a tiny placeholder, never run or publish it."""
    probe = work / "compiler-probe"
    payload = probe / "payload"
    output = probe / "dist"
    payload.mkdir(parents=True)
    output.mkdir()
    (payload / "COMPILE-ONLY.txt").write_text("Not an installable distribution.\n", encoding="ascii")
    # /D inputs match the real build. The fixture output is separate from release dist.
    try:
        run([str(iscc), "/DIDMPayload=" + str(payload), "/DIDMVersion=" + version,
             "/DIDMOutput=" + str(output), str(script)], probe)
    finally:
        # Remove only the unique probe directory created by this invocation.
        shutil.rmtree(probe)


def build(archive: Path, runtime: Path, runtime_sha: str, out: Path,
          iscc: Path, expected_commit: str, *, work_root: Path | None = None) -> None:
    check_platform()
    archive = archive.resolve(strict=True)
    runtime = runtime.resolve(strict=True)
    iscc = iscc.resolve(strict=True)
    version, commit = archive_identity(archive)
    if commit != expected_commit:
        raise ValueError("Release commit mismatch")
    if not re.fullmatch(r"[a-f0-9]{64}", runtime_sha) or digest(runtime) != runtime_sha:
        raise ValueError("Python runtime SHA-256 mismatch")
    out = out.resolve()
    if out.exists():
        raise ValueError("Choose a new Setup output directory")
    work = setup_workspace(work_root or Path(os.environ["LOCALAPPDATA"]) / "IQ")
    mark_fixture(work, out.parent, "setup-build")
    out.mkdir(parents=True, exist_ok=False)
    report_path = out / "build-report.json"
    report = {
        "format": 1, "status": "RUNNING", "commit": commit, "version": version,
        "zip_sha256": digest(archive), "runtime_archive_sha256": runtime_sha,
        "iscc_sha256": digest(iscc), "work_directory": str(work),
        "license_review": "NOT_REVIEWED", "windows_acceptance": "NOT_RUN",
    }

    def stage(name: str) -> None:
        report["stage"] = name
        atomic_json(report_path, report)
        print("[SETUP BUILD] " + name, flush=True)

    try:
        stage("verify-release")
        build_payload(archive, runtime, runtime_sha, out, work, iscc, commit, version, report, stage)
    except (Exception, KeyboardInterrupt) as exc:
        report.update(status="FAIL", error_type=type(exc).__name__)
        if isinstance(exc, OSError):
            for field in ("errno", "winerror"):
                value = getattr(exc, field, None)
                if type(value) is int and 0 <= value <= 65535:
                    report[field] = value
        atomic_json(report_path, report)
        raise
    report["status"] = "PASS"
    stage("complete")


def build_payload(archive: Path, runtime: Path, runtime_sha: str, out: Path, work: Path,
                  iscc: Path, commit: str, version: str, report: dict, stage) -> None:
    staging = work / "staging"
    staging.mkdir()
    app = staging / "verified"
    verify(archive, commit, app, require_notes=False)
    stage("compile-preflight")
    script = app / "installer" / "DatasetManager.iss"
    compile_preflight(iscc, script, work, version)
    # Bootstrap source comes from the verified release, not a dirty checkout.
    bundle = work / "payload"
    bundle.mkdir()
    release = bundle / "release"
    release.mkdir()
    for source in (archive, archive.with_suffix(".zip.sha256")):
        shutil.copyfile(source, release / source.name)
    bootstrap = bundle / "bootstrap"
    bootstrap.mkdir()
    for name in BOOTSTRAP_FILES:
        shutil.copyfile(app / "scripts" / name, bootstrap / name)
    stage("extract-runtime")
    extract_runtime(runtime, staging / "python-unpack", runtime_sha)
    shutil.move(str(staging / "python-unpack" / "python"), str(bundle / "runtime"))
    python = str(bundle / "runtime" / "python.exe")
    run([python, "-I", "-B", "-c",
         "import sys, struct, ssl, sqlite3, venv; "
         "assert sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8"], staging)
    stage("download-wheels")
    wheels = bundle / "wheels"
    wheels.mkdir()
    run([python, "-I", "-B", "-m", "pip", "--isolated", "download", "--only-binary=:all:",
         "--dest", str(wheels), "-r", str(app / "backend" / "requirements.txt"),
         "-r", str(app / "frontend_2" / "requirements.txt"), "pip==26.3.1"], app)
    # Validate offline resolution with a fresh venv outside the final payload.
    stage("offline-dependency-check")
    test_venv = staging / "test-venv"
    run([python, "-I", "-B", "-m", "venv", str(test_venv)], staging)
    test_python = str(test_venv / "Scripts" / "python.exe")
    run([test_python, "-m", "pip", "--isolated", "install", "--no-index",
         "--find-links", str(wheels), "--only-binary=:all:", "pip==26.3.1",
         "-r", str(app / "backend" / "requirements.txt"),
         "-r", str(app / "frontend_2" / "requirements.txt")], app)
    run([test_python, "-m", "pip", "check"], staging)
    stage("inventory-and-verify-payload")
    license_inventory(bundle, runtime_sha)
    write_manifest(bundle, archive.name, commit)
    verify_bundle(bundle)
    # The embedded archive must be the same verified input, not a rebuilt ZIP.
    if digest(release / archive.name) != report["zip_sha256"]:
        raise ValueError("Embedded release ZIP identity mismatch")
    report["bundle_manifest_sha256"] = digest(bundle / MANIFEST)
    stage("compile-setup")
    dist = out / "dist"
    dist.mkdir()
    run([str(iscc), "/DIDMPayload=" + str(bundle), "/DIDMVersion=" + version,
         "/DIDMOutput=" + str(dist), str(script)], staging)
    setup = dist / ("DatasetManager-" + version + "-Setup.exe")
    if not setup.is_file():
        raise RuntimeError("Compiler did not produce expected Setup.exe")
    shutil.copyfile(bundle / "license-inventory.json", dist / "license-inventory.json")
    setup_sha = digest(setup)
    setup.with_suffix(".exe.sha256").write_text(setup_sha + "  " + setup.name + "\n", encoding="ascii")
    report.update(setup=setup.name, setup_sha256=setup_sha,
                  license_inventory_sha256=digest(dist / "license-inventory.json"))
    print("[SETUP BUILD PASS] " + str(setup))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--runtime-sha256", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--iscc", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, help="Short parent for temporary payload and trial venv (default LOCALAPPDATA/IQ)")
    args = parser.parse_args(argv)
    try:
        build(args.archive, args.runtime, args.runtime_sha256, args.out, args.iscc, args.commit, work_root=args.work_root)
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        print(f"[SETUP BUILD FAILED] {type(exc).__name__}; inspect build output")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
