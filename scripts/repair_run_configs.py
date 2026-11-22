"""Repair the project's three shared PyCharm Python run configurations.

The repair is safe to repeat and does not touch arbitrary user run profiles.
Legacy/invalid configurations are backed up outside .run, so PyCharm will not
load duplicate names or developer-specific interpreters on another PC.
"""
from __future__ import annotations

import shutil
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from check_portability import inspect_python_run_config, scan_developer_paths

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SHARED = {
    "Backend (FastAPI)": ("Backend.run.xml", "backend/run.py"),
    "Frontend 2 (PySide6)": ("Frontend_2_PySide6.run.xml", "frontend_2/run.py"),
    "Frontend (Vite)": ("Frontend.run.xml", "scripts/run_frontend.py"),
}
LEGACY_FILENAMES = {
    "Backend (FastAPI).run.xml": "Backend (FastAPI)",
    "Frontend 2 (PySide6).run.xml": "Frontend 2 (PySide6)",
    "Frontend (Vite).run.xml": "Frontend (Vite)",
}


def config_name(path: Path) -> str | None:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return None
    config = root.find("configuration")
    return config.get("name") if config is not None else None


def portable_xml(name: str, script: str) -> str:
    name = escape(name, {'"': '&quot;'})
    script = escape(script, {'"': '&quot;'})
    return f'''<component name="ProjectRunConfigurationManager">
  <configuration default="false" name="{name}" type="PythonConfigurationType" factoryName="Python">
    <option name="INTERPRETER_OPTIONS" value="" />
    <option name="PARENT_ENVS" value="true" />
    <option name="WORKING_DIRECTORY" value="$PROJECT_DIR$" />
    <option name="IS_MODULE_SDK" value="true" />
    <option name="ADD_CONTENT_ROOTS" value="true" />
    <option name="ADD_SOURCE_ROOTS" value="true" />
    <option name="SCRIPT_NAME" value="$PROJECT_DIR$/{script}" />
    <option name="PARAMETERS" value="" />
    <option name="MODULE_MODE" value="false" />
    <method v="2" />
  </configuration>
</component>
'''


def backup(path: Path, root: Path) -> Path:
    # data/ is gitignored. Do not store old absolute paths in a tracked folder.
    folder = root / "data" / "runtime" / "run-config-backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = folder / f"{stamp}-{path.name}"
    index = 1
    while dst.exists():
        dst = folder / f"{stamp}-{index}-{path.name}"
        index += 1
    shutil.move(str(path), str(dst))
    return dst


def repair(root: Path = PROJECT_ROOT) -> list[str]:
    run_dir = root / ".run"
    run_dir.mkdir(parents=True, exist_ok=True)
    messages: list[str] = []

    # Remove duplicates first: if both canonical and PyCharm-generated names
    # are present, PyCharm may mark one invalid or present two indistinguishable
    # entries. Backups remain available for manual recovery.
    canonical_paths = {run_dir / file_name for file_name, _ in SHARED.values()}
    for path in sorted(run_dir.glob("*.xml")):
        if path in canonical_paths:
            continue
        target = config_name(path) or LEGACY_FILENAMES.get(path.name)
        if target in SHARED:
            dst = backup(path, root)
            messages.append(f"Retired duplicate {path.name}; backup: {dst.relative_to(root)}")

    for name, (file_name, script) in SHARED.items():
        path = run_dir / file_name
        expected_name = config_name(path) if path.is_file() else None
        errors = inspect_python_run_config(path, root) if path.is_file() else ["missing"]
        if path.is_file():
            errors += scan_developer_paths(path.read_text(encoding="utf-8-sig"), path.name)
        if expected_name != name:
            errors.append("configuration name differs")
        if errors:
            if path.exists():
                dst = backup(path, root)
                messages.append(f"Backed up invalid {path.name}: {dst.relative_to(root)}")
            path.write_text(portable_xml(name, script), encoding="utf-8")
            messages.append(f"Restored portable {path.relative_to(root)}")
    return messages


def main() -> int:
    try:
        messages = repair()
    except (OSError, PermissionError) as exc:
        print(f"[Run configs] Repair failed: {exc}", file=sys.stderr)
        return 1
    for message in messages:
        print("[Run configs]", message)
    if not messages:
        print("[Run configs] Already portable; no changes needed.")
    print("[Run configs] Select this PC's .venv in PyCharm Project Interpreter.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
