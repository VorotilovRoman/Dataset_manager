"""Annotation REST slice; SQL initially, S3 enabled only after its repository."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.v1.schemas.annotations import RevisionCreate, RevisionRead, SetCreate, SetRead, SummaryRead
from app.api.v1.schemas.catalog import CatalogErrorResponse, Page
from app.core.security import require_api_token
from app.domain.annotations import AnnotationError
from app.storage.contracts.repositories import AnnotationRepository

router = APIRouter(tags=["Annotations"], dependencies=[Depends(require_api_token)],
                   responses={code: {"model": CatalogErrorResponse}
                              for code in (401, 404, 409, 413, 422, 503)})


def get_annotations(request: Request) -> AnnotationRepository:
    repo = getattr(request.app.state, "annotations", None)
    if repo is None:
        raise AnnotationError(503, "ANNOTATION_STORAGE_UNAVAILABLE",
                              "Annotations are not yet implemented for this storage provider")
    repo.check_ready()
    return repo


def _page(result, model):
    return Page[model](items=[model.model_validate(row) for row in result.items],
                       total=result.total, limit=result.limit, offset=result.offset)


@router.get("/projects/{project_id}/assets/{asset_id}/annotation-sets", response_model=Page[SetRead])
def list_sets(project_id: UUID, asset_id: UUID, limit: int = Query(20, ge=1, le=100),
              offset: int = Query(0, ge=0), repo: AnnotationRepository = Depends(get_annotations)):
    return _page(repo.list_sets(project_id, asset_id, limit, offset), SetRead)


@router.post("/annotation-sets", status_code=201, response_model=SetRead)
def create_set(payload: SetCreate, response: Response, repo: AnnotationRepository = Depends(get_annotations)):
    result = repo.create_set(payload.command())
    response.headers["Location"] = f"/api/v1/annotation-sets/{result.id}"
    return result


@router.get("/annotation-sets/{set_id}", response_model=SetRead)
def get_set(set_id: UUID, repo: AnnotationRepository = Depends(get_annotations)):
    return repo.get_set(set_id)


@router.get("/annotation-sets/{set_id}/revisions", response_model=Page[SummaryRead])
def list_revisions(set_id: UUID, limit: int = Query(20, ge=1, le=100),
                   offset: int = Query(0, ge=0), repo: AnnotationRepository = Depends(get_annotations)):
    return _page(repo.list_revisions(set_id, limit, offset), SummaryRead)


@router.get("/annotation-revisions/{revision_id}", response_model=RevisionRead)
def get_revision(revision_id: UUID, repo: AnnotationRepository = Depends(get_annotations)):
    return repo.get_revision(revision_id)


@router.post("/annotation-sets/{set_id}/revisions", status_code=201, response_model=RevisionRead,
             responses={200: {"model": RevisionRead, "description": "Replay of committed operation"}})
def append_revision(set_id: UUID, payload: RevisionCreate, response: Response,
                    repo: AnnotationRepository = Depends(get_annotations)):
    result = repo.append_revision(set_id, payload.command())
    response.status_code = 201 if result.created else 200
    response.headers["Location"] = f"/api/v1/annotation-revisions/{result.revision.id}"
    return result.revision
