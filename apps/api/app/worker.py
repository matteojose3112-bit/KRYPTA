import logging
import time
from uuid import uuid4

from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.services.job_queue import process_next_job
from app.services.worker_heartbeat import record_worker_heartbeat

configure_logging()
logger = logging.getLogger("krypta.worker")
HEARTBEAT_INTERVAL_SECONDS = 15


def run_worker(poll_seconds: float = 2.0) -> None:
    worker_id = uuid4().hex
    last_heartbeat = 0.0
    logger.info("KRYPTA background worker started", extra={"event": "worker.started", "worker_id": worker_id})
    record_worker_heartbeat(SessionLocal, worker_id, "running")
    try:
        while True:
            try:
                if not process_next_job(SessionLocal):
                    time.sleep(poll_seconds)
                now = time.monotonic()
                if now - last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
                    record_worker_heartbeat(SessionLocal, worker_id, "running")
                    last_heartbeat = now
            except KeyboardInterrupt:
                logger.info("KRYPTA background worker stopping", extra={"event": "worker.stopping", "worker_id": worker_id})
                return
            except Exception:
                logger.exception("Background worker iteration failed", extra={"event": "worker.iteration_failed", "worker_id": worker_id})
                time.sleep(min(30.0, poll_seconds * 5))
    finally:
        try:
            record_worker_heartbeat(SessionLocal, worker_id, "stopped")
        except Exception:
            logger.exception("Could not persist worker shutdown heartbeat", extra={"event": "worker.shutdown_heartbeat_failed", "worker_id": worker_id})


if __name__ == "__main__":
    run_worker()
