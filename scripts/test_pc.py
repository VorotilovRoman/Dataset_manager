"""Portable QA from any working directory, with optional strict Windows release QA."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
NODE = "node-v24.19.0-win-x64"
NODE_SHA256 = "57f71ab3652e797d84acddc79c81cc9ff1c6ddb2a1974cdb83f00fee9bff4c73"


def run(*command):
    subprocess.run(command, cwd=ROOT, check=True)


def node_ready(folder: Path) -> bool:
    if not (folder / "npm.cmd").is_file() or not (folder / "node.exe").is_file():
        return False
    try:
        version = subprocess.check_output([folder / "node.exe", "--version"], text=True, timeout=15)
        return version.strip() == "v24.19.0"
    except (OSError, subprocess.SubprocessError):
        return False


def node_archive(cache: Path) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (NODE + ".zip")
    if target.is_symlink():
        raise ValueError("Redirected Node archive")
    if not target.exists():
        print("Downloading pinned Node.js from nodejs.org", flush=True)
        with tempfile.TemporaryDirectory(dir=cache) as work:
            scratch = Path(work) / "download.zip"
            with urlopen(f"https://nodejs.org/dist/v24.19.0/{target.name}", timeout=90) as src, scratch.open("xb") as dst:
                while chunk := src.read(1024 * 1024):
                    if dst.tell() + len(chunk) > 100 * 1024 * 1024:
                        raise ValueError("Oversized Node download")
                    dst.write(chunk)
            with scratch.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != NODE_SHA256:
                    raise ValueError("Unexpected Node archive SHA256")
            scratch.rename(target)  # Windows refuses to replace an existing destination.
    with target.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != NODE_SHA256:
            raise ValueError(f"Invalid cached Node archive preserved: {target}")
    return target


def ensure_node(work: Path) -> Path:
    if (ROOT / "frontend/.nvmrc").read_text().strip().lstrip("v") != "24.19.0":
        raise ValueError("Node pin changed; update the verified archive before QA")
    candidates = []
    found = shutil.which("node.exe")
    if found:
        candidates.append(Path(found).resolve().parent)
    candidates.extend(Path(os.environ[key]) / "nodejs" for key in ("ProgramFiles", "LOCALAPPDATA") if os.getenv(key))
    if os.getenv("LOCALAPPDATA"):
        candidates.append(Path(os.environ["LOCALAPPDATA"]) / "Programs/nodejs")
    folder = next((p for p in candidates if node_ready(p)), None)
    if folder is None:
        archive = node_archive(Path(os.environ["LOCALAPPDATA"]) / "IDM-Tools")
        with ZipFile(archive) as source:
            source.extractall(work)
        folder = work / NODE
        if not node_ready(folder):
            raise ValueError("Extracted Node/npm unavailable")
    os.environ["PATH"] = str(folder) + os.pathsep + os.environ["PATH"]
    return folder


def fixture_root(local: Path, home: Path) -> Path:
    from run_local_distribution import check_smoke_path_budget
    for candidate in (local / "IQ", home / ".idm-iq"):
        if any(c in str(candidate) for c in "%!&|<>^"):
            continue
        try:
            if candidate.resolve() != candidate or candidate.is_symlink():
                continue
            check_smoke_path_budget(candidate)
            if not candidate.exists() or candidate.is_dir():
                return candidate
        except (ValueError, RuntimeError, OSError):
            continue
    raise ValueError("No safe short user directory for the 55-unit Windows installation test")


def portable():
    # Keep dependency installation outside the checkout. Never use a copied .venv.
    base = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "IDM-Portable"
    base.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="run-", dir=base))
    print("Portable report:", out / "results" / "summary.json", flush=True)
    with tempfile.TemporaryDirectory(prefix="env-", dir=base) as temp:
        py = Path(temp) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        run(sys.executable, "-m", "venv", temp)
        run(py, "-m", "pip", "--isolated", "install", "pip==26.3.1")
        run(py, "-m", "pip", "--isolated", "install", "-r", "backend/requirements-dev.txt")
        run(py, "scripts/check_test_dependencies.py")
        run(py, "scripts/run_distribution_full.py", "--out", out / "results")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--confirm-disposable", action="store_true")
    parser.add_argument("--reclaim-legacy-qa", action="store_true")
    parser.add_argument("--auto-volume", action="store_true")
    args = parser.parse_args(argv)
    if args.full != args.confirm_disposable or ((args.reclaim_legacy_qa or args.auto_volume) and not args.full):
        parser.error("Use --full and --confirm-disposable together for Windows only")
    if sys.version_info[:2] != (3, 12) or sys.maxsize <= 2**32:
        raise ValueError("QA needs Python 3.12 x64")
    if not shutil.which("git"):
        raise ValueError("Git required")
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        raise ValueError("Use a clean checkout for tests")
    print("QA commit:", subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(), flush=True)
    os.environ.update(PYTHONNOUSERSITE="1", QT_QPA_PLATFORM="offscreen")
    for key in ("PYTHONPATH", "PYTHONHOME"):
        os.environ.pop(key, None)
    if not args.full:
        portable()
        return
    from run_local_distribution import check_windows_host
    check_windows_host()
    base = fixture_root(Path(os.environ["LOCALAPPDATA"]), Path.home())
    run(sys.executable, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_local_distribution_gate.py", "-v")
    with tempfile.TemporaryDirectory(prefix="idm-node-") as work:
        ensure_node(Path(work))
        run(sys.executable, "scripts/run_local_distribution.py", "--full", "--confirm-disposable",
            *(["--auto-volume"] if args.auto_volume else ["--windows-test-root", base]),
            *(["--reclaim-legacy-qa"] if args.reclaim_legacy_qa else []))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"[PC QA ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
