"""Visual asset selection: AI images, stock images, and stock videos."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

from app.config import Settings
from app.models.schemas import ScriptSchema
from app.utils.logging import get_logger

logger = get_logger(__name__)


class VisualType(str, Enum):
    IMAGE = "image"
    VIDEO = "video"


@dataclass
class VisualAsset:
    """A selected visual asset for video composition."""

    path: Path
    visual_type: VisualType
    source: str
    query: str
    duration_seconds: float = 5.0


class VisualProvider(ABC):
    """Abstract visual asset provider."""

    @abstractmethod
    async def select_visuals(
        self,
        script: ScriptSchema,
        output_dir: Path,
        count: int = 4,
    ) -> list[VisualAsset]:
        """Select visuals matching the script content."""


class StubVisualProvider(VisualProvider):
    """Generate placeholder gradient images for development."""

    async def select_visuals(
        self,
        script: ScriptSchema,
        output_dir: Path,
        count: int = 4,
    ) -> list[VisualAsset]:
        output_dir.mkdir(parents=True, exist_ok=True)
        assets: list[VisualAsset] = []
        colors = [(30, 60, 120), (80, 40, 100), (20, 100, 80), (120, 60, 30)]

        for index in range(count):
            img = Image.new("RGB", (1080, 1920), colors[index % len(colors)])
            draw = ImageDraw.Draw(img)
            label = script.title[:40] if index == 0 else f"Scene {index + 1}"
            draw.text((80, 900), label, fill=(255, 255, 255))
            path = output_dir / f"visual_{index:02d}.png"
            img.save(path)
            assets.append(
                VisualAsset(
                    path=path,
                    visual_type=VisualType.IMAGE,
                    source="stub",
                    query=script.title,
                    duration_seconds=8.0,
                )
            )

        return assets


class PexelsVisualProvider(VisualProvider):
    """Licensed stock images and videos from Pexels API."""

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.pexels_api_key

    async def select_visuals(
        self,
        script: ScriptSchema,
        output_dir: Path,
        count: int = 4,
    ) -> list[VisualAsset]:
        if not self._api_key:
            raise RuntimeError("PEXELS_API_KEY is required for Pexels visuals")

        output_dir.mkdir(parents=True, exist_ok=True)
        query = " ".join(script.title.split()[:4])
        headers = {"Authorization": self._api_key}
        assets: list[VisualAsset] = []

        async with httpx.AsyncClient(timeout=60.0) as client:
            # Prefer vertical videos, fall back to photos
            video_resp = await client.get(
                "https://api.pexels.com/videos/search",
                headers=headers,
                params={"query": query, "orientation": "portrait", "per_page": count},
            )
            if video_resp.status_code == 200:
                videos = video_resp.json().get("videos", [])
                for index, video in enumerate(videos[:count]):
                    files = sorted(
                        video.get("video_files", []),
                        key=lambda f: f.get("width", 0),
                        reverse=True,
                    )
                    if not files:
                        continue
                    url = files[0]["link"]
                    path = output_dir / f"visual_{index:02d}.mp4"
                    content = await client.get(url)
                    content.raise_for_status()
                    path.write_bytes(content.content)
                    assets.append(
                        VisualAsset(
                            path=path,
                            visual_type=VisualType.VIDEO,
                            source="pexels",
                            query=query,
                            duration_seconds=min(video.get("duration", 10), 12),
                        )
                    )

            if len(assets) < count:
                photo_resp = await client.get(
                    "https://api.pexels.com/v1/search",
                    headers=headers,
                    params={"query": query, "orientation": "portrait", "per_page": count},
                )
                photo_resp.raise_for_status()
                photos = photo_resp.json().get("photos", [])
                for index, photo in enumerate(photos[: count - len(assets)]):
                    url = photo["src"]["large2x"]
                    path = output_dir / f"photo_{index:02d}.jpg"
                    content = await client.get(url)
                    content.raise_for_status()
                    path.write_bytes(content.content)
                    assets.append(
                        VisualAsset(
                            path=path,
                            visual_type=VisualType.IMAGE,
                            source="pexels",
                            query=query,
                            duration_seconds=8.0,
                        )
                    )

        if not assets:
            logger.warning("Pexels returned no results; falling back to stub visuals")
            return await StubVisualProvider().select_visuals(script, output_dir, count)

        return assets


class AIVisualProvider(VisualProvider):
    """AI-generated images via OpenAI DALL-E (original content)."""

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.openai_api_key

    async def select_visuals(
        self,
        script: ScriptSchema,
        output_dir: Path,
        count: int = 4,
    ) -> list[VisualAsset]:
        if not self._api_key:
            raise RuntimeError("OPENAI_API_KEY is required for AI visuals")

        output_dir.mkdir(parents=True, exist_ok=True)
        prompts = [
            f"Vertical cinematic illustration for YouTube Short about: {script.title}",
            f"Abstract visual metaphor related to: {script.body[:80]}",
            f"Dramatic portrait-style scene about trending news: {script.hook[:80]}",
            f"Clean modern graphic for short-form video ending: {script.ending[:80]}",
        ][:count]

        assets: list[VisualAsset] = []
        async with httpx.AsyncClient(timeout=120.0) as client:
            for index, prompt in enumerate(prompts):
                response = await client.post(
                    "https://api.openai.com/v1/images/generations",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={
                        "model": "dall-e-3",
                        "prompt": prompt,
                        "size": "1024x1792",
                        "n": 1,
                    },
                )
                response.raise_for_status()
                url = response.json()["data"][0]["url"]
                image_data = await client.get(url)
                image_data.raise_for_status()
                path = output_dir / f"ai_visual_{index:02d}.png"
                path.write_bytes(image_data.content)
                assets.append(
                    VisualAsset(
                        path=path,
                        visual_type=VisualType.IMAGE,
                        source="ai",
                        query=prompt,
                        duration_seconds=8.0,
                    )
                )

        return assets


class VisualService:
    """Facade for visual asset selection."""

    def __init__(self, provider: VisualProvider) -> None:
        self._provider = provider

    async def select_visuals(
        self,
        script: ScriptSchema,
        output_dir: Path,
        count: int = 4,
    ) -> list[VisualAsset]:
        return await self._provider.select_visuals(script, output_dir, count)


def create_visual_service(settings: Settings) -> VisualService:
    """Factory for visual service based on VISUAL_PROVIDER setting."""
    provider_name = settings.visual_provider.lower()
    if provider_name == "pexels":
        provider: VisualProvider = PexelsVisualProvider(settings)
    elif provider_name == "ai":
        provider = AIVisualProvider(settings)
    else:
        provider = StubVisualProvider()
    return VisualService(provider)
