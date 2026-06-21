"""Pydantic schemas for API requests and responses."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    public_dashboard_url: Optional[str] = None


class PublicUrlResponse(BaseModel):
    public_url: Optional[str] = None
    dashboard_url: Optional[str] = None
    docs_url: Optional[str] = None
    source: str = "unknown"


class GenerateRequest(BaseModel):
    topic: Optional[str] = Field(
        default=None,
        description="Optional topic override. If omitted, uses top trending topic.",
    )
    upload: Optional[bool] = Field(
        default=None,
        description="Override UPLOAD_ENABLED for this run.",
    )


class ScriptSchema(BaseModel):
    hook: str
    body: str
    ending: str
    title: str
    hashtags: list[str]


class JobStepResponse(BaseModel):
    step_key: str
    step_order: int
    label: str
    description: str
    status: str
    message: Optional[str] = None
    detail: Optional[dict[str, Any]] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class JobResponse(BaseModel):
    id: int
    status: str
    topic: Optional[str] = None
    current_step: Optional[str] = None
    retry_count: int
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    steps: Optional[list[JobStepResponse]] = None
    video_id: Optional[int] = None

    model_config = {"from_attributes": True}


class JobDetailResponse(JobResponse):
    """Full job detail including all pipeline steps."""
    steps: list[JobStepResponse]


class VideoResponse(BaseModel):
    id: int
    job_id: int
    title: str
    description: Optional[str] = None
    tags: Optional[list[str]] = None
    hashtags: Optional[list[str]] = None
    script_json: Optional[dict[str, Any]] = None
    file_path: str
    duration_seconds: Optional[float] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class UploadResponse(BaseModel):
    id: int
    video_id: int
    platform: str
    platform_video_id: Optional[str] = None
    status: str
    url: Optional[str] = None
    uploaded_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class GenerateResponse(BaseModel):
    job_id: int
    message: str


class LogsResponse(BaseModel):
    lines: list[str]
    total_lines: int


class MetadataSchema(BaseModel):
    seo_title: str
    description: str
    tags: list[str]
    hashtags: list[str]
