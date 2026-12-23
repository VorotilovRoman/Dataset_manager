"""Check local payloads for every reachable LFS pointer. Never execute payloads."""
from hashlib import sha256
from pathlib import Path
import re
import sys

from audit_git_history import git, scan_chunk


def verify(path, oid):
    digest = sha256()
    issues = set()
    tail = b""
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            data = tail + chunk
            issues.update(scan_chunk(data))
            tail = data[-512:]
    if digest.hexdigest() != oid:
        issues.add("SHA256 mismatch")
    return issues


def main():
    media = next(line.split("=", 1)[1] for line in git("lfs", "env").decode().splitlines()
                 if line.startswith("LocalMediaDir="))
    oids = {line.split()[0] for line in git("lfs", "ls-files", "--all", "--long").decode().splitlines()}
    if not oids or git("rev-parse", "--is-shallow-repository").strip() != b"false":
        return 2
    failed = False
    for oid in sorted(oids):
        if not re.fullmatch("[a-f0-9]{64}", oid):
            return 2
        try:
            issues = verify(Path(media) / oid[:2] / oid[2:4] / oid, oid)
        except OSError:
            issues = {"missing or unreadable payload"}
        print(oid[:12], sorted(issues) if issues else "OK")
        failed |= bool(issues)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
