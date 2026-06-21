"""Resolve public ngrok URL for sharing the dashboard."""

from typing import Optional

import httpx

from app.config import Settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


async def get_public_url(settings: Settings) -> Optional[str]:
    """
    Return the public HTTPS URL for this deployment.

    Priority:
    1. PUBLIC_URL from .env (best for stable reserved ngrok domains)
    2. ngrok local API at NGROK_API_URL
    """
    if settings.public_url:
        return settings.public_url.rstrip("/")

    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.get(f"{settings.ngrok_api_url.rstrip('/')}/api/tunnels")
            response.raise_for_status()
            tunnels = response.json().get("tunnels", [])
            https_url = next(
                (t["public_url"] for t in tunnels if t.get("public_url", "").startswith("https")),
                None,
            )
            if https_url:
                return https_url.rstrip("/")
            if tunnels:
                return tunnels[0].get("public_url", "").rstrip("/") or None
    except Exception as exc:
        logger.debug("Could not fetch ngrok URL: %s", exc)

    return None
