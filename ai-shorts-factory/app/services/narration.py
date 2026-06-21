"""Text-to-speech narration with pluggable providers."""

import asyncio
import struct
import wave
from abc import ABC, abstractmethod
from pathlib import Path

import httpx

from app.config import Settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


class NarrationProvider(ABC):
    """Abstract voice generation interface."""

    @abstractmethod
    async def generate_voice(self, text: str, output_path: Path) -> Path:
        """
        Generate narration audio from text.

        Returns:
            Path to the generated audio file (typically voice.mp3 or voice.wav).
        """


class StubNarrationProvider(NarrationProvider):
    """Generate a silent WAV placeholder when no TTS provider is configured."""

    async def generate_voice(self, text: str, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        wav_path = output_path.with_suffix(".wav")
        duration = max(30.0, min(45.0, len(text.split()) / 2.5))
        sample_rate = 44100
        num_frames = int(sample_rate * duration)

        with wave.open(str(wav_path), "w") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(struct.pack("<h", 0) * num_frames)

        logger.info("Stub narration created: %s (%.1fs)", wav_path, duration)
        return wav_path


class EdgeTTSNarrationProvider(NarrationProvider):
    """Edge TTS provider (optional dependency: edge-tts)."""

    async def generate_voice(self, text: str, output_path: Path) -> Path:
        try:
            import edge_tts  # type: ignore[import-untyped]
        except ImportError as exc:
            raise RuntimeError(
                "Install edge-tts for Edge TTS support: pip install edge-tts"
            ) from exc

        output_path.parent.mkdir(parents=True, exist_ok=True)
        mp3_path = output_path.with_suffix(".mp3")
        communicate = edge_tts.Communicate(text, voice="en-US-GuyNeural")
        await communicate.save(str(mp3_path))
        return mp3_path


class ElevenLabsNarrationProvider(NarrationProvider):
    """ElevenLabs API narration provider."""

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.elevenlabs_api_key
        self._voice_id = settings.elevenlabs_voice_id or "21m00Tcm4TlvDq8ikWAM"

    async def generate_voice(self, text: str, output_path: Path) -> Path:
        if not self._api_key:
            raise RuntimeError("ELEVENLABS_API_KEY is required")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        mp3_path = output_path.with_suffix(".mp3")

        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{self._voice_id}",
                headers={
                    "xi-api-key": self._api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "text": text,
                    "model_id": "eleven_monolingual_v1",
                },
            )
            response.raise_for_status()
            mp3_path.write_bytes(response.content)

        return mp3_path


class NarrationService:
    """Facade over pluggable narration providers."""

    def __init__(self, provider: NarrationProvider) -> None:
        self._provider = provider

    async def generate_voice(self, text: str, output_path: Path) -> Path:
        """Generate voice audio from narration text."""
        return await self._provider.generate_voice(text, output_path)


def create_narration_service(settings: Settings) -> NarrationService:
    """Factory for narration service based on VOICE_PROVIDER setting."""
    provider_name = settings.voice_provider.lower()
    if provider_name == "edge_tts":
        provider: NarrationProvider = EdgeTTSNarrationProvider()
    elif provider_name == "elevenlabs":
        provider = ElevenLabsNarrationProvider(settings)
    else:
        provider = StubNarrationProvider()
    return NarrationService(provider)
