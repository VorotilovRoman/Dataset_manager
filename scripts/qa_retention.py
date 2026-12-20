"""Conservative cleanup for the current disposable QA run, not user installations."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat
import time

GIB = 1024 ** 3
MIN_FREE_GIB = 12
MARKER = ".idm-qa-fixture.json"


def disk_space(paths: dict[str, Path]) -> dict:
    result = {}
    for name, path in paths.items():
        existing = path.resolve()
        while not existing.exists():
            if existing == existing.parent:
                raise ValueError(f"QA volume unavailable: {name}")
            existing = existing.parent
        result[name] = (shutil.disk_usage(existing).free * 100 // GIB) / 100
    return result


def inventory_size(folder: Path, *, seconds: float = 8) -> dict:
    """Bounded read-only logical size, never traverse a reparse point or expose names."""
    deadline = time.monotonic() + seconds
    total = count = 0
    partial = False
    try:
        if not folder.exists():
            return {"logical_gib": 0.0, "files": 0, "partial": False}
        if redirected(folder) or folder.resolve() != folder or not folder.is_dir():
            return {"logical_gib": 0.0, "files": 0, "partial": True}
        pending = [folder]
        while pending:
            if time.monotonic() >= deadline:
                partial = True
                break
            current = pending.pop()
            try:
                with os.scandir(current) as entries:
                    for entry in entries:
                        if time.monotonic() >= deadline:
                            return {"logical_gib": round(total / GIB, 2), "files": count, "partial": True}
                        try:
                            info = entry.stat(follow_symlinks=False)
                            if (stat.S_ISLNK(info.st_mode)
                                    or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                                partial = True
                            elif stat.S_ISDIR(info.st_mode):
                                pending.append(Path(entry.path))
                            elif stat.S_ISREG(info.st_mode):
                                total += info.st_size
                                count += 1
                        except OSError:
                            partial = True
            except OSError:
                partial = True
    except OSError:
        partial = True
    return {"logical_gib": round(total / GIB, 2), "files": count, "partial": partial}


def storage_inventory(local: Path) -> dict:
    return {name: inventory_size(local / name) for name in ("IDM-QA", "IDM-QA-DIAG", "IQ")}


class InsufficientSpace(ValueError):
    pass


def require_space(paths: dict[str, Path]) -> dict:
    free = disk_space(paths)
    print("QA free GiB: " + json.dumps(free, sort_keys=True), flush=True)
    if any(value < MIN_FREE_GIB for value in free.values()):
        raise InsufficientSpace(f"Full QA needs at least {MIN_FREE_GIB} GiB free on each test volume. "
                                f"Largest shortfall: {MIN_FREE_GIB - min(free.values()):.2f} GiB")
    return free


def redirected(path: Path) -> bool:
    info = path.lstat()
    return (path.is_symlink()
            or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT))


def mark_fixture(folder: Path, owner: Path, stage: str) -> None:
    # This directory was just allocated with mkdtemp by the runner.
    with (folder / MARKER).open("x", encoding="utf-8") as stream:
        json.dump({"owner": str(owner.resolve()), "stage": stage}, stream)


def verify_offline_payload(payload: Path, build: dict) -> None:
    from setup_bundle import MANIFEST, digest, verify_bundle

    ordinary_tree(payload)
    if digest(payload / MANIFEST) != build["bundle_manifest_sha256"]:
        raise ValueError("W06 manifest mismatch")
    manifest = verify_bundle(payload)
    archive = "Dataset_manager-candidate-" + build["commit"][:12] + ".zip"
    if (manifest["commit"] != build["commit"] or manifest["archive"] != archive
            or manifest["files"]["release/" + archive] != build["zip_sha256"]):
        raise ValueError("W06 candidate identity mismatch")


def preserve_offline_payload(folder: Path, owner: Path, build: dict) -> None:
    import errno

    source = folder / "payload"
    target = owner / "setup-build" / "payload"
    if (Path(build["work_directory"]) != folder or not re.fullmatch(r"s[a-z0-9_]{8}", folder.name)
            or os.path.lexists(target) or redirected(target.parent)
            or {item.name for item in folder.iterdir()} != {MARKER, "staging", "payload"}):
        raise ValueError("Unsafe W06 payload transfer")
    verify_offline_payload(source, build)
    try:
        source.rename(target)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        shutil.copytree(source, target)
    verify_offline_payload(target, build)


def remove_fixture(folder: Path, base: Path, owner: Path, stage: str, build: dict | None = None) -> None:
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
    if stage == "setup-build":
        if build is None:
            raise ValueError("Setup evidence required")
        preserve_offline_payload(folder, owner, build)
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
                if (report.get("requested_status") != "PASS" or
                        report["results"].get("windows-setup-lifecycle", {}).get("status") != "PASS"):
                    result[name] = "RETAINED"
                    continue
                evidence = owner / "setup-build" / "build-report.json"
            else:
                evidence = Path(report["artifacts"][name]) / "summary.json"
            if (evidence.parent.resolve() != evidence.parent or not evidence.is_relative_to(owner)
                    or redirected(evidence) or not evidence.is_file()):
                raise ValueError("Missing copied fixture evidence")
            from distribution_diagnostics import read_json
            data = read_json(evidence)
            if data.get("status") != "PASS" or data.get("commit") != report.get("commit"):
                raise ValueError("Fixture evidence is not passing")
            remove_fixture(folder, base, owner, name, data)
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


def verify_handoff(folder: Path, commit: str) -> None:
    from release_candidate import build_manifest, check_candidate, ordinary, read_json

    handoff = ordinary(folder.parent / ("handoff-" + folder.name), directory=True)
    candidate = ordinary(handoff / "candidate", directory=True)
    expected, _ = build_manifest(folder, commit)
    info = read_json(ordinary(handoff / "handoff.json"))
    actual = check_candidate(candidate, commit, info["manifest_sha256"])
    if actual != expected or actual["node_policy"] != "exact":
        raise ValueError("Candidate does not match QA evidence")


def validate_caches(folder: Path) -> None:
    env = folder / "venv"
    browsers = folder / "browsers"
    if (not (env / "pyvenv.cfg").is_file() or not (env / "Scripts/python.exe").is_file()
            or not (browsers / ".links").is_dir()
            or any(item.name.lower() not in {"include", "lib", "scripts", "share", "pyvenv.cfg", ".gitignore"}
                   for item in env.iterdir())
            or any(not item.is_dir() or not re.fullmatch(
                r"\.links|(?:chromium|chromium_headless_shell|ffmpeg|winldd)-[0-9]+", item.name)
                for item in browsers.iterdir())):
        raise ValueError("Unrecognized QA dependencies")


def historical_fixtures(folder: Path, report: dict) -> dict:
    """Recover only installations recorded by this run, under its own IQ sibling."""
    from verify_local_setup_evidence import digest, read_json

    base = folder.parent.parent / "IQ"
    if not base.exists() or redirected(base) or base.resolve(strict=True) != base:
        return {}
    stages = {"windows-zip-lifecycle": "zip-lifecycle", "windows-client-e2e": "client-e2e",
              "windows-installed-providers": "installed-providers", "windows-setup-lifecycle": "setup-lifecycle",
              "setup-build": "setup-build"}
    result = {}
    for stage, relative in stages.items():
        try:
            if report.get("fixture_cleanup", {}).get(stage) == "REMOVED":
                continue  # Never adopt a recreated directory.
            evidence = folder / relative
            if redirected(evidence):
                raise ValueError("Redirected evidence")
            if stage == "setup-build":
                work = Path(read_json(evidence / "build-report.json")["work_directory"])
                allowed = {MARKER, "staging", "payload"}
                prefix = "s"
            else:
                target = Path(report["windows_test_dirs"][stage])
                if target.name != "i" or report["artifacts"][stage] != str(evidence):
                    raise ValueError("Unexpected installation path")
                work = target.parent
                allowed = {MARKER, "i"}
                prefix = "q"
            if work.parent != base or not re.fullmatch(prefix + r"[a-z0-9_]{8}", work.name):
                raise ValueError("Unexpected QA directory")
            if not os.path.lexists(work):
                continue
            if redirected(work) or {entry.name for entry in work.iterdir()} != allowed:
                raise ValueError("Unexpected fixture contents")
            if stage != "setup-build" and (redirected(work / "i") or
                    digest(work / "i/summary.json") != digest(evidence / "summary.json")):
                raise ValueError("Installation summary changed")
            result.update(cleanup_fixtures(report, {stage: work}, base, folder))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
            result[stage] = "RETAINED_UNVERIFIED"
    return result


def compact_old_successes(base: Path, repo: Path, *, reclaim_legacy: bool = False,
                          completed: Path | None = None, history_fixtures: dict | None = None) -> dict:
    """Retain every report and artifact, newest success and all failed/legacy runs.

    By default only compact fresh successful runs marked after exact handoff.
    Explicit legacy opt-in requires full evidence verification; it never deletes
    failed, incomplete, custom-named or resumed workspaces.
    An explicit completed run is handled alone, even if newest, after checking
    its marker and candidate. History mode also admits verified legacy runs.
    Git is responsible for unregistering worktrees; never force-remove them.
    """
    import subprocess
    from local_distribution_resume import workspace_lock

    if not base.is_dir() or base.resolve() != base or redirected(base):
        return {}
    eligible = []
    if completed is not None and (completed.parent != base or base.name != "IDM-QA"):
        return {}
    for folder in ([completed] if completed is not None else base.iterdir()):
        if not STAMP.fullmatch(folder.name):
            continue
        marker, summary = folder / READY, folder / "summary.json"
        try:
            if not folder.is_dir() or redirected(folder):
                continue
            if redirected(summary) or not summary.is_file() or summary.stat().st_size > 1024 * 1024:
                continue
            report = json.loads(summary.read_text(encoding="utf-8"))
            commit = report["commit"]
            marked = False
            if marker.exists() or marker.is_symlink():
                if redirected(marker) or not marker.is_file() or marker.stat().st_size > 4096:
                    continue
                marked = json.loads(marker.read_text(encoding="utf-8")) == {"workspace": str(folder), "commit": commit}
                if not marked:
                    continue
            if (SHA.fullmatch(commit) and SHA.fullmatch(report["previous_commit"])
                    and report.get("workspace") == str(folder)
                    and report.get("runner_commit") == commit
                    and report.get("requested_status") == "PASS" and report.get("complete") is True
                    and report.get("resumed_from") is None
                    and not any(folder.glob("resume-*"))):
                eligible.append((folder, report, marked))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    results = {}
    for folder, report, marked in (eligible if completed is not None else sorted(eligible, reverse=True)[1:]):
        if not marked and (not reclaim_legacy or (completed is not None and history_fixtures is None)):
            continue
        try:
            with workspace_lock(folder):
                if any(folder.glob("resume-*")):
                    continue
                check_full = marked and (completed is not None or "results" in report)
                if (redirected(folder / "summary.json")
                        or json.loads((folder / "summary.json").read_text(encoding="utf-8")) != report
                        or os.path.lexists(folder / READY) != marked):
                    raise ValueError("Workspace changed")
                clean = not any(os.path.lexists(folder / key) for key in ("old", "src", "venv", "browsers"))
                if check_full:
                    if (redirected(folder / READY) or json.loads((folder / READY).read_text(encoding="utf-8")) != {
                            "workspace": str(folder), "commit": report["commit"]}):
                        raise ValueError("Workspace changed")
                    if clean and history_fixtures is None:
                        results[folder.name] = "ALREADY_CLEAN"
                        continue
                    try:
                        verify_handoff(folder, report["commit"])
                    except Exception:
                        results[folder.name] = "RETAINED_UNVERIFIED_HANDOFF"
                        continue
                if not marked:
                    if os.path.lexists(base / ("handoff-" + folder.name)):
                        results[folder.name] = "RETAINED_MISSING_MARKER"
                        continue
                    # Check the retained exact ZIP/Setup, hashes and mandatory summaries.
                    # Refuse old formats that cannot satisfy this verifier.
                    from verify_local_setup_evidence import verify
                    try:
                        verify(folder, report["commit"], require_expanded=True)
                    except Exception:
                        results[folder.name] = "RETAINED_UNVERIFIED_LEGACY"
                        continue
                if history_fixtures is not None and completed is not None:
                    iq = base.parent / "IQ"
                    if not repo.is_relative_to(iq) and not iq.is_relative_to(repo):
                        history_fixtures.update(historical_fixtures(folder, report))
                    if clean:
                        results[folder.name] = "ALREADY_CLEAN"
                        continue
                strict = check_full or not marked
                if strict:
                    records = subprocess.check_output(
                        ["git", "-C", str(repo), "worktree", "list", "--porcelain", "-z"],
                        encoding="utf-8", timeout=60).split("\0\0")
                    registrations = {Path(record.split("\0")[0][9:]) for record in records
                                     if record.startswith("worktree ") and "detached" in record.split("\0")
                                     and not any(f.startswith("locked") for f in record.split("\0"))}
                # Validate both checkouts and caches before removing either checkout.
                # Git worktree remove can silently discard ignored files (.env, databases).
                checkouts = []
                for name in ("venv", "browsers"):
                    cache = folder / name
                    if cache.exists() or cache.is_symlink():
                        ordinary_tree(cache)
                if check_full or history_fixtures is not None:
                    validate_caches(folder)
                for name, expected in (("src", report["commit"]), ("old", report["previous_commit"])):
                    path = folder / name
                    if strict and path not in registrations:
                        raise ValueError("Expected a registered detached QA worktree")
                    if not path.exists() and not path.is_symlink():
                        if strict:
                            raise ValueError("Missing QA worktree")
                        continue
                    ordinary_tree(path)
                    actual = subprocess.check_output(
                        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True, timeout=60).strip()
                    if actual != expected:
                        raise ValueError("QA worktree identity changed")
                    state = subprocess.check_output(
                        ["git", "-C", str(path), "status", "--porcelain=v1", "--ignored=matching",
                         "--untracked-files=normal", "-z"], timeout=60)
                    for entry in state.split(b"\0"):
                        if not entry:
                            continue
                        generated = {b"frontend/node_modules/", b"frontend/dist/", b".pytest_cache/",
                                     b".ruff_cache/", b"frontend/test-results/", b"frontend/playwright-report/"}
                        if not entry.startswith(b"!! ") or not (
                                entry[3:] in generated or entry[3:].split(b"/")[-2:] == [b"__pycache__", b""]):
                            raise ValueError("Unexpected local files in QA checkout")
                    checkouts.append(path)
                for path in checkouts:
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


def cleanup_completed(folder: Path, repo: Path) -> str:
    try:
        if not folder.is_absolute() or folder.resolve(strict=True) != folder or ".." in folder.parts:
            raise ValueError("Expected an absolute ordinary run directory")
        before = disk_space({"qa": folder})["qa"]
        result = compact_old_successes(folder.parent, repo, completed=folder)
        status = result.get(folder.name, "RETAINED_NOT_ELIGIBLE")
        print(f"QA free GiB: {before} -> {disk_space({'qa': folder})['qa']}", flush=True)
    except (OSError, ValueError, RuntimeError):
        status = "RETAINED_UNSAFE_OR_BUSY"
    print("QA workspace cleanup: " + status, flush=True)
    return status


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Remove only verified disposable QA worktrees and dependencies")
    parser.add_argument("--completed", required=True, type=Path)
    outcome = cleanup_completed(parser.parse_args().completed, Path(__file__).resolve().parents[1])
    raise SystemExit(0 if outcome in {"COMPACTED", "ALREADY_CLEAN"} else 1)
