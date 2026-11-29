"""Regression coverage for PyCharm-generated, machine-specific duplicate profiles."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import check_portability  # noqa: E402
import repair_run_configs  # noqa: E402


def prepare_root(tmp_path: Path) -> Path:
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "run.py").touch()
    (tmp_path / "frontend_2").mkdir()
    (tmp_path / "frontend_2" / "run.py").touch()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "run_frontend.py").touch()
    return tmp_path


def test_legacy_configs_fail_portability_then_are_safely_repaired(tmp_path: Path) -> None:
    root = prepare_root(tmp_path)
    run_dir = root / ".run"
    run_dir.mkdir()
    legacy = run_dir / "Backend (FastAPI).run.xml"
    legacy.write_text('''<component><configuration name="Backend (FastAPI)" type="PythonConfigurationType">
      <option name="SDK_HOME" value="C:\\Users\\old-user\\.venv\\Scripts\\python.exe"/>
      <option name="SCRIPT_NAME" value="C:\\Users\\old-user\\src\\backend\\run.py"/>
    </configuration></component>''', encoding="utf-8")
    legacy_2 = run_dir / "Frontend 2 (PySide6).run.xml"
    legacy_2.write_text('''<component><configuration name="Frontend 2 (PySide6)" type="PythonConfigurationType">
      <option name="SDK_HOME" value="D:\\old-python\\python.exe"/>
    </configuration></component>''', encoding="utf-8")
    custom = run_dir / "Custom.run.xml"
    custom.write_text('<component><configuration name="Custom" /></component>', encoding="utf-8")

    before = check_portability.audit(root)
    assert any('duplicate PyCharm configuration' in error for error in before)
    assert any('developer-specific absolute' in error for error in before)

    changes = repair_run_configs.repair(root)
    assert len(changes) >= 4
    assert check_portability.audit(root) == []
    assert not legacy.exists() and not legacy_2.exists()
    assert custom.exists()  # user's unrelated configuration is untouched
    backups = list((root / "data" / "runtime" / "run-config-backups").iterdir())
    assert len(backups) == 2
    assert any('C:\\Users\\old-user' in p.read_text(encoding="utf-8") for p in backups)
    assert repair_run_configs.repair(root) == []  # idempotent


def test_stale_canonical_is_replaced_after_backup(tmp_path: Path) -> None:
    root = prepare_root(tmp_path)
    run_dir = root / ".run"
    run_dir.mkdir()
    canonical = run_dir / "Backend.run.xml"
    canonical.write_text('''<component><configuration name="Backend (FastAPI)">
    <option name="SDK_HOME" value="Z:\\Python\\python.exe" />
    </configuration></component>''', encoding="utf-8")
    repaired = repair_run_configs.repair(root)
    assert any('Backed up invalid Backend.run.xml' in entry for entry in repaired)
    assert check_portability.audit(root) == []
    assert 'SDK_HOME' not in canonical.read_text(encoding="utf-8")


def test_config_detection_does_not_touch_other_named_python_profile(tmp_path: Path) -> None:
    root = prepare_root(tmp_path)
    run_dir = root / ".run"
    run_dir.mkdir()
    other = run_dir / "My own script.run.xml"
    other.write_text('<component><configuration name="My own script" type="PythonConfigurationType" /></component>', encoding="utf-8")
    repair_run_configs.repair(root)
    assert other.exists()
    assert check_portability.audit(root) == []
