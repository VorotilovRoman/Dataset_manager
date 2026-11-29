"""Preflight: verify all required test/runtime imports live in project .venv.

No pip writes or changes to global/user site packages are performed.
"""
from __future__ import annotations

import importlib
import os
import importlib.util
import re
import subprocess
import sys
import warnings
from importlib import metadata
from pathlib import Path

# Test and application packages must be imported from this .venv.
LOCAL_IMPORTS = (
    "pytest", "fastapi", "pydantic", "pygments", "sqlalchemy", "alembic",
    "boto3", "PIL", "python_multipart",  # Stage 3 runtime imports
)

REQUIREMENTS = {
    "anyio": ((4, 15), (5, 0)),
    "httpx2": ((2, 0), (3, 0)),
}


def version_pair(value: str) -> tuple[int, int] | None:
    """Parse the stable major.minor prefix without extra dependencies."""
    match = re.match(r"^(\d+)\.(\d+)(?:\.|$)", value)
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2))


def module_in_venv(name: str) -> tuple[bool, str]:
    """Ensure that the *imported* package is local, not user/system site."""
    spec = importlib.util.find_spec(name)
    if spec is None or spec.origin is None:
        return False, "not importable"
    actual = Path(spec.origin).resolve()
    root = Path(sys.prefix).resolve()
    try:
        actual.relative_to(root)
    except ValueError:
        return False, str(actual)
    return True, str(actual)


def check() -> int:
    errors: list[str] = []
    if sys.prefix == sys.base_prefix:
        errors.append("Python interpreter is not a virtual environment (.venv).")
    for name, (minimum, maximum) in REQUIREMENTS.items():
        try:
            version = metadata.version(name)
        except metadata.PackageNotFoundError:
            errors.append(f"{name} is not installed")
            continue
        parsed = version_pair(version)
        if parsed is None or not minimum <= parsed < maximum:
            errors.append(
                f"{name} {version}: required >= {minimum[0]}.{minimum[1]}"
                f" and < {maximum[0]}.{maximum[1]}"
            )
        local, path = module_in_venv(name)
        if not local:
            errors.append(f"{name} resolves outside .venv: {path}")
        else:
            print(f"[DEPENDENCIES] {name}=={version} (local: {path})")

    for name in LOCAL_IMPORTS:
        local, path = module_in_venv(name)
        if not local:
            errors.append(f"{name} missing from local .venv (resolved: {path})")

    # Report broken transitive dependencies (click, markupsafe, packaging etc.).
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "check"],
            capture_output=True, text=True, check=False, timeout=60,
        )
        if result.returncode:
            errors.append("pip check failed: " + (result.stdout + result.stderr).strip()[-2500:])
    except (OSError, subprocess.TimeoutExpired) as exc:
        errors.append(f"pip check could not run: {exc}")

    if not errors:
        with warnings.catch_warnings(record=True) as emitted:
            warnings.simplefilter("always")
            try:
                importlib.import_module("anyio.pytest_plugin")
                importlib.import_module("fastapi.testclient")
            except ImportError as exc:
                errors.append(f"Test imports failed: {exc}")
        for item in emitted:
            message = str(item.message)
            if "CallSpec2" in message or ("Using " in message and "httpx" in message and "testclient" in message):
                errors.append(f"Deprecated test dependency: {message}")

    if errors:
        print("[DEPENDENCIES FAIL] " + "; ".join(errors), file=sys.stderr)
        print(
            "Repair only this project's venv: scripts\\fix_test_dependencies.cmd",
            file=sys.stderr,
        )
        return 1
    print("[DEPENDENCIES PASS] AnyIO >=4.15 and httpx2 >=2 are local; "
          "Pillow and python-multipart are local; "
          "deprecated TestClient/pytest plugin imports are absent.")
    return 0


def main() -> int:
    # User-site isolation requires an interpreter restart, not just env changes.
    # A direct PyCharm/PowerShell invocation is checked like all .cmd wrappers.
    if os.environ.get("PYTHONNOUSERSITE") != "1":
        env = os.environ.copy()
        env["PYTHONNOUSERSITE"] = "1"
        print("[DEPENDENCIES] Checking with PYTHONNOUSERSITE=1", flush=True)
        return subprocess.run(
            [sys.executable, str(Path(__file__).resolve())],
            env=env, check=False,
        ).returncode
    return check()


if __name__ == "__main__":
    raise SystemExit(main())
