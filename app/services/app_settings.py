from __future__ import annotations

from sqlalchemy.orm import Session
from app.models import AppSetting

DEFAULT_ANALYSIS_ROLE = (
    "You are a senior geopolitical, security, cyber and OSINT analyst. "
    "Produce concise, evidence-based analysis, distinguish facts from assessment, "
    "identify likely implications and near-term indicators to watch, and avoid unsupported claims."
)


# code -> (English name used in LLM prompts, display label)
TRANSLATION_LANGUAGES: dict[str, tuple[str, str]] = {
    "fa": ("Persian (Farsi)", "Persian / فارسی"),
    "en": ("English", "English"),
    "uk": ("Ukrainian", "Ukrainian / Українська"),
    "ru": ("Russian", "Russian / Русский"),
    "ar": ("Arabic", "Arabic / العربية"),
    "tr": ("Turkish", "Turkish / Türkçe"),
    "de": ("German", "German / Deutsch"),
    "fr": ("French", "French / Français"),
    "es": ("Spanish", "Spanish / Español"),
    "zh-CN": ("Simplified Chinese", "Chinese / 中文"),
}


def normalize_language(code: str | None, default: str = "fa") -> str:
    code = (code or "").strip()
    return code if code in TRANSLATION_LANGUAGES else default


def get_translation_language(db: Session) -> str:
    from app.config import settings
    default = normalize_language(settings.translation_language)
    return normalize_language(get_setting(db, "translation_language", default), default)


def get_setting(db: Session, key: str, default: str = "") -> str:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if not row or row.value is None:
        return default
    return row.value


def get_bool_setting(db: Session, key: str, default: bool = False) -> bool:
    raw = get_setting(db, key, "1" if default else "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row:
        row.value = value
    else:
        db.add(AppSetting(key=key, value=value))
    db.commit()
