"""One-use, instance-bound local launch tickets. Only hashes are stored on disk."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time

from idm_lifecycle import validate_nonce

TTL = 60
TICKET = re.compile(r"[a-f0-9]{64}")
FILE = re.compile(r"launch-[a-f0-9]{64}\.json")
USED = re.compile(r"launch-[a-f0-9]{64}\.used")


def ticket_path(runtime: Path, ticket: str) -> Path:
    if not isinstance(ticket, str) or not TICKET.fullmatch(ticket):
        raise ValueError("Invalid launch ticket")
    return runtime / ("launch-" + hashlib.sha256(ticket.encode("ascii")).hexdigest() + ".json")


def prune(runtime: Path, now: float) -> None:
    for path in runtime.glob("launch-*.json"):
        if FILE.fullmatch(path.name) and not path.is_symlink() and path.is_file():
            try:
                if now - path.stat().st_mtime > TTL:
                    path.unlink(missing_ok=True)
            except OSError:
                # Cleanup is best effort; expiration and claims remain enforced.
                continue
    for marker in runtime.glob("launch-*.used"):
        if not USED.fullmatch(marker.name) or marker.is_symlink() or not marker.is_file():
            continue
        try:
            # Never remove a claim while its ticket might still be accessible.
            # stat() distinguishes a missing name from a sharing/access error.
            if now - marker.stat().st_mtime <= TTL:
                continue
            try:
                marker.with_suffix(".json").stat()
            except FileNotFoundError:
                marker.unlink(missing_ok=True)
        except OSError:
            continue


def issue(runtime: Path, instance: str) -> str:
    validate_nonce(instance)
    now = time.time()
    prune(runtime, now)
    # Do not reissue a name with a retained consumption marker.
    while True:
        ticket = secrets.token_hex(32)
        path = ticket_path(runtime, ticket)
        if path.with_suffix(".used").exists():
            continue
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            json.dump({"instance": instance, "issued": now}, stream)
        return ticket


def consume(runtime: Path, instance: str, ticket: str) -> bool:
    try:
        path = ticket_path(runtime, ticket)
        if path.is_symlink() or not path.is_file():
            return False
        # Windows deletion may be deferred: two unlink calls can report success.
        # Claim the hashed name with exclusive creation BEFORE reading the ticket.
        # Keep the empty claim even on failure/crash; no second reader can win.
        fd = os.open(path.with_suffix(".used"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        doc = json.loads(path.read_text(encoding="ascii"))
        path.unlink()
        issued = doc["issued"]
        return (doc["instance"] == instance and type(issued) in (int, float)
                and 0 <= time.time() - issued <= TTL)
    except (OSError, ValueError, KeyError, TypeError):
        return False
