"""Offline checks for shared files that must work after cloning to another PC.

The development/runtime URLs (127.0.0.1, Docker /data volumes) are deliberately
NOT file-system paths to the developer's home directory.
"""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Detect developer-machine Windows and Unix home paths, not URLs or container paths.
ABSOLUTE_USER_PATH = re.compile(
    r"(?i)(?:[A-Z]:[\\/](?:Users|Documents and Settings|Program Files|PycharmProjects)[\\/]"
    r"|/(?:home|Users)/[^/\\\s]+/)"
)


def inspect_python_run_config(path: Path, root: Path = PROJECT_ROOT) -> list[str]:
    """PyCharm must use the *project's* Python interpreter, not a developer SDK."""
    errors: list[str] = []
    try:
        config = ET.parse(path).getroot().find('configuration')
    except ET.ParseError as exc:
        return [f'{path.name}: invalid XML: {exc}']
    if config is None:
        return [f'{path.name}: missing configuration element']
    if config.get('type') != 'PythonConfigurationType' or config.get('factoryName') != 'Python':
        errors.append(f'{path.name}: unsupported run configuration type; use PythonConfigurationType')
    options = {opt.get('name'): opt.get('value') for opt in config.findall('option')}
    if options.get('SDK_HOME'):
        errors.append(f'{path.name}: SDK_HOME is machine-specific; use project interpreter')
    if options.get('IS_MODULE_SDK') != 'true':
        errors.append(f'{path.name}: IS_MODULE_SDK must be true')
    if options.get('WORKING_DIRECTORY') != '$PROJECT_DIR$':
        errors.append(f'{path.name}: WORKING_DIRECTORY must be $PROJECT_DIR$')
    script = options.get('SCRIPT_NAME', '')
    if not script.startswith('$PROJECT_DIR$/'):
        errors.append(f'{path.name}: SCRIPT_NAME must use $PROJECT_DIR$')
    else:
        relative_script = script[len('$PROJECT_DIR$/'):]
        if not (root / relative_script).is_file():
            errors.append(f'{path.name}: target script missing: {relative_script}')
    return errors


def scan_developer_paths(text: str, name: str) -> list[str]:
    if ABSOLUTE_USER_PATH.search(text):
        return [f'{name}: developer-specific absolute filesystem path found']
    return []


def audit(root: Path = PROJECT_ROOT) -> list[str]:
    errors: list[str] = []
    run_dir = root / '.run'
    for name in ('Backend.run.xml', 'Frontend_2_PySide6.run.xml', 'Frontend.run.xml'):
        path = run_dir / name
        if not path.is_file():
            errors.append(f'{name}: missing shared run configuration')
        else:
            errors.extend(inspect_python_run_config(path, root))
    # PyCharm may generate a second *.run.xml named after the configuration.
    # These duplicates are especially dangerous when they retain an old SDK_HOME.
    # They must be repaired/retired rather than merely ignored by the path scan.
    shared_names = {'Backend (FastAPI)', 'Frontend 2 (PySide6)', 'Frontend (Vite)'}
    for path in run_dir.glob('*.xml'):
        try:
            config = ET.parse(path).getroot().find('configuration')
        except (ET.ParseError, OSError) as exc:
            errors.append(f'{path.name}: invalid XML: {exc}')
            continue
        if config is None:
            errors.append(f'{path.name}: missing configuration element')
            continue
        if config.get('name') in shared_names:
            canonical = {
                'Backend (FastAPI)': 'Backend.run.xml',
                'Frontend 2 (PySide6)': 'Frontend_2_PySide6.run.xml',
                'Frontend (Vite)': 'Frontend.run.xml',
            }[config.get('name')]
            if path.name != canonical:
                errors.append(f'{path.name}: duplicate PyCharm configuration; '
                              f'run scripts/fix_portability.cmd to back it up')

    # Shared launch scripts, settings templates and run configurations are the
    # portability boundary. Local .env/.idea/volumes are explicitly excluded.
    tracked_candidates = [*run_dir.glob('*.xml'), * (root / 'scripts').glob('*.cmd'),
                          * (root / 'scripts').glob('*.ps1'),
                          * (root / 'config').glob('*.example.json')]
    for folder in ("scripts", "backend/tests", "frontend/tests", "frontend_2/tests"):
        for path in (root / folder).rglob("*"):
            if path.suffix not in {".py", ".ts", ".sh", ".tsx"} or path.is_symlink():
                continue
            content = path.read_text(encoding="utf-8-sig")
            errors.extend(scan_developer_paths(content, str(path.relative_to(root))))
    for path in tracked_candidates:
        errors.extend(scan_developer_paths(path.read_text(encoding='utf-8-sig'),
                                           str(path.relative_to(root))))
    return errors


def main() -> int:
    errors = audit()
    if errors:
        for error in errors:
            print('[PORTABILITY FAIL]', error, file=sys.stderr)
        return 1
    print('[PORTABILITY PASS] Shared PyCharm configs and launch scripts have no developer-specific paths.')
    print('[PORTABILITY INFO] On each PC select its own .venv interpreter in PyCharm once.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
