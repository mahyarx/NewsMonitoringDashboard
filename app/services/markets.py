from __future__ import annotations

import logging
import re
import time
from typing import Any

import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

_CACHE: dict[str, tuple[float, Any]] = {}
CACHE_SECONDS = 300
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"
}


def _cached(key: str):
    row = _CACHE.get(key)
    if row and time.time() - row[0] < CACHE_SECONDS:
        return row[1]
    return None


def _put(key: str, value):
    _CACHE[key] = (time.time(), value)
    return value


def get_nbu_rates() -> dict:
    cached = _cached("nbu")
    if cached is not None:
        return cached
    result = {"USD/UAH": None, "EUR/UAH": None}
    try:
        url = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?json"
        r = requests.get(url, timeout=15, headers=HEADERS)
        r.raise_for_status()
        for item in r.json():
            cc = item.get("cc")
            if cc == "USD":
                result["USD/UAH"] = item.get("rate")
            elif cc == "EUR":
                result["EUR/UAH"] = item.get("rate")
    except Exception as e:
        log.warning("NBU rates failed: %s", e)
    return _put("nbu", result)


def get_cash_market_rates() -> dict:
    """Free Minfin informer: cash-market buy/sell plus NBU values, no API key required."""
    cached = _cached("cash")
    if cached is not None:
        return cached
    result = {
        "USD": {"buy": None, "sell": None},
        "EUR": {"buy": None, "sell": None},
    }
    try:
        url = "https://informer.minfin.com.ua/gen/region/0/?color=grey"
        r = requests.get(url, timeout=15, headers=HEADERS)
        r.raise_for_status()
        text = BeautifulSoup(r.text, "lxml").get_text(" ", strip=True)
        # Typical rendered text: USD 44.250 44.750 ... EUR 51.500 52.000
        for code in ("USD", "EUR"):
            m = re.search(rf"\b{code}\b\s+(\d{{2}}[.,]\d{{2,4}})\s+(\d{{2}}[.,]\d{{2,4}})", text, re.I)
            if m:
                result[code] = {
                    "buy": float(m.group(1).replace(",", ".")),
                    "sell": float(m.group(2).replace(",", ".")),
                }
    except Exception as e:
        log.warning("Cash market rates failed: %s", e)
    return _put("cash", result)


import re
from bs4 import BeautifulSoup


def _extract_upg_a95(html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")

    # Convert page to normalized visible text
    text = soup.get_text(" ", strip=True)

    # Normalize spaces and decimal commas
    text = re.sub(r"\s+", " ", text)

    patterns = [
        # Example: А-95 84,90 ₴
        r"(?:А|A)[\s\-]?95(?!\+).*?(\d{2,3}[.,]\d{1,2})",

        # Example: A-95 | 84.90
        r"(?:А|A)[\s\-]?95(?!\+)\s*[:|–—-]?\s*(\d{2,3}[.,]\d{1,2})",
    ]

    for pattern in patterns:
        matches = re.findall(
            pattern,
            text,
            flags=re.IGNORECASE
        )

        for raw_price in matches:
            try:
                price = float(raw_price.replace(",", "."))

                # Sanity range for gasoline A-95.
                # Prevent accidental LPG / discount / percentage matches.
                if 60 <= price <= 120:
                    return f"{price:.2f}"

            except ValueError:
                continue

    return None

def get_upg_a95_price() -> str | None:
    cached = _cached("upg")
    if cached is not None:
        return cached

    sources = [
        "https://upg.ua/cini-na-palne/",

        # Kyiv UPG station fallback
        "https://azs24.com.ua/azs/upg/kyiv/bratyslavska-vulytsia-11-a/",
    ]

    for url in sources:
        try:
            r = requests.get(
                url,
                timeout=15,
                headers=HEADERS
            )
            r.raise_for_status()

            price = _extract_upg_a95(r.text)

            if price:
                log.info(
                    "UPG A-95 found from %s: %s UAH/L",
                    url,
                    price
                )

                return _put("upg", price)

            log.warning(
                "UPG page loaded but valid A-95 price not found: %s",
                url
            )

        except Exception as e:
            log.warning(
                "Fuel scraping failed for %s: %s",
                url,
                e
            )

    return _put("upg", None)


def get_market_snapshot() -> dict:
    nbu = get_nbu_rates()
    cash = get_cash_market_rates()
    return {
        "rates": nbu,  # backwards compatible
        "bank": nbu,
        "market": cash,
        "fuel": {"A95_UPG": get_upg_a95_price()},
    }
