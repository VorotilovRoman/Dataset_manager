"""Preflight: verify AnyIO and httpx2 are up-to-date in the project's own venv.

No pip writes or changes to global/user site packages are performed.
"""
from __future__ import annotations

import importlib
import importlib.util
import re
import sys
import warnings
from importlib import metadata
from pathlib import Path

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
          "deprecated TestClient/pytest plugin imports are absent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(check())
