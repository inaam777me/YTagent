"""FastAPI dependency injection container."""

from functools import lru_cache

from app.config import Settings, get_settings
from app.services.metadata import MetadataGenerator
from app.services.narration import create_narration_service
from app.services.script_generator import create_script_generator
from app.services.subtitle import SubtitleGenerator
from app.services.trend_finder import TrendFinderService
from app.services.upload import create_upload_service
from app.services.video_builder import VideoBuilder
from app.services.visual import create_visual_service
from app.workers.pipeline import PipelineWorker


@lru_cache
def get_pipeline_worker() -> PipelineWorker:
    """Build and cache the pipeline worker with all injected services."""
    settings = get_settings()
    return PipelineWorker(
        settings=settings,
        trend_finder=TrendFinderService(settings),
        script_generator=create_script_generator(settings),
        narration=create_narration_service(settings),
        visual_service=create_visual_service(settings),
        subtitle_generator=SubtitleGenerator(),
        video_builder=VideoBuilder(settings),
        metadata_generator=MetadataGenerator(),
        upload_service=create_upload_service(settings),
    )


def get_app_settings() -> Settings:
    """FastAPI dependency for settings."""
    return get_settings()
