from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any

import feedparser
import httpx


_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(s: str) -> str:
    s = s or ""
    s = _TAG_RE.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _to_utc_naive(dt: datetime | None) -> datetime | None:
    if not dt:
        return None
    if dt.tzinfo is None:
        # on considère déjà UTC
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


async def fetch_and_parse_rss(rss_url: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(rss_url)
        r.raise_for_status()

    feed = feedparser.parse(r.text)
    items: list[dict[str, Any]] = []

    for e in feed.entries:
        title = (e.get("title") or "").strip()
        link = (e.get("link") or "").strip()

        if not title or not link:
            continue

        # source (si dispo)
        source = None
        if isinstance(e.get("source"), dict):
            source = e["source"].get("title")
        source = source or (e.get("publisher") or e.get("author") or None)

        # published_at
        published_at = None
        if e.get("published_parsed"):
            published_at = datetime(*e.published_parsed[:6], tzinfo=timezone.utc)

        excerpt_raw = e.get("summary") or e.get("description") or ""
        excerpt = _strip_html(excerpt_raw)
        excerpt = excerpt[:800] if excerpt else None

        url_hash = hashlib.sha256(link.encode("utf-8")).hexdigest()

        items.append(
            {
                "title": title,
                "original_url": link,
                "url_hash": url_hash,
                "source": (source or "").strip()[:255] or None,
                "published_at": _to_utc_naive(published_at),
                "excerpt": excerpt,
            }
        )

    return items
