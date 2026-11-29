from sqlalchemy.orm import Session
from app.models import Source

DEFAULT_RSS = [
    ("Ukrinform EN", "rss", "https://www.ukrinform.net/rss/block-lastnews", "en", 90),
    ("Ukrinform UA", "rss", "https://www.ukrinform.ua/rss/block-lastnews", "uk", 90),
    ("Interfax Ukraine", "rss", "https://en.interfax.com.ua/news/general/rss.html", "en", 85),
    ("Kyiv Independent", "rss", "https://kyivindependent.com/feed/", "en", 88),
    ("NV", "rss", "https://english.nv.ua/rss.html", "en", 75),
    ("TSN", "rss", "https://tsn.ua/rss/full.rss", "uk", 72),
    ("Hromadske", "rss", "https://hromadske.ua/rss", "uk", 74),
    ("UNIAN", "rss", "https://www.unian.ua/rss/index.xml", "uk", 78),
    ("RBC Ukraine", "rss", "https://www.rbc.ua/static/rss/all.ukr.rss.xml", "uk", 76),
    ("Reuters World", "rss", "https://feeds.reuters.com/reuters/worldNews", "en", 70),
    ("AP Europe", "rss", "https://apnews.com/hub/europe/rss", "en", 66),
    ("BBC World", "rss", "http://feeds.bbci.co.uk/news/world/rss.xml", "en", 65),
]

DEFAULT_TELEGRAM = [
    ("UkraineNow", "telegram", "UkraineNow", "uk", 80),
    ("uniannet", "telegram", "uniannet", "uk", 80),
    ("hromadske_ua", "telegram", "hromadske_ua", "uk", 76),
    ("DeepStateUA", "telegram", "DeepStateUA", "uk", 82),
    ("operativnoZSU", "telegram", "operativnoZSU", "uk", 82),
]

def seed_sources(db: Session):
    if db.query(Source).count() > 0:
        return
    for name, stype, url, lang, priority in DEFAULT_RSS + DEFAULT_TELEGRAM:
        db.add(Source(name=name, source_type=stype, url=url, language=lang, enabled=True, priority=priority))
    db.commit()
