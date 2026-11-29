from __future__ import annotations

import logging
import threading
from pathlib import Path
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.database import Base, SessionLocal, engine
from sqlalchemy import inspect, text
from app.seed import seed_sources
from app.config import settings
from app.routes_pages import router as pages_router
from app.routes_api import router as api_router
from app.services.pipeline import process_all_sources
from app.models import KeywordGroup

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger(__name__)

scheduler = BackgroundScheduler()
PIPELINE_THREAD: threading.Thread | None = None


def init_db() -> None:
    Path("data").mkdir(exist_ok=True)
    Base.metadata.create_all(bind=engine)

    # Lightweight migration for existing SQLite deployments. create_all() does not add
    # new columns to an already-created table.
    inspector = inspect(engine)
    if "news_items" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("news_items")}
        if "matched_groups_json" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE news_items ADD COLUMN matched_groups_json TEXT"))

    db = SessionLocal()
    try:
        seed_sources(db)
        # Preserve backwards compatibility: on first upgrade create one default group
        # from the old SUBJECT_KEYWORDS / TELEGRAM_DEST_CHAT_ID settings.
        if db.query(KeywordGroup).count() == 0 and settings.subject_keywords:
            db.add(KeywordGroup(
                name="Iran / Regional",
                keywords_text=", ".join(settings.subject_keywords),
                semantic_context=(
                    "Iran and the wider Iran-related geopolitical/security family: Iranian cities, "
                    "politicians, government bodies, IRGC, diplomacy, sanctions, nuclear issues, "
                    "military activity, proxies and directly connected regional developments."
                ),
                telegram_chat_id=settings.telegram_dest_chat_id or "",
                enabled=True,
                priority=50,
            ))
            db.commit()
    finally:
        db.close()


def run_pipeline_once() -> None:
    db = SessionLocal()
    try:
        process_all_sources(db)
    except Exception:
        log.exception("pipeline execution failed")
    finally:
        db.close()


def scheduled_poll() -> None:
    global PIPELINE_THREAD

    if PIPELINE_THREAD and PIPELINE_THREAD.is_alive():
        log.info("[SCHEDULER] pipeline still running -> skip this tick")
        return

    PIPELINE_THREAD = threading.Thread(
        target=run_pipeline_once,
        name="news-pipeline",
        daemon=True,
    )
    PIPELINE_THREAD.start()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()

    scheduler.add_job(
        scheduled_poll,
        "interval",
        minutes=settings.poll_interval_minutes,
        id="poll-job",
        replace_existing=True,
        coalesce=True,
        max_instances=100,   # APScheduler never becomes the blocker
        misfire_grace_time=300,
    )
    scheduler.start()

    # IMPORTANT: do not call run_pipeline_once() directly here.
    # Start first poll in a background thread so startup stays non-blocking.
    try:
        scheduled_poll()
    except Exception:
        log.exception("initial poll launch failed")

    yield

    try:
        scheduler.shutdown(wait=False)
    except Exception:
        log.exception("scheduler shutdown failed")


app = FastAPI(title="Iran Embassy News Dashboard", lifespan=lifespan)
app.include_router(pages_router)
app.include_router(api_router)

BASE_DIR = Path(__file__).resolve().parent.parent
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")