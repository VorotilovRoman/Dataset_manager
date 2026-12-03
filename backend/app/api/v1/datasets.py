"""Stage 5-B provider-neutral REST catalog and empty draft endpoints."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.v1.schemas.catalog import CatalogErrorResponse, Page
from app.api.v1.schemas.datasets import DatasetCreate, DatasetPatch, DatasetRead, DatasetVersionRead, DraftCreate, DatasetItemRead, DatasetItemsPage, ReplaceItems, AutoSplit, ValidateVersion, DatasetValidationRead, PublishVersion, DatasetStatsRead
from app.core.security import require_api_token
from app.domain.catalog import entity_tag
from app.domain.datasets import DatasetError
from app.storage.contracts.repositories import DatasetRepository

router = APIRouter(tags=["Datasets"], dependencies=[Depends(require_api_token)],
                   responses={code: {"model": CatalogErrorResponse} for code in (401, 404, 409, 413, 422, 503)})


def get_datasets(request: Request) -> DatasetRepository:
    repo = getattr(request.app.state, "datasets", None)
    if repo is None:
        raise DatasetError(503, "DATASET_STORAGE_UNAVAILABLE", "Dataset provider not yet implemented")
    repo.check_ready()
    return repo


def _page(result, model):
    return Page[model](items=[model.model_validate(row) for row in result.items],
                       total=result.total, limit=result.limit, offset=result.offset)


def _etag(response, record):
    response.headers["ETag"] = entity_tag(record.revision)
    return record


@router.get("/projects/{project_id}/datasets", response_model=Page[DatasetRead])
def list_datasets(project_id: UUID, limit: int = Query(20, ge=1, le=100),
                  offset: int = Query(0, ge=0), include_archived: bool = False,
                  repo: DatasetRepository = Depends(get_datasets)):
    return _page(repo.list_datasets(project_id, limit, offset, include_archived), DatasetRead)


@router.post("/projects/{project_id}/datasets", status_code=201, response_model=DatasetRead)
def create_dataset(project_id: UUID, payload: DatasetCreate, response: Response,
                   repo: DatasetRepository = Depends(get_datasets)):
    result = repo.create_dataset(project_id, payload.model_dump())
    response.headers["Location"] = f"/api/v1/datasets/{result.id}"
    return _etag(response, result)


@router.get("/datasets/{dataset_id}", response_model=DatasetRead)
def get_dataset(dataset_id: UUID, response: Response, repo: DatasetRepository = Depends(get_datasets)):
    return _etag(response, repo.get_dataset(dataset_id))


@router.patch("/datasets/{dataset_id}", response_model=DatasetRead)
def patch_dataset(dataset_id: UUID, payload: DatasetPatch, response: Response,
                  repo: DatasetRepository = Depends(get_datasets)):
    result = repo.patch_dataset(dataset_id, payload.model_dump(exclude_unset=True, exclude={"expected_revision"}),
                                payload.expected_revision)
    return _etag(response, result)


@router.delete("/datasets/{dataset_id}", status_code=204)
def archive_dataset(dataset_id: UUID, expected_revision: int = Query(..., ge=1, lt=2**31 - 1),
                    repo: DatasetRepository = Depends(get_datasets)):
    repo.archive_dataset(dataset_id, expected_revision)
    return Response(status_code=204)


@router.get("/datasets/{dataset_id}/versions", response_model=Page[DatasetVersionRead])
def list_versions(dataset_id: UUID, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                  repo: DatasetRepository = Depends(get_datasets)):
    return _page(repo.list_versions(dataset_id, limit, offset), DatasetVersionRead)


@router.post("/datasets/{dataset_id}/versions", status_code=201, response_model=DatasetVersionRead)
def create_draft(dataset_id: UUID, payload: DraftCreate, response: Response,
                 repo: DatasetRepository = Depends(get_datasets)):
    result = repo.create_draft(dataset_id, payload.expected_revision)
    response.headers["Location"] = f"/api/v1/dataset-versions/{result.id}"
    return _etag(response, result)


@router.get("/dataset-versions/{version_id}", response_model=DatasetVersionRead)
def get_version(version_id: UUID, response: Response, repo: DatasetRepository = Depends(get_datasets)):
    return _etag(response, repo.get_version(version_id))


@router.get("/dataset-versions/{version_id}/items", response_model=DatasetItemsPage)
def list_items(version_id: UUID, response: Response, limit: int = Query(20, ge=1, le=100),
               offset: int = Query(0, ge=0), repo: DatasetRepository = Depends(get_datasets)):
    revision, page = repo.list_items(version_id, limit, offset)
    response.headers["ETag"] = entity_tag(revision)
    return DatasetItemsPage(items=[DatasetItemRead.model_validate(row) for row in page.items],
                            total=page.total, limit=page.limit, offset=page.offset, revision=revision)


@router.put("/dataset-versions/{version_id}/items", response_model=DatasetVersionRead)
def replace_items(version_id: UUID, payload: ReplaceItems, response: Response,
                  repo: DatasetRepository = Depends(get_datasets)):
    result = repo.replace_items(version_id, payload.expected_revision,
                                tuple(item.command() for item in payload.items))
    return _etag(response, result)


@router.post("/dataset-versions/{version_id}/split", response_model=DatasetVersionRead)
def auto_split(version_id: UUID, payload: AutoSplit, response: Response,
               repo: DatasetRepository = Depends(get_datasets)):
    return _etag(response, repo.auto_split(version_id, payload.expected_revision, payload.command()))


@router.post("/dataset-versions/{version_id}/validate", response_model=DatasetValidationRead)
def validate_version(version_id: UUID, payload: ValidateVersion, response: Response,
                     repo: DatasetRepository = Depends(get_datasets)):
    result = repo.validate_version(version_id, payload.expected_revision, payload.allow_unannotated)
    response.headers["ETag"] = entity_tag(result["revision"])
    return result


@router.post("/dataset-versions/{version_id}/publish", response_model=DatasetVersionRead)
def publish_version(version_id: UUID, payload: PublishVersion, response: Response,
                    repo: DatasetRepository = Depends(get_datasets)):
    return _etag(response, repo.publish(version_id, payload.expected_revision,
                                        payload.allow_unannotated, payload.operation_id))


@router.get("/dataset-versions/{version_id}/stats", response_model=DatasetStatsRead)
def version_statistics(version_id: UUID, response: Response,
                       repo: DatasetRepository = Depends(get_datasets)):
    result = repo.statistics(version_id)
    response.headers["ETag"] = entity_tag(result["revision"])
    response.headers["Cache-Control"] = "no-store"
    return result
