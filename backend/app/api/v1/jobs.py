"""Authenticated provider-neutral job management; admission belongs to E/F."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.schemas.catalog import CatalogErrorResponse, Page
from app.core.security import require_api_token
from app.domain.catalog import entity_tag
from app.domain.jobs import JobKind, JobState, MAX_COUNTER
from app.jobs.blobs import CHUNK
from app.jobs.records import missing, unavailable
from app.jobs.yolo_export import KIND, capture_export
from app.jobs.integrity_check import KIND as INTEGRITY_KIND, COMMAND, capture_integrity

router = APIRouter(tags=["Jobs"], dependencies=[Depends(require_api_token)],
                   responses={code: {"model": CatalogErrorResponse}
                              for code in (401, 404, 409, 422, 429, 503)})


class ArtifactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    byte_size: int
    sha256: str


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    kind: JobKind
    state: JobState
    revision: int
    attempt: int
    done: int
    total: int | None
    progress: float
    cancel_requested: bool
    retryable: bool
    error_code: str | None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    artifact: ArtifactRead | None


class JobMutation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(strict=True, ge=1, le=MAX_COUNTER)


class ExportRequest(JobMutation):
    unsupported_format: Literal["skip", "png", "jpeg"] = "skip"
    allow_draft: bool = Field(default=False, strict=True)
    allow_unannotated: bool = Field(default=False, strict=True)


def get_executor(request: Request):
    worker = getattr(request.app.state, "job_executor", None)
    if worker is None:
        raise unavailable()
    worker.check_ready()
    return worker


def tagged(response, job):
    response.headers["ETag"] = entity_tag(job.revision)
    return JobRead.model_validate(job)


@router.post("/dataset-versions/{version_id}/exports", status_code=202, response_model=JobRead)
def create_export(version_id: UUID, payload: ExportRequest, request: Request, response: Response,
                  key: str = Header(..., alias="Idempotency-Key")):
    # Dependencies run before FastAPI checks missing headers. Only consult
    # storage once the authenticated export request has passed validation.
    worker = get_executor(request)
    command = payload.model_dump()
    # Old job keys and snapshot hashes must remain replayable.
    if command["unsupported_format"] == "skip":
        del command["unsupported_format"]
    normalized = {"version_id": str(version_id), **command}
    state = request.app.state
    job = worker.submit(KIND, key, normalized,
                        lambda: capture_export(state.datasets, state.annotations, state.assets, version_id, command))
    response.headers["Location"] = f"/api/v1/jobs/{job.id}"
    return tagged(response, job)


@router.post("/admin/integrity-check", status_code=202, response_model=JobRead)
@router.post("/storage/integrity-checks", status_code=202, response_model=JobRead, include_in_schema=False)
def create_integrity_check(response: Response,
                           key: str = Header(..., alias="Idempotency-Key"),
                           worker=Depends(get_executor)):
    job = worker.submit(INTEGRITY_KIND, key, COMMAND, capture_integrity)
    response.headers["Location"] = f"/api/v1/jobs/{job.id}"
    return tagged(response, job)


@router.get("/jobs", response_model=Page[JobRead])
def list_jobs(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
              state: JobState | None = None, worker=Depends(get_executor)):
    page = worker.repo.list_jobs(limit=limit, offset=offset, state=state)
    return Page[JobRead](items=[JobRead.model_validate(job) for job in page.items],
                         total=page.total, limit=page.limit, offset=page.offset)


@router.get("/jobs/{job_id}", response_model=JobRead)
def get_job(job_id: UUID, response: Response, worker=Depends(get_executor)):
    job = worker.repo.get_job(job_id)
    if job is None:
        raise missing()
    return tagged(response, job)


@router.post("/jobs/{job_id}/cancel", response_model=JobRead)
def cancel_job(job_id: UUID, payload: JobMutation, response: Response,
               worker=Depends(get_executor)):
    return tagged(response, worker.cancel(job_id, payload.expected_revision))


@router.post("/jobs/{job_id}/retry", response_model=JobRead)
def retry_job(job_id: UUID, payload: JobMutation, response: Response,
              worker=Depends(get_executor)):
    return tagged(response, worker.retry(job_id, payload.expected_revision))


@router.get("/jobs/{job_id}/issues")
def integrity_issues(job_id: UUID, limit: int = Query(20, ge=1, le=100),
                     offset: int = Query(0, ge=0), worker=Depends(get_executor)):
    from app.jobs.records import conflict
    from app.storage.canonical_backup import strict_json, BackupError, require
    from app.domain.jobs import JobError
    job = worker.repo.get_job(job_id)
    if job is None:
        raise missing()
    if job.kind != INTEGRITY_KIND:
        raise conflict()
    with worker.artifact(job_id) as (_, stream):
        try:
            report = strict_json(stream.read(16*1024*1024+1),16*1024*1024)
            require(report["schema_version"]==1 and report["status"] in ("pass","fail","inconclusive")
                    and isinstance(report["issues"],list),"INVALID_REPORT")
        except (BackupError,KeyError,TypeError) as exc:
            raise JobError(503,"JOB_ARTIFACT_INVALID","Invalid integrity report") from exc
    issues=report["issues"]
    return {"status":report["status"],"items":issues[offset:offset+limit],
            "total":len(issues),"limit":limit,"offset":offset}


@router.get("/jobs/{job_id}/export-summary")
def export_summary(job_id: UUID, limit: int = Query(20, ge=1, le=100),
                   offset: int = Query(0, ge=0), worker=Depends(get_executor)):
    """Read only the bounded manifest of a verified, persisted YOLO artifact."""
    from collections import Counter
    from zipfile import ZipFile, BadZipFile
    import json
    from app.domain.jobs import JobError
    from app.jobs.records import conflict
    job = worker.repo.get_job(job_id)
    if job is None:
        raise missing()
    if job.kind != KIND:
        raise conflict()
    with worker.artifact(job_id) as (_, stream):
        try:
            with ZipFile(stream) as archive:
                def read(name):
                    entries = [i for i in archive.infolist() if i.filename == name]
                    if len(entries) != 1 or entries[0].file_size > 64 * 1024 * 1024:
                        raise ValueError("Invalid manifest entry")
                    return json.loads(archive.read(entries[0]))
                manifest, warnings = read("manifest.json"), read("warnings.json")
            mapping = manifest["class_mapping"]
            if manifest["kind"] != KIND or not isinstance(mapping, list) or not isinstance(warnings, list):
                raise ValueError("Invalid export summary")
            return {"version_id": manifest["version_id"], "revision": manifest["revision"],
                    "snapshot_sha256": manifest["snapshot_sha256"],
                    "exported_counts": manifest["exported_counts"],
                    "skipped_counts": dict(Counter(row["skipped_reason"] for row in manifest["items"]
                                                   if row["skipped_reason"])),
                    "warning_counts": dict(Counter(row["code"] for row in warnings)),
                    "items": mapping[offset:offset+limit], "total": len(mapping),
                    "limit": limit, "offset": offset}
        except (BadZipFile, ValueError, KeyError, TypeError, OSError) as exc:
            raise JobError(503, "JOB_ARTIFACT_INVALID", "Invalid export summary") from exc


class VerifiedDownload(StreamingResponse):
    """Own the verified temporary spool until ASGI finishes or disconnects."""
    def __init__(self, context, stream, **kwargs):
        self.context = context
        def chunks():
            while block := stream.read(CHUNK):
                yield block
        super().__init__(chunks(), **kwargs)

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.context.__exit__(None, None, None)


@router.get("/jobs/{job_id}/download", response_class=StreamingResponse)
def download_job(job_id: UUID, worker=Depends(get_executor)):
    # Enter before response headers: corrupt/missing bytes yield structured 503.
    context = worker.artifact(job_id)
    ref, stream = context.__enter__()
    try:
        job = worker.repo.get_job(job_id)
        is_export = job is not None and job.kind == KIND
        is_integrity = job is not None and job.kind == INTEGRITY_KIND
        extension = "zip" if is_export else "json" if is_integrity else "bin"
        media_type = "application/zip" if is_export else "application/json" if is_integrity else "application/octet-stream"
        return VerifiedDownload(context, stream, media_type=media_type,
                                headers={"Content-Length": str(ref.byte_size),
                                         "X-Content-SHA256": ref.sha256,
                                         "Content-Disposition": f'attachment; filename="{job_id}.{extension}"',
                                         "Cache-Control": "no-store"})
    except BaseException:
        context.__exit__(None, None, None)
        raise
