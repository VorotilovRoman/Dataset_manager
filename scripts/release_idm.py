"""Build and verify a source distribution with a compiled React client."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from audit_git_history import SIGNATURES, private_path

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ["backend", "frontend", "frontend_2", "infra", "config", "scripts", "installer", ".run",
          ".env.example", ".python-version", "README.md", "docs", ".gitignore", "install.sh", "install.cmd"]
REQUIRED = {"backend/app/main.py", "backend/constraints.txt", "backend/alembic.ini",
            "backend/migrations/versions/0010_history_compat.py", "frontend/dist/index.html",
            "frontend/package-lock.json", "frontend_2/__main__.py", "infra/compose.yml",
            "scripts/setup_windows.ps1", ".env.example", "docs/distribution.md",
            "openapi.json", "components.json", "RELEASE.md",
            "install.sh", "install.cmd", "installer/DatasetManager.iss",
            "scripts/install_windows.py", "scripts/bootstrap_setup.py", "scripts/setup_bundle.py",
            "scripts/build_windows_setup.py", "scripts/installed_manager.py",
            "scripts/installed_dispatch.py", "scripts/installed_maintenance.py",
            "scripts/installed_sqlite_backup.py", "scripts/installed_uninstall.py",
            "scripts/installed_registration.py", "scripts/uninstall_windows.ps1",
            "scripts/installed_permissions.py", "scripts/installed_profiles.py",
            "scripts/installed_smoke.py", "scripts/installed_upgrade_smoke.py",
            "scripts/installed_shortcuts.py", "backend/idm_lifecycle.py",
            "backend/managed_server.py", "backend/idm_launch_ticket.py",
            "backend/app/local_launch.py", "backend/app/production_web.py",
            "backend/app/storage/installed_attach.py"}
MANIFEST = "manifest.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def validate(name, data):
    parts = PurePosixPath(name).parts
    if (not parts or name.startswith("/") or ".." in parts or "\\" in name or ":" in name
            or str(PurePosixPath(name)) != name or private_path(name)
            or set(parts) & {".git", ".venv", "node_modules", "__pycache__", "data", "logs"}
            or name.lower().endswith((".log", ".pyc", ".bak", ".zip"))):
        raise ValueError("Unsafe distribution path: " + name)
    if any(part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
           or any(ord(char) < 32 or char in '<>"|?*' for char in part)
           for part in parts):
        raise ValueError("Unsafe Windows distribution path: " + name)
    for issue, pattern in SIGNATURES.items():
        if pattern.search(data):
            raise ValueError(f"{issue} detected in {name}")


def version_name(value):
    if not re.fullmatch(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)|candidate-[a-f0-9]{12}", value):
        raise ValueError("Expected vX.Y.Z or candidate-<short SHA>")
    return value


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode().strip()


def components(lock):
    python = []
    for line in (ROOT / "backend/constraints.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        name, version = line.split("==")
        try:
            pkg = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            license_id = "not installed on build host"
        else:
            if pkg.version != version:
                raise ValueError(f"Unexpected version: {name}")
            license_id = (pkg.metadata.get("License-Expression") or
                          pkg.metadata.get("License", "NOASSERTION").split("\n")[0][:160])
        python.append(dict(name=name, version=version, license=license_id))
    return {"python": python, "npm": {k: {"version": v["version"],
            "license": v.get("license", "NOASSERTION"), "integrity": v["integrity"]}
            for k, v in lock["packages"].items() if k}}


def release_notes(version, sha):
    return (f"# Image Dataset Manager {version}\n\n"
            f"Исходный коммит `{sha}`.\n\n"
            "В архиве находятся сервер, собранный веб-клиент и настольное приложение PySide6. "
            "Для установки из ZIP нужны Python 3.12 x64 и интернет.\n\n"
            "После распаковки откройте [установку](docs/distribution.md), "
            "[руководство пользователя](docs/README.md) и "
            "[ограничения MVP](docs/extended/mvp_candidate.md).\n").encode("utf-8")


def build(out, version):
    sha = git("rev-parse", "HEAD")
    if os.environ.get("GITHUB_SHA", sha) != sha or git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("Expected clean tracked files at the CI commit")
    version = version_name(version or "candidate-" + sha[:12])
    payload = {}
    for name in git("ls-files", "-z", "--", *INPUTS).rstrip("\0").split("\0"):
        if name == "docs/extended/DEVELOPMENT.log":
            continue  # Historical notes stay in Git. Never include logs in distributions.
        source = ROOT / name
        if source.is_symlink() or not source.is_file():
            raise ValueError("Unsupported source: " + name)
        payload[name] = source.read_bytes()
    for path in sorted((ROOT / "frontend/dist").rglob("*")):
        if path.is_symlink():
            raise ValueError("Unexpected symlink")
        if path.is_file():
            payload[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    payload["components.json"] = encode(components(json.loads(payload["frontend/package-lock.json"])))
    sys.path.insert(0, str(ROOT / "backend"))
    os.environ["API_TOKEN"] = "temporary-openapi-build-only"
    from app.main import create_app
    payload["openapi.json"] = encode(create_app().openapi())
    payload["RELEASE.md"] = release_notes(version, sha)
    images = sorted({m for key, data in payload.items() if key.endswith(("Dockerfile", "compose.yml"))
                     for m in re.findall(r"[^\s]+@sha256:[0-9a-f]{64}", data.decode())})
    # Build the current contract; verify() still accepts supported historical ZIPs.
    required = REQUIRED | {"installer/idm.ico", "scripts/installed_state.py", "scripts/installed_components.py",
                           "scripts/installed_canonical.py", "scripts/managed_provider.py"}
    if not images or not required <= payload.keys():
        raise ValueError(f"Incomplete package: {required - payload.keys()}")
    payload[MANIFEST] = encode({"commit": sha, "version": version, "schema": "0010_history_compat",
                                "images": images, "files": {k: digest(v) for k, v in payload.items()}})
    out.mkdir(exist_ok=True, parents=True)
    archive = out / f"Dataset_manager-{version}.zip"
    with ZipFile(archive, "x") as z:
        for name, data in sorted(payload.items()):
            validate(name, data)
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    archive.with_suffix(".zip.sha256").write_text(f"{digest(archive.read_bytes())}  {archive.name}\n")
    (out / "RELEASE.md").write_bytes(payload["RELEASE.md"])
    print(archive.name, sha, len(payload))


def verify(archive, sha, dest, *, require_notes=True):
    expected = f"{digest(archive.read_bytes())}  {archive.name}"
    if archive.with_suffix(".zip.sha256").read_text().strip() != expected:
        raise ValueError("Checksum mismatch")
    with ZipFile(archive) as z:
        names = z.namelist()
        if len(set(n.casefold() for n in names)) != len(names):
            raise ValueError("Duplicate path")
        manifest = json.loads(z.read(MANIFEST))
        version = version_name(manifest["version"])
        if (not re.fullmatch("[0-9a-f]{40}", sha) or manifest["commit"] != sha
                or archive.name != f"Dataset_manager-{version}.zip"
                or manifest["schema"] != "0010_history_compat"
                or set(names) != set(manifest["files"]) | {MANIFEST}
                or not REQUIRED <= manifest["files"].keys()):
            raise ValueError("Manifest mismatch")
        for info in z.infolist():
            name = info.filename
            data = z.read(info)
            validate(name, data)
            if info.external_attr >> 16 != 0o100644:
                raise ValueError("Unexpected entry type")
            if name != MANIFEST and digest(data) != manifest["files"][name]:
                raise ValueError("File mismatch: " + name)
        notes = archive.parent / "RELEASE.md"
        if (require_notes or notes.exists()) and notes.read_bytes() != z.read("RELEASE.md"):
            raise ValueError("Release notes mismatch")
        dest.mkdir(parents=True, exist_ok=False)
        z.extractall(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    make = sub.add_parser("build")
    make.add_argument("out", type=Path)
    make.add_argument("--version", default="")
    check = sub.add_parser("verify")
    check.add_argument("archive", type=Path)
    check.add_argument("sha")
    check.add_argument("dest", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        build(args.out, args.version)
    else:
        verify(args.archive, args.sha, args.dest)
