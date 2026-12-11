"""Chunked durable blobs in the active SQL database."""
from contextlib import contextmanager

from sqlalchemy import select, insert, func
from sqlalchemy.exc import SQLAlchemyError

from app.jobs.blobs import JobBlobStore, CHUNK, check_manifest, invalid
from app.jobs.records import unavailable
from app.storage.sql.models import job_blobs, job_blob_chunks


class SQLJobBlobStore(JobBlobStore):
    def __init__(self, engine):
        self.engine = engine

    def _persist(self, doc, source):
        try:
            with self.engine.begin() as conn:
                conn.execute(insert(job_blobs).values(id=doc["id"], document=doc))
                for index in range(doc["chunks"]):
                    block = source.read(CHUNK)
                    if len(block) != min(CHUNK, doc["byte_size"]-index*CHUNK):
                        raise invalid()
                    conn.execute(insert(job_blob_chunks).values(blob_id=doc["id"], part=index, data=block))
                if source.read(1):
                    raise invalid()
        except SQLAlchemyError as exc:
            raise unavailable() from exc

    @contextmanager
    def _read_parts(self, kind, ref):
        with self.engine.connect() as conn:
            doc = conn.scalar(select(job_blobs.c.document).where(job_blobs.c.id == str(ref.id)))
            check_manifest(doc, kind, ref)
            total = conn.scalar(select(func.count()).select_from(job_blob_chunks).where(
                job_blob_chunks.c.blob_id == str(ref.id)))
            if total != doc["chunks"]:
                raise invalid()

            def parts():
                for index in range(total):
                    criteria = (job_blob_chunks.c.blob_id == str(ref.id)) & (job_blob_chunks.c.part == index)
                    size = conn.scalar(select(func.length(job_blob_chunks.c.data)).where(criteria))
                    if size != min(CHUNK, doc["byte_size"]-index*CHUNK):
                        raise invalid()
                    yield conn.scalar(select(job_blob_chunks.c.data).where(criteria))
            yield doc, parts()
