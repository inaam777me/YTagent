"""FFmpeg-based vertical Shorts video builder."""

import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path

from app.config import Settings
from app.services.visual import VisualAsset, VisualType
from app.utils.ffmpeg import get_media_duration, run_ffmpeg
from app.utils.logging import get_logger

logger = get_logger(__name__)

ProgressCallback = Callable[[str], Awaitable[None]]


class VideoBuilder:
    """Compose final 1080x1920 Shorts video with voice, captions, and music."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._width = settings.video_width
        self._height = settings.video_height
        self._fps = settings.video_fps

    async def build(
        self,
        visuals: list[VisualAsset],
        voice_path: Path,
        srt_path: Path,
        output_path: Path,
        job_id: int,
        on_progress: ProgressCallback | None = None,
    ) -> Path:
        """Build the final Shorts video, optionally reporting sub-step progress."""

        async def progress(message: str) -> None:
            if on_progress:
                await on_progress(message)

        work_dir = self._settings.temp_path / f"job_{job_id}"
        work_dir.mkdir(parents=True, exist_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        await progress("Measuring narration length to time each visual scene…")
        voice_duration = await get_media_duration(voice_path)
        if voice_duration <= 0:
            voice_duration = 35.0
        await progress(f"Narration is {voice_duration:.1f}s — building {len(visuals)} visual segments")

        segment_duration = voice_duration / max(len(visuals), 1)
        segments: list[Path] = []

        for index, visual in enumerate(visuals):
            segment = work_dir / f"segment_{index:03d}.mp4"
            kind = "video clip" if visual.visual_type == VisualType.VIDEO else "image"
            await progress(
                f"FFmpeg: rendering scene {index + 1}/{len(visuals)} "
                f"({kind}, {segment_duration:.1f}s each)…"
            )
            await self._create_segment(visual, segment, segment_duration)
            segments.append(segment)

        await progress("Concatenating all visual scenes into one timeline…")
        concat_list = work_dir / "concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in segments),
            encoding="utf-8",
        )

        visuals_video = work_dir / "visuals.mp4"
        await run_ffmpeg(
            [
                "-f", "concat", "-safe", "0", "-i", str(concat_list),
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-r", str(self._fps), "-t", str(voice_duration),
                str(visuals_video),
            ]
        )

        mixed_audio = work_dir / "mixed_audio.aac"
        music_path = self._settings.background_music_path
        if music_path.exists():
            await progress(
                f"Mixing voice with background music (volume {self._settings.background_music_volume})…"
            )
            await run_ffmpeg(
                [
                    "-i", str(voice_path),
                    "-stream_loop", "-1", "-i", str(music_path),
                    "-filter_complex",
                    f"[1:a]volume={self._settings.background_music_volume}[music];"
                    f"[0:a][music]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                    "-map", "[aout]", "-t", str(voice_duration),
                    "-c:a", "aac", str(mixed_audio),
                ]
            )
        else:
            await progress("No background music file found — using voice narration only")
            await run_ffmpeg(
                [
                    "-i", str(voice_path), "-t", str(voice_duration),
                    "-c:a", "aac", str(mixed_audio),
                ]
            )

        await progress("Burning captions onto video and exporting final MP4…")
        srt_escaped = str(srt_path.resolve()).replace("\\", "/").replace(":", "\\:")
        await run_ffmpeg(
            [
                "-i", str(visuals_video), "-i", str(mixed_audio),
                "-vf",
                (
                    f"scale={self._width}:{self._height}:force_original_aspect_ratio=decrease,"
                    f"pad={self._width}:{self._height}:(ow-iw)/2:(oh-ih)/2,"
                    f"subtitles='{srt_escaped}':force_style='FontSize=24,PrimaryColour=&HFFFFFF&,"
                    f"OutlineColour=&H000000&,BorderStyle=3,Alignment=2,MarginV=120'"
                ),
                "-c:v", "libx264", "-preset", "medium", "-crf", "23",
                "-c:a", "aac", "-shortest", str(output_path),
            ]
        )

        await progress(f"Video file written: {output_path.name}")
        logger.info("Video built: %s", output_path)
        return output_path

    async def _create_segment(
        self,
        visual: VisualAsset,
        output: Path,
        duration: float,
    ) -> None:
        """Create a single video segment from an image or video asset."""
        scale = (
            f"scale={self._width}:{self._height}:force_original_aspect_ratio=decrease,"
            f"pad={self._width}:{self._height}:(ow-iw)/2:(oh-ih)/2"
        )
        if visual.visual_type == VisualType.VIDEO and visual.path.exists():
            await run_ffmpeg(
                [
                    "-i", str(visual.path), "-vf", scale,
                    "-t", str(duration), "-r", str(self._fps),
                    "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(output),
                ]
            )
        else:
            await run_ffmpeg(
                [
                    "-loop", "1", "-i", str(visual.path), "-vf", scale,
                    "-t", str(duration), "-r", str(self._fps),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(output),
                ]
            )

    def cleanup_job_temp(self, job_id: int) -> None:
        """Remove temporary files for a completed job."""
        work_dir = self._settings.temp_path / f"job_{job_id}"
        if work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)
