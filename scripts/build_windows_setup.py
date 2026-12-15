"""Build an offline x64 Windows Setup candidate from a trusted release and runtime.

Run on a Windows x64 builder with Python 3.12, internet (wheel download), and
Inno Setup. Supply a trusted python-build-standalone install_only tar.gz and
its independently obtained SHA-256. No GitHub Actions are started.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from zipfile import ZipFile

from install_windows import archive_identity, check_platform, clean_environment
from release_idm import verify
from setup_bundle import BOOTSTRAP_FILES, digest, safe_name, write_manifest, verify_bundle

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


def build(archive: Path, runtime: Path, runtime_sha: str, out: Path,
          iscc: Path, expected_commit: str) -> None:
    check_platform()
    archive = archive.resolve(strict=True)
    runtime = runtime.resolve(strict=True)
    iscc = iscc.resolve(strict=True)
    version, commit = archive_identity(archive)
    if commit != expected_commit:
        raise ValueError("Release commit mismatch")
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    staging = out / "staging"
    staging.mkdir()
    app = staging / "verified"
    verify(archive, commit, app, require_notes=False)
    # Bootstrap source comes from the verified release, not a dirty checkout.
    bundle = out / "payload"
    bundle.mkdir()
    release = bundle / "release"
    release.mkdir()
    for source in (archive, archive.with_suffix(".zip.sha256")):
        shutil.copyfile(source, release / source.name)
    bootstrap = bundle / "bootstrap"
    bootstrap.mkdir()
    for name in BOOTSTRAP_FILES:
        shutil.copyfile(app / "scripts" / name, bootstrap / name)
    extract_runtime(runtime, staging / "python-unpack", runtime_sha)
    shutil.move(str(staging / "python-unpack" / "python"), str(bundle / "runtime"))
    python = str(bundle / "runtime" / "python.exe")
    run([python, "-I", "-B", "-c",
         "import sys, struct, ssl, sqlite3, venv; "
         "assert sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8"], staging)
    wheels = bundle / "wheels"
    wheels.mkdir()
    run([python, "-I", "-B", "-m", "pip", "--isolated", "download", "--only-binary=:all:",
         "--dest", str(wheels), "-r", str(app / "backend" / "requirements.txt"),
         "-r", str(app / "frontend_2" / "requirements.txt"), "pip==26.3.1"], app)
    # Validate offline resolution with a fresh venv outside the final payload.
    test_venv = staging / "test-venv"
    run([python, "-I", "-B", "-m", "venv", str(test_venv)], staging)
    test_python = str(test_venv / "Scripts" / "python.exe")
    run([test_python, "-m", "pip", "--isolated", "install", "--no-index",
         "--find-links", str(wheels), "--only-binary=:all:", "pip==26.3.1",
         "-r", str(app / "backend" / "requirements.txt"),
         "-r", str(app / "frontend_2" / "requirements.txt")], app)
    run([test_python, "-m", "pip", "check"], staging)
    license_inventory(bundle, runtime_sha)
    write_manifest(bundle, archive.name, commit)
    verify_bundle(bundle)
    dist = out / "dist"
    dist.mkdir()
    script = app / "installer" / "DatasetManager.iss"
    run([str(iscc), "/DIDMPayload=" + str(bundle), "/DIDMVersion=" + version,
         "/DIDMOutput=" + str(dist), str(script)], staging)
    setup = dist / ("DatasetManager-" + version + "-Setup.exe")
    if not setup.is_file():
        raise RuntimeError("Compiler did not produce expected Setup.exe")
    shutil.copyfile(bundle / "license-inventory.json", dist / "license-inventory.json")
    setup.with_suffix(".exe.sha256").write_text(digest(setup) + "  " + setup.name + "\n", encoding="ascii")
    print("[SETUP BUILD PASS] " + str(setup))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--runtime-sha256", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--iscc", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        build(args.archive, args.runtime, args.runtime_sha256, args.out, args.iscc, args.commit)
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        print(f"[SETUP BUILD FAILED] {type(exc).__name__}; inspect build output")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
