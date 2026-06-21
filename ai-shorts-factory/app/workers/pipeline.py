"""Pipeline worker orchestrating the full Shorts generation flow."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.entities import Job, Video
from app.services.base import log_job_error
from app.services.metadata import MetadataGenerator
from app.services.narration import NarrationService
from app.services.script_generator import ScriptGenerator
from app.services.step_tracker import StepTracker
from app.services.subtitle import SubtitleGenerator
from app.services.trend_finder import TrendFinderService
from app.services.upload import YouTubeUploadService
from app.services.video_builder import VideoBuilder
from app.services.visual import VisualService
from app.utils.ffmpeg import get_media_duration
from app.utils.logging import get_logger

logger = get_logger(__name__)


class PipelineWorker:
    """End-to-end pipeline with live activity logging at every step."""

    def __init__(
        self,
        settings: Settings,
        trend_finder: TrendFinderService,
        script_generator: ScriptGenerator,
        narration: NarrationService,
        visual_service: VisualService,
        subtitle_generator: SubtitleGenerator,
        video_builder: VideoBuilder,
        metadata_generator: MetadataGenerator,
        upload_service: YouTubeUploadService,
    ) -> None:
        self._settings = settings
        self._trend_finder = trend_finder
        self._script_generator = script_generator
        self._narration = narration
        self._visual_service = visual_service
        self._subtitle_generator = subtitle_generator
        self._video_builder = video_builder
        self._metadata_generator = metadata_generator
        self._upload_service = upload_service

    async def run(
        self,
        session: AsyncSession,
        topic_override: Optional[str] = None,
        upload_override: Optional[bool] = None,
        job_id: Optional[int] = None,
    ) -> Job:
        """Execute the pipeline for a single Short."""
        job = await self._get_or_create_job(session, topic_override, job_id)
        upload_enabled = (
            upload_override if upload_override is not None else self._settings.upload_enabled
        )
        tracker = StepTracker(session, job)
        await tracker.initialize(include_upload=upload_enabled)

        try:
            topic = await self._step_trend(session, job, tracker, topic_override)
            script = await self._step_script(session, job, tracker, topic)
            voice_path = await self._step_voice(session, job, tracker, script)
            visuals = await self._step_visuals(session, job, tracker, script)
            srt_path = await self._step_subtitles(session, job, tracker, script, voice_path)
            video_path = await self._step_video(
                session, job, tracker, visuals, voice_path, srt_path
            )
            metadata = await self._step_metadata(session, job, tracker, script, topic)
            video_record = await self._save_video(session, job, script, metadata, video_path)

            if upload_enabled:
                await self._step_upload(session, job, tracker, video_record, metadata)
            else:
                await tracker.start("upload_skipped")
                await tracker.log("upload_skipped", "UPLOAD_ENABLED=false in your .env file")
                await tracker.log("upload_skipped", f"Video saved locally: {video_path.name}")
                await tracker.skip(
                    "upload_skipped",
                    "Upload skipped — your Short is in the output folder",
                )

            job.status = "completed"
            job.completed_at = datetime.now(timezone.utc)
            job.current_step = "done"
            await session.flush()
            await session.commit()

            self._video_builder.cleanup_job_temp(job.id)
            logger.info("Pipeline completed for job %d", job.id)
            return job

        except Exception as exc:
            logger.exception("Pipeline failed for job %d: %s", job.id, exc)
            step_key = job.current_step or "unknown"
            await tracker.fail(step_key, str(exc))
            await log_job_error(session, job, step_key, str(exc), exc)
            job.retry_count += 1
            await session.flush()
            await session.commit()
            raise

    async def retry_failed_jobs(self, session: AsyncSession) -> list[Job]:
        """Retry jobs that failed and are under the max retry limit."""
        max_retries = self._settings.max_retry_attempts
        result = await session.execute(
            select(Job).where(Job.status == "failed", Job.retry_count < max_retries)
        )
        retried: list[Job] = []
        for job in result.scalars().all():
            job.status = "pending"
            job.error_message = None
            await session.flush()
            try:
                retried.append(
                    await self.run(session, topic_override=job.topic, job_id=job.id)
                )
            except Exception:
                logger.warning("Retry failed for job %d", job.id)
        return retried

    async def _get_or_create_job(
        self,
        session: AsyncSession,
        topic_override: Optional[str],
        job_id: Optional[int],
    ) -> Job:
        if job_id:
            result = await session.execute(select(Job).where(Job.id == job_id))
            job = result.scalar_one()
            job.status = "running"
            job.current_step = "starting"
            await session.flush()
            await session.commit()
            return job

        job = Job(status="running", topic=topic_override, current_step="starting")
        session.add(job)
        await session.flush()
        await session.commit()
        return job

    async def _step_trend(
        self,
        session: AsyncSession,
        job: Job,
        tracker: StepTracker,
        topic_override: Optional[str],
    ) -> str:
        await tracker.start("trend_finder")

        if topic_override:
            await tracker.log("trend_finder", f"You provided a custom topic: «{topic_override}»")
            await tracker.log("trend_finder", "Skipping RSS scan — using your topic directly")
            job.topic = topic_override
            await session.flush()
            await tracker.complete(
                "trend_finder",
                {"topic": topic_override, "source": "manual (you typed it)"},
            )
            return topic_override

        feeds = self._settings.rss_feed_list
        await tracker.log("trend_finder", f"Loading {len(feeds)} RSS feed(s) from your .env…")
        for index, feed_url in enumerate(feeds, start=1):
            await tracker.log("trend_finder", f"Fetching feed {index}/{len(feeds)}: {feed_url[:70]}…")

        await tracker.log("trend_finder", "Parsing headlines and removing duplicate topics…")
        topics = await self._trend_finder.fetch_top_topics(limit=10)
        if not topics:
            raise RuntimeError("No trending topics found from configured RSS feeds")

        await tracker.log("trend_finder", f"Found {len(topics)} unique topics")
        for index, candidate in enumerate(topics[:5], start=1):
            await tracker.log(
                "trend_finder",
                f"  #{index}: «{candidate.title[:70]}» ({candidate.source})",
            )

        topic = topics[0].title
        await tracker.log("trend_finder", f"Picked #1 topic for this Short: «{topic}»")
        job.topic = topic
        await session.flush()
        await tracker.complete(
            "trend_finder",
            {
                "topic": topic,
                "source": topics[0].source,
                "candidates": [t.title for t in topics[:5]],
            },
        )
        return topic

    async def _step_script(
        self, session: AsyncSession, job: Job, tracker: StepTracker, topic: str
    ):
        await tracker.start("script_generator")
        await tracker.log(
            "script_generator",
            f"Using provider: {self._settings.script_provider}",
        )
        await tracker.log("script_generator", f"Generating script about: «{topic[:80]}»")
        await tracker.log(
            "script_generator",
            "Rules: 30–45s length, hook in first 3 seconds, original wording, CTA ending",
        )

        script = await self._script_generator.generate(topic)
        full_text = " ".join([script.hook, script.body, script.ending])
        word_count = len(full_text.split())

        await tracker.log("script_generator", f"Hook written: «{script.hook[:90]}»")
        await tracker.log("script_generator", f"Body: {len(script.body.split())} words")
        await tracker.log("script_generator", f"Ending CTA: «{script.ending[:90]}»")
        await tracker.log("script_generator", f"Total script: {word_count} words (~{word_count / 2.5:.0f}s spoken)")

        job.metadata_json = {"script_preview": script.title}
        await session.flush()
        await tracker.complete(
            "script_generator",
            {
                "title": script.title,
                "hook": script.hook[:120],
                "hashtags": script.hashtags,
                "word_count": word_count,
            },
        )
        return script

    async def _step_voice(
        self, session: AsyncSession, job: Job, tracker: StepTracker, script
    ):
        await tracker.start("voice_generator")
        work_dir = self._settings.temp_path / f"job_{job.id}"
        text = self._subtitle_generator.build_narration_text(script)

        await tracker.log(
            "voice_generator",
            f"Using TTS provider: {self._settings.voice_provider}",
        )
        await tracker.log(
            "voice_generator",
            f"Sending {len(text.split())} words to text-to-speech engine…",
        )

        voice_path = await self._narration.generate_voice(text, work_dir / "voice")
        duration = await get_media_duration(voice_path)

        await tracker.log("voice_generator", f"Audio file created: {voice_path.name}")
        await tracker.log(
            "voice_generator",
            f"Duration: {duration:.1f}s" if duration else "Duration: estimating…",
        )

        await tracker.complete(
            "voice_generator",
            {
                "file": voice_path.name,
                "duration_seconds": round(duration, 1) if duration else None,
                "word_count": len(text.split()),
                "provider": self._settings.voice_provider,
            },
        )
        return voice_path

    async def _step_visuals(
        self, session: AsyncSession, job: Job, tracker: StepTracker, script
    ):
        await tracker.start("visual_selection")
        work_dir = self._settings.temp_path / f"job_{job.id}" / "visuals"

        await tracker.log(
            "visual_selection",
            f"Using visual provider: {self._settings.visual_provider}",
        )
        await tracker.log(
            "visual_selection",
            f"Searching visuals matching script title: «{script.title[:60]}»",
        )
        await tracker.log("visual_selection", "Downloading / generating 4 vertical scenes…")

        visuals = await self._visual_service.select_visuals(script, work_dir)

        for index, visual in enumerate(visuals, start=1):
            await tracker.log(
                "visual_selection",
                f"  Scene {index}: {visual.path.name} ({visual.visual_type.value}, source: {visual.source})",
            )

        await tracker.complete(
            "visual_selection",
            {
                "count": len(visuals),
                "sources": list({v.source for v in visuals}),
                "files": [v.path.name for v in visuals],
            },
        )
        return visuals

    async def _step_subtitles(
        self,
        session: AsyncSession,
        job: Job,
        tracker: StepTracker,
        script,
        voice_path: Path,
    ) -> Path:
        await tracker.start("subtitle_generator")
        duration = await get_media_duration(voice_path)
        srt_path = self._settings.temp_path / f"job_{job.id}" / "captions.srt"

        await tracker.log("subtitle_generator", "Combining hook + body + ending into narration text")
        await tracker.log(
            "subtitle_generator",
            f"Syncing captions to {duration:.1f}s of audio" if duration else "Syncing captions to script length",
        )
        await tracker.log("subtitle_generator", "Splitting into sentence-sized caption cues…")

        self._subtitle_generator.generate_srt(script, srt_path, duration or None)
        cue_count = srt_path.read_text(encoding="utf-8").count("\n\n")

        await tracker.log("subtitle_generator", f"SRT file saved: {srt_path.name}")
        await tracker.log("subtitle_generator", f"Created {cue_count} timed caption blocks")

        await tracker.complete(
            "subtitle_generator",
            {
                "file": srt_path.name,
                "cue_count": cue_count,
                "duration_seconds": round(duration, 1) if duration else None,
            },
        )
        return srt_path

    async def _step_video(
        self,
        session: AsyncSession,
        job: Job,
        tracker: StepTracker,
        visuals,
        voice_path: Path,
        srt_path: Path,
    ) -> Path:
        await tracker.start("video_builder")
        output_path = self._settings.output_path / f"video_{job.id}.mp4"

        await tracker.log(
            "video_builder",
            f"Target: {self._settings.video_width}×{self._settings.video_height} @ {self._settings.video_fps}fps",
        )
        await tracker.log("video_builder", f"Output file: {output_path.name}")

        async def on_progress(message: str) -> None:
            await tracker.log("video_builder", message)

        await self._video_builder.build(
            visuals=visuals,
            voice_path=voice_path,
            srt_path=srt_path,
            output_path=output_path,
            job_id=job.id,
            on_progress=on_progress,
        )

        duration = await get_media_duration(output_path)
        await tracker.complete(
            "video_builder",
            {
                "file": output_path.name,
                "path": str(output_path.resolve()),
                "duration_seconds": round(duration, 1) if duration else None,
                "resolution": f"{self._settings.video_width}x{self._settings.video_height}",
                "fps": self._settings.video_fps,
            },
        )
        return output_path

    async def _step_metadata(
        self, session: AsyncSession, job: Job, tracker: StepTracker, script, topic: str
    ):
        await tracker.start("metadata")
        await tracker.log("metadata", "Building YouTube SEO title from script…")
        await tracker.log("metadata", "Writing description with hook, body, and hashtags…")
        await tracker.log("metadata", "Generating search tags from topic keywords…")

        metadata = self._metadata_generator.generate(script, topic)

        await tracker.log("metadata", f"Title: «{metadata.seo_title}»")
        await tracker.log("metadata", f"Tags: {', '.join(metadata.tags[:8])}")
        await tracker.log("metadata", f"Hashtags: {' '.join(metadata.hashtags[:6])}")

        await tracker.complete(
            "metadata",
            {
                "seo_title": metadata.seo_title,
                "tag_count": len(metadata.tags),
                "hashtags": metadata.hashtags,
            },
        )
        return metadata

    async def _save_video(
        self,
        session: AsyncSession,
        job: Job,
        script,
        metadata,
        video_path: Path,
    ) -> Video:
        duration = await get_media_duration(video_path)
        video = Video(
            job_id=job.id,
            title=metadata.seo_title,
            description=metadata.description,
            tags=metadata.tags,
            hashtags=metadata.hashtags,
            script_json=script.model_dump(),
            file_path=str(video_path.resolve()),
            duration_seconds=duration or None,
        )
        session.add(video)
        await session.flush()
        await session.commit()
        return video

    async def _step_upload(
        self, session: AsyncSession, job: Job, tracker: StepTracker, video: Video, metadata
    ) -> None:
        await tracker.start("upload")
        await tracker.log("upload", f"Preparing upload: {video.file_path}")
        await tracker.log("upload", f"Title: «{metadata.seo_title}»")

        if self._settings.upload_enabled:
            await tracker.log("upload", "Connecting to YouTube API…")
        else:
            await tracker.log("upload", "Real upload disabled — running simulated upload")

        upload = await self._upload_service.upload_video(
            session,
            video,
            metadata.seo_title,
            metadata.description,
            metadata.tags,
        )

        await tracker.log("upload", f"Upload status: {upload.status}")
        if upload.url:
            await tracker.log("upload", f"Video URL: {upload.url}")

        await tracker.complete(
            "upload",
            {
                "message": f"Upload {upload.status}",
                "url": upload.url,
                "platform_video_id": upload.platform_video_id,
            },
        )
