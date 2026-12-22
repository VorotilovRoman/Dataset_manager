"""Managed, loopback-only, short-lived launch-ticket exchange."""
import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from idm_launch_ticket import consume
from idm_lifecycle import HOST, PORT, runtime_dir
from starlette.middleware.trustedhost import TrustedHostMiddleware

ORIGIN = f"http://{HOST}:{PORT}"


def install_local_launch(app: FastAPI, state: Path, instance: str, port: int = PORT) -> None:
    runtime = runtime_dir(state)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST])

    @app.post("/__idm/launch/exchange", include_in_schema=False)
    async def exchange(request: Request):
        headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
        denied = JSONResponse({"error": "Launch ticket rejected"}, status_code=403, headers=headers)
        if (request.client is None or request.client.host != HOST
                or request.headers.get("host") != f"{HOST}:{port}"
                or request.headers.get("origin") != f"http://{HOST}:{port}"
                or request.headers.get("content-type") != "application/json"):
            return denied
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 128:
                return denied
            raw.extend(chunk)
        try:
            doc = json.loads(raw)
            if not isinstance(doc, dict) or set(doc) != {"ticket"}:
                return denied
        except (ValueError, UnicodeError):
            return denied
        if not consume(runtime, instance, doc["ticket"]):
            return denied
        token = app.state.settings.api_token.get_secret_value()
        return JSONResponse({"token": token}, headers=headers)
