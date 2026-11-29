from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Form
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc, and_
from app.database import get_db
from app.models import Source, NewsItem, AnalysisSnapshot, KeywordGroup, VisitorSession, ClickEvent
from app.schemas import SourceCreate, SourceOut
from app.services.markets import get_market_snapshot
from app.services.pipeline import process_all_sources, refresh_analysis
from app.services.app_settings import set_setting, get_setting
from app.services.live_services import weather as live_weather, alerts as live_alerts, threat_feed
from app.security import require_admin
from fastapi import Request
import csv, io

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/health")
def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat()}


@router.get("/news")
def news(db: Session = Depends(get_db)):
    items = (
        db.query(NewsItem)
        .filter(NewsItem.is_relevant == True)
        .order_by(desc(NewsItem.created_at))
        .limit(100)
        .all()
    )
    return [{
        "id": i.id,
        "source_name": i.source_name,
        "source_type": i.source_type,
        "original_title": i.original_title,
        "translated_title": i.translated_title,
        "translated_summary": i.translated_summary,
        "url": i.url,
        "image_url": i.image_url,
        "published_at": i.published_at.isoformat() if i.published_at else None,
        "created_at": i.created_at.isoformat(),
    } for i in items]


@router.get("/analysis")
def analysis(db: Session = Depends(get_db)):
    a = db.query(AnalysisSnapshot).order_by(desc(AnalysisSnapshot.created_at)).first()
    return {
        "fa": a.body_fa if a else "",
        "en": a.body_en if a else "",
        "created_at": a.created_at.isoformat() if a else None,
    }


@router.get("/markets")
def markets():
    return get_market_snapshot()


@router.get("/sources")
def sources(db: Session = Depends(get_db)):
    rows = db.query(Source).order_by(desc(Source.priority), Source.name).all()
    return [SourceOut.model_validate(r).model_dump() for r in rows]


@router.post("/sources", dependencies=[Depends(require_admin)])
def create_source(payload: SourceCreate, db: Session = Depends(get_db)):
    row = Source(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return SourceOut.model_validate(row)


@router.post("/sources/form", dependencies=[Depends(require_admin)])
def create_source_form(
    name: str = Form(...),
    source_type: str = Form(...),
    url: str = Form(...),
    language: str = Form("uk"),
    enabled: str | None = Form(None),
    priority: int = Form(50),
    notes: str | None = Form(None),
    db: Session = Depends(get_db),
):
    row = Source(name=name, source_type=source_type, url=url, language=language, enabled=bool(enabled), priority=priority, notes=notes)
    db.add(row)
    db.commit()
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/sources/{source_id}/delete", dependencies=[Depends(require_admin)])
def delete_source(source_id: int, db: Session = Depends(get_db)):
    row = db.query(Source).filter(Source.id == source_id).first()
    if row:
        db.delete(row)
        db.commit()
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/sources/{source_id}/toggle", dependencies=[Depends(require_admin)])
def toggle_source(source_id: int, db: Session = Depends(get_db)):
    row = db.query(Source).filter(Source.id == source_id).first()
    if row:
        row.enabled = not row.enabled
        db.commit()
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/keyword-groups/form", dependencies=[Depends(require_admin)])
def create_keyword_group(
    name: str = Form(...),
    keywords_text: str = Form(...),
    semantic_context: str | None = Form(None),
    telegram_chat_id: str = Form(...),
    enabled: str | None = Form(None),
    priority: int = Form(50),
    db: Session = Depends(get_db),
):
    db.add(KeywordGroup(
        name=name.strip(),
        keywords_text=keywords_text.strip(),
        semantic_context=(semantic_context or "").strip(),
        telegram_chat_id=telegram_chat_id.strip(),
        enabled=bool(enabled),
        priority=priority,
    ))
    db.commit()
    return RedirectResponse(url="/admin#routing", status_code=303)


@router.post("/keyword-groups/{group_id}/update", dependencies=[Depends(require_admin)])
def update_keyword_group(
    group_id: int,
    name: str = Form(...),
    keywords_text: str = Form(...),
    semantic_context: str | None = Form(None),
    telegram_chat_id: str = Form(...),
    enabled: str | None = Form(None),
    priority: int = Form(50),
    db: Session = Depends(get_db),
):
    row = db.query(KeywordGroup).filter(KeywordGroup.id == group_id).first()
    if row:
        row.name = name.strip()
        row.keywords_text = keywords_text.strip()
        row.semantic_context = (semantic_context or "").strip()
        row.telegram_chat_id = telegram_chat_id.strip()
        row.enabled = bool(enabled)
        row.priority = priority
        db.commit()
    return RedirectResponse(url="/admin#routing", status_code=303)


@router.post("/keyword-groups/{group_id}/delete", dependencies=[Depends(require_admin)])
def delete_keyword_group(group_id: int, db: Session = Depends(get_db)):
    row = db.query(KeywordGroup).filter(KeywordGroup.id == group_id).first()
    if row:
        db.delete(row)
        db.commit()
    return RedirectResponse(url="/admin#routing", status_code=303)


@router.post("/settings", dependencies=[Depends(require_admin)])
def update_settings(
    analysis_role: str = Form(""),
    telegram_ai_summary: str | None = Form(None),
    google_analytics_ga4_id: str = Form(""),
    kyiv_threat_feed_url: str = Form(""),
    translation_language: str = Form(""),
    db: Session = Depends(get_db),
):
    from app.services.app_settings import TRANSLATION_LANGUAGES
    if translation_language in TRANSLATION_LANGUAGES:
        set_setting(db, "translation_language", translation_language)
    set_setting(db, "analysis_role", analysis_role.strip())
    set_setting(db, "telegram_ai_summary", "1" if telegram_ai_summary else "0")
    set_setting(db, "google_analytics_ga4_id", google_analytics_ga4_id.strip())
    set_setting(db, "kyiv_threat_feed_url", kyiv_threat_feed_url.strip())
    return RedirectResponse(url="/admin#ai-settings", status_code=303)


@router.post("/run-now", dependencies=[Depends(require_admin)])
def run_now(db: Session = Depends(get_db)):
    return process_all_sources(db)


@router.post("/analysis/refresh", dependencies=[Depends(require_admin)])
def analysis_refresh(db: Session = Depends(get_db)):
    refresh_analysis(db)
    return {"status": "ok"}


@router.get("/weather")
def weather_api():
    return live_weather()

@router.get("/alerts")
def alerts_api(db: Session = Depends(get_db)):
    return live_alerts(db)

@router.get("/threats")
def threats_api(db: Session = Depends(get_db)):
    return threat_feed(db)

@router.post("/threats/translate")
async def threats_translate(request: Request):
    """Best-effort Persian translation. The live feed never waits for this endpoint."""
    try:
        body = await request.json()
        text = str(body.get("text") or "").strip()[:420]
        if not text:
            return {"ok": False, "translation": ""}
        from app.services.openai_service import translate_text
        tr = translate_text(text)
        ok = bool(tr and tr != "ترجمه در دسترس نیست" and tr.strip() != text.strip())
        return {"ok": ok, "translation": tr if ok else ""}
    except Exception as e:
        return {"ok": False, "translation": ""}


@router.get("/presence/ping")
def presence_ping(request: Request, client_id: str, device_name: str = "", url: str = "", visible: int = 1, delta: int = 0, day_key: str = "", db: Session = Depends(get_db)):
    """Simple GET heartbeat: intentionally dependency-light so proxies/WAFs do not block JSON POST beacons."""
    client_id=(client_id or "")[:80]
    if not client_id: return {"ok":False}
    now=datetime.utcnow(); day=(day_key or now.date().isoformat())[:10]
    row=db.query(VisitorSession).filter(VisitorSession.client_id==client_id, VisitorSession.day_key==day).first()
    if not row:
        row=VisitorSession(client_id=client_id, day_key=day); db.add(row)
    forwarded=request.headers.get("x-forwarded-for","").split(",")[0].strip()
    row.ip_address=forwarded or (request.client.host if request.client else "")
    row.user_agent=request.headers.get("user-agent","")[:2000]
    row.device_name=(device_name or "")[:120]
    row.current_url=(url or "")[:3000]
    row.is_visible=bool(visible)
    d=max(0,min(int(delta or 0),30))
    if row.is_visible:
        row.active_seconds = int(row.active_seconds or 0) + d
    else:
        row.background_seconds = int(row.background_seconds or 0) + d
    row.last_seen=now; db.commit()
    return {"ok":True,"server_time":now.isoformat()}

@router.post("/presence")
async def presence(request: Request, db: Session = Depends(get_db)):
    data = await request.json()
    client_id = str(data.get("client_id") or "")[:80]
    if not client_id: return {"ok":False}
    now = datetime.utcnow(); day = str(data.get("day_key") or now.date().isoformat())[:10]
    row = db.query(VisitorSession).filter(VisitorSession.client_id==client_id, VisitorSession.day_key==day).first()
    if not row:
        row=VisitorSession(client_id=client_id, day_key=day); db.add(row)
    forwarded=request.headers.get("x-forwarded-for","").split(",")[0].strip()
    row.ip_address=forwarded or (request.client.host if request.client else "")
    row.user_agent=request.headers.get("user-agent","")[:2000]
    row.device_name=str(data.get("device_name") or "")[:120]
    row.current_url=str(data.get("url") or "")[:3000]
    row.referrer=str(data.get("referrer") or "")[:3000]
    row.is_visible=bool(data.get("visible",True))
    row.active_seconds = int(row.active_seconds or 0) + max(0,min(int(data.get("active_delta") or 0),60))
    row.background_seconds = int(row.background_seconds or 0) + max(0,min(int(data.get("background_delta") or 0),60))
    row.last_seen=now; db.commit()
    return {"ok":True}

@router.post("/click")
async def click_track(request: Request, db: Session = Depends(get_db)):
    data=await request.json(); cid=str(data.get("client_id") or "")[:80]
    if not cid:return {"ok":False}
    day=str(data.get("day_key") or datetime.utcnow().date().isoformat())[:10]
    db.add(ClickEvent(client_id=cid,day_key=day,page_url=str(data.get("page_url") or "")[:3000],target_url=str(data.get("target_url") or "")[:3000],target_text=str(data.get("target_text") or "")[:1000]))
    row=db.query(VisitorSession).filter(VisitorSession.client_id==cid,VisitorSession.day_key==day).first()
    if row: row.clicks = int(row.clicks or 0) + 1
    db.commit(); return {"ok":True}

@router.get("/admin/live", dependencies=[Depends(require_admin)])
def admin_live(db: Session = Depends(get_db)):
    now=datetime.utcnow(); cutoff=now-timedelta(seconds=75); recent=now-timedelta(hours=36)
    rows=db.query(VisitorSession).filter(VisitorSession.last_seen>=recent).order_by(desc(VisitorSession.last_seen)).all()
    return [{"client_id":r.client_id,"device_name":r.device_name,"ip":r.ip_address,"user_agent":r.user_agent,"url":r.current_url,"visible":r.is_visible,"online":r.last_seen>=cutoff,"active_seconds":int(r.active_seconds or 0),"background_seconds":int(r.background_seconds or 0),"clicks":int(r.clicks or 0),"last_seen":r.last_seen.isoformat()} for r in rows]

@router.get("/admin/clicks", dependencies=[Depends(require_admin)])
def admin_clicks(client_id: str="", db: Session=Depends(get_db)):
    q=db.query(ClickEvent)
    if client_id:q=q.filter(ClickEvent.client_id==client_id)
    rows=q.order_by(desc(ClickEvent.created_at)).limit(300).all()
    return [{"client_id":r.client_id,"page_url":r.page_url,"target_url":r.target_url,"target_text":r.target_text,"created_at":r.created_at.isoformat()} for r in rows]

@router.get("/admin/export-news", dependencies=[Depends(require_admin)])
def export_news(date_from: str="", date_to: str="", db: Session=Depends(get_db)):
    q=db.query(NewsItem)
    try:
        if date_from:q=q.filter(NewsItem.created_at>=datetime.fromisoformat(date_from))
        if date_to:q=q.filter(NewsItem.created_at<datetime.fromisoformat(date_to)+timedelta(days=1))
    except ValueError: pass
    rows=q.order_by(NewsItem.created_at).all(); buf=io.StringIO(); w=csv.writer(buf)
    w.writerow(["id","created_at","published_at","source","type","original_title","persian_title","persian_summary","url","relevance_score","sentiment","is_relevant"])
    for r in rows:w.writerow([r.id,r.created_at.isoformat(),r.published_at.isoformat() if r.published_at else "",r.source_name,r.source_type,r.original_title,r.translated_title or "",r.translated_summary or "",r.url,r.relevance_score,r.sentiment or "",r.is_relevant])
    data=buf.getvalue().encode("utf-8-sig")
    return StreamingResponse(iter([data]),media_type="text/csv; charset=utf-8",headers={"Content-Disposition":f'attachment; filename="news_{date_from or "all"}_{date_to or "all"}.csv"'})
