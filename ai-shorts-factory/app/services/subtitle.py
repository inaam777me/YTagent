"""Subtitle generation and SRT formatting."""

import re
from pathlib import Path

from app.models.schemas import ScriptSchema
from app.utils.logging import get_logger

logger = get_logger(__name__)


def _format_timestamp(seconds: float) -> str:
    """Convert seconds to SRT timestamp format HH:MM:SS,mmm."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _split_sentences(text: str) -> list[str]:
    """Split text into caption-friendly sentences."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


class SubtitleGenerator:
    """Generate SRT subtitle files from a Shorts script."""

    def build_narration_text(self, script: ScriptSchema) -> str:
        """Combine script sections into full narration text."""
        return " ".join([script.hook, script.body, script.ending])

    def generate_srt(
        self,
        script: ScriptSchema,
        output_path: Path,
        total_duration: float | None = None,
    ) -> Path:
        """
        Generate an SRT file from the script.

        Distributes caption timing evenly across the total duration.
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        full_text = self.build_narration_text(script)
        sentences = _split_sentences(full_text)

        if not sentences:
            sentences = [full_text]

        duration = total_duration or max(30.0, min(45.0, len(full_text.split()) / 2.5))
        slot = duration / len(sentences)

        lines: list[str] = []
        for index, sentence in enumerate(sentences, start=1):
            start = (index - 1) * slot
            end = min(index * slot, duration)
            lines.append(str(index))
            lines.append(f"{_format_timestamp(start)} --> {_format_timestamp(end)}")
            lines.append(sentence)
            lines.append("")

        output_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("SRT generated: %s (%d cues)", output_path, len(sentences))
        return output_path
