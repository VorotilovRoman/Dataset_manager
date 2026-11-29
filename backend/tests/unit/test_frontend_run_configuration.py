"""Portable PyCharm React configuration and harmless port-conflict tests."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import check_portability  # noqa: E402
import repair_run_configs  # noqa: E402
import run_frontend  # noqa: E402


class FrontendRunConfigTests(unittest.TestCase):
    @staticmethod
    def _isolated_project(root: Path) -> None:
        # Real .run files are mutable PyCharm state. Unit tests must never
        # depend on their current names or alter developer run configurations.
        (root / ".run").mkdir()
        (root / "scripts").mkdir()
        (root / "backend").mkdir()
        (root / "frontend_2").mkdir()
        for name in ("scripts/run_frontend.py", "backend/run.py", "frontend_2/run.py"):
            (root / name).touch()

    def test_portable_frontend_template_is_python_based(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._isolated_project(root)
            path = root / ".run" / "Frontend.run.xml"
            path.write_text(repair_run_configs.portable_xml(
                "Frontend (Vite)", "scripts/run_frontend.py"
            ), encoding="utf-8")
            config = ET.parse(path).getroot().find("configuration")
            self.assertEqual(config.get("type"), "PythonConfigurationType")
            self.assertEqual(config.get("factoryName"), "Python")
            self.assertEqual(config.get("name"), "Frontend (Vite)")
            self.assertEqual(check_portability.inspect_python_run_config(path, root), [])

    def test_missing_frontend_config_is_repaired_without_modifying_real_pycharm(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._isolated_project(root)
            # Simulates PyCharm removing/renaming the canonical shared XML.
            self.assertTrue(any("Frontend.run.xml: missing" in problem
                                for problem in check_portability.audit(root)))
            changes = repair_run_configs.repair(root)
            expected_message = f"Restored portable {Path('.run') / 'Frontend.run.xml'}"
            self.assertIn(expected_message, changes)
            path = root / ".run" / "Frontend.run.xml"
            self.assertTrue(path.is_file())
            self.assertEqual(check_portability.audit(root), [])
            self.assertEqual(repair_run_configs.repair(root), [])

    def test_repairs_unsupported_npm_config_and_preserves_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".run").mkdir()
            (root / "scripts").mkdir()
            (root / "backend").mkdir()
            (root / "frontend_2").mkdir()
            for name in ("scripts/run_frontend.py", "backend/run.py", "frontend_2/run.py"):
                (root / name).touch()
            invalid = root / ".run" / "Frontend.run.xml"
            original = '<component name="ProjectRunConfigurationManager"><configuration default="false" name="Frontend (Vite)" type="js.build_tools.npm" /></component>'
            invalid.write_text(original, encoding="utf-8")
            messages = repair_run_configs.repair(root)
            self.assertTrue(any("Frontend.run.xml" in message for message in messages))
            self.assertEqual(check_portability.audit(root), [])
            backups = list((root / "data" / "runtime" / "run-config-backups").glob("*Frontend.run.xml"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), original)
            self.assertEqual(repair_run_configs.repair(root), [])

    @patch.object(run_frontend, "find_npm", return_value="npm.cmd")
    @patch.object(run_frontend, "port_in_use", return_value=True)
    @patch.object(run_frontend, "is_dataset_manager_vite", return_value=True)
    @patch.object(run_frontend.subprocess, "run")
    def test_existing_project_vite_is_not_started_twice(self, start, _probe, _port, _npm):
        self.assertEqual(run_frontend.main(), 0)
        start.assert_not_called()

    @patch.object(run_frontend, "find_npm", return_value="npm.cmd")
    @patch.object(run_frontend, "port_in_use", return_value=True)
    @patch.object(run_frontend, "is_dataset_manager_vite", return_value=False)
    @patch.object(run_frontend.subprocess, "run")
    def test_occupied_foreign_port_is_not_killed(self, start, _probe, _port, _npm):
        self.assertEqual(run_frontend.main(), 2)
        start.assert_not_called()

    @patch.object(run_frontend, "find_npm", return_value="npm.cmd")
    @patch.object(run_frontend, "port_in_use", return_value=False)
    @patch.object(run_frontend.subprocess, "run")
    def test_available_port_runs_npm_from_frontend_directory(self, start, _port, _npm):
        start.return_value.returncode = 0
        self.assertEqual(run_frontend.main(), 0)
        start.assert_called_once_with(["npm.cmd", "run", "dev"], cwd=run_frontend.FRONTEND, check=False)


if __name__ == "__main__":
    unittest.main()
