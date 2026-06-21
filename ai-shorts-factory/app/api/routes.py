"""Dashboard and control API routes."""

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import __version__
from app.api.deps import get_app_settings, get_pipeline_worker
from app.config import Settings
from app.database.session import async_session_factory, get_db
from app.models.entities import Job, Video
from app.models.schemas import (
    GenerateRequest,
    GenerateResponse,
    HealthResponse,
    JobDetailResponse,
    JobResponse,
    JobStepResponse,
    LogsResponse,
    PublicUrlResponse,
    VideoResponse,
)
from app.utils.ngrok import get_public_url
from app.utils.logging import read_log_tail
from app.workers.pipeline import PipelineWorker

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _job_to_detail(job: Job) -> JobDetailResponse:
    video_id = job.video.id if job.video else None
    return JobDetailResponse(
        id=job.id,
        status=job.status,
        topic=job.topic,
        current_step=job.current_step,
        retry_count=job.retry_count,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
        video_id=video_id,
        steps=[JobStepResponse.model_validate(s) for s in job.steps],
    )


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_app_settings)) -> HealthResponse:
    """Health check endpoint."""
    public = await get_public_url(settings)
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=__version__,
        public_dashboard_url=f"{public}/dashboard" if public else None,
    )


@router.get("/public-url", response_model=PublicUrlResponse)
async def public_url(settings: Settings = Depends(get_app_settings)) -> PublicUrlResponse:
    """Return the public ngrok URL for sharing the live dashboard."""
    if settings.public_url:
        base = settings.public_url.rstrip("/")
        return PublicUrlResponse(
            public_url=base,
            dashboard_url=f"{base}/dashboard",
            docs_url=f"{base}/docs",
            source="env",
        )

    detected = await get_public_url(settings)
    if detected:
        return PublicUrlResponse(
            public_url=detected,
            dashboard_url=f"{detected}/dashboard",
            docs_url=f"{detected}/docs",
            source="ngrok_api",
        )

    return PublicUrlResponse(source="unavailable")


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request) -> HTMLResponse:
    """Live step-by-step pipeline dashboard."""
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"app_name": "AI Shorts Factory"},
    )


async def _run_pipeline_task(
    worker: PipelineWorker,
    topic: str | None,
    upload: bool | None,
    job_id: int,
) -> None:
    async with async_session_factory() as session:
        try:
            await worker.run(
                session,
                topic_override=topic,
                upload_override=upload,
                job_id=job_id,
            )
            await session.commit()
        except Exception:
            await session.rollback()


@router.post("/generate", response_model=GenerateResponse)
async def generate_short(
    request: GenerateRequest,
    background_tasks: BackgroundTasks,
    worker: PipelineWorker = Depends(get_pipeline_worker),
    session: AsyncSession = Depends(get_db),
) -> GenerateResponse:
    """
    Trigger Shorts generation.

    Runs asynchronously in the background and returns the job ID immediately.
    Poll GET /jobs/{id} or open /dashboard to watch each step.
    """
    job = Job(status="queued", topic=request.topic, current_step="queued")
    session.add(job)
    await session.flush()

    background_tasks.add_task(
        _run_pipeline_task,
        worker,
        request.topic,
        request.upload,
        job.id,
    )

    return GenerateResponse(
        job_id=job.id,
        message="Generation started. Open /dashboard or GET /jobs/{id} to watch each step.",
    )


@router.get("/jobs", response_model=list[JobResponse])
async def list_jobs(
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db),
) -> list[JobResponse]:
    """List recent pipeline jobs."""
    result = await session.execute(
        select(Job)
        .options(selectinload(Job.steps), selectinload(Job.video))
        .order_by(Job.created_at.desc())
        .limit(limit)
    )
    jobs = result.scalars().all()
    return [_job_to_detail(j) for j in jobs]


@router.get("/jobs/{job_id}", response_model=JobDetailResponse)
async def get_job(
    job_id: int,
    session: AsyncSession = Depends(get_db),
) -> JobDetailResponse:
    """Get a single job with full step-by-step progress."""
    result = await session.execute(
        select(Job)
        .options(selectinload(Job.steps), selectinload(Job.video))
        .where(Job.id == job_id)
    )
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return _job_to_detail(job)


@router.get("/jobs/{job_id}/stream")
async def stream_job_progress(job_id: int) -> StreamingResponse:
    """Server-Sent Events stream of job step progress (live updates)."""

    async def event_generator():
        while True:
            async with async_session_factory() as session:
                result = await session.execute(
                    select(Job)
                    .options(selectinload(Job.steps), selectinload(Job.video))
                    .where(Job.id == job_id)
                )
                job = result.scalar_one_or_none()
                if not job:
                    yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
                    break

                payload = _job_to_detail(job).model_dump(mode="json")
                yield f"data: {json.dumps(payload)}\n\n"

                if job.status in ("completed", "failed"):
                    break

            await asyncio.sleep(1)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/video/{video_id}", response_model=VideoResponse)
async def get_video(
    video_id: int,
    session: AsyncSession = Depends(get_db),
) -> VideoResponse:
    """Retrieve a generated video record by ID."""
    result = await session.execute(
        select(Video)
        .options(selectinload(Video.upload))
        .where(Video.id == video_id)
    )
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return VideoResponse.model_validate(video)


@router.get("/logs", response_model=LogsResponse)
async def get_logs(
    lines: int = Query(default=200, ge=1, le=2000),
    settings: Settings = Depends(get_app_settings),
) -> LogsResponse:
    """Return the tail of the application log file."""
    log_file = settings.log_path / "app.log"
    content = read_log_tail(Path(log_file), lines=lines)
    return LogsResponse(lines=content, total_lines=len(content))
