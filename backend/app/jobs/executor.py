"""Single-process durable queue and cooperative executor.

Trusted handlers are registered explicitly by the application. No generic
public job admission; each real handler requires validated snapshot capture.
Exactly one service instance / worker per active store is required.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from tempfile import SpooledTemporaryFile
from threading import Event, RLock, Thread, current_thread
from uuid import uuid4

from app.domain.jobs import (
    ERROR_CODES, JobError, idempotency_digest, matching_request, new_job,
    request_digest,
)
from app.jobs.blobs import LIMITS, SPOOL, limit_error
from app.jobs.records import missing, conflict, unavailable

MAX_QUEUE = 32
MAX_WORK_UNITS = 1_000_000
RETRYABLE = {"JOB_INTERRUPTED", "JOB_STORAGE_UNAVAILABLE", "JOB_INTERNAL_ERROR"}


class Interrupted(Exception):
    pass


class BoundedOutput:
    """Sequential writer for trusted handler output (not a random access file)."""
    def __init__(self, stream):
        self.stream = stream
        self.size = 0

    def write(self, data):
        if not isinstance(data, bytes):
            raise TypeError("Expected binary output")
        if self.size + len(data) > LIMITS["artifact"]:
            raise limit_error()
        count = self.stream.write(data)
        if count != len(data):
            raise OSError("Incomplete temporary write")
        self.size += count
        return count

    def tell(self):
        return self.size

    def flush(self):
        self.stream.flush()


class JobExecutor:
    """Handlers expose prepare(verified_stream)->(total, plan),
    run(plan, output, checkpoint). Prepare and run must be cooperative,
    finite, and must not alter persisted business records. checkpoint(done)
    checks stop/cancel and persists nondecreasing progress. The handler must
    report every required unit before returning. No arbitrary user code.
    """
    def __init__(self, repo, blobs, handlers, *, max_queue=MAX_QUEUE, clock=None):
        if type(max_queue) is not int or not 1 <= max_queue <= MAX_QUEUE:
            raise ValueError("Invalid job queue capacity")
        self.repo, self.blobs = repo, blobs
        self.handlers = dict(handlers)
        self.max_queue = max_queue
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._lock = RLock()
        self._stop, self._wake = Event(), Event()
        self._thread = None
        self._executing = False
        self._recovered = False
        self._broken = False

    def check_ready(self):
        if self._broken or self._stop.is_set() or not self._recovered:
            raise unavailable()
        self.repo.check_ready()

    def _get(self, job_id):
        job = self.repo.get_job(job_id)
        if job is None:
            raise missing()
        return job

    def _now(self, job):
        return max(self.clock(), job.updated_at)

    def _change(self, job, action, **params):
        return self.repo.transition(job.id, job.revision, action, self._now(job), **params)

    def _admission_time(self):
        """Persist a strict admission order even on coarse/backward clocks.

        The service lock serializes admissions, and both repositories return
        newest creation first. Read the durable maximum on every admission so
        a restart or uncertain create acknowledgement cannot reset ordering.
        Existing ties from older metadata retain the UUID tie-break.
        """
        now = self.clock()
        latest = self.repo.list_jobs(limit=1).items
        if latest and now <= latest[0].created_at:
            now = latest[0].created_at + timedelta(microseconds=1)
        return now

    def _capacity(self):
        if self.repo.list_jobs(limit=1, state="queued").total >= self.max_queue:
            raise JobError(429, "JOB_QUEUE_FULL", "Job queue is full")

    def recover(self):
        """Call once after repository journal recovery, before any worker.
        Queued jobs stay queued; interrupted running jobs fail or cancel.
        """
        with self._lock:
            if self._thread is not None or self._executing or self._recovered or self._stop.is_set():
                raise conflict()
            while True:
                page = self.repo.list_jobs(limit=1, state="running")
                if not page.items:
                    break
                self._change(page.items[0], "recover")
            self._recovered = True

    def submit(self, kind, key, normalized_request, capture):
        """capture() returns a context manager yielding frozen binary input.
        Validate caller intent before capture; exact retries never recapture.
        Only a verified durable snapshot can become a visible queued job.
        """
        with self._lock:
            self.check_ready()
            request_digest(kind, normalized_request)
            existing = self.repo.find_job(kind, idempotency_digest(key))
            if existing is not None:
                matching_request(existing, kind, key, normalized_request)
                return existing
            if kind not in self.handlers:
                raise JobError(422, "JOB_KIND_UNAVAILABLE", "Job handler is not registered")
            self._capacity()
            with capture() as stream:
                snapshot = self.blobs.save("snapshot", stream)
            job = new_job(uuid4(), kind, key, normalized_request, snapshot, self._admission_time())
            result = self.repo.create_job(job)
            self._wake.set()
            return result

    def cancel(self, job_id, revision):
        with self._lock:
            self.check_ready()
            job = self._get(job_id)
            if type(revision) is not int or job.revision != revision:
                raise conflict()
            result = self._change(job, "cancel")
            self._wake.set()
            return result

    def retry(self, job_id, revision):
        with self._lock:
            self.check_ready()
            job = self._get(job_id)
            if (type(revision) is not int or job.revision != revision or job.state != "failed"
                    or not job.retryable or job.kind not in self.handlers):
                raise conflict()
            self._capacity()
            with self.blobs.open_verified("snapshot", job.snapshot):
                pass
            result = self._change(job, "retry")
            self._wake.set()
            return result

    @contextmanager
    def artifact(self, job_id):
        self.check_ready()
        job = self._get(job_id)
        if job.state != "completed" or job.artifact is None:
            raise conflict()
        with self.blobs.open_verified("artifact", job.artifact) as stream:
            yield job.artifact, stream

    def _checkpoint(self, job_id, attempt, done=None):
        with self._lock:
            job = self._get(job_id)
            if job.state != "running" or job.attempt != attempt:
                raise Interrupted()
            if job.cancel_requested or self._stop.is_set():
                raise Interrupted()
            if done is not None:
                if type(done) is not int or not job.done <= done <= job.total:
                    raise ValueError("Invalid handler progress")
                if done != job.done:
                    job = self._change(job, "progress", done=done)
            return job

    def _finish_error(self, job_id, attempt, code):
        try:
            self._persist_error(job_id, attempt, code)
        except Exception:
            self._broken = True
            raise

    def _persist_error(self, job_id, attempt, code):
        with self._lock:
            job = self._get(job_id)
            if job.attempt != attempt or job.state not in ("queued", "running"):
                return
            if job.state == "queued":
                if self._stop.is_set():
                    return
                job = self._change(job, "start", total=0)
            if job.cancel_requested:
                self._change(job, "ack_cancel")
            else:
                self._change(job, "fail", code=code, retryable=code in RETRYABLE)

    def run_once(self):
        """Execute at most one job; false when no queued job exists.
        Called by the sole worker; deterministic synchronous hook for tests.
        """
        with self._lock:
            self.check_ready()
            if self._executing or (self._thread is not None and self._thread is not current_thread()):
                raise conflict()
            page = self.repo.list_jobs(limit=100, state="queued")
            if not page.items:
                return False
            if page.total > self.max_queue:
                self._broken = True
                raise unavailable()
            job = min(page.items, key=lambda j: (j.created_at, str(j.id)))
            # During staged handler rollout, preserve unsupported queued work.
            # Do not skip the oldest job: retain strict global FIFO.
            if job.kind not in self.handlers:
                return False
            self._executing = True
        try:
            handler = self.handlers.get(job.kind)
            if handler is None:
                raise JobError(422, "JOB_INVALID_INPUT", "No registered handler")
            with self.blobs.open_verified("snapshot", job.snapshot) as stream:
                total, plan = handler.prepare(stream)
                if type(total) is not int or not 0 <= total <= MAX_WORK_UNITS:
                    raise limit_error()
                with self._lock:
                    current = self._get(job.id)
                    if current.state != "queued" or current.revision != job.revision or self._stop.is_set():
                        return True
                    running = self._change(current, "start", total=total)
                def check(done=None):
                    return self._checkpoint(job.id, running.attempt, done)
                check()
                with SpooledTemporaryFile(max_size=SPOOL, mode="w+b") as output:
                    writer = BoundedOutput(output)
                    handler.run(plan, writer, check)
                    if check().done != total:
                        raise ValueError("Handler returned incomplete progress")
                    output.seek(0)
                    artifact = self.blobs.save("artifact", output)
                with self._lock:
                    current = check()
                    self._change(current, "complete", artifact=artifact)
            return True
        except Interrupted:
            self._finish_error(job.id, job.attempt, "JOB_INTERRUPTED")
            return True
        except JobError as exc:
            # An uncertain metadata commit must never be followed by a
            # second guessed mutation. Read authoritative state; if that
            # fails, stop and require normal repository restart/recovery.
            if exc.code == "JOB_STORAGE_UNAVAILABLE":
                self._broken = True
                raise
            code = exc.code if exc.code in ERROR_CODES else "JOB_INVALID_INPUT"
            self._finish_error(job.id, job.attempt, code)
            return True
        except Exception:
            self._finish_error(job.id, job.attempt, "JOB_INTERNAL_ERROR")
            return True
        finally:
            with self._lock:
                self._executing = False

    def start(self):
        with self._lock:
            self.check_ready()
            if self._thread is not None or self._executing:
                raise conflict()
            self._thread = Thread(target=self._loop, name="idm-job-worker", daemon=False)
            self._thread.start()

    def _loop(self):
        try:
            while not self._stop.is_set():
                self._wake.clear()
                if not self.run_once():
                    self._wake.wait(0.25)
        except Exception:
            if not self._stop.is_set():
                self._broken = True

    def close(self, timeout=30):
        """Cooperative shutdown; caller must not close provider while false."""
        self._stop.set()
        self._wake.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return (thread is None or not thread.is_alive()) and not self._executing
