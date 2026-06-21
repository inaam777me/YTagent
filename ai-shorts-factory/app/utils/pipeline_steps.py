"""Pipeline step definitions and human-readable activity messages."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class StepDefinition:
    """Metadata for a single pipeline step shown in the dashboard."""

    key: str
    order: int
    label: str
    what_it_does: str
    waiting_message: str


PIPELINE_STEPS: list[StepDefinition] = [
    StepDefinition(
        key="trend_finder",
        order=1,
        label="Trend Finder",
        what_it_does="Scans your RSS news feeds, collects headlines, removes duplicates, and picks the #1 trending topic for today's Short.",
        waiting_message="Waiting to read RSS feeds…",
    ),
    StepDefinition(
        key="script_generator",
        order=2,
        label="Script Generator",
        what_it_does="Writes an original 30–45 second script: attention-grabbing hook, main story, and a call-to-action ending.",
        waiting_message="Waiting to write the script…",
    ),
    StepDefinition(
        key="voice_generator",
        order=3,
        label="Voice Generator",
        what_it_does="Turns the full script into spoken narration audio using your configured TTS provider.",
        waiting_message="Waiting to create narration…",
    ),
    StepDefinition(
        key="visual_selection",
        order=4,
        label="Visual Selection",
        what_it_does="Finds or generates vertical images/videos that match each part of the script.",
        waiting_message="Waiting to pick visuals…",
    ),
    StepDefinition(
        key="subtitle_generator",
        order=5,
        label="Subtitle Generator",
        what_it_does="Splits the script into timed caption lines and saves an SRT subtitle file synced to the voice.",
        waiting_message="Waiting to build captions…",
    ),
    StepDefinition(
        key="video_builder",
        order=6,
        label="Video Builder",
        what_it_does="Uses FFmpeg to stitch visuals, narration, background music, and burned-in captions into a 1080×1920 Short.",
        waiting_message="Waiting to build the video…",
    ),
    StepDefinition(
        key="metadata",
        order=7,
        label="Metadata Generator",
        what_it_does="Creates the YouTube SEO title, description, tags, and hashtags from the script.",
        waiting_message="Waiting to generate metadata…",
    ),
    StepDefinition(
        key="upload",
        order=8,
        label="YouTube Upload",
        what_it_does="Uploads the finished MP4 to YouTube and saves the link in upload history.",
        waiting_message="Waiting to upload…",
    ),
]

STEP_BY_KEY: dict[str, StepDefinition] = {s.key: s for s in PIPELINE_STEPS}
TOTAL_STEPS = len(PIPELINE_STEPS)


def build_completion_summary(key: str, detail: dict[str, Any] | None = None) -> str:
    """One-line summary shown when a step finishes."""
    detail = detail or {}
    summaries: dict[str, str] = {
        "trend_finder": f"Done — using topic: «{detail.get('topic', '—')}»",
        "script_generator": f"Done — script «{detail.get('title', '—')}» ({detail.get('word_count', '?')} words)",
        "voice_generator": (
            f"Done — narration {detail.get('duration_seconds', '?')}s "
            f"saved as {detail.get('file', 'voice')}"
        ),
        "visual_selection": (
            f"Done — {detail.get('count', 0)} visuals from {', '.join(detail.get('sources', [])) or 'provider'}"
        ),
        "subtitle_generator": (
            f"Done — {detail.get('cue_count', 0)} captions over {detail.get('duration_seconds', '?')}s"
        ),
        "video_builder": (
            f"Done — {detail.get('resolution', '1080x1920')} video saved: {detail.get('file', 'output')}"
        ),
        "metadata": f"Done — title «{detail.get('seo_title', '—')}» with {detail.get('tag_count', 0)} tags",
        "upload": detail.get("message", "Done — upload recorded"),
        "upload_skipped": "Skipped — UPLOAD_ENABLED is false, video kept in output folder",
    }
    return summaries.get(key, "Step finished successfully")


def format_detail_lines(key: str, detail: dict[str, Any] | None = None) -> list[str]:
    """Extra result lines shown under a completed step."""
    detail = detail or {}
    lines: list[str] = []

    if key == "trend_finder":
        if detail.get("source"):
            lines.append(f"Source: {detail['source']}")
        if detail.get("candidates"):
            lines.append("Other topics considered:")
            for title in detail["candidates"][:4]:
                lines.append(f"  • {title}")
    elif key == "script_generator":
        if detail.get("hook"):
            lines.append(f"Hook: «{detail['hook']}»")
        if detail.get("hashtags"):
            lines.append(f"Hashtags: {' '.join(detail['hashtags'][:6])}")
    elif key == "voice_generator":
        lines.append(f"Provider: {detail.get('provider', 'configured')}")
        lines.append(f"Words spoken: {detail.get('word_count', '?')}")
    elif key == "visual_selection":
        for name in detail.get("files", []):
            lines.append(f"  • {name}")
    elif key == "video_builder":
        lines.append(f"Duration: {detail.get('duration_seconds', '?')}s @ {detail.get('fps', 30)}fps")
        lines.append(f"Full path: {detail.get('path', '—')}")
    elif key == "metadata":
        if detail.get("hashtags"):
            lines.append(f"Hashtags: {' '.join(detail['hashtags'][:6])}")
    elif key == "upload":
        if detail.get("url"):
            lines.append(f"URL: {detail['url']}")

    return lines
