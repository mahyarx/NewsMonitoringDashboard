from __future__ import annotations

import asyncio
import logging
import threading
from concurrent.futures import Future

import requests
from telethon import TelegramClient

from app.config import settings

log = logging.getLogger(__name__)


def post_to_channel(text: str, chat_id: str | None = None) -> bool:
    destination = (chat_id or settings.telegram_dest_chat_id or "").strip()
    if not settings.telegram_bot_token or not destination:
        return False
    try:
        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
        r = requests.post(
            url,
            json={
                "chat_id": destination,
                "text": text[:4000],
                "disable_web_page_preview": False,
            },
            timeout=20,
        )
        r.raise_for_status()
        return True
    except Exception as e:
        log.warning("telegram post failed: %s", e)
        return False


async def fetch_telegram_channel(channel: str, limit: int = 20) -> list[dict]:
    if not settings.tg_api_id or not settings.tg_api_hash:
        return []

    results = []
    clean_channel = str(channel).replace("https://t.me/", "").strip("/@")
    client = TelegramClient(settings.tg_session_name, settings.tg_api_id, settings.tg_api_hash)
    await client.start()
    try:
        async for msg in client.iter_messages(clean_channel or channel, limit=limit):
            if not msg.message:
                continue
            results.append(
                {
                    "title": (msg.message.split("\n")[0] if msg.message else clean_channel)[:250],
                    "summary": msg.message[:2000],
                    "url": f"https://t.me/{clean_channel}/{msg.id}" if clean_channel else str(channel),
                    "published_at": msg.date.replace(tzinfo=None) if msg.date else None,
                    "image_url": None,
                }
            )
    finally:
        await client.disconnect()
    return results


def _run_coroutine_in_thread(coro) -> list[dict]:
    result_future: Future = Future()

    def runner():
        try:
            result = asyncio.run(coro)
            result_future.set_result(result)
        except Exception as exc:
            result_future.set_exception(exc)

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    return result_future.result(timeout=settings.telegram_fetch_timeout_seconds)


def fetch_telegram_channel_sync(channel: str, limit: int = 20) -> list[dict]:
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    try:
        return _run_coroutine_in_thread(fetch_telegram_channel(channel, limit))
    except Exception as e:
        log.warning("telegram fetch failed for %s: %s", channel, e)
        return []


# Post labels per target language: (summary, translation, source, topic)
_POST_LABELS = {
    "fa": ("🧠 خلاصه خبر", "🌐 ترجمه فارسی", "منبع", "موضوع"),
    "en": ("🧠 News summary", "🌐 English translation", "Source", "Topic"),
    "uk": ("🧠 Короткий зміст", "🌐 Переклад українською", "Джерело", "Тема"),
    "ru": ("🧠 Краткое содержание", "🌐 Перевод на русский", "Источник", "Тема"),
    "ar": ("🧠 ملخص الخبر", "🌐 الترجمة العربية", "المصدر", "الموضوع"),
    "tr": ("🧠 Haber özeti", "🌐 Türkçe çeviri", "Kaynak", "Konu"),
    "de": ("🧠 Zusammenfassung", "🌐 Deutsche Übersetzung", "Quelle", "Thema"),
    "fr": ("🧠 Résumé", "🌐 Traduction française", "Source", "Sujet"),
    "es": ("🧠 Resumen", "🌐 Traducción al español", "Fuente", "Tema"),
    "zh-CN": ("🧠 新闻摘要", "🌐 中文翻译", "来源", "主题"),
}


def format_telegram_post(item: dict, ai_summary: str = "", language: str = "fa") -> str:
    title = item.get("original_title", "").strip()
    url = item.get("url", "").strip()
    tr_title = item.get("translated_title", "").strip()
    tr_summary = item.get("translated_summary", "").strip()
    source = item.get("source_name", "").strip()
    group = item.get("group_name", "").strip()
    summary_label, translation_label, source_label, topic_label = _POST_LABELS.get(language, _POST_LABELS["en"])
    if ai_summary:
        summary_block = f"{summary_label}:\n{ai_summary.strip()}"
    else:
        summary_block = f"{translation_label}:\n{tr_title}\n\n{tr_summary}"
    group_line = f"{topic_label}: {group}\n" if group else ""
    return (
        f"🔹 {title}\n"
        f"{url}\n\n"
        f"{source_label}: {source}\n"
        f"{group_line}\n"
        f"{summary_block}"
    )
