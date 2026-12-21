"""Non-secret desktop settings and explicit local development token helper."""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_API_URL = os.environ.get("IDM_API_URL", "http://127.0.0.1:8000")


def read_local_token(env_file: Path | None = None) -> str:
    """Read the local development token only when the user clicks the button.

    The value is never cached, saved, printed or added to application settings.
    """
    state = os.environ.get("IDM_STATE_ROOT")
    root = Path(state) if state else PROJECT_ROOT
    source = env_file if env_file is not None else root / ".env"
    try:
        content = source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise ValueError("Файл .env не найден или недоступен") from exc
    for line in content.splitlines():
        item = line.strip()
        if item.startswith("export "):
            item = item[7:].lstrip()
        if not item or item.startswith("#") or "=" not in item:
            continue
        name, raw = item.split("=", 1)
        if name.strip() != "API_TOKEN":
            continue
        value = raw.strip()
        if value and value[:1] in ('"', "'") and value[-1:] == value[:1]:
            value = value[1:-1]
        if not value or value in {"change-this-api-token-at-least-12-chars", "change-this-local-api-token"}:
            raise ValueError("Укажите действительный API_TOKEN в корневом .env")
        return value
    raise ValueError("В корневом .env нет API_TOKEN")
