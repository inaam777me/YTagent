"""APScheduler background job runner."""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.config import Settings
from app.database.session import async_session_factory
from app.utils.logging import get_logger
from app.workers.pipeline import PipelineWorker

logger = get_logger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _scheduled_pipeline_run(worker: PipelineWorker) -> None:
    """Execute pipeline and retry failed jobs on each scheduled tick."""
    async with async_session_factory() as session:
        try:
            await worker.run(session)
            await worker.retry_failed_jobs(session)
            await session.commit()
        except Exception as exc:
            await session.rollback()
            logger.error("Scheduled pipeline run failed: %s", exc)


def start_scheduler(settings: Settings, worker: PipelineWorker) -> AsyncIOScheduler:
    """Start the background scheduler if enabled."""
    global _scheduler

    if not settings.scheduler_enabled:
        logger.info("Scheduler disabled via SCHEDULER_ENABLED=false")
        return AsyncIOScheduler()

    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _scheduled_pipeline_run,
        trigger=IntervalTrigger(minutes=settings.scheduler_interval_minutes),
        args=[worker],
        id="shorts_pipeline",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()
    logger.info(
        "Scheduler started: every %d minutes",
        settings.scheduler_interval_minutes,
    )
    return _scheduler


def stop_scheduler() -> None:
    """Shut down the scheduler gracefully."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
    _scheduler = None
