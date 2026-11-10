"""
app/workers/worker_runner.py – Long-running worker process entry point.

Run with:
    python -m app.workers.worker_runner

The worker polls for jobs, processes them, and sleeps between polls.
Multiple worker instances can run safely thanks to SELECT FOR UPDATE SKIP LOCKED.
"""

from __future__ import annotations

import logging
import signal
import sys
import time

from app.config import get_settings
from app.database import get_session_factory
from app.workers.ingestion_worker import process_one_job

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)

_shutdown = False


def _handle_signal(signum, frame):
    global _shutdown
    logger.info("Received signal %d – shutting down gracefully after current job.", signum)
    _shutdown = True


def run_worker():
    """Main worker loop. Polls for jobs and processes them."""
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    settings = get_settings()
    SessionLocal = get_session_factory()
    poll_interval = settings.WORKER_POLL_INTERVAL_SECONDS

    logger.info("Ingestion worker started. Poll interval: %ds", poll_interval)

    consecutive_errors = 0
    max_consecutive_errors = 10

    while not _shutdown:
        db = SessionLocal()
        try:
            job = process_one_job(db)
            if job is None:
                # No jobs available – wait before next poll
                consecutive_errors = 0
                time.sleep(poll_interval)
            else:
                consecutive_errors = 0
                # Process next job immediately if available
        except Exception as exc:
            consecutive_errors += 1
            logger.exception(
                "Worker loop error (consecutive=%d): %s",
                consecutive_errors,
                exc,
            )
            try:
                db.rollback()
            except Exception:
                pass
            if consecutive_errors >= max_consecutive_errors:
                logger.critical(
                    "Too many consecutive errors (%d). Exiting worker.",
                    consecutive_errors,
                )
                sys.exit(1)
            time.sleep(min(poll_interval * consecutive_errors, 60))
        finally:
            try:
                db.close()
            except Exception:
                pass

    logger.info("Worker shut down cleanly.")


if __name__ == "__main__":
    run_worker()
