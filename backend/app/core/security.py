"""Local MVP API-token validation, never exposed in /storage/status."""
from hmac import compare_digest

from fastapi import HTTPException, Request


def require_api_token(request: Request) -> None:
    raw = request.headers.get("Authorization", "")
    scheme, _, candidate = raw.partition(" ")
    expected = request.app.state.settings.api_token.get_secret_value()
    if scheme.lower() != "bearer" or not compare_digest(candidate, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API token", headers={"WWW-Authenticate": "Bearer"})
