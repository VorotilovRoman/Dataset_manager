"""Provider-independent Stage 2 REST routes for SQL and S3 catalogs."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status

from app.api.v1.schemas.catalog import (
    ClassCreate, ClassPatch, ClassRead, DomainCreate, DomainPatch, DomainRead,
    Page, ProjectCreate, ProjectPatch, ProjectRead, CatalogErrorResponse,
)
from app.core.security import require_api_token
from app.domain.catalog import entity_tag, not_found, parse_entity_tag
from app.storage.contracts.repositories import CatalogListQuery, CatalogRepository

CATALOG_ERROR_RESPONSES = {
    401: {"model": CatalogErrorResponse, "description": "Bearer authentication required"},
    404: {"model": CatalogErrorResponse, "description": "Resource not found"},
    409: {"model": CatalogErrorResponse, "description": "Business conflict or uniqueness violation"},
    412: {"model": CatalogErrorResponse, "description": "Stale If-Match revision"},
    422: {"model": CatalogErrorResponse, "description": "Invalid body, query or precondition syntax"},
    428: {"model": CatalogErrorResponse, "description": "Missing If-Match revision"},
    503: {"model": CatalogErrorResponse, "description": "Selected catalog temporarily unavailable"},
}

router = APIRouter(
    tags=["Catalog"], dependencies=[Depends(require_api_token)],
    responses=CATALOG_ERROR_RESPONSES,
)


def get_catalog(request: Request) -> CatalogRepository:
    catalog = getattr(request.app.state, "catalog", None)
    if catalog is None:
        raise HTTPException(
            status_code=503,
            detail="Catalog is unavailable for the selected storage provider",
        )
    return catalog


def _page(result, model):
    return Page[model](
        items=[model.model_validate(row) for row in result.items],
        total=result.total, limit=result.limit, offset=result.offset,
    )


def _etag(response: Response, revision: int) -> None:
    response.headers["ETag"] = entity_tag(revision)


@router.get("/domains", response_model=Page[DomainRead])
def list_domains(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: str | None = Query(None, max_length=200),
    parent_id: UUID | None = None,
    sort: str = "-created_at",
    repo: CatalogRepository = Depends(get_catalog),
):
    return _page(repo.list_domains(CatalogListQuery(
        limit=limit, offset=offset, q=q, parent_id=parent_id, sort=sort,
    )), DomainRead)


@router.post("/domains", response_model=DomainRead, status_code=status.HTTP_201_CREATED)
def create_domain(payload: DomainCreate, response: Response, repo: CatalogRepository = Depends(get_catalog)):
    entity = repo.create_domain(payload.model_dump())
    response.headers["Location"] = f"/api/v1/domains/{entity.id}"
    _etag(response, entity.revision)
    return entity


@router.get("/domains/{domain_id}", response_model=DomainRead)
def get_domain(domain_id: UUID, response: Response, repo: CatalogRepository = Depends(get_catalog)):
    entity = repo.get_domain(domain_id)
    if entity is None:
        raise not_found("Domain")
    _etag(response, entity.revision)
    return entity


@router.patch("/domains/{domain_id}", response_model=DomainRead)
def patch_domain(
    domain_id: UUID, payload: DomainPatch, response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
    repo: CatalogRepository = Depends(get_catalog),
):
    entity = repo.patch_domain(
        domain_id, payload.model_dump(exclude_unset=True), parse_entity_tag(if_match),
    )
    _etag(response, entity.revision)
    return entity


@router.delete("/domains/{domain_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_domain(
    domain_id: UUID, if_match: str | None = Header(None, alias="If-Match"),
    repo: CatalogRepository = Depends(get_catalog),
):
    repo.delete_domain(domain_id, parse_entity_tag(if_match))


@router.get("/projects", response_model=Page[ProjectRead])
def list_projects(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: str | None = Query(None, max_length=200),
    domain_id: UUID | None = None,
    sort: str = "-created_at",
    repo: CatalogRepository = Depends(get_catalog),
):
    return _page(repo.list_projects(CatalogListQuery(
        limit=limit, offset=offset, q=q, domain_id=domain_id, sort=sort,
    )), ProjectRead)


@router.post("/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, response: Response, repo: CatalogRepository = Depends(get_catalog)):
    entity = repo.create_project(payload.model_dump())
    response.headers["Location"] = f"/api/v1/projects/{entity.id}"
    _etag(response, entity.revision)
    return entity


@router.get("/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: UUID, response: Response, repo: CatalogRepository = Depends(get_catalog)):
    entity = repo.get_project(project_id)
    if entity is None:
        raise not_found("Project")
    _etag(response, entity.revision)
    return entity


@router.patch("/projects/{project_id}", response_model=ProjectRead)
def patch_project(
    project_id: UUID, payload: ProjectPatch, response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
    repo: CatalogRepository = Depends(get_catalog),
):
    entity = repo.patch_project(
        project_id, payload.model_dump(exclude_unset=True), parse_entity_tag(if_match),
    )
    _etag(response, entity.revision)
    return entity


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: UUID, if_match: str | None = Header(None, alias="If-Match"),
    repo: CatalogRepository = Depends(get_catalog),
):
    repo.delete_project(project_id, parse_entity_tag(if_match))


@router.get("/projects/{project_id}/classes", response_model=Page[ClassRead])
def list_classes(
    project_id: UUID,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: str | None = Query(None, max_length=200),
    sort: str = "code",
    include_inactive: bool = False,
    repo: CatalogRepository = Depends(get_catalog),
):
    return _page(repo.list_classes(CatalogListQuery(
        project_id=project_id, limit=limit, offset=offset,
        q=q, sort=sort, include_inactive=include_inactive,
    )), ClassRead)


@router.post(
    "/projects/{project_id}/classes",
    response_model=ClassRead, status_code=status.HTTP_201_CREATED,
)
def create_class(
    project_id: UUID, payload: ClassCreate, response: Response,
    repo: CatalogRepository = Depends(get_catalog),
):
    entity = repo.create_class(project_id, payload.model_dump())
    response.headers["Location"] = f"/api/v1/classes/{entity.id}"
    _etag(response, entity.revision)
    return entity


@router.get("/classes/{class_id}", response_model=ClassRead)
def get_class(class_id: UUID, response: Response, repo: CatalogRepository = Depends(get_catalog)):
    entity = repo.get_class(class_id)
    if entity is None:
        raise not_found("Class")
    _etag(response, entity.revision)
    return entity


@router.patch("/classes/{class_id}", response_model=ClassRead)
def patch_class(
    class_id: UUID, payload: ClassPatch, response: Response,
    if_match: str | None = Header(None, alias="If-Match"),
    repo: CatalogRepository = Depends(get_catalog),
):
    entity = repo.patch_class(
        class_id, payload.model_dump(exclude_unset=True), parse_entity_tag(if_match),
    )
    _etag(response, entity.revision)
    return entity


@router.delete("/classes/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_class(
    class_id: UUID, if_match: str | None = Header(None, alias="If-Match"),
    repo: CatalogRepository = Depends(get_catalog),
):
    repo.archive_class(class_id, parse_entity_tag(if_match))
