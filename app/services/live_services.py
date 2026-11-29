from __future__ import annotations
import requests
from sqlalchemy.orm import Session
from app.services.app_settings import get_setting

KYIV_LAT, KYIV_LON = 50.4501, 30.5234

WEATHER_FA = {
    0:"صاف",1:"عمدتاً صاف",2:"نیمه‌ابری",3:"ابری",45:"مه",48:"مه یخ‌زننده",
    51:"نم‌نم باران سبک",53:"نم‌نم باران",55:"نم‌نم باران شدید",61:"باران سبک",63:"باران",65:"باران شدید",
    71:"برف سبک",73:"برف",75:"برف شدید",80:"رگبار سبک",81:"رگبار",82:"رگبار شدید",85:"رگبار برف",86:"رگبار برف شدید",
    95:"رعدوبرق",96:"رعدوبرق و تگرگ",99:"رعدوبرق و تگرگ شدید"
}

# Approximate oblast/city centroids for visualization only; alert state comes from alerts.in.ua.
CENTROIDS = {
 "Volyn Oblast":[50.75,25.33],"Vinnytsia Oblast":[49.23,28.47],"Dnipropetrovsk Oblast":[48.46,35.05],"Donetsk Oblast":[48.02,37.80],
 "Zhytomyr Oblast":[50.25,28.66],"Zakarpattia Oblast":[48.62,22.30],"Zaporizhzhia Oblast":[47.84,35.14],"Ivano-Frankivsk Oblast":[48.92,24.71],
 "Kyiv":[50.45,30.52],"Kyiv Oblast":[50.05,30.25],"Kirovohrad Oblast":[48.51,32.26],"Luhansk Oblast":[48.57,39.31],"Lviv Oblast":[49.84,24.03],
 "Mykolaiv Oblast":[46.98,31.99],"Odesa Oblast":[46.48,30.73],"Poltava Oblast":[49.59,34.55],"Rivne Oblast":[50.62,26.25],"Sumy Oblast":[50.91,34.80],
 "Ternopil Oblast":[49.55,25.59],"Kharkiv Oblast":[49.99,36.23],"Kherson Oblast":[46.64,32.62],"Khmelnytskyi Oblast":[49.42,26.99],
 "Cherkasy Oblast":[49.44,32.06],"Chernivtsi Oblast":[48.29,25.94],"Chernihiv Oblast":[51.50,31.28]
}

def weather():
    url="https://api.open-meteo.com/v1/forecast"
    params={"latitude":KYIV_LAT,"longitude":KYIV_LON,"current":"temperature_2m,apparent_temperature,precipitation,rain,snowfall,weather_code,wind_speed_10m,wind_direction_10m","timezone":"Europe/Kyiv"}
    try:
        r=requests.get(url,params=params,timeout=8); r.raise_for_status(); c=r.json().get("current",{})
        return {"ok":True,"temperature":c.get("temperature_2m"),"feels_like":c.get("apparent_temperature"),"wind":c.get("wind_speed_10m"),"wind_direction":c.get("wind_direction_10m"),"rain":c.get("rain"),"snow":c.get("snowfall"),"precipitation":c.get("precipitation"),"weather_code":c.get("weather_code"),"description_fa":WEATHER_FA.get(c.get("weather_code"),"وضعیت جوی")}
    except Exception as e: return {"ok":False,"error":str(e)}

def alerts(db: Session):
    """Near-real-time Kyiv City warning state from the official KMVA/KMDA feed.

    IMPORTANT: this is a *state machine*, not a severity scan.  The newest
    status-changing Kyiv post wins even when it is lower severity than an older
    post (red -> yellow -> green is valid).  Telegram message IDs are used to
    determine recency, avoiding DOM/pinned-post ordering problems.
    """
    from bs4 import BeautifulSoup
    import re, time

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/153 Safari/537.36",
        "Accept-Language": "uk-UA,uk;q=0.9,en;q=0.7",
        "Cache-Control": "no-cache, no-store, max-age=0",
        "Pragma": "no-cache",
    }
    # This is the official Kyiv City Military Administration channel shown in
    # the dashboard threat feed and used for the yellow/red Kyiv notifications.
    channel = "VA_Kyiv"
    try:
        r = requests.get(
            f"https://t.me/s/{channel}",
            params={"_": int(time.time() * 1000)}, timeout=8, headers=headers,
        )
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        events = []
        for wrap in soup.select(".tgme_widget_message_wrap"):
            msg = wrap.select_one(".tgme_widget_message")
            text_el = wrap.select_one(".tgme_widget_message_text")
            if not msg or not text_el:
                continue
            post_id = msg.get("data-post", "")
            m = re.search(r"/(\d+)$", post_id)
            if not m:
                continue
            message_id = int(m.group(1))
            txt = " ".join(text_el.stripped_strings)
            low = txt.lower()
            level = kind = None

            # Order matters only *within one message*.  A drone-only warning is
            # yellow.  A conventional air-raid / missile / ballistic warning is
            # red.  An all-clear is green.  Across messages, the highest message
            # ID wins regardless of severity.
            if re.search(r"відбій(?: повітряної)? тривоги|відбій повітряної тривоги|all[ -]?clear|air raid all clear", low, re.I):
                level, kind = "green", "all-clear"
            elif re.search(r"дронова небезпека|drone threat", low, re.I):
                level, kind = "yellow", "drone"
            elif re.search(r"повітряна тривога|air raid|ракетна загроза|ракетно-дронова|баліст|загроза застосування балістичного|missile threat|ballistic", low, re.I):
                level, kind = "red", "air-raid"

            if level:
                time_el = wrap.select_one("time")
                dt = time_el.get("datetime") if time_el else None
                link = wrap.select_one("a.tgme_widget_message_date")
                events.append({"message_id": message_id, "level": level, "kind": kind,
                               "text": txt, "datetime": dt,
                               "url": link.get("href") if link else f"https://t.me/{channel}/{message_id}"})

        if not events:
            raise ValueError("No Kyiv status-changing post found on official KMVA feed")

        # Critical fix: newest status message wins.  Never use max severity.
        e = max(events, key=lambda x: x["message_id"])
        return {"configured": True, "ok": True, "source": "KMVA official Telegram",
                "level": e["level"], "active": e["level"] != "green", "cause": e["kind"],
                "message_id": e["message_id"], "updated_at": e["datetime"],
                "message": e["text"][:320], "url": e["url"]}
    except Exception as exc:
        # Unknown must never be converted to green; browser retains last state.
        return {"configured": True, "ok": False, "source": "KMVA official Telegram",
                "error": str(exc), "level": None}

def threat_feed(db: Session):
    """Kyiv threat feed from official public Telegram web pages; no API/token required.

    Sources:
      - Ukrainian Air Force: https://t.me/s/kpszsu
      - Kyiv City Military Administration: https://t.me/s/VA_Kyiv

    This intentionally reports *publicly stated threat types/status*, not invented object
    counts. Telegram's public HTML is scraped server-side so browsers do not hit CORS.
    """
    from bs4 import BeautifulSoup
    from datetime import datetime, timezone, timedelta
    import re

    sources = [
        ("Повітряні Сили ЗС України", "https://t.me/s/kpszsu"),
        ("КМВА", "https://t.me/s/VA_Kyiv"),
        ("КМДА", "https://t.me/s/KyivCityOfficial"),
    ]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/153 Safari/537.36",
        "Cache-Control": "no-cache, no-store, max-age=0",
        "Pragma": "no-cache",
        "Accept-Language": "uk-UA,uk;q=0.9,en;q=0.7",
    }
    now = datetime.now(timezone.utc)
    # Public warnings are operationally useful only while fresh. Older messages remain
    # visible as context but do not keep a threat marked active indefinitely.
    freshness = timedelta(hours=3)
    kyiv_re = re.compile(r"\b(київ|києва|києві|київщ|kyiv|kiev|столиц)\w*", re.I)
    clear_re = re.compile(r"відбій|скасован|all[ -]?clear|відбій ракетної небезпеки", re.I)
    patterns = {
        "БпЛА / дрони": re.compile(r"бпла|дрон|шахед|shahed", re.I),
        "крилаті ракети": re.compile(r"\bкр\b|крилат\w*\s+ракет", re.I),
        "балістика": re.compile(r"баліст", re.I),
        "швидкісні цілі": re.compile(r"швидкісн\w*\s+ціл", re.I),
        "авіаційна загроза": re.compile(r"авіац|міг-?31|mig-?31", re.I),
    }
    posts=[]; errors=[]
    for source_name, url in sources:
        try:
            r=requests.get(url, params={"_": int(now.timestamp())}, timeout=8, headers=headers); r.raise_for_status()
            soup=BeautifulSoup(r.text,"html.parser")
            for wrap in soup.select(".tgme_widget_message_wrap")[-30:]:
                text_el=wrap.select_one(".tgme_widget_message_text")
                time_el=wrap.select_one("time")
                link_el=wrap.select_one("a.tgme_widget_message_date")
                if not text_el: continue
                txt=" ".join(text_el.stripped_strings)
                if not txt: continue
                dt=None
                if time_el and time_el.get("datetime"):
                    try: dt=datetime.fromisoformat(time_el["datetime"].replace("Z","+00:00"))
                    except Exception: pass
                posts.append({"source":source_name,"text":txt,"datetime":dt,"url":link_el.get("href") if link_el else url})
        except Exception as e:
            errors.append(f"{source_name}: {e}")

    posts.sort(key=lambda x:x["datetime"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    relevant=[p for p in posts if kyiv_re.search(p["text"])]
    fresh=[p for p in relevant if p["datetime"] and now-p["datetime"] <= freshness]

    # A fresh explicit all-clear after the newest warning suppresses active status.
    newest_clear=next((p for p in fresh if clear_re.search(p["text"])),None)
    newest_threat=next((p for p in fresh if not clear_re.search(p["text"])),None)
    active=bool(newest_threat and (not newest_clear or newest_threat["datetime"] > newest_clear["datetime"]))
    types=[]
    if active:
        cutoff=newest_clear["datetime"] if newest_clear else now-freshness
        threat_text="\n".join(p["text"] for p in fresh if not clear_re.search(p["text"]) and p["datetime"]>=cutoff)
        types=[name for name,rx in patterns.items() if rx.search(threat_text)]

    latest=(relevant[:6] if relevant else posts[:4])

    # Return original official messages immediately. Translation is requested separately
    # by the browser so a slow translation provider can never block the live threat feed.
    for p in latest:
        p["text_fa"] = None

    return {
        "configured": True,
        "source": "Official public Telegram: Ukrainian Air Force + Kyiv City Military Administration",
        "no_api": True,
        "active": active,
        "level": "red" if active else "green",
        "types": types,
        "updated_at": (latest[0]["datetime"].isoformat() if latest and latest[0]["datetime"] else None),
        "items": [{"source":p["source"],"text":p["text"][:420],"text_fa":p.get("text_fa"),"original_text":p["text"][:420],"datetime":p["datetime"].isoformat() if p["datetime"] else None,"url":p["url"]} for p in latest],
        "errors": errors,
        "note": "Threat types are taken from official public posts; exact live object counts are not inferred when officials do not publish a count."
    }

