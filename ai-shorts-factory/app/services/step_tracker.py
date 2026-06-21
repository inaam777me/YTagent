"""Persist and update per-step pipeline progress with live activity logs."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Job, JobStep
from app.utils.logging import get_logger
from app.utils.pipeline_steps import (
    PIPELINE_STEPS,
    STEP_BY_KEY,
    TOTAL_STEPS,
    build_completion_summary,
    format_detail_lines,
)

logger = get_logger(__name__)


class StepTracker:
    """Create and update JobStep records — every action is logged for the dashboard."""

    def __init__(self, session: AsyncSession, job: Job) -> None:
        self._session = session
        self._job = job
        self._steps: dict[str, JobStep] = {}

    async def initialize(self, include_upload: bool = True) -> None:
        """Create pending step rows for this job (replaces any previous steps on retry)."""
        result = await self._session.execute(
            select(JobStep).where(JobStep.job_id == self._job.id)
        )
        for old_step in result.scalars().all():
            await self._session.delete(old_step)
        await self._session.flush()
        self._steps.clear()

        for definition in PIPELINE_STEPS:
            if definition.key == "upload" and not include_upload:
                continue
            step = JobStep(
                job_id=self._job.id,
                step_key=definition.key,
                step_order=definition.order,
                label=definition.label,
                description=definition.what_it_does,
                status="pending",
                message=definition.waiting_message,
                detail={"activities": []},
            )
            self._session.add(step)
            self._steps[definition.key] = step

        if not include_upload:
            step = JobStep(
                job_id=self._job.id,
                step_key="upload_skipped",
                step_order=8,
                label="YouTube Upload",
                description="Upload is turned off in your .env (UPLOAD_ENABLED=false).",
                status="pending",
                message="Will skip upload — video stays in output folder",
                detail={"activities": []},
            )
            self._session.add(step)
            self._steps["upload_skipped"] = step

        await self._session.flush()
        await self._session.commit()

    async def start(self, step_key: str, message: Optional[str] = None) -> None:
        """Mark a step as running and log the first activity."""
        step = await self._get_step(step_key)
        definition = STEP_BY_KEY.get(step_key)
        step.status = "running"
        step.started_at = datetime.now(timezone.utc)
        self._job.current_step = step_key
        self._job.status = "running"

        start_msg = message or (
            f"Starting step {step.step_order}/{TOTAL_STEPS}: {step.label}"
        )
        await self._append_activity(step, start_msg)
        if definition:
            await self._append_activity(step, definition.what_it_does)

        await self._persist(step)
        logger.info("Job %d | [%s] START — %s", self._job.id, step.label, start_msg)

    async def log(self, step_key: str, message: str) -> None:
        """Log what is happening right now inside the current step."""
        step = await self._get_step(step_key)
        if step.status == "pending":
            step.status = "running"
            step.started_at = step.started_at or datetime.now(timezone.utc)
            self._job.current_step = step_key
            self._job.status = "running"
        await self._append_activity(step, message)
        await self._persist(step)
        logger.info("Job %d | [%s] %s", self._job.id, step.label, message)

    async def complete(self, step_key: str, detail: Optional[dict[str, Any]] = None) -> None:
        """Mark a step completed and attach result details."""
        step = await self._get_step(step_key)
        merged_detail = {**(step.detail or {}), **(detail or {})}
        merged_detail.setdefault("activities", [])
        merged_detail["result_lines"] = format_detail_lines(step_key, merged_detail)

        summary = build_completion_summary(step_key, merged_detail)
        await self._append_activity(step, summary)

        step.status = "completed"
        step.detail = merged_detail
        step.message = summary
        step.completed_at = datetime.now(timezone.utc)
        await self._persist(step)
        logger.info("Job %d | [%s] DONE — %s", self._job.id, step.label, summary)

    async def skip(self, step_key: str, reason: str) -> None:
        """Mark a step as skipped with explanation."""
        step = await self._get_step(step_key)
        await self._append_activity(step, reason)
        step.status = "skipped"
        step.message = reason
        step.completed_at = datetime.now(timezone.utc)
        await self._persist(step)
        logger.info("Job %d | [%s] SKIPPED — %s", self._job.id, step.label, reason)

    async def fail(self, step_key: str, message: str) -> None:
        """Mark a step as failed."""
        step = await self._get_step(step_key)
        if step.status != "completed":
            await self._append_activity(step, f"FAILED: {message}")
            step.status = "failed"
            step.message = f"Failed: {message}"
            step.completed_at = datetime.now(timezone.utc)
        await self._persist(step)

    async def _append_activity(self, step: JobStep, message: str) -> None:
        detail = dict(step.detail or {})
        activities: list[dict[str, str]] = list(detail.get("activities", []))
        activities.append(
            {
                "at": datetime.now(timezone.utc).strftime("%H:%M:%S"),
                "message": message,
            }
        )
        detail["activities"] = activities
        step.detail = detail
        step.message = message

    async def _persist(self, step: JobStep) -> None:
        await self._session.flush()
        await self._session.commit()

    async def _get_step(self, step_key: str) -> JobStep:
        if step_key not in self._steps:
            result = await self._session.execute(
                select(JobStep).where(
                    JobStep.job_id == self._job.id,
                    JobStep.step_key == step_key,
                )
            )
            step = result.scalar_one_or_none()
            if step is None:
                raise KeyError(f"Unknown step: {step_key}")
            if step.detail is None:
                step.detail = {"activities": []}
            self._steps[step_key] = step
        return self._steps[step_key]
