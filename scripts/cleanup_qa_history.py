"""Discover previous Windows QA runs. Only reclaim verified disposable content."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from installed_permissions import assert_private_acl
from qa_retention import STAMP, compact_old_successes, disk_space, redirected
from qa_volume import fixed_ntfs_roots

ROOT = Path(__file__).resolve().parents[1]
ERRORS = (OSError, RuntimeError, ValueError, subprocess.SubprocessError)


def ordinary(path: Path) -> bool:
    return path.is_absolute() and not redirected(path) and path.is_dir() and path.resolve(strict=True) == path


def locations(local, drives):
    yield local, False
    for drive in drives:
        try:
            for item in drive.iterdir():
                if re.fullmatch(r"IDMQ-[a-z0-9_]{8}", item.name):
                    yield item, True
        except ERRORS:
            print(f"QA {drive}: SCAN_UNAVAILABLE", flush=True)


def scan(local: Path, drives, repo: Path) -> dict:
    results = {}
    for root, private in locations(local, drives):
        base = root / "IDM-QA"
        try:
            if not ordinary(root) or not base.exists() or not ordinary(base):
                continue
            if private:
                assert_private_acl(root, base)
            before = disk_space({"qa": base})["qa"]
            for run in sorted(base.iterdir()):
                if not STAMP.fullmatch(run.name):
                    continue
                fixtures = {}
                try:
                    if not ordinary(run) or run.is_relative_to(repo) or repo.is_relative_to(run):
                        raise ValueError("Unsafe run path")
                    result = compact_old_successes(base, repo, completed=run, reclaim_legacy=True,
                                                   history_fixtures=fixtures)
                    status = result.get(run.name, "RETAINED_NOT_ELIGIBLE")
                except ERRORS:
                    status = "RETAINED_UNSAFE_OR_BUSY"
                results[str(run)] = {"workspace": status, "fixtures": fixtures}
                print(f"QA {run}: " + json.dumps(results[str(run)], sort_keys=True), flush=True)
            after = disk_space({"qa": base})["qa"]
            print(f"QA {root} free GiB: {before} -> {after}", flush=True)
        except ERRORS:
            print(f"QA {root}: SCAN_UNAVAILABLE", flush=True)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cleanup-all", action="store_true", required=True)
    parser.parse_args()
    if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
        parser.error("Windows and LOCALAPPDATA required")
    results = scan(Path(os.environ["LOCALAPPDATA"]), fixed_ntfs_roots(), ROOT)
    removed = sum(status == "REMOVED" for run in results.values() for status in run["fixtures"].values())
    compacted = sum(run["workspace"] == "COMPACTED" for run in results.values())
    print(f"QA runs inspected: {len(results)}, workspaces compacted: {compacted}, fixtures removed: {removed}")


if __name__ == "__main__":
    main()
