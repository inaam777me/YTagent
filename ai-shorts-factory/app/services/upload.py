"""YouTube upload abstraction with history tracking."""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.entities import Upload, Video
from app.utils.logging import get_logger

logger = get_logger(__name__)


class UploadProvider(ABC):
    """Abstract video upload interface."""

    @abstractmethod
    async def upload(
        self,
        video_path: Path,
        title: str,
        description: str,
        tags: list[str],
    ) -> dict[str, str]:
        """
        Upload a video to the target platform.

        Returns:
            Dict with keys: platform_video_id, url, status
        """


class StubUploadProvider(UploadProvider):
    """Simulated upload for development when UPLOAD_ENABLED is false."""

    async def upload(
        self,
        video_path: Path,
        title: str,
        description: str,
        tags: list[str],
    ) -> dict[str, str]:
        fake_id = f"stub_{video_path.stem}_{int(datetime.now(timezone.utc).timestamp())}"
        logger.info("Stub upload: %s -> %s", title, fake_id)
        return {
            "platform_video_id": fake_id,
            "url": f"https://youtube.com/shorts/{fake_id}",
            "status": "simulated",
        }


class YouTubeUploadProvider(UploadProvider):
    """
    YouTube Data API v3 upload provider.

    Requires google-api-python-client and google-auth-oauthlib:
        pip install google-api-python-client google-auth-oauthlib
    """

    def __init__(self, settings: Settings) -> None:
        self._client_secrets = settings.youtube_client_secrets
        self._token_path = settings.youtube_token_path

    async def upload(
        self,
        video_path: Path,
        title: str,
        description: str,
        tags: list[str],
    ) -> dict[str, str]:
        try:
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaFileUpload
        except ImportError as exc:
            raise RuntimeError(
                "Install google-api-python-client and google-auth-oauthlib for YouTube uploads"
            ) from exc

        scopes = ["https://www.googleapis.com/auth/youtube.upload"]
        creds: Optional[Credentials] = None

        if self._token_path.exists():
            creds = Credentials.from_authorized_user_file(str(self._token_path), scopes)

        if not creds or not creds.valid:
            if not self._client_secrets.exists():
                raise RuntimeError(
                    f"YouTube client secrets not found at {self._client_secrets}"
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(self._client_secrets), scopes
            )
            creds = flow.run_local_server(port=0)
            self._token_path.parent.mkdir(parents=True, exist_ok=True)
            self._token_path.write_text(creds.to_json(), encoding="utf-8")

        youtube = build("youtube", "v3", credentials=creds)
        body = {
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "tags": tags[:500],
                "categoryId": "22",
            },
            "status": {
                "privacyStatus": "private",
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = request.execute()

        video_id = response["id"]
        return {
            "platform_video_id": video_id,
            "url": f"https://youtube.com/shorts/{video_id}",
            "status": "uploaded",
        }


class YouTubeUploadService:
    """Upload facade with database history persistence."""

    def __init__(self, provider: UploadProvider, settings: Settings) -> None:
        self._provider = provider
        self._settings = settings

    async def upload_video(
        self,
        session: AsyncSession,
        video: Video,
        title: str,
        description: str,
        tags: list[str],
    ) -> Upload:
        """Upload video and store upload history."""
        if not self._settings.upload_enabled:
            logger.info("Upload disabled; recording simulated upload for video %d", video.id)

        result = await self._provider.upload(
            Path(video.file_path),
            title,
            description,
            tags,
        )

        upload = Upload(
            video_id=video.id,
            platform="youtube",
            platform_video_id=result.get("platform_video_id"),
            status=result.get("status", "completed"),
            url=result.get("url"),
            uploaded_at=datetime.now(timezone.utc),
        )
        session.add(upload)
        await session.flush()
        logger.info("Upload recorded: video=%d url=%s", video.id, upload.url)
        return upload


def create_upload_service(settings: Settings) -> YouTubeUploadService:
    """Factory for upload service."""
    if settings.upload_enabled:
        provider: UploadProvider = YouTubeUploadProvider(settings)
    else:
        provider = StubUploadProvider()
    return YouTubeUploadService(provider, settings)
