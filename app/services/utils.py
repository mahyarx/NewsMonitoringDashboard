import hashlib
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

IRAN_KEYWORDS = [
    "iran", "iranian", "tehran", "irgc", "islamic republic",
    "іран", "іранський", "тегеран",
    "nuclear", "sanctions", "middle east", "persian gulf", "khamenei"
]

def dedupe_key(title: str, url: str) -> str:
    raw = f"{title}|{url}".strip().lower()
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()

def strip_html(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"<[^>]+>", " ", text).replace("\n", " ").strip()

def heuristic_relevant(text: str) -> bool:
    t = (text or "").lower()
    return any(k in t for k in IRAN_KEYWORDS)

def parse_date(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo:
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except Exception:
        return None

def json_dumps(data) -> str:
    return json.dumps(data, ensure_ascii=False)
