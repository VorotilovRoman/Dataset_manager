"""Prepare and check exact tested release candidates; never publish or authorize.

Independent Windows review is an operator assertion with hashed evidence, not
an automated attestation. Keep QA logs and review evidence private.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import stat
from zipfile import BadZipFile

from verify_local_setup_evidence import digest, read_json, require, verify

MANIFEST = "candidate-manifest.json"
BUILD_DIGESTS = ("runtime_archive_sha256", "iscc_sha256", "bundle_manifest_sha256")
MANIFEST_FIELDS = frozenset((
    "format", "commit", "version", "previous_commit", "previous_zip_sha256", "artifacts",
    *BUILD_DIGESTS, "local_evidence", "passed_steps", "node_policy", "full_windows_acceptance",
    "license_review", "publication_authorized",
))
NODE_POLICIES = ("exact", "allow-newer-same-major")
REVIEW_CHECKS = (
    "W01-build-inventory", "W02-clean-offline-install",
    "W03-reboot-web-qt-crud", "W04-local-remote-providers-tls",
    "W05-acl-registry-shortcuts-ownership", "W06-two-release-update-interruption",
    "W06-offline-network-isolation", "W07-apps-cmd-uninstall-busy-files",
    "W08-verified-recovery-graph", "W09-regression-and-skips",
    "license-redistribution-review", "installer-signature-policy",
)


def sha(value, size=64):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{" + str(size) + "}", value) is not None


def ordinary(path: Path, *, directory=False):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)),
            "Expected ordinary directory or file")
    return path


def separate(a: Path, b: Path):
    require(not (a.is_relative_to(b) or b.is_relative_to(a)), "Input and output must be separate")


def write_new(path: Path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=True)
        stream.write("\n")


def artifact_names(commit):
    require(sha(commit, 40), "Expected full source SHA")
    version = "candidate-" + commit[:12]
    archive = "Dataset_manager-" + version + ".zip"
    setup = "DatasetManager-" + version + "-Setup.exe"
    return (archive, setup, "license-inventory.json", archive + ".sha256", setup + ".sha256")


def build_manifest(qa: Path, commit: str):
    # Check directories before the verifier opens files through them. In particular,
    # do not package data reached by a redirected artifact directory/junction.
    ordinary(qa, directory=True)
    for relative in ("zip-current", "zip-repeat", "zip-previous", "setup-build",
                     "setup-build/dist", "setup-lifecycle", "zip-lifecycle",
                     "client-e2e", "installed-providers"):
        path = qa / relative
        if path.exists() or path.is_symlink():
            ordinary(path, directory=True)
    report = verify(qa, commit, require_recovery=True)
    require(report["passed_steps"] == 35 and report["license_review"] == "NOT_REVIEWED",
            "Unexpected local QA scope")
    require(report["publication_authorized"] is False
            and report["full_windows_acceptance"] == "NOT_RUN", "Unexpected local QA status")
    names = artifact_names(commit)
    sources = (qa / "zip-current" / names[0],
               qa / "setup-build" / "dist" / names[1],
               qa / "setup-build" / "dist" / names[2],
               qa / "zip-current" / names[3],
               qa / "setup-build" / "dist" / names[4])
    for index in (0, 1):
        sidecar = ordinary(sources[index + 3])
        expected = report[("zip_sha256", "setup_sha256")[index]]
        require(sidecar.read_text(encoding="ascii").strip() == f"{expected}  {names[index]}",
                "Artifact checksum sidecar changed")
    hashes = (report["zip_sha256"], report["setup_sha256"], report["license_inventory_sha256"],
              digest(sources[3]), digest(sources[4]))
    require(all(sha(value) for value in hashes), "Invalid artifact digest")
    for path, expected in zip(sources, hashes):
        ordinary(path)
        require(digest(path) == expected, "Source artifact changed")
    policy = report["node_toolchain"]["policy"]
    require(policy in NODE_POLICIES, "Unexpected Node policy")
    require(sha(report["previous_commit"], 40) and report["previous_commit"] != commit
            and sha(report["previous_zip_sha256"]), "Invalid previous release")
    for key in BUILD_DIGESTS:
        require(sha(report[key]), "Invalid build digest")
    manifest = {
        "format": 1, "commit": commit, "version": "candidate-" + commit[:12],
        "previous_commit": report["previous_commit"], "previous_zip_sha256": report["previous_zip_sha256"],
        "artifacts": dict(zip(names, hashes)),
        "runtime_archive_sha256": report["runtime_archive_sha256"],
        "iscc_sha256": report["iscc_sha256"],
        "bundle_manifest_sha256": report["bundle_manifest_sha256"],
        "local_evidence": "PASS", "passed_steps": 35, "node_policy": policy,
        "full_windows_acceptance": "NOT_RUN", "license_review": "NOT_REVIEWED",
        "publication_authorized": False,
    }
    return manifest, sources


def check_candidate(root: Path, commit: str, manifest_sha: str):
    names = artifact_names(commit)
    require(sha(manifest_sha), "Expected independently recorded manifest SHA-256")
    ordinary(root, directory=True)
    require({p.name for p in root.iterdir()} == {*names, MANIFEST}, "Unexpected candidate file set")
    path = ordinary(root / MANIFEST)
    require(digest(path) == manifest_sha, "Candidate manifest digest mismatch")
    data = read_json(path)
    require(set(data) == MANIFEST_FIELDS
            and type(data.get("format")) is int and data["format"] == 1 and data.get("commit") == commit
            and data.get("version") == "candidate-" + commit[:12]
            and data.get("local_evidence") == "PASS"
            and type(data.get("passed_steps")) is int and data["passed_steps"] == 35
            and data.get("full_windows_acceptance") == "NOT_RUN"
            and data.get("license_review") == "NOT_REVIEWED"
            and data.get("publication_authorized") is False, "Unexpected candidate identity or status")
    require(data["node_policy"] in NODE_POLICIES and sha(data["previous_commit"], 40)
            and data["previous_commit"] != commit and sha(data["previous_zip_sha256"])
            and all(sha(data[key]) for key in BUILD_DIGESTS), "Unexpected candidate build identity")
    files = data.get("artifacts")
    require(isinstance(files, dict) and set(files) == set(names), "Unexpected artifact inventory")
    for name in names:
        require(sha(files[name]) and digest(ordinary(root / name)) == files[name],
                "Candidate artifact digest mismatch: " + name)
    for index in (0, 1):
        require((root / names[index + 3]).read_text(encoding="ascii").strip()
                == f"{files[names[index]]}  {names[index]}", "Candidate sidecar mismatch")
    return data


def prepare(qa: Path, commit: str, out: Path, *, require_exact=False):
    ordinary(qa, directory=True)
    qa, out = qa.resolve(strict=True), out.absolute()
    require(not out.exists() and not out.is_symlink(), "Choose a new candidate directory")
    separate(qa, out.resolve())
    separate(Path(__file__).resolve().parents[1], out.resolve())
    manifest, sources = build_manifest(qa, commit)
    if require_exact:
        require(manifest["node_policy"] == "exact", "Strict Node toolchain gate not passed")
    out.mkdir(exist_ok=False)
    for source in sources:
        with source.open("rb") as src, (out / source.name).open("xb") as dest:
            shutil.copyfileobj(src, dest)
    write_new(out / MANIFEST, manifest)
    expected = digest(out / MANIFEST)
    check_candidate(out, commit, expected)
    return {"status": "CANDIDATE_PREPARED", "commit": commit,
            "manifest_sha256": expected, "node_policy": manifest["node_policy"],
            "publication_authorized": False}


def review_template(root: Path, commit: str, manifest_sha: str, out: Path):
    check_candidate(root, commit, manifest_sha)
    separate(root.resolve(), out.resolve())
    review = {
        "format": 1, "commit": commit, "manifest_sha256": manifest_sha,
        "reviewer": "", "checks": {
            name: {"status": "NOT_RUN", "file": "", "sha256": ""} for name in REVIEW_CHECKS
        },
    }
    write_new(out, review)


def windows_checker_command(root: Path, commit: str, manifest_sha: str, *, require_clean_offline=False):
    """Run this trusted repository script with process-only RemoteSigned policy."""
    require(sha(commit, 40) and sha(manifest_sha), "Expected full source and manifest SHA")
    script = Path(__file__).with_name("verify_candidate_windows.ps1")
    args = ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "RemoteSigned", "-File", str(script),
            "-Candidate", str(root), "-Commit", commit, "-ManifestSha256", manifest_sha]
    if require_clean_offline:
        args.append("-RequireCleanOffline")
    return args


def prepare_handoff(qa: Path, commit: str, verifier: Path):
    """Create the exact candidate and an unfilled independent review, without rebuilding."""
    qa = ordinary(qa, directory=True).resolve(strict=True)
    ordinary(verifier)
    handoff = qa.parent / ("handoff-" + qa.name)
    separate(qa, handoff.resolve())
    handoff.mkdir(exist_ok=False)
    root = handoff / "candidate"
    result = prepare(qa, commit, root, require_exact=True)
    review_template(root, commit, result["manifest_sha256"], handoff / "review.json")
    script = handoff / "verify_candidate_windows.ps1"
    expected = digest(verifier)
    with verifier.open("rb") as src, script.open("xb") as dest:
        shutil.copyfileobj(src, dest)
    require(digest(script) == expected, "Windows verifier copy changed")
    info = {**result, "candidate": "candidate", "review": "review.json",
            "verifier": script.name, "verifier_sha256": expected,
            "full_windows_acceptance": "NOT_RUN"}
    write_new(handoff / "handoff.json", info)
    return handoff, info


def evidence_filename(filename):
    return (isinstance(filename, str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", filename) is not None
            and not filename.endswith(".")
            and re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", filename.split(".", 1)[0], re.I)
            is None)


def assess(qa: Path, root: Path, commit: str, manifest_sha: str, review: Path, evidence: Path):
    data = check_candidate(root, commit, manifest_sha)
    ordinary(qa, directory=True)
    expected, _ = build_manifest(qa.resolve(strict=True), commit)
    require(data == expected, "Candidate no longer matches verified QA")
    require(data["node_policy"] == "exact", "Strict Node toolchain gate not passed")
    separate(root.resolve(), evidence.resolve())
    ordinary(evidence, directory=True)
    doc = read_json(ordinary(review))
    reviewer = doc.get("reviewer")
    require(doc.get("format") == 1 and doc.get("commit") == commit
            and doc.get("manifest_sha256") == manifest_sha
            and isinstance(reviewer, str) and 0 < len(reviewer.strip()) <= 256,
            "Independent review identity mismatch")
    checks = doc.get("checks")
    require(isinstance(checks, dict) and set(checks) == set(REVIEW_CHECKS),
            "Independent review incomplete")
    for name in REVIEW_CHECKS:
        item = checks[name]
        require(isinstance(item, dict) and set(item) == {"status", "file", "sha256"}
                and item["status"] == "PASS", "Review not passed: " + name)
        filename = item["file"]
        require(evidence_filename(filename) and sha(item["sha256"]), "Invalid evidence reference")
        path = ordinary(evidence / filename)
        require(path.resolve() != review.resolve() and path.stat().st_size > 0
                and digest(path) == item["sha256"], "Review evidence mismatch: " + name)
    return {
        "status": "READY_FOR_OWNER_REVIEW", "commit": commit, "manifest_sha256": manifest_sha,
        "review_sha256": digest(review), "recorded_review_checks": len(REVIEW_CHECKS),
        "scope": "local consistency and operator-reported checks only",
        "publication_authorized": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "check", "template", "assess"):
        sub = subs.add_parser(action)
        sub.add_argument("--commit", required=True)
        if action in ("prepare", "assess"):
            sub.add_argument("--qa", required=True, type=Path)
        if action != "prepare":
            sub.add_argument("--candidate", required=True, type=Path)
            sub.add_argument("--manifest-sha256", required=True)
        if action in ("prepare", "template"):
            sub.add_argument("--out", required=True, type=Path)
        if action == "assess":
            sub.add_argument("--review", required=True, type=Path)
            sub.add_argument("--evidence", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "prepare":
            result = prepare(args.qa, args.commit, args.out)
        elif args.action == "check":
            check_candidate(args.candidate, args.commit, args.manifest_sha256)
            result = {"status": "CANDIDATE_IDENTITY_PASS", "publication_authorized": False}
        elif args.action == "template":
            review_template(args.candidate, args.commit, args.manifest_sha256, args.out)
            result = {"status": "REVIEW_TEMPLATE_CREATED", "publication_authorized": False}
        else:
            result = assess(args.qa, args.candidate, args.commit, args.manifest_sha256, args.review, args.evidence)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as exc:
        print("[CANDIDATE FAIL] " + type(exc).__name__ + ": " + str(exc))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
