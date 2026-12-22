"""Cooperative Uvicorn lifecycle for the installed application."""
from pathlib import Path

import uvicorn

from idm_lifecycle import (
    HOST, PORT, INSTANCE_HEADER, bind_listener, exclusive, record_path,
    runtime_dir, stop_path, validate_nonce, write_record,
)


class ManagedServer(uvicorn.Server):
    def __init__(self, config, stop_file: Path):
        super().__init__(config)
        self.stop_file = stop_file

    async def on_tick(self, counter: int) -> bool:
        if self.stop_file.exists():
            self.should_exit = True
        return await super().on_tick(counter)


def serve_managed(app_factory, state: Path, app_root: Path, nonce: str, *, port: int = PORT) -> int:
    validate_nonce(nonce)
    runtime = runtime_dir(state)
    stop_file = stop_path(runtime, nonce)
    with exclusive(runtime / "installed-backend.lock"):
        # Bind before importing/initializing storage. Never adopt an unrelated port.
        with bind_listener(port) as listener:
            write_record(runtime, nonce, app_root, listener.getsockname()[1])
            try:
                if stop_file.exists():
                    return 2
                config = uvicorn.Config(
                    app_factory(), host=HOST, port=port, workers=1, reload=False,
                    headers=[(INSTANCE_HEADER, nonce)], proxy_headers=False,
                )
                server = ManagedServer(config, stop_file)
                server.run(sockets=[listener])
                return 0 if server.started else 2
            finally:
                stop_file.unlink(missing_ok=True)
                record_path(runtime).unlink(missing_ok=True)
