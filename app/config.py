from __future__ import annotations

import json
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "dev"
    host: str = "0.0.0.0"
    port: int = 8888
    database_url: str = "sqlite:///./data/dashboard.db"
    poll_interval_minutes: int = 5

    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"

    telegram_bot_token: str | None = None
    telegram_dest_chat_id: str | None = None
    tg_api_id: int | None = None
    tg_api_hash: str | None = None
    tg_session_name: str = "iran_dashboard_session"

    base_url: str = "http://localhost:8888"
    auto_post_to_telegram: bool = True
    max_rss_items_per_source: int = 10
    max_telegram_items_per_source: int = 12
    analysis_lookback_hours: int = 12
    admin_username: str | None = None
    admin_password: str | None = None

    relevance_provider: str = "ollama"
    translation_provider: str = "ollama"
    # Default target language code (fa, en, uk, ru, ar, tr, de, fr, es, zh-CN); can be changed in /admin
    translation_language: str = "fa"
    llm_provider: str = "ollama"
    enable_analysis: bool = True
    enable_openai_analysis: bool = False
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "translategemma:12b"
    enable_local_relevance_filter: bool = True
    translate_only_relevant: bool = True
    enable_openai_translation: bool = False
    max_translation_chars: int = 900
    max_summary_chars_for_translation: int = 700
    max_relevance_chars: int = 2200
    local_relevance_score_threshold: float = 0.35
    max_concurrent_sources: int = 4
    telegram_fetch_timeout_seconds: int = 90
    subject_keywords: List[str] = [
        "iran", "iranian", "tehran", "irgc", "khamenei", "islamic republic",
        "israel", "gaza", "hezbollah", "hamas", "syria", "iraq", "yemen",
        "missile", "drone", "strike", "attack", "nuclear", "sanction",
        "ایران", "ایرانی", "تهران", "سپاه", "خامنه", "جمهوری اسلامی",
        "اسرائیل", "اسراييل", "غزه", "حمله", "موشک", "پهپاد", "تحریم",
        "Іран", "Тегеран", "Ізраїль", "удар", "ракета", "дрон", "санкц",
        "Иран", "Тегеран", "Израиль", "удар", "ракета", "дрон", "санкц",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",
        enable_decoding=False,
    )

    @field_validator(
        "openai_api_key",
        "telegram_bot_token",
        "telegram_dest_chat_id",
        "tg_api_hash",
        "admin_username",
        "admin_password",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("tg_api_id", mode="before")
    @classmethod
    def parse_optional_int(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return None
            return int(raw)
        return value

    @field_validator("subject_keywords", mode="before")
    @classmethod
    def parse_subject_keywords(cls, value):
        if value is None or value == "":
            return []
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, list):
                    return [str(item).strip() for item in loaded if str(item).strip()]
            except Exception:
                pass
            return [item.strip() for item in raw.split(",") if item.strip()]
        return value


settings = Settings()
