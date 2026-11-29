from pathlib import Path
from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import NewsItem, AnalysisSnapshot, Source, KeywordGroup
from app.services.markets import get_market_snapshot
from app.services.app_settings import (
    DEFAULT_ANALYSIS_ROLE,
    TRANSLATION_LANGUAGES,
    get_bool_setting,
    get_setting,
    get_translation_language,
)
from app.security import require_admin

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    latest = (
        db.query(NewsItem)
        .filter(NewsItem.is_relevant == True)
        .order_by(desc(NewsItem.created_at))
        .limit(60)
        .all()
    )
    analysis = db.query(AnalysisSnapshot).order_by(desc(AnalysisSnapshot.created_at)).first()
    sources_count = db.query(Source).filter(Source.enabled == True).count()
    markets = get_market_snapshot()
    featured_items = [
        {
            "image_url": i.image_url,
            "source_name": i.source_name,
            "url": i.url,
            "original_title": i.original_title,
            "translated_title": i.translated_title or "",
            "translated_summary": i.translated_summary or "",
        }
        for i in latest if i.image_url
    ][:20]
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "items": latest,
        "analysis": analysis,
        "sources_count": sources_count,
        "bank": markets["bank"],
        "market": markets["market"],
        "fuel": markets["fuel"].get("A95_UPG"),
        "featured_items": featured_items,
        "google_analytics_ua_id": "UA-16791232-4",
        "google_analytics_ga4_id": get_setting(db, "google_analytics_ga4_id", ""),
    })


@router.get("/admin", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def admin_page(request: Request, db: Session = Depends(get_db)):
    sources = db.query(Source).order_by(desc(Source.priority), Source.name).all()
    groups = db.query(KeywordGroup).order_by(desc(KeywordGroup.priority), KeywordGroup.name).all()
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "sources": sources,
        "groups": groups,
        "analysis_role": get_setting(db, "analysis_role", DEFAULT_ANALYSIS_ROLE),
        "telegram_ai_summary": get_bool_setting(db, "telegram_ai_summary", False),
        "translation_language": get_translation_language(db),
        "translation_languages": {code: label for code, (_, label) in TRANSLATION_LANGUAGES.items()},
        "google_analytics_ua_id": "UA-16791232-4",
        "google_analytics_ga4_id": get_setting(db, "google_analytics_ga4_id", ""),
        "kyiv_threat_feed_url": get_setting(db, "kyiv_threat_feed_url", ""),
    })
