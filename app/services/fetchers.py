from __future__ import annotations
import logging
import feedparser
import requests
from bs4 import BeautifulSoup
from readability import Document
from app.services.utils import strip_html, parse_date

log = logging.getLogger(__name__)
USER_AGENT = "Mozilla/5.0 (compatible; IranEmbassyDashboard/1.0)"

def fetch_rss(source_url: str, limit: int = 15) -> list[dict]:
    feed = feedparser.parse(source_url)
    items = []
    for entry in feed.entries[:limit]:
        items.append({
            "title": getattr(entry, "title", "").strip(),
            "summary": strip_html(getattr(entry, "summary", "") or getattr(entry, "description", "")),
            "url": getattr(entry, "link", "").strip(),
            "published_at": parse_date(getattr(entry, "published", None) or getattr(entry, "updated", None)),
            "image_url": _extract_rss_image(entry),
        })
    return items

def _extract_rss_image(entry):
    media_content = getattr(entry, "media_content", None)
    if media_content and isinstance(media_content, list):
        for item in media_content:
            url = item.get("url")
            if url:
                return url
    for link in getattr(entry, "links", []):
        if link.get("type", "").startswith("image/"):
            return link.get("href")
    return None

def extract_article_text(url: str) -> tuple[str, str, str | None]:
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20)
        r.raise_for_status()
        html = r.text
        doc = Document(html)
        content_html = doc.summary(html_partial=True)
        title = doc.short_title() or ""
        soup = BeautifulSoup(content_html, "lxml")
        text = soup.get_text(" ", strip=True)
        image_url = _extract_image_from_html(html)
        return title, text[:12000], image_url
    except Exception as e:
        log.warning("article extraction failed for %s: %s", url, e)
        return "", "", None

def _extract_image_from_html(html: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    selectors = [
        ('meta[property="og:image"]', "content"),
        ('meta[name="twitter:image"]', "content"),
        ("img", "src"),
    ]
    for selector, attr in selectors:
        tag = soup.select_one(selector)
        if tag and tag.get(attr):
            return tag.get(attr)
    return None
