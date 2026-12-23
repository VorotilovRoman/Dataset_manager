"""Provider-neutral Asset REST API."""
from __future__ import annotations

from dataclasses import asdict
from typing import BinaryIO
from datetime import datetime
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.v1.schemas.assets import (
    AssetRead, AssetUploadResponse, AssetLinkRequest, AssetListItemRead, AssetPage,
    BatchFileError, BatchUploadItem, BatchUploadResponse,
    AssetMemberships, AssetMembershipRead, AssetIntegrityRead,
    AssetUserMetadataRead, AssetUserMetadataPatch, AssetIntegrityPage,
)
from app.api.v1.schemas.catalog import CatalogErrorResponse
from app.core.security import require_api_token
from app.domain.assets import AssetError, AssetListQuery, StoredAsset
from app.services.assets_service import AssetService
from app.domain.catalog import entity_tag, parse_entity_tag


router = APIRouter(
    tags=["Assets"],
    dependencies=[Depends(require_api_token)],
    responses={
        401: {"model": CatalogErrorResponse},
        404: {"model": CatalogErrorResponse},
        412: {"model": CatalogErrorResponse},
        413: {"model": CatalogErrorResponse},
        415: {"model": CatalogErrorResponse},
        422: {"model": CatalogErrorResponse},
        428: {"model": CatalogErrorResponse},
        503: {"model": CatalogErrorResponse},
        507: {"model": CatalogErrorResponse},
    },
)


class VerifiedOriginalDownloadResponse(StreamingResponse):
    """Close verified temp file on normal completion or ASGI cancellation.

    A generator's finally may not execute when cancelled before its first
    next() call. Wrapping the ASGI response guarantees that the source is
    closed even if the client disconnects during headers or before a read.
    """

    def __init__(self, source: BinaryIO, *, chunk_bytes: int = 1024 * 1024,
                 **kwargs) -> None:
        self._verified_source = source

        def chunks():
            try:
                while piece := source.read(chunk_bytes):
                    yield piece
            finally:
                source.close()

        super().__init__(chunks(), **kwargs)

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._verified_source.close()


# Backward-compatible name for existing ASGI cancellation and cleanup tests.
VerifiedSQLiteDownloadResponse = VerifiedOriginalDownloadResponse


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
    summary="Upload one original image and link it to a project",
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


@router.post(
    "/projects/{project_id}/assets/batch",
    response_model=BatchUploadResponse,
    summary="Upload multiple images independently",
)
def upload_assets_batch(
    project_id: UUID,
    files: list[UploadFile] = File(...),
    service: AssetService = Depends(get_asset_service),
):
    # Starlette has already spooled the multipart fields, but the ASGI
    # upload-body middleware bounded the entire request before parsing.
    # Validate the sum and count before any Asset DB writes.
    sizes = []
    for uploaded in files:
        if uploaded.size is not None:
            sizes.append(uploaded.size)
        else:
            uploaded.file.seek(0, 2)
            sizes.append(uploaded.file.tell())
            uploaded.file.seek(0)
    service.validate_batch(len(files), sizes)

    items: list[BatchUploadItem] = []
    for index, uploaded in enumerate(files):
        name = uploaded.filename or ""
        try:
            outcome = service.upload(
                project_id, uploaded.file, name, uploaded.content_type,
            )
            asset = service.require_asset(outcome.asset_id)
            state = (
                "created" if outcome.asset_created else
                "linked" if outcome.link_created else "already_linked"
            )
            items.append(BatchUploadItem(
                index=index, filename=name, status=state, asset=_read_model(asset),
                asset_created=outcome.asset_created, link_created=outcome.link_created,
            ))
        except AssetError as exc:
            items.append(BatchUploadItem(
                index=index, filename=name, status="error",
                error=BatchFileError(code=exc.code, message=exc.message, status=exc.status),
            ))
    failures = sum(item.error is not None for item in items)
    return BatchUploadResponse(
        project_id=project_id, total=len(items),
        success=len(items)-failures, failed=failures, items=items,
    )


def _asset_page(page) -> AssetPage:
    return AssetPage(
        items=[
            AssetListItemRead(
                asset=_read_model(item.asset),
                project_id=item.project_id,
                display_name=item.display_name,
                added_at=item.added_at,
                **({"annotation_summary": asdict(item.annotation_summary)} if item.annotation_summary else {}),
            ) for item in page.items
        ],
        total=page.total, limit=page.limit, offset=page.offset,
    )


@router.get("/assets", response_model=AssetPage, response_model_exclude_unset=True)
def list_assets(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: str | None = Query(None, max_length=200),
    project_id: UUID | None = Query(None),
    mime_type: str | None = Query(None),
    created_from: datetime | None = Query(None),
    created_to: datetime | None = Query(None),
    sort: str = Query("-created_at"),
    class_id: UUID | None = Query(None),
    annotation_state: str | None = Query(None),
    include_annotation_summary: bool = Query(False),
    service: AssetService = Depends(get_asset_service),
):
    """Metadata-only global page; optional Project membership filter."""
    return _asset_page(service.list_assets(AssetListQuery(
        limit=limit, offset=offset, q=q, project_id=project_id,
        mime_type=mime_type, created_from=created_from,
        created_to=created_to, sort=sort, class_id=class_id,
        annotation_state=annotation_state, include_annotation_summary=include_annotation_summary,
    )))


@router.get("/projects/{project_id}/assets", response_model=AssetPage, response_model_exclude_unset=True)
def list_project_assets(
    project_id: UUID,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: str | None = Query(None, max_length=200),
    mime_type: str | None = Query(None),
    created_from: datetime | None = Query(None),
    created_to: datetime | None = Query(None),
    sort: str = Query("-created_at"),
    class_id: UUID | None = Query(None),
    annotation_state: str | None = Query(None),
    include_annotation_summary: bool = Query(False),
    service: AssetService = Depends(get_asset_service),
):
    """Only assets linked to this active Project, including its display names."""
    return _asset_page(service.list_assets(AssetListQuery(
        limit=limit, offset=offset, q=q, project_id=project_id,
        mime_type=mime_type, created_from=created_from,
        created_to=created_to, sort=sort, class_id=class_id,
        annotation_state=annotation_state, include_annotation_summary=include_annotation_summary,
    )))


@router.post(
    "/projects/{project_id}/assets/{asset_id}",
    response_model=AssetUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def link_existing_asset(
    project_id: UUID, asset_id: UUID,
    payload: AssetLinkRequest, response: Response,
    service: AssetService = Depends(get_asset_service),
):
    """Attach an existing Asset without copying its original or preview."""
    result = service.link_existing(
        project_id, asset_id, display_name=payload.display_name,
    )
    response.status_code = 201 if result.link_created else 200
    response.headers["Location"] = f"/api/v1/assets/{asset_id}"
    return AssetUploadResponse(
        asset=_read_model(service.require_asset(asset_id)),
        project_id=project_id,
        asset_created=False,
        link_created=result.link_created,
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
    # HTTP filenames are display-only UTF-8, never local paths.
    safe_name = quote(entity.facts.original_filename, safe="")
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{safe_name}",
        "X-Content-SHA256": entity.facts.sha256,
        "Cache-Control": "private, max-age=3600",
    }
    # All providers finish checksum verification before HTTP 200.
    stream = service.open_verified_original_for_download(asset_id)
    headers["Content-Length"] = str(entity.facts.byte_size)
    return VerifiedOriginalDownloadResponse(
        stream, media_type=entity.facts.mime_type, headers=headers,
    )


@router.get("/assets/{asset_id}/metadata", response_model=AssetUserMetadataRead)
def get_metadata(asset_id: UUID, response: Response,
                 service: AssetService = Depends(get_asset_service)):
    meta = service.get_user_metadata(asset_id)
    response.headers["ETag"] = entity_tag(meta.revision)
    return AssetUserMetadataRead(**asdict(meta))


@router.patch("/assets/{asset_id}", response_model=AssetUserMetadataRead)
def patch_metadata(asset_id: UUID, payload: AssetUserMetadataPatch, response: Response,
                   if_match: str | None = Header(None, alias="If-Match"),
                   service: AssetService = Depends(get_asset_service)):
    meta = service.patch_user_metadata(asset_id, payload.description, parse_entity_tag(if_match))
    response.headers["ETag"] = entity_tag(meta.revision)
    return AssetUserMetadataRead(**asdict(meta))


@router.get("/admin/assets/integrity", response_model=AssetIntegrityPage)
def integrity_page(limit: int = Query(5, ge=1, le=10), offset: int = Query(0, ge=0),
                   service: AssetService = Depends(get_asset_service)):
    return service.check_integrity_page(limit, offset)


@router.get("/assets/{asset_id}/memberships", response_model=AssetMemberships)
def memberships(asset_id: UUID, limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0),
                service: AssetService = Depends(get_asset_service)):
    page = service.membership_page(asset_id, limit, offset)
    return AssetMemberships(items=[AssetMembershipRead(**asdict(item)) for item in page.items],
                            total=page.total, limit=page.limit, offset=page.offset)


@router.get("/assets/{asset_id}/integrity", response_model=AssetIntegrityRead)
def asset_integrity(asset_id: UUID, service: AssetService = Depends(get_asset_service)):
    return service.check_integrity(asset_id)


@router.get("/assets/{asset_id}/display",
            responses={200: {"content": {"image/png": {}}}})
def get_display(asset_id: UUID, service: AssetService = Depends(get_asset_service)):
    display = service.open_display(asset_id)
    return VerifiedOriginalDownloadResponse(display, media_type="image/png",
                                            headers={"Cache-Control": "private, no-store"})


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
