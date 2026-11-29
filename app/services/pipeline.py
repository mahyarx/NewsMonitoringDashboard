from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import json
import logging

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AnalysisSnapshot, KeywordGroup, NewsItem, Source, TelegramPost
from app.services.app_settings import DEFAULT_ANALYSIS_ROLE, get_bool_setting, get_setting, get_translation_language
from app.services.fetchers import extract_article_text, fetch_rss
from app.services.openai_service import enrich_news_item, generate_analysis, generate_news_summary
from app.services.telegram_service import fetch_telegram_channel_sync, format_telegram_post, post_to_channel
from app.services.utils import dedupe_key, json_dumps, strip_html

log = logging.getLogger(__name__)


class SourceProcessingResult(dict):
    pass


def _fetch_items_for_source(source: Source) -> tuple[Source, list[dict]]:
    if source.source_type == "rss":
        return source, fetch_rss(source.url, settings.max_rss_items_per_source)
    if source.source_type == "telegram":
        return source, fetch_telegram_channel_sync(source.url, settings.max_telegram_items_per_source)
    return source, []


def _group_payload(groups: list[KeywordGroup]) -> list[dict]:
    return [
        {
            "id": g.id,
            "name": g.name,
            "keywords": g.keywords(),
            "semantic_context": g.semantic_context or "",
        }
        for g in groups if g.enabled and g.keywords()
    ]


def process_all_sources(db: Session) -> dict:
    sources = db.query(Source).filter(Source.enabled == True).order_by(desc(Source.priority)).all()
    groups = db.query(KeywordGroup).filter(KeywordGroup.enabled == True).order_by(desc(KeywordGroup.priority), KeywordGroup.id).all()
    groups_by_id = {g.id: g for g in groups}
    classifier_groups = _group_payload(groups)
    telegram_ai_summary = get_bool_setting(db, "telegram_ai_summary", False)
    target_language = get_translation_language(db)
    created = 0
    posted = 0

    with ThreadPoolExecutor(max_workers=max(1, settings.max_concurrent_sources)) as executor:
        futures = [executor.submit(_fetch_items_for_source, source) for source in sources]
        for future in as_completed(futures):
            try:
                source, items = future.result()
            except Exception as e:
                log.exception("failed fetching source batch: %s", e)
                continue

            for raw in items:
                try:
                    key = dedupe_key(raw.get("title", ""), raw.get("url", ""))
                    if db.query(NewsItem).filter(NewsItem.dedupe_key == key).first():
                        continue

                    extracted_title, extracted_text, extracted_image = "", "", None
                    image_url = raw.get("image_url")
                    if raw.get("url") and source.source_type == "rss":
                        extracted_title, extracted_text, extracted_image = extract_article_text(raw["url"])
                        if not image_url and extracted_image:
                            image_url = extracted_image

                    original_title = raw.get("title") or extracted_title or source.name
                    original_summary = strip_html(raw.get("summary"))
                    original_content = extracted_text or original_summary
                    enrichment = enrich_news_item(
                        original_title,
                        original_summary,
                        original_content,
                        source.language,
                        keyword_groups=classifier_groups,
                        target_language=target_language,
                    )
                    matched_groups = enrichment.get("matched_groups", [])

                    item = NewsItem(
                        source_id=source.id,
                        source_name=source.name,
                        source_type=source.source_type,
                        original_title=original_title,
                        original_summary=original_summary,
                        original_content=original_content,
                        translated_title=enrichment.get("translated_title"),
                        translated_summary=enrichment.get("translated_summary"),
                        original_language=enrichment.get("original_language"),
                        url=raw.get("url"),
                        image_url=image_url,
                        published_at=raw.get("published_at"),
                        relevance_score=float(enrichment.get("relevance_score", 0)),
                        sentiment=enrichment.get("sentiment"),
                        keywords_json=json_dumps(enrichment.get("keywords", [])),
                        matched_groups_json=json_dumps(matched_groups),
                        is_relevant=bool(enrichment.get("is_relevant", False)),
                        dedupe_key=key,
                    )
                    db.add(item)
                    db.commit()
                    db.refresh(item)
                    created += 1

                    if item.is_relevant and settings.auto_post_to_telegram:
                        ai_summary = ""
                        if telegram_ai_summary:
                            ai_summary = generate_news_summary(
                                item.original_title,
                                item.original_content or item.original_summary or "",
                                item.translated_title or "",
                                target_language=target_language,
                            )

                        for match in matched_groups:
                            try:
                                gid = int(match.get("id"))
                            except Exception:
                                continue
                            group = groups_by_id.get(gid)
                            if not group or not group.telegram_chat_id.strip():
                                continue
                            already = db.query(TelegramPost).filter(
                                TelegramPost.news_item_id == item.id,
                                TelegramPost.keyword_group_id == group.id,
                            ).first()
                            if already:
                                continue

                            log.info("posting item %s to group %s", item.original_title[:100], group.name)
                            ok = post_to_channel(
                                format_telegram_post({
                                    "original_title": item.original_title,
                                    "translated_title": item.translated_title or "",
                                    "translated_summary": item.translated_summary or "",
                                    "url": item.url,
                                    "source_name": item.source_name,
                                    "group_name": group.name,
                                }, ai_summary=ai_summary, language=target_language),
                                chat_id=group.telegram_chat_id,
                            )
                            if ok:
                                db.add(TelegramPost(
                                    news_item_id=item.id,
                                    keyword_group_id=group.id,
                                    telegram_chat_id=group.telegram_chat_id,
                                ))
                                posted += 1
                                db.commit()

                        # Legacy flag remains useful for old UI/data consumers.
                        item.posted_to_telegram = db.query(TelegramPost).filter(TelegramPost.news_item_id == item.id).first() is not None
                        db.commit()
                except Exception as e:
                    log.exception("failed processing source %s item: %s", source.name, e)
                    db.rollback()

    refresh_analysis(db)
    return {"created": created, "posted": posted, "groups": len(groups)}


def refresh_analysis(db: Session):
    if not settings.enable_analysis:
        return
    cutoff = datetime.utcnow() - timedelta(hours=settings.analysis_lookback_hours)
    items = (
        db.query(NewsItem)
        .filter(NewsItem.is_relevant == True)
        .filter(NewsItem.created_at >= cutoff)
        .order_by(desc(NewsItem.created_at))
        .limit(25)
        .all()
    )
    payload = [{
        "source_name": i.source_name,
        "original_title": i.original_title,
        "original_summary": i.original_summary,
        "translated_summary": i.translated_summary,
    } for i in items]
    role = get_setting(db, "analysis_role", DEFAULT_ANALYSIS_ROLE)
    fa, en = generate_analysis(payload, analyst_role=role)
    snapshot = AnalysisSnapshot(title="Latest Analysis", body_fa=fa, body_en=en)
    db.add(snapshot)
    db.commit()
