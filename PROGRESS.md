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
| **Honest Provider Reporting** | ✅ Completed | Real active provider (`Faster-Whisper`, `Wispr Flow`, or `Web Speech Fallback`) displayed accurately in UI badges; fallback usage is never misrepresented |
| **Tamil, English & Tanglish Support** | ✅ Completed | Full support for Tamil (`ta`), English (`en`), and Tanglish code-mixed speech with Whisper auto-detection |
| **Tamil TTS Voice & Engine Detection** | ✅ Completed | Scans available browser voices for native Tamil TTS (e.g. Google தமிழ், Microsoft Valluvar); reports fallback status if native Tamil TTS is unavailable |
| **Anti-Self-Transcription** | ✅ Completed | Microphone state-gated muting during TTS + 350ms acoustic cooldown + hardware WebRTC echo cancellation |
| **Hands-Free Conversation Continuation** | ✅ Completed | Automatically resumes active listening after TTS playback ends; supports spoken commands: `stop`, `repeat`, `continue`, `change language` |
| **Docker Compose Startup** | ✅ Completed | Entire application builds and starts with `docker compose up --build` |
| **Zero-Config Build & Launch** | ✅ Completed | Verified without `.env` file or API keys; main screen loads immediately on `http://localhost:5173` |
| **Safe Defaults for All Vars** | ✅ Completed | All environment variables have safe fallback defaults (`HOST=0.0.0.0`, `PORT=8000`, `STT_PROVIDER=faster-whisper`, `DATABASE_PATH=/app/data/vivasayi.db`, `WISPR_API_KEY=""`) |
| **Resilient Startup / No Crashes** | ✅ Completed | Missing API keys will never crash the server; tested startup without keys |
| **Database Volume Persistence** | ✅ Completed | SQLite database persisted via Docker volume `vivasayi_data` mounted at `/app/data/vivasayi.db`; stores interaction logs |
| **Model Cache Volume Persistence** | ✅ Completed | Docker volume `whisper_cache` mounted at `/root/.cache/huggingface` to persist downloaded models |
| **Modular Tool Registry** | ✅ Completed | Created `backend/app/tools/registry.py` with `ToolRegistry` supporting strict JSON/Pydantic parameter schemas, type coercion, and execution validation |
| **Decoupled LLM Intent & NLU Engine** | ✅ Completed | Built `backend/app/llm_engine.py` using local LLM (Ollama `qwen3.5:4b`) strictly for intent recognition and parameter extraction with zero-config semantic rule fallback |
| **Never Let LLM Invent Tool Facts** | ✅ Completed | The LLM never hallucinates or invents tool data; verified backend Python tools compute and fetch actual facts |
| **Two-Step Confirmation for Financial Writes** | ✅ Completed | Financial mutations (`record_financial_transaction`) gate on spoken confirmation ("சரி/ஆம்" vs "வேண்டாம்/ரத்து"); never writes to DB without farmer consent |
| **Spoken Clarification & Graceful Errors** | ✅ Completed | Missing required parameters trigger spoken clarification in Tamil/English; graceful error explanations prevent crashes |
| **Conversation Context Tracking** | ✅ Completed | Persistent Farm Memory (`farmer_profile`, `farm_plots`, `farm_activities` tables in `/app/data/vivasayi.db` backed by `vivasayi_data` Docker volume) storing farmer preferences, location, language, plots, crops, acreage, sowing dates, and budgets with automatic context retrieval, spoken corrections, deletions, and strict non-invention of missing fields |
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
| **Unit & Integration Test Suite** | ✅ Completed | 47 automated tests (`tests/test_gemini_integration.py` + full E2E/tool/RAG/dashboard suite) passing |
| **Google Gemini (`google-genai`) Primary LLM & Cloud STT** | ✅ Completed | Integrated official `google-genai` SDK (`backend/app/gemini_service.py`) using `gemini-2.5-flash` as primary multilingual NLU + tool-calling engine + optional `STT_PROVIDER=gemini` audio transcription, with Ollama & `SemanticRuleExtractor` fallbacks, deterministic financial arithmetic guard, and lightweight `296MB` `compose.cloud.yaml` profile |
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
- [x] Frontend build verification (`npm run build` completed in 1.44s with 0 errors)
- [x] Zero `.env` files confirmed (`Test-Path .env` and `Test-Path backend/.env` both False)
- [x] `docker compose up --build -d` execution succeeded with exit code 0
- [x] `vivasayi-backend` container running on `0.0.0.0:8000` with faster-whisper
- [x] `vivasayi-frontend` container running on `0.0.0.0:5173`
- [x] Main application screen loads successfully (`GET http://localhost:5173` $\rightarrow$ 200 OK, HTML loaded)
- [x] Backend health endpoint verified (`GET http://localhost:8000/health` $\rightarrow$ `{"status":"ok","registered_tools_count":11}`)
- [x] Nginx reverse proxy to API verified (`GET http://localhost:5173/api/health` $\rightarrow$ 200 OK)
- [x] Registered tools endpoint verified (`GET http://localhost:8000/tools` $\rightarrow$ 11 tools returned)
- [x] Unit & E2E test suite passed (`tests/test_e2e_system.py`, `tests/test_voice_dashboard.py`, `tests/test_farm_memory.py`, `tests/test_profit_engine.py`, `tests/test_sales_revenue.py`, `tests/test_expense_bookkeeping.py`, `tests/test_market_intelligence.py`, `tests/test_rag_crop_advisory.py`, `tests/test_tools_and_architecture.py`, `tests/test_weather_tools.py`: 41 tests passed in 32.95s with 0 errors)
- [x] Production-readiness QA, security, calculation-bound & mobile/desktop UI audit completed (documented in `QA_REPORT.md`)
- [x] Public HTTPS production deployment verified (`https://tutorials-diane-dogs-vocational.trycloudflare.com` via `cloudflared` tunnel, `wss://.../ws/speech`, CORS origin validation, `Permissions-Policy: microphone=(self)`, incognito desktop/mobile verification, and pushed to `https://github.com/joeldeva/vivasayi-ai`)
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
- [x] Database volume persistence verified for financial records (`GET http://localhost:8000/transactions`)
- [x] Honest active provider badge display verified
- [x] Native Tamil TTS voice scanning verified in frontend
- [x] Clean WebSocket disconnect handling verified without uncaught exceptions

---

## 📝 Recent Activity Log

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
- **Full E2E Testing, Hardening & Documentation:** Added `tests/test_e2e_system.py` (41 tests total), fixed Tanglish `coolie` extraction, word-boundary crop matching (`"price"` vs `"rice"` collision), expense edit/delete & partial balance payment routing, RAG symptom stopword filtering, calculation bounds & unsupported crop validation, non-positive sale/transaction rejection, CORS wildcard hardening, sanitized WebSocket & ToolRegistry error responses, `SpeechSynthesis` stop/cancel race-condition & offline loop guard (`useSpeechSynthesis.js`, `useVoiceLoop.js`), mobile responsive overflow/viewport & desktop 7-tab grid (`App.jsx`, `DashboardNav.jsx`, `DashboardViews.jsx`, `LanguageBadge.jsx`, `Transcript.jsx`, `StatusIndicator.jsx`, `index.html`), and removed misleading `[DEMO]` offline fake replies. Authored `README.md`, `ARCHITECTURE.md`, `DEMO_SCRIPT.md`, and `QA_REPORT.md`.
- **Public HTTPS Production Deployment & GitHub Release:** Disabled production Uvicorn `--reload`, bounded Whisper CPU threads, added Docker healthchecks and Nginx gzip/security/mic headers, pushed public repository (`https://github.com/joeldeva/vivasayi-ai`), deployed live HTTPS/WSS endpoint (`https://tutorials-diane-dogs-vocational.trycloudflare.com`), verified all features from fresh incognito sessions, and documented operations in `DEPLOYMENT.md`.
- **Docker Build Optimization:** Added `.dockerignore` files in `backend/` and `frontend/`.
- **Google Gemini (`google-genai`) Integration & Cloud Profile:** Built `backend/app/gemini_service.py` using the official `google-genai` SDK (`gemini-2.5-flash`), wired Gemini as primary multilingual NLU (preserving deterministic fast-path and arithmetic for expenses, sales, profit, and memory) and optional `STT_PROVIDER=gemini` audio transcription, exposed `Gemini: Key not set` / model status badges honestly in `/health`, `/config`, and UI headers, added lightweight `backend/requirements-cloud.txt` + `compose.cloud.yaml` (`296MB` backend image without local Whisper/NumPy), and added `tests/test_gemini_integration.py` (47 tests passing total).

 -   * * R a i l w a y   F r e e   P l a n   C l o u d   D e p l o y m e n t : * *   C r e a t e d   s i n g l e - c o n t a i n e r   ` D o c k e r f i l e . r a i l w a y `   ( N o d e   2 0   A l p i n e   b u i l d   +   P y t h o n   3 . 1 0 - s l i m   r u n t i m e ,   R e a c t   S P A   +   F a s t A P I   i n   o n e   i m a g e ) ,   p r o v i s i o n e d   R a i l w a y   p r o j e c t   ` v i v a s a y i - a i `   w i t h   p e r s i s t e n t   ` v i v a s a y i - d a t a `   v o l u m e   ( 5 0 0   M B   a t   ` / a p p / d a t a ` ) ,   c o n f i g u r e d   G e m i n i   F l a s h   N L U   ( ` g e m i n i - 3 - f l a s h - p r e v i e w ` )   a n d   G e m i n i   A u d i o   S T T   ( ` g e m i n i - 3 . 1 - f l a s h - l i t e - p r e v i e w ` )   a s   t h e   c l o u d - n a t i v e   i n f e r e n c e   s t a c k   ( n o   l o c a l   W h i s p e r / O l l a m a ) ,   s e t   a l l   1 2   p r o d u c t i o n   e n v   v a r s   s e c u r e l y   v i a   R a i l w a y   s e c r e t   s t o r e ,   g e n e r a t e d   p u b l i c   H T T P S   d o m a i n   ( ` h t t p s : / / v i v a s a y i - a i - p r o d u c t i o n . u p . r a i l w a y . a p p ` ) ,   c o n n e c t e d   G i t H u b   a u t o - d e p l o y   f r o m   ` j o e l d e v a / v i v a s a y i - a i @ m a s t e r ` ,   v e r i f i e d   h e a l t h c h e c k   ( ` / h e a l t h `   �!  2 0 0   O K ,   ` g e m i n i _ m o d e l :   g e m i n i - 3 - f l a s h - p r e v i e w ` ,   2 7   t o o l s ,   5 7   M B   R A M ) ,   c o n f i r m e d   ` a c t i v e _ l l m _ m o d e l :   G e m i n i   ( g e m i n i - 3 - f l a s h - p r e v i e w ) `   i n   l i v e   h e a l t h   A P I ,   a l l   9   W S S   c o m m a n d   f l o w s   t e s t e d ,   D B   p e r s i s t e n c e   c o n f i r m e d   o n   R a i l w a y   v o l u m e ,   s e c u r i t y   h e a d e r s   a n d   C O R S   l o c k d o w n   v e r i f i e d   f r o m   e x t e r n a l   o r i g i n .   U p d a t e d   ` D E P L O Y M E N T . m d ` ,   ` R E A D M E . m d ` ,   a n d   ` P R O G R E S S . m d `   w i t h   R a i l w a y   a s   t h e   p r i m a r y   p r o d u c t i o n   d e p l o y m e n t .  
 