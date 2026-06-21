"""Shared service helpers."""

import re
import traceback
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import ErrorLog, Job


def normalize_topic(text: str) -> str:
    """Normalize a topic string for deduplication."""
    cleaned = re.sub(r"\s+", " ", text.strip().lower())
    return re.sub(r"[^\w\s-]", "", cleaned)


async def log_job_error(
    session: AsyncSession,
    job: Job,
    step: str,
    message: str,
    exc: Optional[BaseException] = None,
) -> None:
    """Persist an error record and update the job state."""
    tb = traceback.format_exc() if exc else None
    error = ErrorLog(job_id=job.id, step=step, message=message, traceback=tb)
    session.add(error)
    job.error_message = message
    job.status = "failed"
    await session.flush()
