"""Script generation for YouTube Shorts."""

import json
import re
from abc import ABC, abstractmethod

from pathlib import Path

import httpx
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import Settings
from app.models.schemas import ScriptSchema
from app.utils.logging import get_logger

logger = get_logger(__name__)


class ScriptGenerator(ABC):
    """Abstract script generator interface."""

    @abstractmethod
    async def generate(self, topic: str) -> ScriptSchema:
        """Generate an original Shorts script for the given topic."""


class StubScriptGenerator(ScriptGenerator):
    """Template-based script generator for development and testing."""

    def __init__(self, settings: Settings) -> None:
        templates_dir = Path(__file__).resolve().parent.parent / "templates"
        self._env = Environment(
            loader=FileSystemLoader(str(templates_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )

    async def generate(self, topic: str) -> ScriptSchema:
        template = self._env.get_template("script_stub.j2")
        raw = template.render(topic=topic)
        data = json.loads(raw)
        return ScriptSchema.model_validate(data)


class OpenAIScriptGenerator(ScriptGenerator):
    """LLM-backed script generator using OpenAI-compatible chat API."""

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.openai_api_key
        self._model = "gpt-4o-mini"

    async def generate(self, topic: str) -> ScriptSchema:
        if not self._api_key:
            raise RuntimeError("OPENAI_API_KEY is required for OpenAI script generation")

        prompt = (
            "Write an original YouTube Shorts script about this topic. "
            "Return ONLY valid JSON with keys: hook, body, ending, title, hashtags.\n"
            "Rules:\n"
            "- Hook must grab attention within the first 3 seconds when spoken.\n"
            "- Total script 30-45 seconds when read aloud (~75-120 words).\n"
            "- Conversational, engaging tone.\n"
            "- No copyrighted quotations; original wording only.\n"
            "- End with a call-to-action.\n"
            "- hashtags must include #shorts and 3-5 relevant tags.\n"
            f"Topic: {topic}"
        )

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.8,
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]

        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            raise RuntimeError("LLM did not return valid JSON script")
        return ScriptSchema.model_validate(json.loads(match.group()))


def create_script_generator(settings: Settings) -> ScriptGenerator:
    """Factory for script generator based on configuration."""
    provider = settings.script_provider.lower()
    if provider == "openai":
        return OpenAIScriptGenerator(settings)
    return StubScriptGenerator(settings)
