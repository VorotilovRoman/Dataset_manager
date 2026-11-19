"""Read-only scan of reachable Git history; never prints credential contents.

A lightweight pre-publication guardrail, not a complete secret-scanning audit.
Requires a full Git checkout (CI sets fetch-depth: 0).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import PurePosixPath

MAX_BYTES = 8 * 1024 * 1024
SIGNATURES = {
    "private-key header": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "GitHub access token": re.compile(
        rb"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|github_pat_[A-Za-z0-9_]{25,}"
    ),
    "AWS access key": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "Yandex OAuth token": re.compile(rb"\by0__[A-Za-z0-9_-]{18,}"),
}


def git(*args: str, input_data: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", *args], input=input_data, check=True, capture_output=True,
    ).stdout


def private_path(path: str) -> bool:
    name = PurePosixPath(path).name.lower()
    return (
        name == ".env"
        or (name.startswith(".env.") and name != ".env.example")
        or name == "storage-profiles.local.json"
        or name.endswith((".pem", ".p12", ".pfx", ".db", ".sqlite", ".sqlite3"))
        or name in {"id_rsa", "id_ed25519"}
    )


def main() -> int:
    try:
        mapping: dict[str, set[str]] = {}
        for line in git("rev-list", "--objects", "--all").decode().splitlines():
            sha, _, path = line.partition(" ")
            if path:
                mapping.setdefault(sha, set()).add(path)
        if not mapping:
            print("[AUDIT ERROR] No tracked Git history visible")
            return 2
        metadata = git(
            "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)",
            input_data=("\n".join(mapping) + "\n").encode(),
        ).decode().splitlines()
        findings: set[tuple[str, str, str]] = set()
        checked = 0
        for row in metadata:
            sha, kind, size = row.split()
            if kind != "blob":
                continue
            paths = mapping[sha]
            for path in paths:
                if private_path(path):
                    findings.add((sha[:12], path, "private path"))
            if int(size) > MAX_BYTES:
                continue
            payload = git("cat-file", "blob", sha)
            if b"\x00" in payload[:512]:
                continue
            checked += 1
            for issue, pattern in SIGNATURES.items():
                if pattern.search(payload):
                    for path in paths:
                        findings.add((sha[:12], path, issue))
        if findings:
            for sha, path, issue in sorted(findings):
                print(f"[AUDIT FAIL] {sha} {path}: {issue}")
            print("No credential values were printed. Inspect before publishing.")
            return 1
        print(f"[AUDIT PASS] {checked} tracked text blobs; no known secret patterns/private files")
        return 0
    except (OSError, ValueError, UnicodeDecodeError, subprocess.CalledProcessError):
        print("[AUDIT ERROR] Git history unavailable or scan failed", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
