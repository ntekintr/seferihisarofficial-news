"""Keep attribution in captions without image-production boilerplate."""
from __future__ import annotations

import re

from .editor import caption_with_hashtags

GENERATED_IMAGE_NOTE = "Görsel: yapay zekâyla hazırlanmış temsili görsel."
PHOTO_CREDIT = re.compile(r"\nFotoğraf: [^\n]*")
SOURCE_FOOTER = re.compile(r"^Kaynak: [^\n]*(?:\nhttps?://\S+)*", re.M)


def without_photo_credit(caption: str) -> str:
    return PHOTO_CREDIT.sub("", caption)


def photo_credit_caption(caption: str, publisher: str | None, limit: int = 2200) -> str:
    """Name the publisher of a photograph taken from another source's report."""
    caption = without_photo_credit(caption)
    footer = list(SOURCE_FOOTER.finditer(caption))
    line = "\nFotoğraf: " + (publisher or "")
    if not publisher or not footer or len(caption) + len(line) > limit:
        return caption
    return caption[:footer[-1].end()] + line + caption[footer[-1].end():]


def kept_photo_credit(caption: str, previous: dict) -> str:
    """Carry a card's credit line over to its rebuilt caption.

    25 Dec 2026: the publisher's refresh dropped the line, the caption no longer
    matched its visual review and no card with a photograph could be published.
    """
    line = PHOTO_CREDIT.search(previous.get("caption", "")) if previous.get("source_photo_keys") else None
    return photo_credit_caption(caption, line.group().split(": ", 1)[1]) if line else caption


def missing_required_credit(caption: str, required: str | None) -> bool:
    """A permitted photograph's credit line ("Fotoğraf: DHA") is absent; the card waits."""
    return bool(required) and "\nFotoğraf: " + required not in caption


def generated_image_caption(caption: str, generated: bool) -> str:
    """Remove the legacy note; preserve news text, source links and hashtags.

    The generation flag remains compatible with research/publisher callers.
    Actual news discussing AI is content, so only our exact old note is removed.
    """
    paragraphs = [part for part in caption.split("\n\n") if part.strip() != GENERATED_IMAGE_NOTE]
    if GENERATED_IMAGE_NOTE not in caption:
        return caption
    tags = []
    if paragraphs and re.fullmatch(r"#[a-z0-9_]+(?: #[a-z0-9_]+)*", paragraphs[-1]):
        tags = paragraphs.pop().split()
    source = paragraphs.pop() if paragraphs and paragraphs[-1].startswith("Kaynak: ") else ""
    return caption_with_hashtags("\n\n".join(paragraphs), tags, footer=source)

