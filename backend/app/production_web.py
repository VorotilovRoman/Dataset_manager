"""Serve the compiled React client without Vite or Node.js at runtime."""
from pathlib import Path

from fastapi import FastAPI
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles


def mount_production_web(app: FastAPI, dist: Path) -> None:
    """Expose only the compiled index and assets; never intercept API routes."""
    dist = dist.resolve(strict=True)
    index = dist / "index.html"
    assets = dist / "assets"
    if not index.is_file() or not assets.is_dir():
        raise ValueError("Incomplete compiled React distribution")

    async def web_index() -> FileResponse:
        return FileResponse(index, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    app.add_api_route("/", web_index, methods=["GET", "HEAD"], include_in_schema=False)
    app.mount("/assets", StaticFiles(directory=assets, follow_symlink=False), name="web-assets")
