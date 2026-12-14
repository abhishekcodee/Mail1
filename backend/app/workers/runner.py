"""Background thread that runs the sending engine inside the web process.

Render's free plan has no free background-worker service, so the engine runs as a daemon thread
of the web service. Because every bit of progress is stored in the database and jobs are leased,
the thread can be killed at any time (deploy, crash, free-tier spin-down) and the campaign continues
from where it stopped as soon as the service is running again.
"""
import logging
import os
import socket
import threading
import uuid

from app.workers.engine import run_once

log = logging.getLogger("bulkmail.worker")

_thread: threading.Thread | None = None
_stop = threading.Event()
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"


def is_running() -> bool:
    return _thread is not None and _thread.is_alive()


def start_worker(app) -> None:
    global _thread
    if is_running():
        return
    poll = app.config["WORKER_POLL_SECONDS"]

    def loop():
        log.info("Sending worker %s started", WORKER_ID)
        while not _stop.is_set():
            try:
                with app.app_context():
                    run_once(WORKER_ID, _stop)
            except Exception:  # noqa: BLE001
                log.exception("Worker loop error")
            _stop.wait(poll)
        log.info("Sending worker stopped")

    _stop.clear()
    _thread = threading.Thread(target=loop, name="bulkmail-worker", daemon=True)
    _thread.start()


def stop_worker(timeout: float = 10) -> None:
    _stop.set()
    if _thread is not None:
        _thread.join(timeout)
