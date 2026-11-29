
from fastapi import APIRouter
from app.services import fetch_news
from app.services.pipeline import process_all_sources

router = APIRouter()

@router.get("/")
def root():
    return {"status":"ok"}

@router.get("/api/news")
def news():
    return fetch_news()
