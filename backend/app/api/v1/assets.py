"""First real Stage 3 Asset REST slice: SQL provider, one image per POST.

Never silently use SQL storage when the active provider is S3. Until the S3
AssetRepository implements the same protocol, routes fail closed with 503.
"""
from __future__ import annotations

from dataclasses import asdict
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status

from app.api.v1.schemas.assets import AssetRead, AssetUploadResponse
from app.api.v1.schemas.catalog import CatalogErrorResponse
from app.core.security import require_api_token
from app.domain.assets import StoredAsset
from app.services.assets_service import AssetService


router = APIRouter(
    tags=["Assets"],
    dependencies=[Depends(require_api_token)],
    responses={
        401: {"model": CatalogErrorResponse},
        404: {"model": CatalogErrorResponse},
        413: {"model": CatalogErrorResponse},
        415: {"model": CatalogErrorResponse},
        422: {"model": CatalogErrorResponse},
        503: {"model": CatalogErrorResponse},
    },
)


def get_asset_service(request: Request) -> AssetService:
    service = getattr(request.app.state, "assets", None)
    if service is None:
        raise HTTPException(
            status_code=503,
            detail="Asset operations are not available for the selected storage provider",
        )
    return service


def _read_model(item: StoredAsset) -> AssetRead:
    return AssetRead(id=item.id, created_at=item.created_at, **asdict(item.facts))


@router.post(
    "/projects/{project_id}/assets",
    response_model=AssetUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload one original image and link it to a project (SQL slice)",
)
def upload_asset(
    project_id: UUID,
    response: Response,
    file: UploadFile = File(...),
    display_name: str | None = Form(None),
    service: AssetService = Depends(get_asset_service),
):
    outcome = service.upload(
        project_id, file.file, file.filename or "",
        file.content_type, display_name=display_name,
    )
    stored = service.require_asset(outcome.asset_id)
    response.status_code = 201 if outcome.link_created else 200
    response.headers["Location"] = f"/api/v1/assets/{outcome.asset_id}"
    response.headers["X-Content-SHA256"] = outcome.sha256
    return AssetUploadResponse(
        asset=_read_model(stored),
        project_id=project_id,
        asset_created=outcome.asset_created,
        link_created=outcome.link_created,
    )


@router.get("/assets/{asset_id}", response_model=AssetRead)
def get_asset(
    asset_id: UUID, service: AssetService = Depends(get_asset_service),
):
    return _read_model(service.require_asset(asset_id))


@router.get(
    "/assets/{asset_id}/file",
    responses={200: {"content": {"image/png": {}, "image/jpeg": {}, "image/tiff": {}, "image/webp": {}}}},
)
def get_original(
    asset_id: UUID, service: AssetService = Depends(get_asset_service),
):
    entity = service.require_asset(asset_id)
    data = service.read_original(asset_id)
    # HTTP filenames are a display-only UTF-8 field, never a local path.
    safe_name = quote(entity.facts.original_filename, safe="")
    return Response(
        content=data, media_type=entity.facts.mime_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{safe_name}",
            "X-Content-SHA256": entity.facts.sha256,
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get(
    "/assets/{asset_id}/thumbnail",
    responses={200: {"content": {"image/webp": {}}}},
)
def get_thumbnail(
    asset_id: UUID, service: AssetService = Depends(get_asset_service),
):
    asset = service.require_asset(asset_id)
    preview = service.read_thumbnail(asset_id)
    return Response(
        content=preview.data, media_type=preview.mime_type,
        headers={
            "Cache-Control": "private, max-age=3600",
            "ETag": f'"{asset.facts.sha256}-{preview.variant}"',
        },
    )


@router.delete(
    "/projects/{project_id}/assets/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def unlink_asset(
    project_id: UUID, asset_id: UUID,
    service: AssetService = Depends(get_asset_service),
):
    service.unlink(project_id, asset_id)
