# News Monitoring Dashboard

A real-time, one-page news monitoring dashboard. It collects news from RSS feeds and Telegram channels, filters items by topic using keyword matching plus LLM-based semantic relevance, translates relevant items into a **language you choose**, and auto-posts them to Telegram channels. It also shows AI analysis ("AI Outlook"), FX rates and fuel prices.

Built with **FastAPI**, **SQLite** and **Jinja2**. LLM work runs locally through **Ollama** by default, with optional **OpenAI** support.

## Features
- One-page large-screen dashboard with internally auto-scrolling sections
- News ingestion from RSS feeds and (optionally) Telegram channels via Telethon
- Keyword families: separate topics, each with its own keywords, semantic context and Telegram destination
- Semantic relevance filtering (`keywords`, `ollama` or `hybrid`)
- Translation into a selectable target language (Persian, English, Ukrainian, Russian, Arabic, Turkish, German, French, Spanish, Chinese)
- Auto-posting of relevant items to Telegram via the Bot API, with an optional AI-generated summary
- AI Outlook analysis with an editable analyst role
- Admin panel for sources, keyword groups, AI settings, live visitors and CSV export
- USD/UAH and EUR/UAH rates from NBU, plus UPG A-95 fuel price
- Docker support

## Requirements
- Python 3.11+
- [Ollama](https://ollama.com) (needed for the default `ollama` relevance, translation and analysis providers)
- Optional: an OpenAI API key, a Telegram bot token, and Telegram API credentials (for reading channels)

## Quick start

### 1. Start Ollama
With the default settings, the app calls a local Ollama server for relevance checks, translation and analysis, so **Ollama must be running before you start the app**:

```bash
ollama pull translategemma:12b   # or the model set in OLLAMA_MODEL
ollama serve                     # serves the API on http://localhost:11434
```

> On Windows/macOS the Ollama desktop app starts the server automatically. If you see `address already in use`, it is already running.
> If Ollama is not running, relevance falls back to plain keyword matching and translations show "Translation unavailable".

### 2. Configure
```bash
cp .env.example .env
```
Then edit `.env`:
- `TELEGRAM_BOT_TOKEN` and `TELEGRAM_DEST_CHAT_ID`: for posting to Telegram
- `TG_API_ID` and `TG_API_HASH` (optional): for reading Telegram channels (get them at <https://my.telegram.org>)
- `OPENAI_API_KEY` (optional): only needed if you use an `openai` provider
- `ADMIN_USERNAME` and `ADMIN_PASSWORD`: protect `/admin` and the write API endpoints
- `TRANSLATION_LANGUAGE`: default target language (`fa`, `en`, `uk`, `ru`, `ar`, `tr`, `de`, `fr`, `es`, `zh-CN`)

### 3. Run
- Linux/macOS: `chmod +x run.sh && ./run.sh`
- Windows: `start.bat`
- Docker: `docker compose up --build`

> **Docker note:** inside the container, `localhost` is the container itself. Set `OLLAMA_URL=http://host.docker.internal:11434` in `.env` to reach Ollama running on the host.

## URLs
- Dashboard: `http://localhost:8888/`
- Admin: `http://localhost:8888/admin`
- API docs: `http://localhost:8888/docs`

## Choosing the translation language
Open **Admin → AI & Telegram Output** and choose a **Translation language**. This sets the language for:
- translated news titles and summaries
- Telegram posts, including their labels (Source, Topic, and so on)
- the optional AI Telegram summary

The admin setting overrides `TRANSLATION_LANGUAGE` from `.env`. It applies to news fetched after you save it; items already stored keep their existing translation.

## Notes
- The app still runs without OpenAI or Telegram credentials and uses fallbacks.
- On first use of Telegram channel reading, Telethon asks for an interactive login and creates a `*.session` file. **Never commit that file**: it grants access to the Telegram account.
- If `ADMIN_USERNAME` and `ADMIN_PASSWORD` are set, `/admin` and mutating `/api/*` endpoints are protected with HTTP Basic auth.

## Cost-optimized relevance → translation flow

The app checks relevance locally first and only translates relevant items.

### How it works
1. RSS/Telegram items are fetched.
2. The local relevance filter runs first (`keywords`, `ollama` or `hybrid`).
3. Only relevant items are translated into the selected language.
4. Only relevant translated items are posted to Telegram.

### Providers
| Setting | Values |
|---|---|
| `RELEVANCE_PROVIDER` | `keywords`, `ollama`, `hybrid` |
| `TRANSLATION_PROVIDER` | `ollama`, `openai` (needs `ENABLE_OPENAI_TRANSLATION=true`), `google` |
| `LLM_PROVIDER` | `ollama`, `openai` |

### Ollama model
The recommended model is `translategemma:12b`, which gives good translation quality. Pull it and point `.env` at it:

```bash
ollama pull translategemma:12b
```

```env
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=translategemma:12b
```

### Security note
Do not commit your real `.env` with API keys or Telegram secrets. Use `.env.example` as the template.
