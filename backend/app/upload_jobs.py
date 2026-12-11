"""In-memory registry of background upload jobs.

An upload used to hold its HTTP request open for the whole ingest (OCR, model
call, publish). On the free host a real scan takes minutes, and the browser or
the proxy dropped the connection first. Now the request returns at once with a
job id, the ingest runs on a background thread, and the page reads progress
from a status endpoint.

Kept in process memory on purpose: the demo runs one worker, and what is lost
on a restart is only the progress record. A document that finished before the
restart is already in the register; one cut off by it never reaches the
publish transaction, so nothing half-extracted appears. The status endpoint
answers 404 for a job it no longer knows, and the page reports that as an
interrupted upload to retry.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field

# Finished jobs are kept long enough for a polling page to read the outcome,
# then dropped so the registry cannot grow without bound.
_FINISHED_TTL_SECONDS = 6 * 60 * 60
_MAX_JOBS = 500


@dataclass
class UploadJob:
    id: str
    user_id: str
    package_id: str
    filename: str
    status: str = "processing"  # processing | done | failed
    result: dict | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None


class UploadJobs:
    def __init__(self) -> None:
        self._jobs: dict[str, UploadJob] = {}
        self._lock = threading.Lock()

    def create(self, *, user_id: str, package_id: str, filename: str) -> UploadJob:
        job = UploadJob(id=str(uuid.uuid4()), user_id=user_id,
                        package_id=package_id, filename=filename)
        with self._lock:
            self._prune_locked()
            self._jobs[job.id] = job
        return job

    def finish(self, job_id: str, *, result: dict) -> None:
        self._set(job_id, status="done", result=result)

    def fail(self, job_id: str, *, error: str) -> None:
        self._set(job_id, status="failed", error=error)

    def get(self, job_id: str, *, user_id: str, package_id: str) -> UploadJob | None:
        """Only the account and package that created the job can read it."""
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None or job.user_id != user_id or job.package_id != package_id:
            return None
        return job

    def _set(self, job_id: str, **changes) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            for key, value in changes.items():
                setattr(job, key, value)
            job.finished_at = time.time()

    def _prune_locked(self) -> None:
        now = time.time()
        for job_id in [j.id for j in self._jobs.values()
                       if j.finished_at and now - j.finished_at > _FINISHED_TTL_SECONDS]:
            del self._jobs[job_id]
        # Hard cap: drop the oldest finished jobs first, never a running one.
        overflow = len(self._jobs) - _MAX_JOBS + 1
        if overflow > 0:
            finished = sorted((j for j in self._jobs.values() if j.finished_at),
                              key=lambda j: j.finished_at)
            for job in finished[:overflow]:
                del self._jobs[job.id]


jobs = UploadJobs()
