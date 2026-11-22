"""Review and explicitly reset ONE configured LOCAL test storage.

Default: read-only preview. Never touches remote endpoints, unconfigured volumes,
other containers, or the isolated CI Compose projects. Does not modify .env.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

from storage_profiles import ROOT, validate_profiles

EXPECTED = {
    "postgres": ("/var/lib/postgresql/data", "5432/tcp"),
    "s3": ("/data", "9000/tcp"),
}


class ResetRefused(RuntimeError):
    pass


def docker(*args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["docker", *args], text=True, encoding="utf-8", errors="replace",
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if check and result.returncode:
        raise ResetRefused(f"Docker command failed ({result.returncode}): "
                           f"{' '.join(args[:2])}. Check Docker Desktop.")
    return result.stdout.strip()


def loaded_profiles(root: Path) -> dict:
    path = root / "config" / "storage-profiles.local.json"
    if not path.is_file():
        raise ResetRefused("Private local profiles missing. Run storage_profiles.py init first.")
    return validate_profiles(json.loads(path.read_text(encoding="utf-8-sig")))


def port_occupied(port: int) -> bool:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


def require_backend_stopped() -> None:
    if port_occupied(8000):
        raise ResetRefused(
            "Port 8000 is occupied: stop the backend (including PyCharm/Compose) "
            "before resetting persistent storage."
        )


def sqlite_file(root: Path, profiles: dict) -> Path:
    db_url = profiles["sqlite"]["database_url"]
    parsed = urlsplit(db_url)
    if parsed.scheme != "sqlite" or parsed.netloc or parsed.query or parsed.fragment:
        raise ResetRefused("SQLite URL must reference a local filesystem file")
    if not db_url.startswith("sqlite:///./data/"):
        raise ResetRefused("Only sqlite:///./data/<filename> is resettable")
    relative = unquote(db_url[len("sqlite:///"):])
    candidate = root / relative
    safe_root = (root / "data").resolve()
    # Check symlinks before resolve(): resolve() would hide the link itself.
    if candidate.is_symlink() or candidate.parent.is_symlink():
        raise ResetRefused("Refusing symlinked SQLite database or directory")
    candidate = candidate.resolve()
    if candidate.parent != safe_root or candidate.suffix not in {".sqlite3", ".db", ".sqlite"}:
        raise ResetRefused("SQLite file must reside directly under project data/")
    if candidate.name in {".", ".."}:
        raise ResetRefused("Refusing unsafe or symlinked SQLite path")
    return candidate


def docker_target(mode: str, profiles: dict) -> dict:
    target = profiles[mode]
    name, volume, image = (target[k] for k in ("container", "volume", "image"))
    # Names restricted to this project's standard development services.
    standard = {
        "postgres": ("idm-postgres", "idm-postgres-data"),
        "s3": ("idm-minio", "idm-minio-data"),
    }[mode]
    if (name, volume) != standard:
        raise ResetRefused(
            f"{mode} does not use the standard local disposable service names; "
            "manual review required"
        )
    if not image or ":" not in image:
        raise ResetRefused("Image must be pinned in the private profile")
    parsed = urlsplit(target["database_url"] if mode == "postgres" else target["endpoint_url"])
    if parsed.hostname not in ("127.0.0.1", "localhost"):
        raise ResetRefused("Remote storage cannot be reset")
    expected_port = parsed.port
    if not expected_port:
        raise ResetRefused("Expected local Docker port is missing")

    status = subprocess.run(
        ["docker", "container", "inspect", name],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        errors="replace", check=False,
    )
    if status.returncode:
        # An absent container is not proof that a similarly named volume belongs to us.
        raise ResetRefused(f"Cannot identify managed container {name}; refusing to delete orphan volume")
    try:
        records = json.loads(status.stdout)
        record = records[0]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ResetRefused("Invalid Docker inspect payload") from exc
    destination, container_port = EXPECTED[mode]
    mounts = record.get("Mounts", [])
    found = [m for m in mounts if m.get("Type") == "volume"
             and m.get("Name") == volume and m.get("Destination") == destination]
    port_map = record.get("HostConfig", {}).get("PortBindings", {})
    bindings = port_map.get(container_port, []) or []
    bound = any(str(b.get("HostPort")) == str(expected_port)
                and b.get("HostIp", "") in {"127.0.0.1", "localhost"} for b in bindings)
    if mode == "s3":
        console_bindings = port_map.get("9001/tcp", []) or []
        bound = bound and any(str(b.get("HostPort")) == "9001"
                              and b.get("HostIp", "") in {"127.0.0.1", "localhost"}
                              for b in console_bindings)
    # This profile is only permitted to own the one named data volume.
    unexpected = [m for m in mounts if m.get("Type") == "volume"
                  and m.get("Name") != volume]
    if unexpected:
        raise ResetRefused("Container uses additional named volumes; refusing reset")
    actual_name = record.get("Name")
    actual_image = record.get("Config", {}).get("Image")
    if (actual_name != "/" + name or actual_image != image or len(found) != 1 or not bound):
        raise ResetRefused("Container image, mount or local port differs from configured profile")
    attached = set(docker("ps", "-a", "--filter", f"volume={volume}",
                          "--format", "{{.Names}}").splitlines())
    if attached != {name}:
        raise ResetRefused("Configured volume is attached to unexpected containers")
    return {"name": name, "volume": volume, "image": image,
            "running": bool(record.get("State", {}).get("Running")),
            "port": expected_port}


def preview(mode: str, root: Path, profiles: dict) -> dict:
    if mode == "sqlite":
        file = sqlite_file(root, profiles)
        return {"mode": mode, "target": str(file), "exists": file.is_file(),
                "bytes": file.stat().st_size if file.is_file() else 0,
                "effect": "delete only the configured SQLite file and its WAL/SHM files"}
    target = docker_target(mode, profiles)
    return {"mode": mode, "container": target["name"], "volume": target["volume"],
            "image": target["image"], "port": target["port"],
            "running": target["running"],
            "effect": "stop/remove only this verified container and named volume"}


def apply(mode: str, root: Path, profiles: dict) -> None:
    require_backend_stopped()
    if mode == "sqlite":
        path = sqlite_file(root, profiles)
        if path.is_file():
            # This is deliberately NOT a general-purpose filesystem cleaner.
            for file in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm")):
                if file.is_file():
                    file.unlink()
        print("[Reset] SQLite cleared. It will be recreated on the next backend start.")
        return
    target = docker_target(mode, profiles)
    name, volume = target["name"], target["volume"]
    if target["running"]:
        docker("stop", "--time", "20", name)
    docker("rm", name)
    docker("volume", "rm", volume)
    print(f"[Reset] {mode}: removed only verified container {name} and volume {volume}.")
    print("[Reset] To recreate: scripts\\switch_postgres.cmd or scripts\\switch_s3.cmd")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Safely preview/reset ONE local test database")
    parser.add_argument("--mode", choices=("sqlite", "postgres", "s3"), required=True)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--apply", action="store_true", help="Destructive operation: off by default")
    parser.add_argument("--confirm", default="", help="Required: DELETE-LOCAL-<mode>")
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve()
        profiles = loaded_profiles(root)
        plan = preview(args.mode, root, profiles)
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        if not args.apply:
            print(f"[DRY RUN] Nothing deleted. To reset: --apply --confirm DELETE-LOCAL-{args.mode}")
            return 0
        if args.confirm != f"DELETE-LOCAL-{args.mode}":
            raise ResetRefused(f"Confirmation must exactly equal DELETE-LOCAL-{args.mode}")
        apply(args.mode, root, profiles)
        return 0
    except (ResetRefused, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"[RESET REFUSED] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
