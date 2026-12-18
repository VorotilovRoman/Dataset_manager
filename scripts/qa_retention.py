"""Conservative cleanup for the current disposable QA run, not user installations."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat

GIB = 1024 ** 3
MIN_FREE_GIB = 12
MARKER = ".idm-qa-fixture.json"


def disk_space(paths: dict[str, Path]) -> dict:
    result = {}
    for name, path in paths.items():
        existing = path.resolve()
        while not existing.exists():
            existing = existing.parent
        result[name] = round(shutil.disk_usage(existing).free / GIB, 2)
    return result


def require_space(paths: dict[str, Path]) -> dict:
    free = disk_space(paths)
    print("QA free GiB: " + json.dumps(free, sort_keys=True), flush=True)
    if any(value < MIN_FREE_GIB for value in free.values()):
        raise ValueError(f"Full QA needs at least {MIN_FREE_GIB} GiB free on each test volume")
    return free


def redirected(path: Path) -> bool:
    info = path.lstat()
    return (path.is_symlink()
            or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT))


def mark_fixture(folder: Path, owner: Path, stage: str) -> None:
    # This directory was just allocated with mkdtemp by the runner.
    with (folder / MARKER).open("x", encoding="utf-8") as stream:
        json.dump({"owner": str(owner.resolve()), "stage": stage}, stream)


def remove_fixture(folder: Path, base: Path, owner: Path, stage: str) -> None:
    """Never infer ownership from a name or follow junctions/reparse points."""
    if (folder.parent != base or not re.fullmatch(r"[qs][a-z0-9_]{8}", folder.name)
            or base.resolve(strict=True) != base or redirected(folder)):
        raise ValueError("Unsafe QA fixture location")
    marker = folder / MARKER
    if redirected(marker) or not marker.is_file() or marker.stat().st_size > 4096:
        raise ValueError("Unsafe fixture marker")
    if json.loads(marker.read_text(encoding="utf-8")) != {"owner": str(owner.resolve()), "stage": stage}:
        raise ValueError("QA fixture owner mismatch")
    ordinary_tree(folder)
    shutil.rmtree(folder)


def cleanup_fixtures(report: dict, owned: dict[str, Path], base: Path, owner: Path) -> dict:
    """Only remove this process's successful fixtures with copied evidence.

    A failed, blocked, timed-out or unverified stage stays intact.
    """
    result = {}
    for name, folder in owned.items():
        if report["results"].get(name, {}).get("status") != "PASS":
            result[name] = "RETAINED"
            continue
        try:
            if name == "setup-build":
                if report["results"].get("windows-setup-lifecycle", {}).get("status") != "PASS":
                    result[name] = "RETAINED"
                    continue
                evidence = owner / "setup-build" / "build-report.json"
            else:
                evidence = Path(report["artifacts"][name]) / "summary.json"
            if (evidence.parent.resolve() != evidence.parent or not evidence.is_relative_to(owner)
                    or redirected(evidence) or not evidence.is_file()):
                raise ValueError("Missing copied fixture evidence")
            if json.loads(evidence.read_text(encoding="utf-8")).get("status") != "PASS":
                raise ValueError("Fixture evidence is not passing")
            remove_fixture(folder, base, owner, name)
            result[name] = "REMOVED"
        except (OSError, ValueError, KeyError, TypeError):
            result[name] = "RETAINED_UNSAFE_OR_BUSY"
    return result

READY = ".idm-qa-retention-ready.json"
STAMP = re.compile(r"\d{8}-\d{6}-\d{6}")
SHA = re.compile(r"[a-f0-9]{40}")


def mark_completed_workspace(workspace: Path, commit: str) -> None:
    """Created only after strict evidence and exact candidate handoff succeeded."""
    with (workspace / READY).open("x", encoding="utf-8") as stream:
        json.dump({"workspace": str(workspace), "commit": commit}, stream)


def ordinary_tree(folder: Path) -> None:
    if redirected(folder) or not folder.is_dir():
        raise ValueError("Redirected QA directory")

    def walk_error(exc):
        raise exc

    for root, dirs, files in os.walk(folder, followlinks=False, onerror=walk_error):
        if any(redirected(Path(root) / name) for name in dirs + files):
            raise ValueError("Redirected entry in QA directory")


def compact_old_successes(base: Path, repo: Path) -> dict:
    """Retain every report and artifact, newest success and all failed/legacy runs.

    Only compact fresh successful runs marked after exact handoff by this runner.
    Git is responsible for unregistering worktrees; never force-remove them.
    """
    import subprocess
    from local_distribution_resume import workspace_lock

    if not base.is_dir() or base.resolve() != base or redirected(base):
        return {}
    eligible = []
    for folder in base.iterdir():
        if not STAMP.fullmatch(folder.name):
            continue
        marker, summary = folder / READY, folder / "summary.json"
        try:
            if not folder.is_dir() or redirected(folder):
                continue
            if any(redirected(p) or not p.is_file() or p.stat().st_size > 1024 * 1024
                   for p in (marker, summary)):
                continue
            ready = json.loads(marker.read_text(encoding="utf-8"))
            report = json.loads(summary.read_text(encoding="utf-8"))
            commit = report["commit"]
            if (SHA.fullmatch(commit) and SHA.fullmatch(report["previous_commit"])
                    and ready == {"workspace": str(folder), "commit": commit}
                    and report.get("workspace") == str(folder)
                    and report.get("runner_commit") == commit
                    and report.get("requested_status") == "PASS" and report.get("complete") is True
                    and report.get("resumed_from") is None
                    and not any(folder.glob("resume-*"))):
                eligible.append((folder, report))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    results = {}
    for folder, report in sorted(eligible, reverse=True)[1:]:
        try:
            with workspace_lock(folder):
                if any(folder.glob("resume-*")):
                    continue
                for name, expected in (("src", report["commit"]), ("old", report["previous_commit"])):
                    path = folder / name
                    if not path.exists() and not path.is_symlink():
                        continue
                    ordinary_tree(path)
                    actual = subprocess.check_output(
                        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True, timeout=60).strip()
                    if actual != expected:
                        raise ValueError("QA worktree identity changed")
                    subprocess.run(["git", "-C", str(repo), "worktree", "remove", str(path)],
                                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
                for name in ("venv", "browsers"):
                    path = folder / name
                    if path.exists() or path.is_symlink():
                        ordinary_tree(path)
                        shutil.rmtree(path)
                results[folder.name] = "COMPACTED"
        except (OSError, ValueError, subprocess.SubprocessError):
            results[folder.name] = "RETAINED_UNSAFE_OR_BUSY"
    return results
