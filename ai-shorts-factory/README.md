# AI Shorts Factory

Fully automated YouTube Shorts generation system that creates **original** content from trending topics. The pipeline discovers trends via RSS, writes scripts, generates narration and visuals, builds vertical videos with FFmpeg, and optionally uploads to YouTube.

> **Important:** This project generates original AI-assisted Shorts using licensed or original media. It does **not** download or republish third-party YouTube videos.

## Features

| Module | Description |
|--------|-------------|
| **Trend Finder** | Fetches top 10 deduplicated topics from configurable RSS feeds |
| **Script Generator** | Original 30–45s conversational scripts with hook, body, CTA |
| **Narration** | Pluggable TTS (stub, Edge TTS, ElevenLabs) |
| **Visuals** | Stub placeholders, Pexels stock, or AI-generated images |
| **Subtitles** | SRT generation with burned-in captions |
| **Video Builder** | 1080×1920 @ 30fps vertical Shorts via FFmpeg |
| **Metadata** | SEO title, description, tags, hashtags |
| **Upload** | YouTube upload abstraction with history tracking |
| **Scheduler** | APScheduler runs the full pipeline on an interval |
| **Dashboard API** | FastAPI endpoints for health, generation, jobs, logs |

## Requirements

- **Development:** Python 3.12+, [FFmpeg](https://ffmpeg.org/download.html) on PATH
- **Production 24/7:** Ubuntu 22.04 or 24.04 VPS — [deploy/ubuntu/README.md](deploy/ubuntu/README.md)
- Optional: API keys for OpenAI, Pexels, ElevenLabs, YouTube OAuth credentials

## Project Structure

```
ai-shorts-factory/
├── app/
│   ├── api/           # FastAPI routes and dependencies
│   ├── services/      # Trend, script, voice, visual, video, upload
│   ├── models/        # SQLAlchemy ORM + Pydantic schemas
│   ├── database/      # Async SQLAlchemy session
│   ├── workers/       # Pipeline orchestration + scheduler
│   ├── utils/         # Logging, FFmpeg helpers
│   ├── templates/     # Jinja2 script templates
│   └── config.py      # Pydantic settings from .env
├── assets/            # Background music, static assets
├── output/            # Generated video.mp4 files
├── logs/              # app.log
├── temp/              # Per-job working files
├── main.py            # FastAPI entry point
├── requirements.txt
└── .env.example
```

## Installation

### 1. Clone and enter the project

```bash
cd ai-shorts-factory
```

### 2. Create a virtual environment

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

Optional providers:

```bash
pip install edge-tts                                    # Edge TTS narration
pip install google-api-python-client google-auth-oauthlib # YouTube uploads
```

### 4. Configure environment

```bash
copy .env.example .env   # Windows
cp .env.example .env     # macOS / Linux
```

Edit `.env` as needed. Key settings:

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | SQLite async URL (default: `sqlite+aiosqlite:///./data/ai_shorts.db`) |
| `UPLOAD_ENABLED` | `true` to enable real YouTube uploads |
| `OUTPUT_PATH` | Where finished videos are saved |
| `TEMP_PATH` | Per-job temp workspace |
| `RSS_FEEDS` | Comma-separated RSS feed URLs |
| `SCHEDULER_INTERVAL_MINUTES` | Automated run interval |
| `VOICE_PROVIDER` | `stub`, `edge_tts`, or `elevenlabs` |
| `VISUAL_PROVIDER` | `stub`, `pexels`, or `ai` |
| `SCRIPT_PROVIDER` | `stub` or `openai` |

### 5. Add background music (optional)

Place a royalty-free track at:

```
assets/music/background.mp3
```

### 6. Verify FFmpeg

```bash
ffmpeg -version
ffprobe -version
```

## Running the Application

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

- API docs: http://localhost:8000/docs
- **Live dashboard:** http://localhost:8000/dashboard
- Health check: http://localhost:8000/health

The scheduler starts automatically when `SCHEDULER_ENABLED=true`.

Open the **dashboard** to watch each step live: pending → running → completed, with a message for what happened.

### Ubuntu VPS (production — 24/7 + ngrok)

**Runs on Ubuntu 22.04 / 24.04 only.** Use a VPS with Ubuntu, then:

```bash
cd /opt/ai-shorts-factory
sudo chmod +x deploy/ubuntu/*.sh
sudo bash deploy/ubuntu/run.sh
```

Guide: [deploy/ubuntu/README.md](deploy/ubuntu/README.md)

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/dashboard` | Live step-by-step pipeline UI |
| `GET` | `/health` | Service health |
| `POST` | `/generate` | Trigger Shorts generation |
| `GET` | `/jobs` | List pipeline jobs (with steps) |
| `GET` | `/jobs/{id}` | Single job with full step progress |
| `GET` | `/jobs/{id}/stream` | SSE live progress stream |
| `GET` | `/video/{id}` | Get video record |
| `GET` | `/logs` | Tail application logs |

### Example: Generate a Short

```bash
curl -X POST http://localhost:8000/generate \
  -H "Content-Type: application/json" \
  -d "{\"topic\": \"Breakthrough in renewable energy storage\"}"
```

Omit `topic` to use the top trending RSS topic.

```bash
curl http://localhost:8000/jobs
curl http://localhost:8000/jobs/1
curl http://localhost:8000/video/1
curl "http://localhost:8000/logs?lines=100"
```

### What each step shows

| Step | What happens |
|------|----------------|
| 1. Trend Finder | Reads RSS feeds, picks topic |
| 2. Script Generator | Writes hook, body, CTA script |
| 3. Voice Generator | Creates narration audio |
| 4. Visual Selection | Picks stock/AI images or videos |
| 5. Subtitle Generator | Builds timed SRT captions |
| 6. Video Builder | FFmpeg composes 1080×1920 Short |
| 7. Metadata Generator | SEO title, tags, hashtags |
| 8. YouTube Upload | Uploads or skips if disabled |

## Pipeline Flow

```
Trend Finder → Script Generator → Voice Generator → Visual Selection
     → Subtitle Generator → Video Builder → Metadata → Upload
```

Each step updates the job record. Failures are logged to the `errors` table and retried up to `MAX_RETRY_ATTEMPTS`.

## Script Output Format

```json
{
  "hook": "...",
  "body": "...",
  "ending": "...",
  "title": "...",
  "hashtags": ["#shorts"]
}
```

Rules enforced by design:
- Hook within first 3 seconds when spoken
- 30–45 second total length
- Conversational tone, original wording, no copyrighted quotes
- Ends with a call-to-action

## YouTube Upload Setup

1. Create a project in [Google Cloud Console](https://console.cloud.google.com/)
2. Enable **YouTube Data API v3**
3. Create OAuth 2.0 credentials (Desktop app)
4. Save `client_secrets.json` to `./credentials/`
5. Set `UPLOAD_ENABLED=true`
6. First upload opens a browser for OAuth; token saved to `./credentials/token.json`

Videos upload as **private** by default — change in `app/services/upload.py` before production use.

## Database Tables

| Table | Purpose |
|-------|---------|
| `jobs` | Pipeline run tracking, status, retries |
| `videos` | Generated video metadata and file path |
| `uploads` | YouTube upload history |
| `errors` | Structured error logs per job |

## Development Defaults

Out of the box, stub providers work without API keys:
- **Script:** Jinja2 template
- **Voice:** Silent WAV (~35s)
- **Visuals:** Generated gradient placeholders
- **Upload:** Simulated (no real upload)

This lets you test the full FFmpeg pipeline locally before connecting paid APIs.

## Logging

Logs are written to `logs/app.log` with timestamps:

```
2026-06-21 10:30:00 | INFO     | app.workers.pipeline | Job 1 → script_generator
```

## License & Content Policy

- Generate **original** scripts and metadata
- Use **licensed** stock media (Pexels) or **AI-generated** visuals
- Do not scrape, download, or re-upload third-party YouTube content
- Ensure background music is royalty-free or properly licensed

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `ffmpeg not found` | Install FFmpeg and add to PATH |
| Empty trend list | Check RSS feed URLs and network access |
| Upload fails | Verify OAuth credentials and `UPLOAD_ENABLED` |
| Job stuck in `failed` | Check `GET /logs` and `errors` table; retries run on next schedule |

## Tech Stack

Python 3.12 · FastAPI · FFmpeg · SQLAlchemy + SQLite · APScheduler · Jinja2 · Pydantic · python-dotenv
