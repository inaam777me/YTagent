"""FFmpeg command helpers."""

import asyncio
import shutil
from pathlib import Path

from app.utils.logging import get_logger

logger = get_logger(__name__)


def ffmpeg_available() -> bool:
    """Return True if ffmpeg is on PATH."""
    return shutil.which("ffmpeg") is not None


async def run_ffmpeg(args: list[str], timeout: float = 600.0) -> None:
    """
    Run an ffmpeg command asynchronously.

    Raises:
        RuntimeError: If ffmpeg is missing or exits with non-zero status.
    """
    if not ffmpeg_available():
        raise RuntimeError(
            "ffmpeg not found on PATH. Install FFmpeg and ensure it is accessible."
        )

    cmd = ["ffmpeg", "-y", *args]
    logger.debug("Running ffmpeg: %s", " ".join(cmd))

    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except asyncio.TimeoutError as exc:
        process.kill()
        raise RuntimeError("ffmpeg command timed out") from exc

    if process.returncode != 0:
        err = stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"ffmpeg failed (code {process.returncode}): {err[-2000:]}")

    if stdout:
        logger.debug(stdout.decode("utf-8", errors="replace")[:500])


async def get_media_duration(path: Path) -> float:
    """Return media duration in seconds using ffprobe."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0

    process = await asyncio.create_subprocess_exec(
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, _ = await process.communicate()
    try:
        return float(stdout.decode().strip())
    except ValueError:
        return 0.0
