from __future__ import annotations

import json
import logging
import hashlib
import re
from typing import Any, Dict, Optional

import httpx

from app.config import settings

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

try:
    from deep_translator import GoogleTranslator
except ImportError:
    GoogleTranslator = None


log = logging.getLogger("openai_service")

client = None
if OpenAI and settings.openai_api_key:
    client = OpenAI(api_key=settings.openai_api_key)

OLLAMA_URL = settings.ollama_url.rstrip("/")
OLLAMA_MODEL = settings.ollama_model

_translation_cache: Dict[str, str] = {}
_relevance_cache: Dict[str, Dict[str, Any]] = {}

NEGATIVE_TERMS = ["attack", "strike", "war", "kill", "sanction", "تحریم", "حمله", "جنگ", "удар", "війна"]
POSITIVE_TERMS = ["agreement", "deal", "cooperation", "support", "توافق", "همکاری", "домовлен", "співпрац"]


def _cache_key(prefix: str, text: str) -> str:
    return hashlib.sha256(f"{prefix}:{text}".encode("utf-8")).hexdigest()


def _truncate(text: str, limit: int) -> str:
    return (text or "")[:limit].strip()


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _safe_json_load(raw: str) -> dict:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        pass
    if "{" in raw and "}" in raw:
        try:
            start = raw.index("{")
            end = raw.rindex("}") + 1
            return json.loads(raw[start:end])
        except Exception:
            pass
    log.warning("Failed to parse JSON from model response")
    return {}


def _ollama_generate(prompt: str, system: str = "") -> str:
    try:
        full_prompt = f"{system}\n\n{prompt}" if system else prompt
        resp = httpx.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": OLLAMA_MODEL, "prompt": full_prompt, "stream": False},
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json().get("response", "").strip()
    except Exception as e:
        log.warning("Ollama failed: %s", e)
        return ""


def _normalize_groups(groups: list[dict] | None) -> list[dict]:
    clean = []
    for group in groups or []:
        keywords = [str(k).strip() for k in (group.get("keywords") or []) if str(k).strip()]
        if not keywords:
            continue
        clean.append({
            "id": int(group.get("id", 0)),
            "name": str(group.get("name", "Group")),
            "keywords": keywords,
            "semantic_context": str(group.get("semantic_context") or "").strip(),
        })
    return clean


def _keyword_relevance(title: str, summary: str, content: str, groups: list[dict]) -> Dict[str, Any]:
    title_norm = title.lower()
    body_norm = f"{summary} {content}".lower()
    matched_groups = []
    all_hits = []
    best_score = 0.0

    for group in groups:
        keywords = [k.lower() for k in group.get("keywords", []) if k]
        title_hits = [kw for kw in keywords if kw in title_norm]
        body_hits = [kw for kw in keywords if kw in body_norm]
        hits = list(dict.fromkeys(title_hits + body_hits))
        if not hits:
            continue

        score = 0.0
        if title_hits:
            score += min(0.72, 0.36 * len(set(title_hits)))
        if body_hits:
            score += min(0.35, 0.13 * len(set(body_hits)))
        score = min(1.0, score)
        strong = bool(title_hits) or len(set(hits)) >= 2
        best_score = max(best_score, score if strong else min(score, 0.34))
        all_hits.extend(hits)
        if strong:
            matched_groups.append({
                "id": group["id"], "name": group["name"],
                "score": round(score, 3), "matched_subjects": hits[:8],
                "reason": "Direct configured keyword match",
            })

    return {
        "is_relevant": bool(matched_groups),
        "relevance_score": round(best_score, 3),
        "keywords": list(dict.fromkeys(all_hits))[:12],
        "matched_groups": matched_groups,
        "method": "keywords",
        "needs_llm": not bool(matched_groups),
    }


def _ollama_relevance(title: str, summary: str, content: str, groups: list[dict]) -> Dict[str, Any]:
    text = _truncate(_normalize_whitespace(f"TITLE: {title}\nSUMMARY: {summary}\nCONTENT: {content}"), settings.max_relevance_chars)
    group_payload = json.dumps(groups, ensure_ascii=False)
    prompt = f"""
Classify this multilingual news item against the configured tracking groups below.

TRACKING GROUPS:
{group_payload}

IMPORTANT SEMANTIC-FAMILY RULES:
- Do NOT require literal keyword matches.
- Treat every keyword as a SUBJECT FAMILY / concept seed.
- Example: if a group contains "Iran", include clearly Iran-related cities (Tehran, Isfahan, Mashhad, etc.),
  Iranian politicians and officials, Iranian state institutions, IRGC, Iranian demonyms/adjectives,
  well-known Iran-specific organizations and events, even if the exact word "Iran" is absent.
- Likewise, a "Ukraine" group should include Ukrainian cities/oblasts, Ukrainian politicians and officials,
  armed forces/state institutions, Ukrainian demonyms/adjectives, and developments clearly about Ukraine.
- Apply the same entity-family expansion to ANY future country, organization, politician, conflict, industry,
  technology or subject configured by the administrator.
- Use semantic_context as an additional description of what belongs to each group.
- A story may match more than one group.
- Do not match a group merely because of a weak or incidental mention.

Return ONLY valid JSON in this structure:
{{
  "matched_groups": [
    {{"id": 1, "name": "...", "score": 0.0, "matched_subjects": ["..."], "reason": "short reason"}}
  ],
  "relevance_score": 0.0
}}

NEWS:
{text}
"""
    raw = _ollama_generate(prompt, "You are a strict multilingual semantic news classifier. Return JSON only.")
    data = _safe_json_load(raw)
    valid_ids = {g["id"] for g in groups}
    matched_groups = []
    keywords = []
    for m in data.get("matched_groups", []) if isinstance(data.get("matched_groups"), list) else []:
        try:
            gid = int(m.get("id"))
            score = float(m.get("score", 0.0))
        except Exception:
            continue
        if gid not in valid_ids or score < settings.local_relevance_score_threshold:
            continue
        subjects = m.get("matched_subjects") if isinstance(m.get("matched_subjects"), list) else []
        keywords.extend(subjects)
        matched_groups.append({
            "id": gid,
            "name": str(m.get("name") or next((g["name"] for g in groups if g["id"] == gid), gid)),
            "score": score,
            "matched_subjects": subjects[:8],
            "reason": str(m.get("reason") or "Semantic family match"),
        })
    try:
        score = float(data.get("relevance_score", max([x["score"] for x in matched_groups], default=0.0)))
    except Exception:
        score = max([x["score"] for x in matched_groups], default=0.0)
    return {
        "is_relevant": bool(matched_groups),
        "relevance_score": score,
        "keywords": list(dict.fromkeys([str(x) for x in keywords]))[:12],
        "matched_groups": matched_groups,
        "reason": "; ".join(x["reason"] for x in matched_groups[:3]),
        "method": "ollama",
        "needs_llm": False,
    }


def local_relevance_check(title: str, summary: str, content: str, groups: list[dict] | None = None) -> Dict[str, Any]:
    title = _normalize_whitespace(title)
    summary = _normalize_whitespace(summary)
    content = _normalize_whitespace(content)
    groups = _normalize_groups(groups)
    if not groups:
        groups = [{"id": 0, "name": "Default", "keywords": list(settings.subject_keywords), "semantic_context": ""}]

    text = f"{title}\n{summary}\n{content}".strip()
    if not text:
        return {"is_relevant": False, "relevance_score": 0.0, "keywords": [], "matched_groups": [], "method": "empty", "needs_llm": False}

    text = _truncate(text, settings.max_relevance_chars)
    config_key = json.dumps(groups, sort_keys=True, ensure_ascii=False)
    cache_key = _cache_key("relevance", config_key + "\n" + text)
    if cache_key in _relevance_cache:
        return _relevance_cache[cache_key]

    keyword_result = _keyword_relevance(title, summary, content, groups)
    provider = settings.relevance_provider.lower()

    if provider == "keywords":
        result = keyword_result
    elif provider == "ollama":
        # Semantic mode asks the LLM so entity families (cities, politicians, institutions, etc.) work,
        # but exact configured matches remain a safe fallback if the model is unavailable or misses one.
        ollama_result = _ollama_relevance(title, summary, content, groups)
        by_id = {m["id"]: m for m in keyword_result.get("matched_groups", [])}
        for m in ollama_result.get("matched_groups", []):
            existing = by_id.get(m["id"])
            if not existing or float(m.get("score", 0)) > float(existing.get("score", 0)):
                by_id[m["id"]] = m
        result = {
            "is_relevant": bool(by_id),
            "relevance_score": max(float(keyword_result.get("relevance_score", 0.0)), float(ollama_result.get("relevance_score", 0.0))),
            "keywords": list(dict.fromkeys(keyword_result.get("keywords", []) + ollama_result.get("keywords", [])))[:12],
            "matched_groups": list(by_id.values()),
            "reason": ollama_result.get("reason", ""),
            "method": "ollama+keyword-fallback",
            "needs_llm": False,
        }
    else:
        ollama_result = _ollama_relevance(title, summary, content, groups)
        by_id = {m["id"]: m for m in keyword_result.get("matched_groups", [])}
        for m in ollama_result.get("matched_groups", []):
            existing = by_id.get(m["id"])
            if not existing or float(m.get("score", 0)) > float(existing.get("score", 0)):
                by_id[m["id"]] = m
        result = {
            "is_relevant": bool(by_id),
            "relevance_score": max(float(keyword_result.get("relevance_score", 0.0)), float(ollama_result.get("relevance_score", 0.0))),
            "keywords": list(dict.fromkeys(keyword_result.get("keywords", []) + ollama_result.get("keywords", [])))[:12],
            "matched_groups": list(by_id.values()),
            "reason": ollama_result.get("reason", ""),
            "method": "hybrid",
            "needs_llm": False,
        }

    _relevance_cache[cache_key] = result
    return result

def _language_name(lang: str) -> str:
    from app.services.app_settings import TRANSLATION_LANGUAGES, normalize_language
    return TRANSLATION_LANGUAGES[normalize_language(lang)][0]


def translate_text(text: str, target_language: str | None = None) -> str:
    text = _normalize_whitespace(text)
    if not text:
        return ""

    from app.services.app_settings import normalize_language
    lang = normalize_language(target_language or settings.translation_language)
    lang_name = _language_name(lang)

    text = _truncate(text, settings.max_translation_chars)
    key = _cache_key(f"translate:{settings.translation_provider}:{lang}", text)
    if key in _translation_cache:
        return _translation_cache[key]

    provider = settings.translation_provider.lower()

    if provider == "ollama":
        result = _ollama_generate(
            text,
            f"Translate to {lang_name}. Output ONLY the translation. Use natural, fluent {lang_name}.",
        )
        if result:
            _translation_cache[key] = result
            return result

    if provider == "openai" and settings.enable_openai_translation and client:
        try:
            resp = client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {"role": "system", "content": f"Translate to {lang_name}. Output only the translation in natural {lang_name}. No explanation."},
                    {"role": "user", "content": text},
                ],
            )
            result = (resp.choices[0].message.content or "").strip()
            if result:
                _translation_cache[key] = result
                return result
        except Exception as e:
            log.warning("OpenAI translation failed: %s", e)

    if provider in {"google", "openai"} and GoogleTranslator:
        try:
            result = GoogleTranslator(source="auto", target=lang).translate(text)
            if result:
                _translation_cache[key] = result
                return result
        except Exception as e:
            log.warning("GoogleTranslator failed: %s", e)

    # Don't cache failures, so the next run can retry once the provider is back.
    return "ترجمه در دسترس نیست" if lang == "fa" else "Translation unavailable"


def enrich_news_item(
    title: str,
    summary: str,
    content: str,
    language_hint: Optional[str] = None,
    keyword_groups: list[dict] | None = None,
    target_language: str | None = None,
) -> Dict[str, Any]:
    title = _normalize_whitespace(title)
    summary = _normalize_whitespace(summary)
    content = _normalize_whitespace(content)

    relevance = local_relevance_check(title, summary, content, keyword_groups) if settings.enable_local_relevance_filter else {
        "is_relevant": True,
        "relevance_score": 1.0,
        "keywords": [],
        "method": "disabled",
        "reason": "",
    }

    is_relevant = bool(relevance.get("is_relevant", False))
    translated_title = None
    translated_summary = None

    if is_relevant or not settings.translate_only_relevant:
        translated_title = translate_text(title, target_language)
        summary_source = summary or content[: settings.max_summary_chars_for_translation]
        translated_summary = translate_text(_truncate(summary_source, settings.max_summary_chars_for_translation), target_language)

    sentiment = "neutral"
    lowered = f"{title} {summary} {content}".lower()
    if any(word in lowered for word in NEGATIVE_TERMS):
        sentiment = "negative"
    elif any(word in lowered for word in POSITIVE_TERMS):
        sentiment = "positive"

    return {
        "is_relevant": is_relevant,
        "relevance_score": float(relevance.get("relevance_score", 0.0)),
        "original_language": language_hint or "unknown",
        "translated_title": translated_title,
        "translated_summary": translated_summary,
        "sentiment": sentiment,
        "keywords": relevance.get("keywords", []),
        "matched_groups": relevance.get("matched_groups", []),
        "filter_method": relevance.get("method", "unknown"),
        "filter_reason": relevance.get("reason", ""),
    }



def generate_news_summary(title: str, content: str, translated_title: str = "", target_language: str | None = None) -> str:
    """Create a concise Telegram summary, in the configured language, from the actual article body."""
    source = _truncate(_normalize_whitespace(content), 5000)
    if not source:
        return ""
    lang_name = _language_name(target_language or settings.translation_language)
    prompt = f"""
Write a concise {lang_name} news summary for Telegram in 2-4 sentences.
Preserve important names, places, numbers and claims. Do not invent facts or add analysis.

TITLE: {title}
TRANSLATED TITLE (if available): {translated_title}
CONTENT: {source}
"""
    if settings.llm_provider == "ollama":
        result = _ollama_generate(prompt, f"Output only the {lang_name} summary, no heading and no markdown.")
        if result:
            return result[:1800].strip()
    if client:
        try:
            resp = client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {"role": "system", "content": f"Write only a concise factual {lang_name} news summary. No markdown."},
                    {"role": "user", "content": prompt},
                ],
            )
            return (resp.choices[0].message.content or "")[:1800].strip()
        except Exception as e:
            log.warning("OpenAI Telegram summary failed: %s", e)
    return ""


def generate_analysis(items: list[dict], analyst_role: str = "") -> tuple[str, str]:
    if not items:
        return (
            "مورد مرتبط تازه‌ای برای تحلیل در این بازه پیدا نشد.",
            "No fresh tracked items were available for this analysis window.",
        )

    condensed = []
    for item in items[:25]:
        condensed.append(
            f"- {item.get('source_name')}: {item.get('original_title')} | "
            f"{item.get('translated_summary') or item.get('original_summary') or ''}"
        )
    joined = "\n".join(condensed)
    role = analyst_role.strip() or (
        "You are a senior geopolitical, security, cyber and OSINT analyst. "
        "Distinguish reported facts from assessment, explain implications, and identify indicators to watch."
    )
    prompt = f"""
ROLE / ANALYST INSTRUCTIONS:
{role}

Using only the supplied news items, produce a useful AI Outlook rather than a generic recap.
Include: 1) what changed, 2) why it matters, 3) likely implications/scenarios, 4) 3-5 concrete indicators to watch next.
Be concise but substantive. Do not invent facts. If evidence is insufficient, say so.
Return strict JSON:
{{
  "fa": "Persian analysis",
  "en": "English analysis"
}}

ITEMS:
{joined}
"""

    if settings.llm_provider == "ollama":
        try:
            raw = _ollama_generate(prompt, "Return ONLY valid JSON. No explanation. No markdown.")
            data = _safe_json_load(raw)
            if data.get("fa") and data.get("en"):
                return str(data["fa"]), str(data["en"])
        except Exception as e:
            log.warning("Ollama analysis fallback used: %s", e)

    if settings.enable_openai_analysis and client:
        try:
            resp = client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {"role": "system", "content": role + " Return ONLY valid JSON."},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
            )
            data = json.loads(resp.choices[0].message.content)
            if data.get("fa") and data.get("en"):
                return str(data["fa"]), str(data["en"])
        except Exception as e:
            log.warning("OpenAI analysis fallback used: %s", e)

    return (
        "مدل هوش مصنوعی در این نوبت تحلیل معتبر برنگرداند. تنظیمات Role و اتصال مدل را در پنل مدیریت بررسی کنید.",
        "The AI model did not return a valid analysis on this run. Check the configured role and model connection in Admin.",
    )
