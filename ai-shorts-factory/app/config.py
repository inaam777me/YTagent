"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the AI Shorts Factory application."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ai-shorts-factory"
    debug: bool = False
    log_level: str = "INFO"

    host: str = "127.0.0.1"
    port: int = 8000
    public_url: str = ""
    ngrok_api_url: str = "http://127.0.0.1:4040"

    database_url: str = "sqlite+aiosqlite:///./data/ai_shorts.db"

    output_path: Path = Path("./output")
    temp_path: Path = Path("./temp")
    assets_path: Path = Path("./assets")
    log_path: Path = Path("./logs")

    upload_enabled: bool = False
    youtube_client_secrets: Path = Path("./credentials/client_secrets.json")
    youtube_token_path: Path = Path("./credentials/token.json")

    scheduler_enabled: bool = True
    scheduler_interval_minutes: int = 60
    max_retry_attempts: int = 3

    rss_feeds: str = (
        "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en,"
        "https://feeds.bbci.co.uk/news/rss.xml"
    )

    voice_provider: str = "stub"
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = ""

    visual_provider: str = "stub"
    pexels_api_key: str = ""
    openai_api_key: str = ""

    script_provider: str = "stub"

    video_width: int = 1080
    video_height: int = 1920
    video_fps: int = 30
    background_music_path: Path = Path("./assets/music/background.mp3")
    background_music_volume: float = 0.15

    @field_validator("output_path", "temp_path", "assets_path", "log_path", mode="before")
    @classmethod
    def parse_path(cls, value: str | Path) -> Path:
        return Path(value)

    @property
    def rss_feed_list(self) -> List[str]:
        """Return RSS feed URLs as a parsed list."""
        return [url.strip() for url in self.rss_feeds.split(",") if url.strip()]

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        for path in (
            self.output_path,
            self.temp_path,
            self.assets_path,
            self.log_path,
            Path("data"),
        ):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    settings = Settings()
    settings.ensure_directories()
    return settings
