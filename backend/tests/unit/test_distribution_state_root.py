"""Persistent configuration must not inherit a developer storage identity."""
import os
from pathlib import Path
import subprocess
import sys

BACKEND = Path(__file__).resolve().parents[2]


def run_config(root=None, *, load=False):
    env = os.environ.copy()
    env.pop("IDM_STATE_ROOT", None)
    if root is not None:
        env["IDM_STATE_ROOT"] = str(root)
    code = ("from app.core.config import PROJECT_ROOT, STATE_ROOT, Settings; "
            "print(PROJECT_ROOT); print(STATE_ROOT); print(Settings.model_config['env_file'])")
    if load:
        env["DATABASE_URL"] = "sqlite:///wrong.db"
        env["API_TOKEN"] = "wrong-developer-token"
        code += ("; s=Settings(); print(s.database_url); "
                 "print(s.api_token.get_secret_value() == 'fixture-installed-token')")
    return subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env,
                          capture_output=True, text=True, timeout=30, encoding="utf-8")


def test_development_state_default():
    run = run_config()
    assert run.returncode == 0, run.stderr
    root = BACKEND.parent.resolve()
    assert run.stdout.splitlines() == [str(root), str(root), str(root / ".env")]


def test_installed_state_ignores_developer_environment(tmp_path):
    state = tmp_path / "state with spaces"
    state.mkdir()
    (state / ".env").write_text(
        "DATABASE_URL=sqlite:///./data/idm.sqlite3\nAPI_TOKEN=fixture-installed-token\n",
        encoding="utf-8",
    )
    run = run_config(state, load=True)
    assert run.returncode == 0, run.stderr
    assert run.stdout.splitlines() == [
        str(BACKEND.parent.resolve()), str(state.resolve()), str(state.resolve() / ".env"),
        "sqlite:///./data/idm.sqlite3", "True",
    ]


def test_invalid_state_root_fails_closed(tmp_path):
    for root in ("relative/path", tmp_path / "missing"):
        run = run_config(root)
        assert run.returncode != 0
        assert "IDM_STATE_ROOT must name an existing absolute directory" in run.stderr
