"""AI Shorts Factory — application entry point."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app import __version__
from app.api.routes import router
from app.api.deps import get_pipeline_worker
from app.config import get_settings
from app.database.session import init_db
from app.utils.logging import setup_logging
from app.workers.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database, logging, and scheduler on startup."""
    setup_logging()
    settings = get_settings()
    await init_db()

    worker = get_pipeline_worker()
    scheduler = start_scheduler(settings, worker)

    yield

    stop_scheduler()


app = FastAPI(
    title="AI Shorts Factory",
    description="Automated YouTube Shorts generation from trending topics",
    version=__version__,
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/")
async def root() -> dict[str, str]:
    """Root redirect info."""
    return {
        "app": "ai-shorts-factory",
        "dashboard": "/dashboard",
        "docs": "/docs",
        "health": "/health",
    }
