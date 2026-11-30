"""Sanitized, bounded diagnostics for Stage3-I PySide6 live E2E gates.

No Qt or HTTP imports, suitable for ordinary backend safety-unit tests.
Do not log bearer tokens, temporary credentials, or absolute user paths.
"""
from __future__ import annotations


def format_gallery_gate(
    stage: str, *,
    busy: bool,
    connected: bool,
    list_count: int,
    row_count: int,
    selected_project: bool,
    active_workers: int,
    backend_asset_total: int | str,
    ui_status: str,
    secrets: tuple[str, ...] = (),
) -> str:
    safe_status = str(ui_status)
    # Replace the longest matches first to avoid partial-secret disclosure.
    for secret in sorted((x for x in secrets if x), key=len, reverse=True):
        safe_status = safe_status.replace(secret, "[REDACTED]")
    # Status comes from test UI; bounding output prevents accidental log bloat.
    safe_status = safe_status.replace("\r", " ").replace("\n", " ")[:160]
    safe_stage = str(stage).replace("\r", " ").replace("\n", " ")[:48]
    return (
        f"{safe_stage}: connected={bool(connected)} busy={bool(busy)} "
        f"list={int(list_count)} rows={int(row_count)} "
        f"project_matches={bool(selected_project)} workers={int(active_workers)} "
        f"backend_asset_total={str(backend_asset_total)[:32]} "
        f"ui_status={safe_status!r}"
    )
