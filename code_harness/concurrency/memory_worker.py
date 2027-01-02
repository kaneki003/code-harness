"""Memory jobs run independently of the tool jobs the agent must wait for."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from code_harness.tracing import log_event


# Each job completes the entire turn's maintenance before the next job starts.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="memory")
_lock = Lock()
_last_job = None


def _run(job, *args):
    try:
        job(*args)
    except Exception as error:
        # Background jobs must not print over the interactive prompt.
        log_event("memory_error", job=job.__name__, error=str(error))


def schedule_memory_job(job, *args):
    global _last_job
    with _lock:
        _last_job = _worker.submit(_run, job, *args)


def wait_for_memory_jobs(timeout=None):
    """Wait for all turns queued so far."""
    with _lock:
        job = _last_job
    if job is not None:
        job.result(timeout=timeout)


def has_pending_memory_jobs():
    with _lock:
        return _last_job is not None and not _last_job.done()


def shutdown_memory_workers():
    _worker.shutdown(wait=True)
