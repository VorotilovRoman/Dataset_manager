"""Local storage profiles: safe, testable .env switching (stdlib only).

The private profiles file is created once. Each switch changes only the fields
owned by the storage selector. Neither API_TOKEN nor arbitrary .env keys change.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
import sys

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "config" / "storage-profiles.example.json"
PRIVATE = ROOT / "config" / "storage-profiles.local.json"
ENV = ROOT / ".env"
MODES = ("sqlite", "postgres", "s3")
PLACEHOLDERS = {"", "change-this-s3-password", "change-me", "changeme"}


def read_env(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    output: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
        if match:
            value = match.group(2).strip()
            output[match.group(1)] = value.strip('"').strip("'")
    return output


def validate_profiles(profiles: dict) -> dict:
    if not isinstance(profiles, dict):
        raise ValueError("Storage profile configuration must be a JSON object")
    for name, field in (("sqlite", "database_url"), ("postgres", "database_url"),
                        ("s3", "endpoint_url"), ("s3", "access_key"),
                        ("s3", "secret_key"), ("s3", "bucket")):
        if not isinstance(profiles.get(name), dict) or not isinstance(profiles[name].get(field), str) or not profiles[name][field]:
            raise ValueError(f"Missing {name}.{field} in local storage profiles")
    if not profiles["sqlite"]["database_url"].startswith("sqlite:///"):
        raise ValueError("sqlite.database_url must use sqlite:///")
    db = urlsplit(profiles["postgres"]["database_url"])
    if db.scheme != "postgresql+psycopg" or not db.hostname or not db.port or not db.username or not db.password or not db.path.strip("/"):
        raise ValueError("postgres.database_url must be a full postgresql+psycopg URL")
    if db.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("Local Docker profile requires PostgreSQL host 127.0.0.1 or localhost")
    endpoint = urlsplit(profiles["s3"]["endpoint_url"])
    if endpoint.scheme != "http" or endpoint.hostname not in {"127.0.0.1", "localhost"} or endpoint.port is None:
        raise ValueError("Local S3 endpoint must be http://127.0.0.1:<port>")
    if profiles["s3"]["secret_key"] in PLACEHOLDERS:
        raise ValueError("Set the real local S3 password in storage-profiles.local.json")
    for name in ("postgres", "s3"):
        for key in ("container", "image", "volume"):
            if not isinstance(profiles[name].get(key), str) or not profiles[name][key].strip():
                raise ValueError(f"Missing {name}.{key}")
    return profiles


def initialize(template: Path = TEMPLATE, private: Path = PRIVATE, env_path: Path = ENV) -> dict:
    if private.exists():
        return validate_profiles(json.loads(private.read_text(encoding="utf-8-sig")))
    profiles = json.loads(template.read_text(encoding="utf-8"))
    current = read_env(env_path)
    db = current.get("DATABASE_URL", "")
    if db.startswith("postgresql+psycopg://"):
        profiles["postgres"]["database_url"] = db
    elif db.startswith("sqlite:///"):
        profiles["sqlite"]["database_url"] = db
    s3 = profiles["s3"]
    for env_key, key in (("S3_ENDPOINT_URL", "endpoint_url"), ("S3_BUCKET", "bucket"),
                         ("S3_REGION", "region"), ("S3_ACCESS_KEY", "access_key"),
                         ("S3_SECRET_KEY", "secret_key"), ("S3_PREFIX", "prefix")):
        if current.get(env_key) and current[env_key] not in PLACEHOLDERS:
            s3[key] = current[env_key]
    validate_profiles(profiles)
    private.parent.mkdir(parents=True, exist_ok=True)
    # First-run file is local/private; never commit it.
    private.write_text(json.dumps(profiles, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return profiles


def selected_settings(mode: str, profiles: dict) -> dict[str, str]:
    validate_profiles(profiles)
    if mode == "sqlite":
        return {"STORAGE_MODE": "sql", "DATABASE_URL": profiles["sqlite"]["database_url"]}
    if mode == "postgres":
        return {"STORAGE_MODE": "sql", "DATABASE_URL": profiles["postgres"]["database_url"]}
    if mode == "s3":
        s3 = profiles["s3"]
        return {
            "STORAGE_MODE": "s3", "DATABASE_URL": "",
            "S3_ENDPOINT_URL": s3["endpoint_url"], "S3_BUCKET": s3["bucket"],
            "S3_REGION": s3["region"], "S3_ACCESS_KEY": s3["access_key"],
            "S3_SECRET_KEY": s3["secret_key"], "S3_PREFIX": s3["prefix"],
        }
    raise ValueError(f"Invalid profile: {mode}")


def atomic_update_env(env_path: Path, updates: dict[str, str]) -> None:
    if not env_path.exists():
        raise FileNotFoundError(f"Missing {env_path}; run scripts/setup_windows.ps1 first")
    old = env_path.read_text(encoding="utf-8-sig")
    newline = "\r\n" if "\r\n" in old else "\n"
    remaining = dict(updates)
    lines = []
    for line in old.splitlines():
        match = re.match(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*=).*$", line)
        if match and match.group(2) in updates:
            key = match.group(2)
            if key not in remaining:  # duplicate keys removed to avoid ambiguity
                continue
            lines.append(f"{match.group(1)}{key}{match.group(3)}{updates[key]}")
            remaining.pop(key)
        else:
            lines.append(line)
    lines.extend(f"{key}={value}" for key, value in remaining.items())
    payload = newline.join(lines) + newline
    # Keep the previous local environment for emergency recovery.
    shutil.copy2(env_path, env_path.with_name(".env.before-storage-switch.bak"))
    fd, temp_name = tempfile.mkstemp(prefix=".env-", dir=str(env_path.parent), text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(payload)
        os.replace(temp_name, env_path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def active_mode(current: dict[str, str]) -> str:
    if current.get("STORAGE_MODE") == "s3":
        return "s3"
    if current.get("STORAGE_MODE") == "sql":
        if current.get("DATABASE_URL", "").startswith("postgresql"):
            return "postgres"
        if current.get("DATABASE_URL", "").startswith("sqlite"):
            return "sqlite"
    return "unknown"


def docker_params(mode: str, profiles: dict) -> dict[str, str]:
    validate_profiles(profiles)
    if mode == "postgres":
        raw = profiles["postgres"]
        db = urlsplit(raw["database_url"])
        return {
            "container": raw["container"], "image": raw["image"], "volume": raw["volume"],
            "host_port": str(db.port), "container_port": "5432",
            "db_user": unquote(db.username or ""), "db_password": unquote(db.password or ""),
            "db_name": unquote(db.path.lstrip("/")),
        }
    if mode == "s3":
        raw = profiles["s3"]
        endpoint = urlsplit(raw["endpoint_url"])
        return {
            "container": raw["container"], "image": raw["image"], "volume": raw["volume"],
            "host_port": str(endpoint.port), "container_port": "9000",
            "console_port": "9001", "access_key": raw["access_key"],
            "secret_key": raw["secret_key"],
        }
    raise ValueError("Docker service is needed only for postgres and s3")


def main() -> int:
    parser = argparse.ArgumentParser(description="Configure local storage with persistent profiles")
    parser.add_argument("action", choices=["init", "apply", "active", "docker-params"])
    parser.add_argument("--mode", choices=MODES)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.root.resolve()
    template = root / "config" / "storage-profiles.example.json"
    private = root / "config" / "storage-profiles.local.json"
    env = root / ".env"
    try:
        if args.action == "active":
            if (root / "data/runtime/storage-cutover.json").exists():
                sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
                from app.core.config import load_settings
                try:
                    current = load_settings(root)
                except Exception:
                    print("Configuration error: verified storage profile invalid", file=sys.stderr)
                    return 2
                print(active_mode({"STORAGE_MODE": current.storage_mode, "DATABASE_URL": current.database_url or ""}))
                return 0
            print(active_mode(read_env(env)))
            return 0
        profiles = initialize(template, private, env)
        if args.action == "init":
            print(f"Local profiles ready: {private}")
            return 0
        if args.mode is None:
            parser.error("--mode is required")
        if args.action == "apply":
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
            from app.storage.maintenance_lock import exclusive
            from app.storage.cutover import receipt
            with exclusive(root):
                if receipt(root) is not None:
                    raise ValueError("Verified cutover active; use canonical cutover/rollback CLI")
                atomic_update_env(env, selected_settings(args.mode, profiles))
            print(f"Selected profile: {args.mode}")  # never print tokens, DB URLs or passwords
        elif args.action == "docker-params":
            print(json.dumps(docker_params(args.mode, profiles)))
        return 0
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
