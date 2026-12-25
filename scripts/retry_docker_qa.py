"""Diagnostic rerun on an explicitly selected, trusted, retained Windows QA build."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from zipfile import BadZipFile

from installed_permissions import assert_private_acl, protect_state
from install_windows import archive_identity
from qa_retention import MARKER, STAMP, ordinary_tree, require_space
from qa_triage import engine_probe, ordinary
from qa_port import available_port
from qa_volume import fixed_ntfs_roots
from run_local_distribution import (FULL_BRANCH, FULL_PREVIOUS, PORT_PREVIOUS, Gate, ROOT, check_windows_host,
                                    checked_sha, clean_env, git, upstream_minio)
from setup_bundle import MANIFEST, verify_bundle
from verify_local_setup_evidence import artifact_digest, digest, read_json, require

STAGES = ("windows-installed-providers", "windows-setup-lifecycle", "upstream-minio")


def check_engine(env):
    for attempt in range(1, 4):
        status = engine_probe(env)
        print(f"Docker readiness {attempt}/3: {status}", flush=True)
        if status == "local-linux-ready":
            return
        if not status.endswith(("TimeoutExpired", "CalledProcessError")):
            break
        if attempt < 3:
            time.sleep(5)
    raise ValueError("Docker not ready. Check Docker Desktop Linux Engine before retrying. No automatic restart.")


def check_root(run):
    base = run.parent.parent
    require(STAMP.fullmatch(run.name) and run.parent.name == "IDM-QA"
            and re.fullmatch(r"IDMQ-[a-z0-9_]{8}", base.name)
            and base.parent in set(fixed_ntfs_roots()), "Select an explicit isolated full QA run")
    require(all(ordinary(path) for path in (base, run.parent, run)), "Unsafe QA path")
    assert_private_acl(base, run.parent, run)
    return base


def verify_inputs(run):
    doc = read_json(run / "summary.json")
    commit = checked_sha(doc["commit"])
    require(doc["workspace"] == str(run) and doc["complete"] is True
            and doc["requested_status"] == "FAIL" and doc["runner_commit"] == commit
            and doc.get("resumed_from") is None and doc["previous_commit"] in (FULL_PREVIOUS, PORT_PREVIOUS),
            "Expected a fresh failed run with the pinned upgrade baseline")
    require(git(ROOT, "merge-base", "HEAD", commit) == commit, "Prior source is not an ancestor")
    for stage in ("zip-current", "zip-previous", "zip-identical", "zip-verify", "setup-build"):
        require(doc["results"][stage]["status"] == "PASS", "Missing prerequisite: " + stage)
    require(all(doc["results"][stage]["status"] in {"FAIL", "ERROR", "TIMEOUT", "BLOCKED"}
                for stage in STAGES), "Expected all three Docker-dependent stages to be unresolved")
    for folder in ("zip-current", "zip-repeat", "zip-previous", "setup-build"):
        ordinary_tree(run / folder)
    name = "Dataset_manager-candidate-" + commit[:12] + ".zip"
    current = run / "zip-current" / name
    previous = run / "zip-previous" / ("Dataset_manager-candidate-" + doc["previous_commit"][:12] + ".zip")
    zip_sha = artifact_digest(current)
    require(artifact_digest(run / "zip-repeat" / name) == zip_sha, "ZIP copies differ")
    for path, expected in ((current, commit), (previous, doc["previous_commit"])):
        require(archive_identity(path) == ("candidate-" + expected[:12], expected), "Wrong archive identity")
    report = run / "setup-build/build-report.json"
    build = read_json(report)
    setup = report.parent / "dist" / ("DatasetManager-candidate-" + commit[:12] + "-Setup.exe")
    require(build["commit"] == commit and build["status"] == "PASS" and build["stage"] == "complete"
            and build["zip_sha256"] == zip_sha and build["setup"] == setup.name
            and artifact_digest(setup) == build["setup_sha256"], "Setup identity mismatch")
    work = Path(build["work_directory"])
    require(work.parent == run.parent.parent / "IQ" and re.fullmatch(r"s[a-z0-9_]{8}", work.name)
            and ordinary(work) and read_json(work / MARKER) == {"owner": str(run), "stage": "setup-build"},
            "Untrusted or removed Setup work directory")
    bundle = work / "payload"
    ordinary_tree(bundle)
    require(digest(bundle / MANIFEST) == build["bundle_manifest_sha256"], "Payload manifest changed")
    manifest = verify_bundle(bundle)
    require(manifest["commit"] == commit and manifest["archive"] == name
            and digest(bundle / "release" / name) == zip_sha, "Embedded ZIP mismatch")
    return commit, current, previous, setup, report, zip_sha, build["setup_sha256"], doc["previous_commit"]


def retry(run):
    check_windows_host()
    require(git(ROOT, "branch", "--show-current") == FULL_BRANCH and not git(ROOT, "status", "--porcelain"),
            "Expected clean distribution branch")
    runner = checked_sha(git(ROOT, "rev-parse", "HEAD"))
    base = check_root(run)
    print(f"Diagnostic only. Runner {runner}, retained run {run.name}", flush=True)
    require_space({"qa": base})
    # Refuse a stalled or nonlocal engine before downloads, execution or test installations.
    env = clean_env(run)
    check_engine(env)
    commit, current, previous, setup, report, zip_sha, setup_sha, baseline = verify_inputs(run)
    require(available_port() == 8000 or baseline == PORT_PREVIOUS, "Retained legacy ZIP requires 8000")
    print(f"Verified retained artifacts: {commit}. No release acceptance.", flush=True)
    out = Path(tempfile.mkdtemp(prefix="retry-", dir=base))
    protect_state(out)
    (out / "empty.npmrc").touch()
    env = clean_env(out)
    env.update(TMP=str(out), TEMP=str(out), LOCALAPPDATA=str(out))
    gate = Gate(out, commit, baseline)
    gate.report.update(scope="diagnostic-only", runner_commit=runner, original_run=run.name,
                       minio_source=runner, setup_sha256=setup_sha, zip_sha256=zip_sha)
    gate.full_run = True  # check copied summaries and remove only verified, successful fixtures
    gate.publish()
    print("Diagnostic report:", out / "summary.json", flush=True)
    with tempfile.TemporaryDirectory(prefix="env-", dir=out) as temp:
        py = Path(temp) / "Scripts/python.exe"
        for name, command in (
            ("venv", [sys.executable, "-m", "venv", temp]),
            ("pip-bootstrap", [py, "-m", "pip", "--isolated", "install", "pip==26.3.1"]),
            ("dependencies", [py, "-m", "pip", "--isolated", "install", "-r", "backend/requirements-dev.txt"]),
            ("dependency-check", [py, "scripts/check_test_dependencies.py"]),
        ):
            if not gate.step(name, command, ROOT, timeout=1800, env=env):
                return gate.finish()
        gate.windows_step(STAGES[0], [py, "scripts/test_windows_installed_providers.py", "--archive",
                          current, "--commit", commit, "--confirm-disposable"], ROOT, "installed-providers",
                          out / "IQ", env=env)
        gate.windows_step(STAGES[1], [py, "scripts/test_windows_distribution.py", "--setup", setup,
                          "--sha256", setup_sha, "--zip-sha256", zip_sha, "--commit", commit,
                          "--confirm-disposable", "--with-managed-providers", "--previous-archive", previous,
                          "--previous-commit", baseline, "--setup-build-report", report],
                          ROOT, "setup-lifecycle", out / "IQ", env=env)
        upstream_minio(gate, py, ROOT, env)
        gate.report["docker_after_minio"] = engine_probe(env)
        print("Docker after MinIO:", gate.report["docker_after_minio"], flush=True)
    return gate.finish()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", required=True, type=Path)
    parser.add_argument("--confirm-disposable", required=True, action="store_true")
    args = parser.parse_args()
    try:
        sys.exit(retry(args.prior))
    except (OSError, ValueError, KeyError, RuntimeError, TypeError, BadZipFile, subprocess.SubprocessError) as exc:
        print("[DOCKER RETRY ERROR]", str(exc) if type(exc) is ValueError else type(exc).__name__, file=sys.stderr)
        sys.exit(2)
