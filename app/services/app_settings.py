from __future__ import annotations

from sqlalchemy.orm import Session
from app.models import AppSetting

DEFAULT_ANALYSIS_ROLE = (
    "You are a senior geopolitical, security, cyber and OSINT analyst. "
    "Produce concise, evidence-based analysis, distinguish facts from assessment, "
    "identify likely implications and near-term indicators to watch, and avoid unsupported claims."
)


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
