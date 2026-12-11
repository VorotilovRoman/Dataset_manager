"""Stage 1 API: health, active storage profile and a protected smoke test."""
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.security import require_api_token
from app.services.storage_diagnostics import run_storage_self_test

router = APIRouter(tags=["System"])


@router.get("/health/live")
def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/health/ready")
def readiness(request: Request) -> dict[str, str]:
    try:
        request.app.state.storage.check_ready()
        request.app.state.assets.check_ready()
        annotations = getattr(request.app.state, "annotations", None)
        if annotations is not None:
            annotations.check_ready()
        datasets = getattr(request.app.state, "datasets", None)
        if datasets is not None:
            datasets.check_ready()
        jobs = getattr(request.app.state, "jobs", None)
        if jobs is not None:
            jobs.check_ready()
        worker = getattr(request.app.state, "job_executor", None)
        if worker is not None:
            worker.check_ready()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Storage is not ready") from exc
    return {"status": "ready"}


@router.get("/storage/status", dependencies=[Depends(require_api_token)])
def storage_status(request: Request) -> dict[str, object]:
    try:
        request.app.state.assets.check_ready()
        annotations = getattr(request.app.state, "annotations", None)
        if annotations is not None:
            annotations.check_ready()
        datasets = getattr(request.app.state, "datasets", None)
        if datasets is not None:
            datasets.check_ready()
        jobs = getattr(request.app.state, "jobs", None)
        if jobs is not None:
            jobs.check_ready()
        worker = getattr(request.app.state, "job_executor", None)
        if worker is not None:
            worker.check_ready()
        return asdict(request.app.state.storage.status())
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Storage status unavailable") from exc


@router.post("/storage/self-test", dependencies=[Depends(require_api_token)])
def storage_self_test(request: Request) -> dict[str, object]:
    try:
        return run_storage_self_test(request.app.state.storage)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Storage read/write verification failed") from exc
