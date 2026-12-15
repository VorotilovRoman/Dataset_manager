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


def ticket_path(runtime: Path, ticket: str) -> Path:
    if not isinstance(ticket, str) or not TICKET.fullmatch(ticket):
        raise ValueError("Invalid launch ticket")
    return runtime / ("launch-" + hashlib.sha256(ticket.encode("ascii")).hexdigest() + ".json")


def issue(runtime: Path, instance: str) -> str:
    validate_nonce(instance)
    now = time.time()
    for path in runtime.glob("launch-*.json"):
        if FILE.fullmatch(path.name) and not path.is_symlink() and path.is_file():
            try:
                if now - path.stat().st_mtime > TTL:
                    path.unlink(missing_ok=True)
            except FileNotFoundError:
                # A concurrent exchange already consumed this ticket.
                continue
    ticket = secrets.token_hex(32)
    fd = os.open(ticket_path(runtime, ticket), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        json.dump({"instance": instance, "issued": now}, stream)
    return ticket


def consume(runtime: Path, instance: str, ticket: str) -> bool:
    try:
        path = ticket_path(runtime, ticket)
        if path.is_symlink() or not path.is_file():
            return False
        doc = json.loads(path.read_text(encoding="ascii"))
        # Only one worker. Atomic unlink is the consume step: even concurrent
        # callers cannot both successfully unlink the same file.
        path.unlink()
        issued = doc["issued"]
        return (doc["instance"] == instance and type(issued) in (int, float)
                and 0 <= time.time() - issued <= TTL)
    except (OSError, ValueError, KeyError, TypeError):
        return False
