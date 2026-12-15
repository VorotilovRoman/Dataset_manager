"""Installed client selection; old receipts retain both clients."""
from pathlib import Path

CLIENT_MODES = ("web", "both")


def client_mode(value: str) -> str:
    if value not in CLIENT_MODES:
        raise ValueError("Unsupported client mode; choose web or both")
    return value


def receipt_client_mode(receipt: dict) -> str:
    return client_mode(receipt.get("client_mode", "both"))


def requirement_args(app: Path, mode: str) -> list[str]:
    args = ["-r", str(app / "backend" / "requirements.txt")]
    if client_mode(mode) == "both":
        args.extend(["-r", str(app / "frontend_2" / "requirements.txt")])
    return args


def require_action(mode: str, action: str) -> None:
    if client_mode(mode) == "web" and action in ("desktop", "both"):
        raise ValueError("Desktop client is not installed; use the Web launcher")
