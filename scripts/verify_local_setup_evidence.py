"""Read-only cross-check of a completed, fresh local ZIP + Setup QA run.

This is a consistency check of local evidence, not a signed attestation,
independent clean-machine test, or permission to publish a release.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

STEPS = frozenset("""
checkout-current checkout-previous venv pip-bootstrap dependencies dependency-check
ruff portability history-audit portable-regression all-script-gates backend-regression
backend-evidence qt-regression node-version-current npm-current react-current zip-current
node-version-previous npm-previous react-previous zip-previous zip-repeat zip-identical
zip-verify windows-zip-lifecycle chromium windows-client-e2e compose-sqlite
compose-postgres compose-s3 upstream-minio setup-build windows-setup-lifecycle
""".split())
SETUP_CHECKS = frozenset("""
permanent-bundled-install-separate-state http-readiness-auth-storage-catalog
verified-sqlite-backup uninstall-retains-state reinstall-verified-copy recovered-start-stop-uninstall
""".split())
ZIP_CHECKS = frozenset("""
previous-zip-install cmd-launch-and-rest-catalog real-two-commit-update-and-stable-launcher
backup-verified uninstall-preserves-state recover-current-zip-separate-state-and-uninstall
""".split())
CLIENT_CHECKS = frozenset("""
separate-state-install registry-install react-local-launch qt-local-launch
separate-state-preserved registry-uninstall
""".split())


def require(condition, message: str) -> None:
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON field")
        result[key] = value
    return result


def read_json(path: Path) -> dict:
    require(path.is_file() and not path.is_symlink(), "Missing or redirected JSON: " + path.name)
    require(path.stat().st_size <= 16 * 1024 * 1024, "Oversize JSON")
    doc = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    require(isinstance(doc, dict), "Expected JSON object")
    return doc


def digest(path: Path) -> str:
    require(path.is_file() and not path.is_symlink(), "Missing or redirected file: " + path.name)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def artifact_digest(path: Path) -> str:
    sha = digest(path)
    sidecar = path.with_suffix(path.suffix + ".sha256")
    require(sidecar.is_file() and not sidecar.is_symlink(), "Missing checksum sidecar")
    require(sidecar.read_text(encoding="ascii").strip() == f"{sha}  {path.name}",
            "Checksum sidecar mismatch: " + path.name)
    return sha


def check_list(doc: dict, expected: frozenset) -> None:
    checks = doc["checks"]
    require(isinstance(checks, list) and len(checks) == len(expected)
            and set(checks) == expected, "Incomplete or duplicate lifecycle checks")


MANAGED_CHECKS = frozenset(("provisioned", "installed-attach", "container-restart-preserves-data",
                            "uninstall-preserves-provider", "disposable-cleanup"))


CANONICAL_CHECKS = frozenset(("rest-graph", "check-export-verify", "sqlite-dry-run-restore-resume",
                              "source-unchanged", "target-not-empty-refused", "source-target-alias-refused"))
CANONICAL_NATIVE = frozenset(("native-target-restore", "native-target-resume", "native-source-unchanged",
                              "wrong-credentials-refused", "unavailable-refused", "missing-schema-refused"))
CANONICAL_COUNTS = ("domains", "projects", "classes", "assets", "annotation_sets", "annotation_revisions",
                    "datasets", "dataset_versions", "jobs", "original", "preview", "snapshot", "artifact")


def verify_canonical(value, *, native=False):
    expected = CANONICAL_CHECKS | CANONICAL_NATIVE if native else CANONICAL_CHECKS
    require(isinstance(value, dict) and value.get("status") == "PASS"
            and isinstance(value.get("graph_sha256"), str)
            and re.fullmatch(r"[a-f0-9]{64}", value["graph_sha256"])
            and value.get("checks") == {name: "PASS" for name in expected}
            and isinstance(value.get("counts"), dict)
            and all(type(value["counts"].get(k)) is int and value["counts"][k] > 0 for k in CANONICAL_COUNTS)
            and value["counts"]["annotation_revisions"] >= 2,
            "Canonical graph checks incomplete")


def verify(root: Path, expected_commit: str, *, require_expanded: bool = False,
           require_managed: bool = False, require_managed_setup: bool = False,
           require_canonical: bool = False, require_offline_upgrade: bool = False, require_recovery: bool = False) -> dict:
    require_offline_upgrade = require_offline_upgrade or require_recovery
    require_canonical = require_canonical or require_offline_upgrade
    require_managed_setup = require_managed_setup or require_canonical
    require_managed = require_managed or require_managed_setup
    require_expanded = require_expanded or require_managed
    require(re.fullmatch(r"[a-f0-9]{40}", expected_commit), "Expected full commit SHA")
    root = root.resolve(strict=True)
    main = read_json(root / "summary.json")
    require(main["commit"] == expected_commit and main["runner_commit"] == expected_commit,
            "Source or runner identity mismatch")
    require(main["complete"] is True and main["requested_status"] == "PASS"
            and main["resumed_from"] is None, "Expected successful fresh run")
    require(main["full_windows_acceptance"] == "NOT_RUN", "Unexpected acceptance status")
    results = main["results"]
    stages = set(results)
    provider_stage = "windows-installed-providers"
    require(stages in (STEPS, STEPS | {provider_stage}), "Incomplete or unexpected stage set")
    if require_expanded:
        require(provider_stage in stages, "Expanded provider stage is missing")
    for name, result in results.items():
        require(result["status"] == "PASS" and result["returncode"] == 0
                and not result.get("reused_from"), "Stage not freshly passed: " + name)
        log = root / (name + ".log")
        require(result["log"] == log.name and log.is_file() and not log.is_symlink(),
                "Missing or unexpected stage log: " + name)

    previous = main["previous_commit"]
    require(re.fullmatch(r"[a-f0-9]{40}", previous), "Invalid previous SHA")
    name = "Dataset_manager-candidate-" + expected_commit[:12] + ".zip"
    current = root / "zip-current" / name
    repeated = root / "zip-repeat" / name
    old = root / "zip-previous" / ("Dataset_manager-candidate-" + previous[:12] + ".zip")
    zip_sha = artifact_digest(current)
    require(artifact_digest(repeated) == zip_sha, "Repeated ZIP differs")
    previous_sha = artifact_digest(old)
    for archive, commit in ((current, expected_commit), (old, previous)):
        with ZipFile(archive) as package:
            manifest = json.loads(package.read("manifest.json"), object_pairs_hook=unique_object)
        require(manifest["commit"] == commit and manifest["version"] == "candidate-" + commit[:12],
                "ZIP manifest identity mismatch")

    build = read_json(root / "setup-build" / "build-report.json")
    version = "candidate-" + expected_commit[:12]
    setup_name = "DatasetManager-" + version + "-Setup.exe"
    dist = root / "setup-build" / "dist"
    setup = dist / setup_name
    setup_sha = artifact_digest(setup)
    require(build["format"] == 1 and build["status"] == "PASS" and build["stage"] == "complete"
            and build["commit"] == expected_commit and build["version"] == version
            and build["zip_sha256"] == zip_sha and build["setup"] == setup_name
            and build["setup_sha256"] == setup_sha, "Setup build identity mismatch")
    for key in ("runtime_archive_sha256", "iscc_sha256", "bundle_manifest_sha256"):
        require(re.fullmatch(r"[a-f0-9]{64}", build[key]), "Invalid build hash: " + key)
    license_path = dist / "license-inventory.json"
    require(digest(license_path) == build["license_inventory_sha256"], "License inventory mismatch")
    licenses = read_json(license_path)
    require(licenses["runtime_archive_sha256"] == build["runtime_archive_sha256"],
            "Runtime inventory mismatch")
    require(licenses["wheels"] and licenses["runtime_license_files"], "Empty license inventory")

    smoke = read_json(root / "setup-lifecycle" / "summary.json")
    require(smoke["status"] == "PASS" and smoke["commit"] == expected_commit
            and smoke["setup_sha256"] == setup_sha and smoke["zip_sha256"] == zip_sha
            and smoke["full_windows_acceptance"] == "NOT_RUN", "Setup smoke identity mismatch")
    check_list(smoke, SETUP_CHECKS)
    components = smoke.get("component_checks")
    if components is not None or require_expanded:
        require(components == {"both": "PASS", "web": "PASS"}, "Component selection smoke incomplete")

    managed_setup_checks = smoke.get("managed_setup_checks")
    if managed_setup_checks is not None or require_managed_setup:
        require(managed_setup_checks == {"postgres": "PASS", "s3": "PASS"},
                "Managed Setup checks incomplete")

    private_acl_checks = smoke.get("private_acl_checks")
    if private_acl_checks is not None or require_recovery:
        require(private_acl_checks == {name: "PASS" for name in (
            "separate-state", "retained-backup", "recovered-state")}, "Private DACL evidence incomplete")
    offline_upgrade = smoke.get("offline_upgrade")
    if offline_upgrade is not None or require_offline_upgrade:
        require(isinstance(offline_upgrade, dict) and offline_upgrade.get("status") == "PASS"
                and offline_upgrade.get("commit") == expected_commit
                and offline_upgrade.get("previous_commit") == previous
                and offline_upgrade.get("bundle_manifest_sha256") == build["bundle_manifest_sha256"]
                and offline_upgrade.get("zip_sha256") == zip_sha
                and offline_upgrade.get("network_isolation") == "NOT_RUN"
                and offline_upgrade.get("checks") == {name: "PASS" for name in (
                    "wrong-bundle-digest-refused", "offline-wheelhouse-update",
                    "unconfirmed-rollback-refused", "receipt-only-rollback", "rollback-start-and-uninstall")},
                "Offline update/rollback evidence incomplete")
    canonical_sqlite = smoke.get("canonical_sqlite")
    if canonical_sqlite is not None or require_canonical:
        verify_canonical(canonical_sqlite)

    lifecycle = read_json(root / "zip-lifecycle" / "summary.json")
    require(lifecycle["status"] == "PASS" and lifecycle["commit"] == expected_commit
            and lifecycle["previous_commit"] == previous, "ZIP lifecycle identity mismatch")
    check_list(lifecycle, ZIP_CHECKS)
    rollback_after_writes = lifecycle.get("rollback_after_writes")
    if rollback_after_writes is not None or require_offline_upgrade:
        require(rollback_after_writes == "PASS", "Rollback after writes evidence incomplete")
    if components is not None:
        require(lifecycle.get("web_only_recovery") == "PASS", "Web-only ZIP recovery not passed")
    clients = read_json(root / "client-e2e" / "summary.json")
    require(clients["status"] == "PASS" and clients["commit"] == expected_commit
            and set(clients["checks"]) == CLIENT_CHECKS
            and all(status == "PASS" for status in clients["checks"].values()),
            "Client smoke identity mismatch")
    provider_checks = None
    managed_checks = None
    canonical_checks = None
    privilege_checks = None
    recovery_checks = None
    if provider_stage in stages:
        providers = read_json(root / "installed-providers" / "summary.json")
        required = {"initialized", "installed-attach", "catalog-restart", "uninstall-preserves-provider"}
        require(providers["status"] == "PASS" and providers["commit"] == expected_commit
                and set(providers["checks"]) == {"postgres", "s3"}
                and all(set(checks) == required and all(v == "PASS" for v in checks.values())
                        for checks in providers["checks"].values()), "Installed provider checks incomplete")
        provider_checks = providers["checks"]
        managed_checks = providers.get("managed_checks")
        if managed_checks is not None or require_managed:
            require(isinstance(managed_checks, dict) and set(managed_checks) == {"postgres", "s3"}
                    and all(isinstance(checks, dict) and set(checks) == MANAGED_CHECKS
                            and all(v == "PASS" for v in checks.values()) for checks in managed_checks.values()),
                    "Managed provider checks incomplete")
        canonical_checks = providers.get("canonical_checks")
        if canonical_checks is not None or require_canonical:
            require(isinstance(canonical_checks, dict) and set(canonical_checks) == {"postgres", "s3"},
                    "Canonical provider checks incomplete")
            for value in canonical_checks.values():
                verify_canonical(value, native=True)
        privilege_checks = providers.get("privilege_checks")
        if privilege_checks is not None or require_offline_upgrade:
            expected_privileges = {"managed-postgres-restricted-role": "PASS"}
            if require_recovery or (isinstance(privilege_checks, dict)
                                    and "managed-silo-restricted-policy" in privilege_checks):
                expected_privileges["managed-silo-restricted-policy"] = "PASS"
            require(privilege_checks == expected_privileges,
                    "Managed provider privilege checks incomplete")
        recovery_checks = providers.get("recovery_checks")
        if recovery_checks is not None or require_recovery:
            require(recovery_checks == {"postgres": "PASS", "s3": "PASS"},
                    "Managed provider recovery checks incomplete")
    return {
        "status": "PASS", "scope": "local evidence consistency only",
        "commit": expected_commit, "previous_commit": previous, "passed_steps": len(stages),
        "zip_sha256": zip_sha, "previous_zip_sha256": previous_sha, "setup_sha256": setup_sha,
        "setup": setup_name, "runtime_archive_sha256": build["runtime_archive_sha256"],
        "iscc_sha256": build["iscc_sha256"], "bundle_manifest_sha256": build["bundle_manifest_sha256"],
        "license_inventory_sha256": build["license_inventory_sha256"],
        "wheel_count": len(licenses["wheels"]), "node_toolchain": main["node_toolchain"],
        "license_review": build["license_review"], "full_windows_acceptance": "NOT_RUN",
        "publication_authorized": False, "component_checks": components, "provider_checks": provider_checks,
        "managed_checks": managed_checks, "managed_setup_checks": managed_setup_checks,
        "canonical_sqlite": canonical_sqlite, "canonical_checks": canonical_checks,
        "offline_upgrade": offline_upgrade, "privilege_checks": privilege_checks,
        "rollback_after_writes": rollback_after_writes, "recovery_checks": recovery_checks,
        "private_acl_checks": private_acl_checks,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qa", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--require-expanded", action="store_true",
                        help="Require new component and installed-provider scenarios")
    parser.add_argument("--require-managed", action="store_true",
                        help="Require expanded and persistent local provider scenarios")
    parser.add_argument("--require-managed-setup", action="store_true",
                        help="Require managed provisioning through the actual Setup executable")
    parser.add_argument("--require-canonical", action="store_true",
                        help="Require installed graph and canonical restore evidence")
    parser.add_argument("--require-offline-upgrade", action="store_true",
                        help="Require actual installed offline wheelhouse update and rollback")
    parser.add_argument("--require-recovery", action="store_true",
                        help="Require interrupted managed-provider publication recovery evidence")
    args = parser.parse_args(argv)
    try:
        report = verify(args.qa, args.commit, require_expanded=args.require_expanded,
                        require_managed=args.require_managed, require_managed_setup=args.require_managed_setup,
                        require_canonical=args.require_canonical,
                        require_offline_upgrade=args.require_offline_upgrade,
                        require_recovery=args.require_recovery)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("[EVIDENCE FAIL] " + type(exc).__name__ + ": " + str(exc))
        return 1
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
