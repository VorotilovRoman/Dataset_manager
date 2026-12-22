"""ASGI application entrypoint. No SQL or S3 client is created at import time."""
import logging
import time
import uuid
from contextlib import asynccontextmanager, ExitStack

from anyio import to_thread, CancelScope

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.system import router as system_router
from app.api.v1.catalog import router as catalog_router
from app.api.v1.assets import router as assets_router
from app.api.v1.annotations import router as annotations_router
from app.api.v1.datasets import router as datasets_router
from app.api.v1.jobs import router as jobs_router
from app.domain.jobs import JobError
from app.jobs.executor import JobExecutor
from app.api.upload_body_limit import UploadBodyLimitMiddleware
from app.domain.catalog import CatalogError
from app.domain.assets import AssetError
from app.domain.annotations import AnnotationError
from app.domain.datasets import DatasetError
from app.core.config import Settings, get_settings, load_settings, STATE_ROOT
from app.core.logging import configure_logging
from app.storage.factory import make_storage_backend

logger = logging.getLogger("idm.http")


def create_app(settings: Settings | None = None, *, job_handlers=None, managed_root=None, local_origin: str | None = None) -> FastAPI:
    if settings is None and managed_root is None:
        managed_root = STATE_ROOT
    current = (load_settings(managed_root, settings) if managed_root is not None
               else settings if settings is not None else get_settings())

    explicit_handlers = None if job_handlers is None else dict(job_handlers)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_logging(current.app_log_level)
        guard = ExitStack()
        backend = None
        worker = None
        handlers = dict(explicit_handlers or {})
        app.state.jobs = None
        app.state.job_executor = None
        try:
            if managed_root is not None:
                from app.storage.maintenance_lock import exclusive
                guard.enter_context(exclusive(managed_root))
                # App construction/import can precede lifespan. Never serve
                # an obsolete cached profile after an intervening cutover.
                if load_settings(managed_root, settings) != current:
                    raise RuntimeError("Storage selection changed; restart backend")
            backend = make_storage_backend(current)
            backend.initialize()
            app.state.storage = backend
            if current.storage_mode == "sql":
                from app.storage.sql.catalog_repository import SQLCatalogRepository
                app.state.catalog = SQLCatalogRepository(backend.engine)
                from app.services.assets_service import AssetService
                from app.storage.sql.asset_repository import SQLAssetRepository
                app.state.assets = AssetService(SQLAssetRepository(backend.engine), current)
                from app.storage.sql.annotation_repository import SQLAnnotationRepository
                app.state.annotations = SQLAnnotationRepository(backend.engine)
                from app.storage.sql.dataset_repository import SQLDatasetRepository
                app.state.datasets = SQLDatasetRepository(backend.engine)
                from app.storage.sql.job_repository import SQLJobRepository
                # Explicit old-schema maintenance clients remain compatible;
                # no managed jobs are served until the 0008 migration exists.
                with backend.engine.connect() as conn:
                    schema_head = conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()
                if schema_head in ("0008_durable_jobs", "0009_job_blobs", "0010_history_compat"):
                    jobs = SQLJobRepository(backend.engine)
                    jobs.initialize()
                    app.state.jobs = jobs
                if schema_head in ("0009_job_blobs", "0010_history_compat"):
                    from app.storage.sql.job_blobs import SQLJobBlobStore
                    worker = JobExecutor(jobs, SQLJobBlobStore(backend.engine), handlers)
            else:
                from app.storage.s3.catalog_repository import S3CatalogRepository
                from app.storage.s3.dataset_layout import select_layout, make_dataset_repository
                generation = select_layout(backend)
                catalog = S3CatalogRepository(backend)
                catalog.initialize()
                app.state.catalog = catalog
                # Asset and Catalog share the same single-process S3 writer lock.
                # Both initialize and recover before serving HTTP requests.
                from app.services.assets_service import AssetService
                from app.storage.s3.asset_repository import S3AssetRepository
                assets = S3AssetRepository(backend, catalog)
                assets.initialize()
                from app.storage.s3.annotation_repository import S3AnnotationRepository
                annotations = S3AnnotationRepository(backend, catalog, assets)
                annotations.initialize()
                assets.bind_annotation_index(annotations)
                app.state.annotations = annotations
                datasets = make_dataset_repository(backend, catalog, annotations, generation)
                datasets.initialize()
                app.state.datasets = datasets
                app.state.assets = AssetService(assets, current)
                from app.storage.s3.job_repository import S3JobRepository
                jobs = S3JobRepository(backend, catalog)
                jobs.initialize()
                app.state.jobs = jobs
                from app.storage.s3.job_blobs import S3JobBlobStore
                worker = JobExecutor(jobs, S3JobBlobStore(backend), handlers)
            if worker is not None:
                if explicit_handlers is None:
                    from app.jobs.yolo_export import KIND, YoloExport
                    handlers[KIND] = YoloExport(app.state.assets)
                    from app.jobs.integrity_check import KIND as INTEGRITY_KIND, IntegrityCheck
                    handlers[INTEGRITY_KIND] = IntegrityCheck(app.state)
                    worker.handlers.update(handlers)
                worker.recover()
                app.state.job_executor = worker
                # No synthetic/default handler or consumption of queued jobs
                # until a trusted implementation is explicitly registered.
                if handlers:
                    worker.start()
            logger.info("Storage initialized: mode=%s", current.storage_mode)
            yield
        finally:
            # Keep provider open until cooperative shutdown completes. A
            # timeout is diagnostic, never permission to dispose active I/O.
            with CancelScope(shield=True):
                if worker is not None:
                    while not await to_thread.run_sync(worker.close):
                        logger.error("Job worker still stopping; storage remains open")
                app.state.job_executor = None
                app.state.jobs = None
                try:
                    if backend is not None:
                        backend.close()
                finally:
                    guard.close()

    api = FastAPI(title=current.app_name, version="0.1.0", lifespan=lifespan)
    api.state.settings = current
    # ASGI receive gate runs before multipart/form-data is parsed; its spool
    # stays temporary. Multipart header overhead is limited separately.
    api.add_middleware(
        UploadBodyLimitMiddleware,
        single_limit=current.max_upload_bytes + current.max_http_multipart_overhead_bytes,
        batch_limit=current.max_batch_bytes + current.max_http_multipart_overhead_bytes,
        annotation_limit=current.max_annotation_json_bytes,
    )
    api.add_middleware(
        CORSMiddleware,
        allow_origins=current.cors_origins if local_origin is None else [local_origin],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "If-Match", "Idempotency-Key"],
        expose_headers=["ETag", "Location", "X-Request-ID", "X-Content-SHA256", "Content-Disposition"],
    )

    @api.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled request exception", extra={"request_id": request_id})
            raise
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info("HTTP request", extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": elapsed_ms,
        })
        return response

    @api.exception_handler(CatalogError)
    async def catalog_error(request: Request, exc: CatalogError):
        return JSONResponse(
            status_code=exc.status,
            content={"error": {
                "code": exc.code, "message": exc.message, "details": exc.details,
            }, "request_id": getattr(request.state, "request_id", "")},
        )

    @api.exception_handler(JobError)
    async def job_error(request: Request, exc: JobError):
        return JSONResponse(status_code=exc.status, content={"error": {
            "code": exc.code, "message": exc.message, "details": exc.details,
        }, "request_id": getattr(request.state, "request_id", "")})

    @api.exception_handler(DatasetError)
    async def dataset_error(request: Request, exc: DatasetError):
        return JSONResponse(status_code=exc.status, content={"error": {
            "code": exc.code, "message": exc.message, "details": exc.details,
        }, "request_id": getattr(request.state, "request_id", "")})

    @api.exception_handler(AnnotationError)
    async def annotation_error(request: Request, exc: AnnotationError):
        return JSONResponse(status_code=exc.status, content={"error": {
            "code": exc.code, "message": exc.message, "details": exc.details,
        }, "request_id": getattr(request.state, "request_id", "")})

    @api.exception_handler(AssetError)
    async def asset_error(request: Request, exc: AssetError):
        return JSONResponse(
            status_code=exc.status,
            content={"error": {
                "code": exc.code, "message": exc.message, "details": {},
            }, "request_id": getattr(request.state, "request_id", "")},
        )

    @api.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        message = exc.detail if isinstance(exc.detail, str) else "HTTP error"
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": f"HTTP_{exc.status_code}", "message": message, "details": {}},
                     "request_id": getattr(request.state, "request_id", "")},
            headers=exc.headers,
        )

    @api.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "Invalid request", "details": {"errors": [
                         {"loc": list(e.get("loc", [])), "msg": str(e.get("msg", "")),
                          "type": str(e.get("type", ""))} for e in exc.errors()
                     ]}},
                     "request_id": getattr(request.state, "request_id", "")},
        )

    @api.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception):
        logger.exception("Unhandled API error", extra={"request_id": getattr(request.state, "request_id", "")})
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "INTERNAL_ERROR", "message": "Internal server error", "details": {}},
                     "request_id": getattr(request.state, "request_id", "")},
        )

    api.include_router(system_router, prefix="/api/v1")
    api.include_router(catalog_router, prefix="/api/v1")
    api.include_router(assets_router, prefix="/api/v1")
    api.include_router(annotations_router, prefix="/api/v1")
    api.include_router(datasets_router, prefix="/api/v1")
    api.include_router(jobs_router, prefix="/api/v1")
    return api


app = create_app()
