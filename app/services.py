
import feedparser

def fake_translate(text):
    return "ترجمه: " + text

def get_news():
    feed = feedparser.parse("https://www.ukrinform.net/rss/block-lastnews")
    items=[]
    for e in feed.entries[:15]:
        items.append({
            "title": e.title,
            "fa": fake_translate(e.title),
            "link": e.link
        })
    return items
