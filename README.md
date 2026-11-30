# 🌾 Vivasayi AI — Voice-First Agricultural Assistant & Farm Dashboard

Vivasayi AI is an accessible, cream-and-forest-green agricultural intelligence dashboard built for farmers in Tamil Nadu and India. After one initial microphone permission tap, every dashboard view, filter, date range, agronomic query, bookkeeping entry, and financial calculation works **100% by voice alone**. The compact selector supports **All Indian Languages** (Gemini auto-detection), **Tamil**, **English**, and **Hindi**; Tanglish remains supported in auto/Tamil mode.

---

## ⚡ 1-Command Zero-Config Startup

- **🏆 Live Railway Cloud Deployment:** [`https://vivasayi-ai-production.up.railway.app`](https://vivasayi-ai-production.up.railway.app) — Gemini Flash NLU, persistent SQLite, 24/7 (sleeps when idle on free plan)
- **GitHub Repository:** [`https://github.com/joeldeva/vivasayi-ai`](https://github.com/joeldeva/vivasayi-ai)

> **Recommended:** Use the Railway URL for demos — it's always accessible, no laptop required.

The entire stack starts cleanly with **no `.env` file, no API keys, and no manual setup**:

```bash
docker compose up --build
```

- **Dashboard UI:** [`http://localhost:5173`](http://localhost:5173)
- **Backend Health & Provider Status:** [`http://localhost:8000/health`](http://localhost:8000/health)
- **Registered Tools Inspection:** [`http://localhost:8000/tools`](http://localhost:8000/tools)
- **Dashboard Snapshot API:** `/api/dashboard` (private; the UI supplies its opaque farmer-session header)

Optional environment variables are documented in [`.env.example`](.env.example). Missing API keys **never** crash the application; affected actions announce `"Key not set"` and `/health` reports it for operators while all independent features continue operating. Provider diagnostics are intentionally hidden from the main farmer interface.

---

## 📊 Honest Feature Availability Status

| Feature / Subsystem | Default (No `.env`, Zero Keys) | Enhanced with Optional Configuration | Fallback / Offline Behavior |
|---|---|---|---|
| **Speech-to-Text (STT)** | **Available** via local `faster-whisper` CPU (auto-discovers cached HuggingFace models first) | **Gemini Flash Audio (`STT_PROVIDER=gemini`)** via `GEMINI_API_KEY`, or **Wispr Flow Cloud STT** via `WISPR_API_KEY` | **Web Speech API** fallback when browser-supported; Mic permission denial is flagged explicitly (never masked as working) |
| **Text-to-Speech (TTS)** | **Available** via Browser `SpeechSynthesis`; scans and reports native Tamil voices (e.g. Microsoft Valluvar / Google தமிழ்) | Native OS Tamil voice pack improves Tamil pronunciation | Transparently displays `"No Native Tamil Voice"` if OS lacks one |
| **Intent & Parameter NLU** | **Available** via deterministic bilingual `SemanticRuleExtractor` | **Google Gemini Flash (`gemini-3-flash-preview`)** primary LLM via `GEMINI_API_KEY`, then **Ollama (`qwen3.5:4b`)** fallback | Deterministic rules execute directly if Gemini/Ollama are unavailable or rate-limited; LLM never computes money or invents facts |
| **Persistent Farm Memory** | **Available** (isolated SQLite files under `/app/data/sessions/` in `vivasayi_data`) | Auto-hydrates farmer location, plots, and acreage within the same opaque browser session | Unset profile fields remain `Not set`; the legacy `/app/data/vivasayi.db` is retained untouched |
| **Voice Expense Bookkeeping** | **Available** (multi-expense extraction, two-step confirmation, undo, category charts) | Persists across container restarts via `vivasayi_data` | 100% offline SQLite ACID transactions + backend arithmetic |
| **Sales & Revenue Tracking** | **Available** (partial payments, buyer balances, farm vs household isolation) | Full payment history via `vivasayi_data` | 100% offline SQLite storage & deterministic balances |
| **Deterministic Profit Engine** | **Available** (crop-wise P&L, margin %, break-even price, cash flow, receivables) | Connects live/snapshot AGMARKNET rates for `[PROJECTION]` proceeds | Clearly flags missing recorded costs (`₹0` never replaced by guesses) |
| **Weather Intelligence** | **Available** via [Open-Meteo](https://open-meteo.com/) (no API key required; 38 TN districts + disambiguation) | Timestamped SQLite cache (`weather_cache`, 30m TTL) | Serves labeled `CACHED (STALE Xm AGO)` or labeled seasonal climate estimate if offline |
| **Mandi Market Prices** | **Attributed Dated Snapshot** (`2026-11-28`, `"Key not set"` banner & speech notice) | **Live AGMARKNET API** (`data.gov.in`) when its published resource is responding and `DATA_GOV_API_KEY` is provided | API timeouts/unavailable resources fall back to a visibly dated snapshot; supports user-placed CSV/JSON snapshots and never fabricates live prices |
| **Crop Advisory RAG (FTS5)** | **Available** (offline SQLite FTS5 BM25 over verified TNAU & Tamil Agri corpora) | Multi-turn voice slot-filling (crop, location, growth stage) | Refuses to guess dosages for unknown symptoms; refers farmer to Kisan Call Centre (`1800-180-1551`) |
| **7-View Voice Dashboard** | **Available** (`Overview`, `Crop Advisory`, `Weather`, `Market`, `Expenses`, `Revenue`, `Profit`) | Auto-navigates view & updates filters/charts per tool result | Real DB & attributed datasets only |
| **Farmer Session Isolation** | **Available** through a cryptographically random browser session ID | HTTP and WebSocket operations use the same isolated database file | Clearing browser storage starts a new farm; full cross-device identity requires future authentication |

---

## 🎙️ Voice Controls & Spoken Commands

### Dashboard Navigation & Filtering (No Clicks Required)
- **Switch Views:** `"Open overview"` / `"முகப்பு பக்கம்"`, `"Open advisory"` / `"பயிர் ஆலோசனை"`, `"Open weather"` / `"வானிலை பக்கம்"`, `"Open market"` / `"சந்தை பக்கம்"`, `"Open expenses"` / `"செலவு பக்கம்"`, `"Open revenue"` / `"விற்பனை பக்கம்"`, `"Open profit"` / `"லாபம் பக்கம்"`.
- **Date Ranges:** `"Last 7 days"` / `"இந்த வாரம்"`, `"Last 30 days"` / `"இந்த மாதம்"`, `"Last 90 days"`, `"All time"` / `"அனைத்து நாட்களும்"`.
- **Filters:** `"Filter by paddy"` / `"நெல் மட்டும் காட்டு"`, `"Show unpaid only"` / `"பாக்கி மட்டும்"`, `"Clear filters"` / `"வடிகட்டி நீக்கு"`.
- **Loop Controls:** `"Repeat"` / `"மீண்டும் சொல்லு"`, `"Continue"` / `"தொடர்"`, `"Change language"` / `"மொழி மாற்று"`, `"Stop"` / `"நிறுத்து"`.

---

## 🛠️ Project Structure

```text
WISPR/
├── backend/
│   ├── app/
│   │   ├── data/agmarknet_tn_snapshot.json  # Attributed dated AGMARKNET dataset
│   │   ├── rag/                             # SQLite FTS5 indexer & TNAU advisory corpus
│   │   ├── tools/                           # 27 validated backend tools & ToolRegistry
│   │   │   ├── calculations.py              # TNAU fertilizer, yield & water math
│   │   │   ├── crop_retrieval.py            # Grounded RAG + agronomy guide
│   │   │   ├── dashboard_nav.py             # 7-view voice router & snapshot aggregator
│   │   │   ├── db_ops.py                    # Atomic expense, sales & household tools
│   │   │   ├── expense_parser.py            # Multi-expense bilingual extractor
│   │   │   ├── farm_memory.py               # Persistent farmer profile & plot CRUD
│   │   │   ├── market_data.py               # data.gov.in + attributed dataset market tool
│   │   │   ├── profit_engine.py             # Deterministic P&L, break-even & cash flow
│   │   │   ├── registry.py                  # Strict Pydantic-backed ToolRegistry
│   │   │   ├── sales_parser.py              # Sales extraction & household scope detector
│   │   │   ├── weather.py                   # Open-Meteo forecasts & farming implications
│   │   │   └── weather_geo.py               # Tamil Nadu gazetteer & disambiguation
│   │   ├── db.py                            # SQLite persistence & migrations
│   │   ├── gemini_service.py                # Google GenAI SDK (Gemini Flash NLU, grounded TTS & Audio STT)
│   │   ├── llm_engine.py                    # Gemini -> Ollama -> SemanticRuleExtractor NLU pipeline
│   │   ├── main.py                          # FastAPI HTTP & WebSocket endpoints
│   │   └── whisper_engine.py                # Local faster-whisper + cache discovery (optional in cloud mode)
│   ├── Dockerfile
│   ├── requirements-cloud.txt               # Lightweight cloud deps (no faster-whisper/numpy; 296MB image)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── AgriculturalCard.jsx         # Rich contextual result cards & tables
│   │   │   ├── DashboardNav.jsx             # 7-view nav & voice filter/date-range bar
│   │   │   ├── DashboardViews.jsx           # Cream & forest-green view panels & charts
│   │   │   ├── LanguageBadge.jsx            # All Indian / தமிழ் / English / हिन्दी selector
│   │   │   ├── StatusIndicator.jsx          # High-visibility listening/thinking/speaking state
│   │   │   ├── Transcript.jsx               # Live STT & response readout
│   │   │   └── VoiceOrb.jsx                 # Single-tap activation & state orb
│   │   ├── hooks/
│   │   │   ├── useAudioRecorder.js          # 16kHz PCM capture & energy VAD + mic error checks
│   │   │   ├── useSpeechSynthesis.js        # Tamil/English TTS + voice scanning
│   │   │   └── useVoiceLoop.js              # Continuous loop, WS sync & fallback handling
│   │   ├── App.jsx
│   │   └── index.css
│   ├── Dockerfile
│   └── nginx.conf
├── scripts/browser_qa.py                    # Chrome DevTools mobile/desktop smoke automation
├── tests/                                   # 59 automated backend/Gemini/NLU/RAG/security/E2E tests
├── ARCHITECTURE.md                          # Detailed architecture & data flow documentation
├── DEMO_SCRIPT.md                           # Step-by-step Tamil/Tanglish/English walkthrough
├── DEPLOYMENT.md                            # Public deployment, cloud profile & ops documentation
├── PROGRESS.md                              # Verification checklist & engineering log
├── AGENTS.md                                # Mandatory compliance rules
├── .env.example
├── compose.cloud.yaml                       # Standalone lightweight cloud profile (no local ML models)
└── docker-compose.yml                       # Canonical one-command local stack
```

---

## 🧪 Running Automated Tests

```bash
# Backend + Gemini + NLU + Tool + RAG + security + Dashboard + E2E suite (59 tests)
python -m unittest discover -s tests -v

# Lightweight cloud Docker profile build & startup (no local Whisper/Ollama required)
docker compose -f compose.cloud.yaml up --build

# Frontend production build verification
cd frontend && npm run build

# With Docker running: mobile UI, all tabs, microphone state, touch targets, JS errors
python scripts/browser_qa.py
```

## 🔐 Session data and legacy-volume compatibility

Vivasayi AI creates one opaque ID in browser `localStorage` and sends it only to same-origin HTTP/WebSocket endpoints. Farmer databases are stored as `/app/data/sessions/<opaque-id>.db` inside `vivasayi_data`; IDs are validated before any path is constructed. Private dashboard, transaction, and interaction reads reject missing or malformed IDs.

The prior single-farm database is **not moved or deleted**. It remains at `/app/data/vivasayi.db`. Before manually assigning legacy records to a browser session, stop the containers, back up the `vivasayi_data` volume, obtain the browser's `vivasayi_farmer_session_v1` value from DevTools, and copy—not move—the legacy database to `sessions/<that-id>.db`. Rollback is therefore non-destructive.

## 📈 Enabling live AGMARKNET data

1. Create/sign in to a free account at [data.gov.in](https://data.gov.in/).
2. Open the [AGMARKNET daily mandi price dataset](https://data.gov.in/catalog/current-daily-price-various-commodities-various-markets-mandi) and obtain an API key from the platform dashboard.
3. Set `DATA_GOV_API_KEY` in `.env` locally or as a Railway secret. Keep `DATA_GOV_RESOURCE_ID=9ef84268-d588-465a-a308-a864a43d0070` unless the official dataset publishes a replacement API identifier.
4. Restart and verify `/health` reports `data_gov_key_status: configured`. A configured key proves configuration only: confirm the Market view itself labels results `LIVE API` with source and arrival date. If data.gov.in times out or withdraws the resource, Vivasayi AI explicitly labels and serves the dated snapshot instead.

---

## 🙏 Dependency, Model & Dataset Attribution

- **Cloud Primary LLM & Optional Audio STT:** Official [Google GenAI Python SDK (`google-genai`)](https://github.com/googleapis/python-genai): `gemini-3-flash-preview` for NLU/tool calling and `gemini-3.1-flash-lite-preview` for audio, with graceful cooldown/fallback.
- **Local Speech Recognition:** [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) (CTranslate2 inference on Whisper models; auto-discovers cached local HuggingFace `Systran/faster-whisper-*` snapshots). Optional cloud streaming via Wispr Flow API.
- **Voice Activity Detection:** Energy-based PCM VAD pattern inspired by [RasaHQ/rasa-voice-interface](https://github.com/RasaHQ/rasa-voice-interface).
- **Local NLU LLM (Optional):** [Ollama](https://ollama.com/) (`qwen3.5:4b`) with deterministic rule fallback (`SemanticRuleExtractor`).
- **Agronomic Corpus (RAG):** Tamil Nadu Agricultural University ([TNAU Agritech Portal](https://agritech.tnau.ac.in/)) and Vinod Anbalagan ([`tamil-agri-dataset-`](https://github.com/VinodAnbalagan/tamil-agri-dataset-)).
- **Weather Data:** [Open-Meteo Weather & Geocoding APIs](https://open-meteo.com/) (free, open meteorological API without API key requirements).
- **Market Data:** Government of India Open Government Data Platform — [AGMARKNET Daily Mandi Prices (`data.gov.in`)](https://data.gov.in/catalog/current-daily-price-various-commodities-various-markets-mandi) (Resource `9ef84268-d588-465a-a308-a864a43d0070`).
- **Core Stack:** FastAPI, Uvicorn, WebSockets, SQLite 3 (with FTS5), React 19, Vite 6, Tailwind CSS 3.

---

## 📄 License

MIT License. Built with transparency and voice accessibility for farmers.
