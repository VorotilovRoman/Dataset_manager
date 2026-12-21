"""Strict first-install profiles; no secret values in command-line arguments."""
from __future__ import annotations

import json
from pathlib import Path
import re
from urllib.parse import quote, urlsplit

LOCAL = {"localhost", "127.0.0.1", "::1"}
HOST = re.compile(r"[A-Za-z0-9.-]+")
PREFIX_PART = re.compile(r"[A-Za-z0-9_.-]+")
BUCKET = re.compile(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]")


def text(value, field):
    if (not isinstance(value, str) or not value or len(value) > 4096
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
            or "${" in value):
        raise ValueError("Invalid storage profile field: " + field)
    return value


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate storage profile field")
        result[key] = value
    return result


def ca_file(value):
    path = Path(text(value, "ca_file"))
    if (not path.is_absolute() or not path.is_file() or path.resolve(strict=True) != path
            or path.stat().st_size == 0 or path.stat().st_size > 16 * 1024 * 1024):
        raise ValueError("CA file must be an existing ordinary absolute file (maximum 16 MiB)")
    return str(path)


def load_profile(path: Path | None) -> tuple[str, dict[str, str]]:
    if path is None:
        return "sqlite", {"STORAGE_MODE": "sql", "DATABASE_URL": "sqlite:///./data/idm.sqlite3",
                          "AUTO_MIGRATE": "true", "S3_ALLOW_INITIALIZE": "false"}
    if path.stat().st_size > 65536:
        raise ValueError("Storage profile is too large")
    doc = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
    if not isinstance(doc, dict):
        raise ValueError("Storage profile must be a JSON object")
    mode = doc.get("storage")
    if mode == "postgres":
        required = {"storage", "host", "port", "database", "username", "password", "sslmode"}
        if not required <= set(doc) <= required | {"ca_file"}:
            raise ValueError("Unexpected or missing PostgreSQL profile fields")
        host = text(doc["host"], "host")
        if not (HOST.fullmatch(host) or host == "::1"):
            raise ValueError("Invalid PostgreSQL host")
        port = doc["port"]
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid PostgreSQL port")
        sslmode = doc["sslmode"]
        if sslmode not in {"verify-full", "disable"} or (sslmode == "disable" and host.lower() not in LOCAL):
            raise ValueError("Remote PostgreSQL requires verify-full TLS")
        database = text(doc["database"], "database")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", database):
            raise ValueError("Use a simple PostgreSQL database name")
        user = text(doc["username"], "username")
        password = text(doc["password"], "password")
        address = "[" + host + "]" if host == "::1" else host
        dsn = ("postgresql+psycopg://" + quote(user, safe="") + ":" + quote(password, safe="")
               + "@" + address + ":" + str(port) + "/" + quote(database, safe="")
               + "?sslmode=" + sslmode + "&connect_timeout=5")
        if "ca_file" in doc:
            if sslmode != "verify-full":
                raise ValueError("Custom CA requires verify-full TLS")
            dsn += "&sslrootcert=" + quote(ca_file(doc["ca_file"]), safe="")
        return mode, {"STORAGE_MODE": "sql", "DATABASE_URL": dsn,
                      "AUTO_MIGRATE": "false", "S3_ALLOW_INITIALIZE": "false"}
    if mode == "s3":
        required = {"storage", "endpoint", "bucket", "prefix", "region", "access_key", "secret_key"}
        if not required <= set(doc) <= required | {"ca_file"}:
            raise ValueError("Unexpected or missing S3 profile fields")
        endpoint = text(doc["endpoint"], "endpoint")
        url = urlsplit(endpoint)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
                or url.password is not None or url.query or url.fragment or url.path not in {"", "/"}
                or url.port == 0 or (url.scheme == "http" and url.hostname.lower() not in LOCAL)):
            raise ValueError("S3 endpoint must be HTTPS or explicit loopback HTTP")
        bucket = text(doc["bucket"], "bucket")
        prefix = text(doc["prefix"], "prefix")
        if not BUCKET.fullmatch(bucket) or any(
            not PREFIX_PART.fullmatch(p) or p in {".", ".."} for p in prefix.split("/")
        ):
            raise ValueError("Invalid S3 bucket or prefix")
        trust = {}
        if "ca_file" in doc:
            if url.scheme != "https":
                raise ValueError("Custom CA requires HTTPS")
            trust["S3_CA_BUNDLE"] = ca_file(doc["ca_file"])
        return mode, {"STORAGE_MODE": "s3", "DATABASE_URL": "", **trust,
                      "AUTO_MIGRATE": "false", "S3_ALLOW_INITIALIZE": "false",
                      "S3_ENDPOINT_URL": endpoint.rstrip("/"), "S3_BUCKET": bucket,
                      "S3_PREFIX": prefix, "S3_REGION": text(doc["region"], "region"),
                      "S3_ACCESS_KEY": text(doc["access_key"], "access_key"),
                      "S3_SECRET_KEY": text(doc["secret_key"], "secret_key")}
    raise ValueError("Expected postgres or s3 profile; omit profile for fresh SQLite")


def dotenv_line(key: str, value: str) -> str:
    # python-dotenv interpolates even quoted values; reject interpolation syntax.
    if value:
        text(value, key)
    return key + "='" + value.replace("\\", "\\\\").replace("'", "\\'") + "'\n"
