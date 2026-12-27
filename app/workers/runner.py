"""Standalone background worker consuming jobs from RedisTaskQueue."""

import asyncio
import signal

from app.api.dependencies import (
    get_execution_repository,
    get_export_service,
    get_llm_provider,
)
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.services.automation_service import AutomationService
from app.workers.queue import RedisTaskQueue

logger = get_logger(__name__)


async def run_worker() -> None:
    """Continuously dequeue automation jobs from Redis and execute them."""
    settings = get_settings()
    configure_logging(settings.log_level)

    if not settings.redis_url.strip():
        raise RuntimeError("REDIS_URL must be configured to start the worker.")

    if not settings.database_url.strip():
        logger.warning(
            "DATABASE_URL is empty; worker state will not be shared with the API process.",
            extra={"stage": "worker_startup"},
        )

    queue = RedisTaskQueue(
        redis_url=settings.redis_url.strip(),
        queue_name=settings.redis_queue_name,
    )
    service = AutomationService(
        settings=settings,
        repository=get_execution_repository(),
        llm_provider=get_llm_provider(),
        export_service=get_export_service(),
    )

    stop_event = asyncio.Event()

    def _handle_stop() -> None:
        logger.info("Worker shutdown requested", extra={"stage": "worker_shutdown"})
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _handle_stop)

    logger.info(
        "Worker started and waiting for jobs",
        extra={"stage": "worker_started"},
    )

    while not stop_event.is_set():
        job = await asyncio.to_thread(queue.dequeue, timeout_seconds=2)
        if job is None:
            continue
        logger.info(
            "Worker picked up job",
            extra={
                "execution_id": str(job.execution_id),
                "stage": "worker_job_start",
                "url": job.request.url,
            },
        )
        await service.execute_queued(job.execution_id, job.request)

    logger.info("Worker stopped cleanly", extra={"stage": "worker_stopped"})


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
