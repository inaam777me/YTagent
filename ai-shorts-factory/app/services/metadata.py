"""SEO metadata generation for YouTube uploads."""

from app.models.schemas import MetadataSchema, ScriptSchema
from app.utils.logging import get_logger

logger = get_logger(__name__)


class MetadataGenerator:
    """Generate upload metadata from script content."""

    MAX_TITLE_LENGTH = 95
    MAX_DESCRIPTION_LENGTH = 4000
    MAX_TAGS = 15

    def generate(self, script: ScriptSchema, topic: str) -> MetadataSchema:
        """
        Create SEO-optimized title, description, tags, and hashtags.

        Uses script fields and topic context; all wording is original.
        """
        seo_title = self._build_title(script, topic)
        description = self._build_description(script, topic)
        tags = self._build_tags(script, topic)
        hashtags = self._normalize_hashtags(script.hashtags)

        metadata = MetadataSchema(
            seo_title=seo_title,
            description=description,
            tags=tags,
            hashtags=hashtags,
        )
        logger.info("Metadata generated for topic: %s", topic[:60])
        return metadata

    def _build_title(self, script: ScriptSchema, topic: str) -> str:
        base = script.title.strip() or topic.strip()
        if len(base) <= self.MAX_TITLE_LENGTH:
            return base
        return base[: self.MAX_TITLE_LENGTH - 3].rstrip() + "..."

    def _build_description(self, script: ScriptSchema, topic: str) -> str:
        hashtag_line = " ".join(self._normalize_hashtags(script.hashtags))
        body = (
            f"{script.hook}\n\n"
            f"{script.body}\n\n"
            f"{script.ending}\n\n"
            f"Topic: {topic}\n\n"
            f"{hashtag_line}\n\n"
            "Subscribe for daily Shorts on trending topics!"
        )
        return body[: self.MAX_DESCRIPTION_LENGTH]

    def _build_tags(self, script: ScriptSchema, topic: str) -> list[str]:
        words = topic.lower().replace(",", "").split()
        base_tags = ["shorts", "youtube shorts", "trending", "news", "viral"]
        topic_tags = [w for w in words if len(w) > 3][:5]
        script_tags = [
            t.lstrip("#").lower()
            for t in script.hashtags
            if t and not t.lower().startswith("#shorts")
        ]
        seen: set[str] = set()
        tags: list[str] = []
        for tag in base_tags + topic_tags + script_tags:
            clean = tag.strip().lower()[:30]
            if clean and clean not in seen:
                seen.add(clean)
                tags.append(clean)
            if len(tags) >= self.MAX_TAGS:
                break
        return tags

    def _normalize_hashtags(self, hashtags: list[str]) -> list[str]:
        normalized: list[str] = []
        for tag in hashtags:
            tag = tag.strip()
            if not tag:
                continue
            if not tag.startswith("#"):
                tag = f"#{tag}"
            normalized.append(tag)
        if not any(h.lower() == "#shorts" for h in normalized):
            normalized.insert(0, "#shorts")
        return normalized[:10]
