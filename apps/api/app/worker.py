import logging
import time
from app.db.session import SessionLocal
from app.services.job_queue import process_next_job

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("krypta.worker")


def run_worker(poll_seconds: float = 2.0) -> None:
    logger.info("KRYPTA background worker started")
    while True:
        try:
            if not process_next_job(SessionLocal):
                time.sleep(poll_seconds)
        except KeyboardInterrupt:
            logger.info("KRYPTA background worker stopping")
            return
        except Exception:
            logger.exception("Background worker iteration failed")
            time.sleep(min(30.0, poll_seconds * 5))


if __name__ == "__main__":
    run_worker()
