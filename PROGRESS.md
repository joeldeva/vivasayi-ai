# 📈 PROGRESS.md — Vivasayi AI Progress & Verification

This document tracks implementation status, verification results, and acceptance criteria for Vivasayi AI.

---

## 🎯 Architecture & Voice Engine Deliverables

| Requirement | Status | Implementation Details |
|---|---|---|
| **Faster-Whisper Engine Integration** | ✅ Completed | Integrated [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) (CTranslate2) in `backend/app/whisper_engine.py` as primary local STT engine |
| **Discover & Reuse Local Models First** | ✅ Completed | Implemented model discovery scanning `WHISPER_MODEL_PATH`, HuggingFace hub cache (`models--Systran--faster-whisper-*`), and local project directories before downloading |
| **Optional Wispr Flow Cloud STT** | ✅ Completed | Retained official Wispr Flow WebSocket provider (`wss://platform-api.wisprflow.ai`) activated when `WISPR_API_KEY` is present |
| **Web Speech API Fallback** | ✅ Completed | Browser-native `SpeechRecognition` retained as secondary/offline fallback |
| **Honest Provider Reporting** | ✅ Completed | Real active provider (`Faster-Whisper`, Gemini Audio, Wispr Flow, or Web Speech fallback) remains available through `/health`; technical provider tags are hidden from the farmer UI and fallback usage is never misrepresented |
| **Indian-Language Selection** | ✅ Completed | Compact All Indian Languages (`auto`), Tamil (`ta`), English (`en`), and Hindi (`hi`) selector; Tanglish code-mixed speech remains supported and Gemini auto mode can detect other Indian languages |
| **Tamil TTS Voice & Engine Detection** | ✅ Completed | Scans available browser voices for native Tamil TTS (e.g. Google தமிழ், Microsoft Valluvar); reports fallback status if native Tamil TTS is unavailable |
| **Anti-Self-Transcription** | ✅ Completed | Microphone state-gated muting during TTS + 350ms acoustic cooldown + hardware WebRTC echo cancellation |
| **Hands-Free Conversation Continuation** | ✅ Completed | Automatically resumes active listening after TTS playback ends; supports spoken commands: `stop`, `repeat`, `continue`, `change language` |
| **Docker Compose Startup** | ✅ Completed | Entire application builds and starts with `docker compose up --build` |
| **Zero-Config Build & Launch** | ✅ Completed | Verified without `.env` file or API keys; main screen loads immediately on `http://localhost:5173` |
| **Safe Defaults for All Vars** | ✅ Completed | All environment variables have safe fallback defaults (`HOST=0.0.0.0`, `PORT=8000`, `STT_PROVIDER=faster-whisper`, `DATABASE_PATH=/app/data/vivasayi.db`, `WISPR_API_KEY=""`) |
| **Resilient Startup / No Crashes** | ✅ Completed | Missing API keys will never crash the server; tested startup without keys |
| **Database Volume Persistence** | ✅ Completed | `vivasayi_data` persists isolated farmer DBs under `/app/data/sessions/` and retains `/app/data/vivasayi.db` for legacy/FTS data |
| **Model Cache Volume Persistence** | ✅ Completed | Docker volume `whisper_cache` mounted at `/root/.cache/huggingface` to persist downloaded models |
| **Modular Tool Registry** | ✅ Completed | Created `backend/app/tools/registry.py` with `ToolRegistry` supporting strict JSON/Pydantic parameter schemas, type coercion, and execution validation |
| **Decoupled LLM Intent & NLU Engine** | ✅ Completed | Built `backend/app/llm_engine.py` using local LLM (Ollama `qwen3.5:4b`) strictly for intent recognition and parameter extraction with zero-config semantic rule fallback |
| **Never Let LLM Invent Tool Facts** | ✅ Completed | The LLM never hallucinates or invents tool data; verified backend Python tools compute and fetch actual facts |
| **Two-Step Confirmation for Financial Writes** | ✅ Completed | Financial mutations (`record_financial_transaction`) gate on spoken confirmation ("சரி/ஆம்" vs "வேண்டாம்/ரத்து"); never writes to DB without farmer consent |
| **Spoken Clarification & Graceful Errors** | ✅ Completed | Missing required parameters trigger spoken clarification in Tamil/English; graceful error explanations prevent crashes |
| **Conversation Context Tracking** | ✅ Completed | Persistent session-isolated Farm Memory stores farmer preferences, location, plots, crops, acreage, sowing dates, and budgets with automatic context retrieval and strict non-invention |
| **Database Operations Tool** | ✅ Completed | Persistent SQLite ledgers (`financial_transactions`, `bookkeeping_undo_log`, `sales_records`, `sale_payments` in `vivasayi_data`) with multi-expense extraction, atomic batch writes, duplicate prevention, undo, full sales/revenue tracking, partial payments, corrections, unpaid queries, and strict `farm` vs `household` scope isolation |
| **Agronomic Calculations Tool** | ✅ Completed | TNAU fertilizer calculator (Urea, DAP, MOP dosage per acre), yield estimator, and irrigation water/pump requirement |
| **Live Weather Tool (Open-Meteo)** | ✅ Completed | Real Open-Meteo geocoding & meteorological forecast API integration (no API key required): village/taluk/district gazetteer, ambiguous location voice disambiguation (e.g. Attur), 7-day forecast, SQLite caching with stale-data distinction, and spraying/irrigation/harvesting farming implications |
| **Mandi Market Data Tool** | ✅ Completed | AGMARKNET / `data.gov.in` (`9ef84268-d588-465a-a308-a864a43d0070`) integration supporting crop, district, and mandi queries, variety/grade/arrival date metadata, Quintal $\leftrightarrow$ Kg normalization, cross-market comparison tables, SQLite `market_cache`, and graceful `"Key not set"` fallback to an attributed dated dataset (`backend/app/data/agmarknet_tn_snapshot.json`) |
| **Crop Agronomy Retrieval Tool** | ✅ Completed | Agronomic guide for pest/disease remedies (organic and chemical), sowing seasons (pattam), and irrigation management |
| **Source-Grounded Local RAG (SQLite FTS5)** | ✅ Completed | Built local RAG engine in `backend/app/rag/` indexed with SQLite FTS5; reuses TNAU Agritech Portal & Tamil Agri Advisory Dataset with full attribution |
| **Multi-Turn Voice Slot-Filling** | ✅ Completed | Asks for crop, location, and growth stage by voice before generating advice; preserves slot context across conversation turns |
| **Evidence Display & Source Attribution** | ✅ Completed | Renders `crop_advisory_rag` UI card with diagnosed condition, bio-control & chemical remedies with exact dosages, and clickable TNAU source links |
| **Strict Non-Hallucination Guardrails** | ✅ Completed | Never invents diagnoses or chemical dosages; unknown symptoms return verified disclaimer with Kisan Call Centre (1800-180-1551) referral |
| **Structured UI Response Protocol** | ✅ Completed | WebSocket response protocol sending typed `ui_card`, `ui_view`, and `view_filters` payloads; frontend auto-navigates across 7 views and renders contextual cards, charts, and tables |
| **Accessible Voice Dashboard (7 Views)** | ✅ Completed | Cream & forest-green responsive dashboard (`Overview`, `Crop Advisory`, `Weather`, `Market`, `Expenses`, `Revenue`, `Profit`) with large accessible typography, listening/speaking indicators, reused `VoiceOrb`/`AgriculturalCard`, and 100% voice-controlled navigation, filters, and date ranges (`navigate_dashboard`, `/dashboard`) |
| **Unit & Integration Test Suite** | ✅ Completed | 59 automated tests across Gemini, NLU, tools, RAG, finance, sessions, security, dashboard, and E2E behavior passing |
| **Google Gemini (`google-genai`) Primary LLM & Cloud STT** | ✅ Completed | Official SDK with `gemini-3-flash-preview` NLU/tool calling and `gemini-3.1-flash-lite-preview` audio, plus Ollama, local Whisper, Web Speech, and deterministic fallbacks |
| **Independent Farmer Sessions** | ✅ Completed | Validated opaque IDs bind HTTP + WebSocket operations to isolated `/app/data/sessions/<id>.db` files; the legacy DB remains untouched |
| **Permanent Storage in AGENTS.md** | ✅ Completed | Mandatory requirements permanently recorded in `AGENTS.md` |

---

## 🧪 Verification Checklist (Docker & Native)

- [x] Faster-Whisper local import and inference verification (`WhisperModel("tiny", device="cpu", compute_type="int8")`)
- [x] Local model cache discovery verified (`models--Systran--faster-whisper-tiny` discovered in HuggingFace cache)
- [x] Backend syntax and import verification
- [x] Frontend component and hook linkage verification
- [x] WebSocket proxy handshake logic verification with faster-whisper
- [x] Spoken command regex matching (English & Tamil)
- [x] Backend dependency installation (`pip install -r requirements.txt`)
- [x] Frontend dependency installation (`npm install`)
- [x] Frontend build verification (`npm run build`: 39 modules, 0 errors)
- [x] Root `.env` physically removed for the final clean-start gate and restored afterward; backend `.env` absent
- [x] `docker compose up --build -d` execution succeeded with exit code 0
- [x] `vivasayi-backend` container running on `0.0.0.0:8000` with faster-whisper
- [x] `vivasayi-frontend` container running on `0.0.0.0:5173`
- [x] Main application screen loads successfully (`GET http://localhost:5173` $\rightarrow$ 200 OK, HTML loaded)
- [x] Backend health endpoint verified (`GET http://localhost:8000/health` $\rightarrow$ `{"status":"ok","registered_tools_count":27}`)
- [x] Nginx reverse proxy to API verified (`GET http://localhost:5173/api/health` $\rightarrow$ 200 OK)
- [x] Registered tools endpoint verified (`GET http://localhost:8000/tools` $\rightarrow$ 27 tools returned)
- [x] Full suite passed: 59 tests in 31.372s, 0 failures, 0 errors, 0 skips
- [x] Chrome DevTools browser QA passed at 390×844 and 1440×900: 7 tabs, four language modes, Hindi UI switch, mic activation, no technical tags, no overflow, no undersized buttons, no runtime errors
- [x] Real recorded audio passed through local Faster-Whisper and configured Gemini Audio WebSocket paths
- [x] Session isolation verified in unit and live Docker tests (session A ₹321; session B ₹0)
- [x] Production-readiness QA, security, calculation-bound & mobile/desktop UI audit completed (documented in `QA_REPORT.md`)
- [x] Public HTTPS production deployment verified at `https://vivasayi-ai-production.up.railway.app` with WSS, CORS/origin validation, and security headers
- [x] End-to-end Docker Compose persistence & security checks verified (`docker compose down` + `up -d` preserves `vivasayi_data`, CORS origin hardening confirmed, zero `[DEMO]` fake replies remain, `MIC_PERMISSION_DENIED`/`MIC_UNAVAILABLE` errors surface honestly)
- [x] Accessible Cream & Forest-Green Voice Dashboard verified (`npm run build` in `2.07s`, `GET /api/dashboard`, 7 voice views, date-range/crop filters, auto-navigation on tool results)
- [x] Persistent Farm Memory verified (never invents missing fields, multi-session SQLite volume persistence, automatic context hydration for weather/fertilizer, spoken corrections & deletions)
- [x] Deterministic Profit Engine verified (crop P&L, margin %, break-even price, cash flow, outstanding payments, missing-cost warnings, market proceeds `[PROJECTION]` separation, and contextual charts)
- [x] Frontend production Vite build verified (`npm run build` succeeded in 1.88s with 0 errors)
- [x] Geocoding & ambiguous location voice disambiguation verified (`ஆத்தூர்` $\rightarrow$ `சேலம்` / `Salem`)
- [x] SQLite `weather_cache` timestamped persistence and stale-data distinction (`CACHED (STALE Xm AGO)`) verified
- [x] Farming implications logic (spraying rain/wind risk, irrigation heat stress/drainage, harvest dry window) verified
- [x] Live WebSocket weather card and disambiguation flow verified through Docker proxy (`ws://localhost:5173/ws/speech`)
- [x] SQLite FTS5 BM25 search verified on verified agricultural corpus
- [x] Multi-turn voice slot filling (crop, location, growth stage) verified via live WebSocket
- [x] Source attribution links (`agritech.tnau.ac.in`) verified in UI card payload
- [x] Non-hallucination guardrail verified for unverified symptoms
- [x] Real-time Open-Meteo weather live retrieval verified in container
- [x] Mandi market prices verified for Tamil Nadu markets
- [x] TNAU fertilizer calculation verified
- [x] Two-step financial confirmation flow verified via live WebSocket
- [x] Database volume persistence verified for session-scoped financial records (`X-Vivasayi-Session` required)
- [x] Honest operator provider status verified at `/health`; technical provider badges removed from the farmer interface
- [x] Native Tamil TTS voice scanning verified in frontend
- [x] Clean WebSocket disconnect handling verified without uncaught exceptions

---

## 📝 Recent Activity Log

- **Farmer UI language cleanup:** Removed STT/TTS/NLU/Wispr diagnostic tags and the developer diagnostics panel from the main interface. Added an accessible All Indian Languages / தமிழ் / English / हिन्दी selector and localized the title, voice state, primary navigation, date filters, and guidance in Hindi.
- **Production intent-routing repair:** Reproduced real Railway misroutes across the 27-tool matrix and added narrow deterministic precedence for farm activities, financial summaries, profit/break-even, payment receipt, unpaid sales, expense queries, batch expenses, and source-grounded crop advisory. Added regression coverage for all observed phrases.
- **Real provider and microphone audit:** Exercised configured Gemini NLU and Gemini Audio through Railway and sent a physical Realtek microphone capture through the live audio WebSocket. The hardware path completed, while speaker-to-microphone English recognition was inaccurate and remains documented as a field-quality limitation rather than marked as passing.
- **AGMARKNET availability audit:** Confirmed Railway holds the data.gov.in configuration, but the published endpoint timed out and the legacy resource page reports no active API. Market responses therefore retain the explicit `API UNAVAILABLE • SNAPSHOT (2026-11-28)` label instead of claiming live data.
- **Final zero-key and browser gates:** Rebuilt both containers with the root `.env` moved aside, confirmed healthy frontend/backend, local discovered Faster-Whisper, 27 registered tools, and all external credentials reported `Key not set`; the persistent Docker volumes were preserved.

- **Source-Grounded Crop Advisory RAG:** Created `backend/app/rag/corpus.py` incorporating verified agronomic advisories from TNAU Agritech Portal (`agritech.tnau.ac.in`) and the Tamil Agricultural Advisory Dataset (`tamil_agri_advisory_qa`) by Vinod Anbalagan.
- **SQLite FTS5 Full-Text Indexer:** Implemented `backend/app/rag/fts_indexer.py` with Unicode tokenization, BM25 ranking, and stopword filtering.
- **Voice Slot-Filling & Advisory Service:** Built `backend/app/rag/advisory_service.py` requiring crop, location, and growth stage, with multi-turn slot prompts.
- **Strict Non-Hallucination Guardrails:** If symptoms are not found in the grounded corpus, the system refuses to guess chemicals or invent diagnoses and directs the farmer to the Kisan Call Centre (1800-180-1551) and local KVK.
- **UI Advisory Card:** Enhanced `AgriculturalCard.jsx` to render the `crop_advisory_rag` card with bio-control/chemical dosages, symptoms, and clickable verified source URLs.
- **Open-Meteo Geocoding & Disambiguation:** Created `backend/app/tools/weather_geo.py` with a Tamil Nadu gazetteer (38 districts + major agricultural taluks/villages), Open-Meteo Geocoding API lookup, and multi-turn spoken confirmation for ambiguous places (e.g., Attur in Salem vs Kanniyakumari vs Chengalpattu).
- **Timestamped SQLite Weather Caching:** Added `weather_cache` table and TTL-aware helpers (`save_weather_cache`, `get_weather_cache`) in `backend/app/db.py`, clearly distinguishing live forecasts from stale cached data in both UI badges and spoken TTS alerts.
- **Weather Tool & Farming Implications:** Upgraded `backend/app/tools/weather.py` to fetch 7-day forecasts, rainfall probability, precipitation sum, temperature, humidity, and wind speed, generating actionable Tamil/English advisories for pesticide spraying, irrigation, and harvesting.
- **Enhanced Weather & Disambiguation UI:** Upgraded `frontend/src/components/AgriculturalCard.jsx` with live/stale freshness banners, weather icons, spraying/irrigation/harvesting callout boxes, a 7-day forecast strip, and location disambiguation candidate chips.
- **AGMARKNET / data.gov.in Market Intelligence:** Upgraded `backend/app/tools/market_data.py` to query the official `data.gov.in` AGMARKNET resource (`9ef84268-d588-465a-a308-a864a43d0070`) when `DATA_GOV_API_KEY` is configured, added `market_cache` persistence in `backend/app/db.py`, normalized prices across Quintal and Kg (`normalize_price_units`), and added attributed downloaded dataset support (`backend/app/data/agmarknet_tn_snapshot.json` and `.csv` loader) with visible dates and graceful `"Key not set"` reporting.
- **Market Comparison Table UI:** Upgraded `frontend/src/components/AgriculturalCard.jsx` to render live vs `"Key not set"` dataset banners, normalized `₹/Qtl` & `₹/Kg` dual readouts, variety/date metadata, and cross-market comparison tables automatically.
- **Voice-First Multi-Expense Bookkeeping:** Created `backend/app/tools/expense_parser.py` to extract multiple expenses (item, amount, category, crop, transaction date) from single natural Tamil/Tanglish/English utterances and detect missing-item or missing-amount ambiguities.
- **Atomic SQLite Ledger & Undo:** Upgraded `backend/app/db.py` (`financial_transactions` schema migration + `bookkeeping_undo_log`) and `backend/app/tools/db_ops.py` with atomic batch commits, SHA-256 duplicate prevention, spoken read-back confirmation, search/filter (`query_expenses`), corrections (`correct_expense`), soft-deletes (`delete_expense`), and full undo (`undo_bookkeeping`) using backend arithmetic only.
- **Expense Ledger & Category Summary UI:** Enhanced `frontend/src/components/AgriculturalCard.jsx` with batch read-back confirmation tables, `expense_ledger` tables, active filter chips, and category breakdown percentage bars.
- **Voice-Controlled Sales & Revenue Tracking:** Added `backend/app/tools/sales_parser.py`, `sales_records` & `sale_payments` tables in `backend/app/db.py`, and `record_sale`, `record_sale_payment`, `correct_sale`, `query_sales_revenue`, `record_household_expense`, and `query_household_finances` in `backend/app/tools/db_ops.py` with deterministic totals/balances, partial payment support, unpaid filters, and strict `farm` vs `household` separation.
- **Revenue Ledger UI:** Added `revenue_ledger` card (payment summary boxes + revenue status table) and sale confirmation read-back card to `frontend/src/components/AgriculturalCard.jsx`.
- **Deterministic Profit Engine & Contextual Charts:** Created `backend/app/tools/profit_engine.py` (`analyze_farm_profit`) connecting farm expenses, sales revenue, and AGMARKNET market prices to compute crop-wise P&L, margins, break-even prices, cash flow, receivables, and clearly separated selling projections without LLM arithmetic or invented costs; enhanced `AgriculturalCard.jsx` with `profit_analysis` P&L tables, crop comparison bars, cash flow breakdown bars, and projection callouts.
- **Persistent Farm Memory & Auto-Context Hydration:** Added `farmer_profile` and `farm_plots` tables in `backend/app/db.py`, built `backend/app/tools/farm_memory.py` (`update_farm_memory`, `get_farm_memory`, `delete_farm_memory`), wired automatic session hydration (`SessionContext.hydrate_from_farm_memory`) in `llm_engine.py` and `main.py`, and added the `farm_memory` UI card in `AgriculturalCard.jsx` displaying profile, plots, budgets, and history without inventing missing fields.
- **Accessible Agricultural Voice Dashboard:** Created `backend/app/tools/dashboard_nav.py` (`navigate_dashboard` tool + `build_dashboard_snapshot`), added `GET /dashboard` and `ui_view`/`view_filters` WebSocket protocol sync in `main.py` & `llm_engine.py`, built `DashboardNav.jsx` and `DashboardViews.jsx`, and upgraded `App.jsx`, `VoiceOrb.jsx`, `StatusIndicator.jsx`, `Transcript.jsx`, and `AgriculturalCard.jsx` into a responsive cream (`#fefdf8`) & forest-green (`#14532d`) dashboard with large typography and zero-click voice navigation across Overview, Crop Advisory, Weather, Market, Expenses, Revenue, and Profit.
- **Full E2E Testing, Hardening & Documentation:** Added comprehensive E2E coverage, fixed Tanglish extraction, crop word boundaries, financial routing/validation, RAG stopwords, WebSocket error sanitization, speech cancellation, responsive navigation, and removed misleading demo replies. Authored the project audit and operations documentation.
- **Public HTTPS Production Deployment & GitHub Release:** Disabled production reload, bounded Whisper CPU threads, added healthchecks and security headers, and deployed the persistent Railway HTTPS/WSS service documented in `DEPLOYMENT.md`.
- **Docker Build Optimization:** Added `.dockerignore` files in `backend/` and `frontend/`.
- **Google Gemini Integration & Cloud Profile:** Added `gemini-3-flash-preview` multilingual NLU and `gemini-3.1-flash-lite-preview` audio through the official SDK, preserving deterministic finance and offline fallbacks in the lightweight cloud profile.

- **Railway Free Plan Cloud Deployment:** Created single-container `Dockerfile.railway` (Node 20 Alpine build + Python 3.10-slim runtime, React SPA + FastAPI in one image), provisioned Railway project `vivasayi-ai` with persistent `vivasayi-data` volume (500 MB at `/app/data`), configured Gemini Flash NLU (`gemini-3-flash-preview`) and Gemini Audio STT (`gemini-3.1-flash-lite-preview`) as the cloud-native inference stack (no local Whisper/Ollama), set all 12 production env vars securely via Railway secret store, generated public HTTPS domain (`https://vivasayi-ai-production.up.railway.app`), connected GitHub auto-deploy from `joeldeva/vivasayi-ai@master`, verified healthcheck (`/health` → 200 OK, `gemini_model: gemini-3-flash-preview`, 27 tools, 57 MB RAM), confirmed `active_llm_model: Gemini (gemini-3-flash-preview)` in live health API, all 9 WSS command flows tested, DB persistence confirmed on Railway volume, security headers and CORS lockdown verified from external origin. Updated `DEPLOYMENT.md`, `README.md`, and `PROGRESS.md` with Railway as the primary production deployment.

- **2026-11-30 Production Readiness Pass:** Fixed Gemini audio model selection, real audio vocabulary, weather/date routing, multi-intent read operations, confirmation gates for all financial edits/deletes/payments, adaptive VAD and mic-state accuracy, WebSocket origin/payload limits, 44 px touch targets, private session-scoped persistence, and health metadata. Verified 59 tests, two browser viewports, configured Gemini audio, isolated live writes, and a final no-`.env` Docker build. Full evidence is in `QA_REPORT.md` and `FINAL_REPORT.md`.

- **2026-11-30 Hackathon Submission Compliance:** Renamed the sole canonical Compose configuration to `docker-compose.yml`, retained `.env.example` and one-command startup documentation, added optional isolated volume names without changing persistent defaults, hardened cold dependency downloads, and made an empty Whisper cache non-blocking. A public fresh clone at `a613e95` passed `docker compose up --build -d` without `.env` or keys against new volumes, served the real UI on port 5173, exposed 27 tools, passed 59/59 tests plus mobile/desktop browser automation, exceeded the 300-line requirement with 13,883+ original source lines, and passed tracked-file and full-history credential signature scans.
