# Iran Embassy News Dashboard

Production-style one-page dashboard for monitoring Iran-related news from Ukrainian and English-language sources, translating them to Persian, publishing new relevant items to Telegram, and showing AI analysis, FX rates, and A-95 fuel price.

## Features
- One-page large-screen dashboard, no page scrolling
- Internal auto-scroll for each section
- RSS news ingestion
- Optional Telegram channel ingestion via Telethon
- Persian translation and analysis via OpenAI API
- Telegram posting via Bot API
- Admin panel to add/remove/toggle sources
- USD/UAH and EUR/UAH from NBU
- UPG A-95 best-effort scraper
- SQLite default database
- Docker support

## Quick start
1. Copy `.env.example` to `.env`
2. Fill `OPENAI_API_KEY`
3. Fill `TELEGRAM_BOT_TOKEN` and `TELEGRAM_DEST_CHAT_ID`
4. Optional for reading Telegram channels:
   - `TG_API_ID`
   - `TG_API_HASH`
5. Run:
   - Linux: `chmod +x run.sh && ./run.sh`
   - Windows: `start.bat`
   - Docker: `docker compose up --build`

## URLs
- Dashboard: `http://localhost:8088/`
- Admin: `http://localhost:8088/admin`
- Docs: `http://localhost:8088/docs`

## Notes
- The app will still run without OpenAI or Telegram credentials, using fallbacks.
- For external Telegram reading, Telethon may prompt for interactive login on first use.
- If `ADMIN_USERNAME` and `ADMIN_PASSWORD` are set, `/admin` and mutating `/api/*` endpoints are protected with HTTP Basic auth.


## Cost-optimized relevance → translation flow

This version first checks relevance locally and only translates relevant items.

### How it works
1. RSS/Telegram items are fetched.
2. Local relevance filter runs first (`keywords`, `ollama`, or `hybrid`).
3. Only relevant items are translated to Persian.
4. Only relevant translated items are posted to Telegram.

### Recommended settings
- `RELEVANCE_PROVIDER=hybrid`
- `TRANSLATION_PROVIDER=openai`
- `TRANSLATE_ONLY_RELEVANT=true`
- `SUBJECT_KEYWORDS=...your tracked subjects...`

### Ollama setup
Run Ollama locally and pull a small model, for example:

```bash
ollama pull mistral:7b
```

Then set in `.env`:

```env
RELEVANCE_PROVIDER=hybrid
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=mistral:7b
TRANSLATION_PROVIDER=openai
```

### Security note
Do not commit your real `.env` with API keys or Telegram secrets.
Use `.env.example` as the template.

## v3 routing / AI / dashboard changes

- Admin now supports multiple **Keyword Families**, each with its own keywords, semantic context, priority, enabled state, and Telegram destination.
- Relevance classification treats keywords as semantic subject families. For example, a country group can match its cities, politicians, institutions and demonyms even when the literal country name is absent.
- One news item may match several groups and is posted once to each matching Telegram destination.
- **AI Telegram Summary** is optional in Admin. When enabled, Telegram receives a concise Persian summary generated from the article content; when disabled, the previous translated title/summary format is used.
- **AI Outlook Role** is editable in Admin and is injected into every generated analysis.
- Featured image/headline/translation/summary rotate as one synchronized slide.
- Market Snapshot displays NBU reference rates plus cash-market buy/sell rates and refreshes automatically.
- UPG A-95 uses the UPG page first and a public station mirror as fallback.

### Upgrade notes
Existing SQLite databases are upgraded automatically at startup for the new `matched_groups_json` field. New tables are created with SQLAlchemy `create_all()`. If no keyword group exists after upgrade, the app creates an initial `Iran / Regional` group from the old `SUBJECT_KEYWORDS` and `TELEGRAM_DEST_CHAT_ID` values so the previous configuration is retained.

After upgrading, open `/admin` and configure groups such as:

- **Ukraine** → `@newslistua` → keywords like `Ukraine, Ukrainian, Ukraine war, Zelenskyy`
- **Iran** → `@newslistir` → keywords like `Iran, Iranian, IRGC, Khamenei`

For best semantic-family matching, use `RELEVANCE_PROVIDER=ollama` or `RELEVANCE_PROVIDER=hybrid`. `keywords` mode only performs literal configured-keyword matching.

## v4 additions
- Admin live visibility: online heartbeat, browser/device ID, IP, current page, active-tab time, background-tab time and clicked links.
- Optional Google Analytics: set a `G-...` Measurement ID in Admin > AI & Telegram Output.
- Kyiv weather in Persian via Open-Meteo.
- Ukraine siren/alert map via the public Tryvoha.online JSON API (no registration/API token required). Alert border is Kyiv-centric: green normally, yellow when an alert/warning is present, red for a red Kyiv alert.
- Optional structured Kyiv/Ukraine threat-count feed. The app deliberately does not invent drone/missile counts. Configure a reliable JSON URL returning e.g. `{ "source":"...", "updated_at":"...", "kyiv":{"drones":2,"cruise_missiles":0}, "ukraine":{"drones":12} }`.
- Latest Relevant News can still auto-scroll, but pauses under the mouse and can be scrolled manually with the wheel. AI Outlook is independently scrollable.
- Admin date/date-range CSV export for all news.

Privacy note: live visibility records IP address, user agent, page URL, visibility time and link-click metadata in the local database. Use it only where your users have been appropriately informed and where applicable law/policy permits it.


## v4.3 fixes
- Air-raid panel no longer calls Tryvoha/Alerts.in.ua APIs. It embeds the official Ukraine Alarm live map (`map.ukrainealarm.com/onlymap`) directly, so no token is required.
- Live visibility uses a simple same-origin GET heartbeat every 8 seconds, which is more reliable behind reverse proxies/WAFs than JSON beacon-only tracking. Admin polling remains every 10 seconds.
- Google Analytics 4 has an explicit admin setting/status. Enter a `G-...` Measurement ID and save; the public dashboard loads gtag automatically.

### v4.4 fixes
- Live presence tracker now exposes browser console diagnostics, uses a stable browser ID, sends a same-origin heartbeat every 10 seconds, and records the browser's local day.
- Google Analytics setting accepts both GA4 `G-...` and legacy `UA-...` IDs. `UA-16791232-4` is preloaded as the default when no saved setting exists. Note: Google Universal Analytics stopped processing new standard-property data in 2023; use a GA4 `G-...` Measurement ID for new analytics data.

### v4.6 Kyiv threat feed
The Kyiv threat box no longer needs an API or token. It reads the public web versions of the official Ukrainian Air Force (`t.me/s/kpszsu`) and Kyiv City Military Administration (`t.me/s/VA_Kyiv`) channels server-side. It reports fresh Kyiv-related threat types and recent official messages. It intentionally does not invent exact drone/missile counts when official posts do not state them.


## v4.7
- Moved Kyiv Threat Feed below AI Outlook.
- Added independent mouse-wheel scrolling to the Kyiv Threat Feed.
- Kyiv operational threat messages are translated to Persian using the configured translation provider and cached.
- Ukraine Air Alerts map remains under Latest Relevant News.


## v4.13 hotfix
- Fixed JavaScript parse error in Kyiv alert catch handler that prevented the entire live-status IIFE from running.
- Restored Kyiv border status polling and weather rendering.
- Weather now refreshes every 5 minutes with cache bypass and visible failure state.
- Frontend cache version bumped to 4.13.


## v4.16 Google Analytics
- Legacy UA-16791232-4 is loaded via analytics.js for compatibility/network diagnostics.
- Current Google Analytics reporting requires a GA4 Web Stream Measurement ID (G-...). Configure it in Admin.
- GA4 sends page_view on dashboard load.
