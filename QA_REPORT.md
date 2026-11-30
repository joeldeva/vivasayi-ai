# 📋 Vivasayi AI — Production-Readiness QA & Security Audit Report

**Audit Date:** 2026-11-30  
**Scope:** Clean Docker startup (zero `.env`, zero API keys), end-to-end backend/tool/RAG/database verification, voice-only accessibility & loop safety, security & input validation hardening, headless Chrome Desktop & Mobile UI/UX audit, and regression testing.

---

## 1. Feature-Wise Test Results

| Feature / Domain | Result | Observed Verification Evidence |
|---|---|---|
| **Clean Zero-Config Startup** | ✅ Pass | `Test-Path .env` & `Test-Path backend/.env` confirmed `False`; `docker compose up --build -d` built `wispr-backend` and `wispr-frontend` (`exit 0`), `GET /health` returned `200 OK` (`registered_tools_count: 27`), `HEAD http://localhost:5173` returned `HTTP/1.1 200 OK`. |
| **Faster-Whisper Local STT** | ✅ Pass | Discovered cached `Systran/faster-whisper-tiny` snapshot inside HuggingFace cache (`/root/.cache/huggingface/hub/...`), `faster_whisper_available: true`, PCM transcription returns cleanly on synthetic PCM input. |
| **Wispr Flow & Web Speech Fallback** | ✅ Pass | With `WISPR_API_KEY` unset, `/health` and WS `session.ready` honestly report `key_status: "Key not set"` and activate `faster-whisper` (retaining `webspeech` fallback only when backend STT/WS fails, never masking mic permission errors). |
| **Local LLM Discovery & Fallback** | ✅ Pass (with note) | Backend detects host Ollama `qwen3.5:4b` via `http://host.docker.internal:11434/api/tags` (`ollama_available: true`); when cold CPU inference exceeds `LLM_TIMEOUT` (`5.0s`), `extract_intent_with_llm` gracefully falls back to `SemanticRuleExtractor` (~1ms) with zero user crash or hallucination. |
| **Voice Loop & Self-Transcription Safety** | ✅ Pass | Audited `useAudioRecorder.js`, `useSpeechSynthesis.js`, and `useVoiceLoop.js`: TTS playback stops mic + applies 350ms cooldown; fixed `cancelSpeech()` callback race so `"Stop"` never re-arms the microphone; offline state stops looping cleanly. |
| **Source-Grounded Crop Advisory (RAG FTS5)** | ✅ Pass | Multi-turn voice slot-filling (crop, location, growth stage) + BM25 search over TNAU & Tamil Agri corpora verified; unverified symptoms return `UNVERIFIED SYMPTOM` and `1800-180-1551` Kisan Call Centre guidance without inventing chemicals. |
| **Weather Intelligence (Open-Meteo)** | ✅ Pass | Village/district geocoding (`கும்பகோணம்` → Thanjavur, `Pollachi` → Coimbatore), ambiguous location confirmation (`ஆத்தூர்` → Salem/Kanniyakumari/Chengalpattu), live Open-Meteo 7-day forecast, `CACHED (STALE Xm AGO)` distinction, and offline fallback verified. |
| **Market Intelligence (AGMARKNET / data.gov.in)** | ✅ Pass | Zero-key startup displays `"Key not set"` banner & speech notice and serves dated snapshot (`2026-11-28`, 25 normalized records with Quintal & Kg prices); live/CSV parsing verified via unit tests. |
| **Multi-Entry Expense Bookkeeping** | ✅ Pass | Tamil, English, and Tanglish multi-clause extraction (`urea 1200 rs and coolie 800 rs`), ambiguity clarification, spoken confirmation gate (`சரி`/`ஆம்`), atomic SQLite batch save, duplicate prevention, corrections, deletions, undo, and category percentages verified. |
| **Sales, Revenue & Farm vs Household Isolation** | ✅ Pass | Deterministic sale total/balance math (`10 qtl × ₹2,200 = ₹22,000`, `₹15,000` paid, `₹7,000` due), partial payments, unpaid filters, sale corrections, and household scope isolation verified. |
| **Profit, Loss & Break-Even Engine** | ✅ Pass | Deterministic crop P&L, margin %, cash flow, receivables, missing-cost warnings, and `[PROJECTION]` separation verified. |
| **Persistent Farm Memory** | ✅ Pass | `farmer_profile`, `farm_plots`, and `farm_activities` persist across `docker compose down` / `up -d` in `vivasayi_data`; unset fields remain `None` / `Not set`; auto-hydrates saved district & acreage into weather/fertilizer queries. |
| **7-View Accessible Dashboard & Voice Nav** | ✅ Pass | All 7 views (`overview`, `advisory`, `weather`, `market`, `expenses`, `revenue`, `profit`), date-range filters (`today`, `7d`, `30d`, `90d`, `all`), crop filters, and automatic tool-triggered view switches verified via WebSocket + headless Chrome screenshots. |

---

## 2. Bugs Discovered & Fixed

1. **`"price"` Matched `"rice"` → Misclassified Crops as `"paddy"` (`backend/app/tools/expense_parser.py`, `backend/app/llm_engine.py`)**
   - **Root Cause:** Substring check `"rice" in text.lower()` matched inside `"price"` (`p-rice`) before `"tomato"` could be checked; crop keyword matching was duplicated across two files.
   - **Fix:** Enforced `\b...\b` word boundaries for ASCII crop keywords inside `extract_crop_from_text` and reused it inside `_extract_crop`.
2. **Tanglish `"coolie"` & Multi-Word `"Delete <item> expense"` NLU Misses (`expense_parser.py`, `llm_engine.py`)**
   - **Root Cause:** `"coolie"` was missing from labor keywords; `"Delete labor expense"` missed `"delete expense"` and fell through to missing-amount `record_expenses_batch`. Also `"Change urea amount to 1500 rupees"` and `"balance payment"` had strict multi-word phrase checks.
   - **Fix:** Added `"coolie"/"cooli"/"kooli"`, broadened delete/edit/payment-collection matching while preserving `"டீசல் பதிவை நீக்கு"`. Regression tests added in `tests/test_e2e_system.py`.
3. **Silent Calculation Fallback & Non-Positive Financial Inputs (`backend/app/tools/calculations.py`, `backend/app/tools/db_ops.py`)**
   - **Root Cause:** `_normalize_crop_name` silently substituted `"paddy"` for unsupported crops (e.g., `"grapes"`); `acreage <= 0` produced negative fertilizer dosages; `record_sale` coerced `0` quantity to `1.0` and allowed negative prices/quantities.
   - **Fix:** Return `None` for unsupported crops, validate `acreage > 0`, `quantity_value > 0`, `unit_price > 0`, `total_amount > 0`, and `amount > 0` with bilingual `needs_clarification` prompts. Regression tests added in `test_03_qa_audit_regressions`.
4. **RAG Symptom False Positive on Carrier Stopwords (`backend/app/rag/fts_indexer.py`)**
   - **Root Cause:** Generic words (`"நோய்"`, `"பருவம்"`, crop/district names) inside full natural queries matched unrelated entries during FTS5 OR matching.
   - **Fix:** Expanded `STOP_WORDS` in `_sanitize_fts_query` so disease/crop carrier tokens do not create false symptom matches.
5. **Security & Privacy Hardening (`backend/app/main.py`, `backend/app/tools/registry.py`, `compose.yaml`, `.env.example`)**
   - **Root Cause:** `CORS_ORIGINS=*` defaulted alongside `allow_credentials=True`; raw server exception `str(e)` leaked to WebSocket clients and tool error UI cards.
   - **Fix:** Defaulted CORS to explicit local origins, disabled `allow_credentials` if wildcard `"*"` is configured, and sanitized WS & ToolRegistry client error messages while preserving detailed server logs.
6. **Misleading Offline `[DEMO]` Fallback & Speech Cancel Race (`useVoiceLoop.js`, `useSpeechSynthesis.js`, `useAudioRecorder.js`, `db.py`)**
   - **Root Cause:** Disconnected WebSocket returned a fake `[DEMO] Hello!... I am ready to advise` reply; `SpeechSynthesis` cancellation fired `onerror` → `onEnd` → `resumeListening()` after `"Stop"`; `NotAllowedError` mic permission denial fell back silently to Web Speech label.
   - **Fix:** Removed fake offline advice, gated `finish()` on `utteranceRef.current === utterance` and `stateRef.current === 'speaking'`, added explicit `MIC_PERMISSION_DENIED` / `MIC_UNAVAILABLE` / `MIC_NOT_FOUND` surfacing, and defaulted `db.log_interaction(..., is_demo=False)`.
7. **Desktop Navigation Clipping, Mobile Viewport Zoom Lock & Overview KPI Consistency (`App.jsx`, `DashboardNav.jsx`, `DashboardViews.jsx`, `Transcript.jsx`, `LanguageBadge.jsx`, `StatusIndicator.jsx`, `index.html`)**
   - **Root Cause:** Overview `Booked Sales` KPI read only `sales_records` (showing `₹0`) while `Net Profit` included legacy `financial_transactions` `type='sale'` (`₹15,000`); Desktop 7-tab bar clipped `Revenue`/`Profit` behind horizontal scroll; `LanguageBadge` dropdown clipped left on small screens; `Transcript` displayed `"Activated"` before activation; `user-scalable=no` restricted zoom accessibility; `<header>`/pills lacked `max-w-full`/`flex-wrap`.
   - **Fix:** Aligned Overview `Booked Sales` KPI to `realized.total_booked_revenue`, upgraded `DashboardNav` to responsive 7-column desktop / 2-column mobile grid (`grid-cols-2 sm:grid-cols-4 lg:grid-cols-7`), aligned `LanguageBadge` dropdown (`left-0 sm:left-auto sm:right-0`), passed `isActivated` to `Transcript`, removed `user-scalable=no`, and tightened responsive wrappers. Verified visually in headless Chrome at `1440×1200` and `520×1100`.

---

## 3. Automated Test Results

- **Backend + NLU + Tool + RAG + Dashboard + E2E Test Suite (`python -m unittest discover -s tests -v`):**  
  **41 tests ran in 32.949s — `OK` (41 passed, 0 failed, 0 skipped)** across 10 test modules (`test_e2e_system.py`, `test_voice_dashboard.py`, `test_farm_memory.py`, `test_profit_engine.py`, `test_sales_revenue.py`, `test_expense_bookkeeping.py`, `test_market_intelligence.py`, `test_rag_crop_advisory.py`, `test_tools_and_architecture.py`, `test_weather_tools.py`).
- **Frontend Production Build (`cd frontend && npm run build`):**  
  **Succeeded in 2.72s** (`39` modules bundled into `dist/assets/index-BTMEqo5-.js` `347.28 kB` and `dist/assets/index-CO8w2qnu.css` `31.78 kB`).

---

## 4. Active AI & Voice Providers Observed

- **Speech-to-Text:** `Faster-Whisper (Local CPU) [Discovered Model]` reusing cached HuggingFace snapshot (`models--Systran--faster-whisper-tiny`, `int8`).
- **Wispr Flow Cloud STT:** `Key not set` (`WISPR_API_KEY` omitted cleanly without failure).
- **Web Speech API Fallback:** Retained in `useVoiceLoop.js` if backend WS/STT fails while browser mic permission is granted.
- **Text-to-Speech:** Browser `SpeechSynthesis` scanning system voices honestly (headless host reported default English/German voice with `"No Native Tamil Voice"` clearly displayed; Tamil native voices depend on host OS/Chrome voice packs).
- **NLU Engine:** Host Ollama `qwen3.5:4b` detected via `/api/tags`; CPU cold inference timed out past `5.0s` (`ReadTimeout`), cleanly handing off to deterministic `SemanticRuleExtractor`.
- **AGMARKNET API:** `Key not set` (`DATA_GOV_API_KEY` omitted); displays attributed snapshot dated `2026-11-28`.

---

## 5. Remaining Limitations & External Dependencies

1. **Physical Microphone Hardware Audio Capture:** Live physical microphone hardware could not be spoken into inside the headless server environment; audio capture/VAD logic was audited in code and backend PCM transcription + full WebSocket `process_command` + TTS state guards were verified cleanly.
2. **Browser DevTools MCP:** Chrome DevTools MCP could not attach (`DevToolsActivePort` absent because desktop Chrome was not started with `--remote-debugging-port`), so visual DOM/screenshot verification was executed directly via headless Chromium (`1440×1200` desktop and `520×1100` mobile viewports).
3. **Host Ollama CPU Speed:** `qwen3.5:4b` (`4.2B`, `3.3 GB`) running CPU-only on the host exceeds `5s` on cold load; increasing `LLM_TIMEOUT` or running Ollama on GPU makes general free-form Ollama NLU responses active within timeout, while all 27 registered tools already run deterministically in ~1ms via `SemanticRuleExtractor`.
4. **Native Tamil TTS Voices:** Spoken Tamil quality depends on browser/OS Tamil voice packs (e.g., Google தமிழ் in Chrome or Microsoft Valluvar on Windows).

---

## 6. Exact Startup Instructions for Judges

No `.env` file or API keys needed:

```bash
docker compose up --build
```

Then open [`http://localhost:5173`](http://localhost:5173) in Chrome/Edge, click the **Voice Orb** once to grant microphone access, and operate completely by voice.

---

## 7. Final Hackathon Demo Script

See [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md) for the complete 7-step bilingual voice walkthrough:
1. Tap the Voice Orb once to activate.
2. **Farm Memory:** *"My name is Muthu, I am from Thanjavur, I have 4 acres paddy in Kaveri plot."*
3. **Hydrated Weather & Advisory:** *"இன்று மழை வருமா?"* (Weather view) → *"நெல்லுக்கு எவ்வளவு உரம் போடணும்?"* (Advisory view auto-hydrates 4 acres).
4. **AGMARKNET Honesty:** *"தக்காளி சந்தை விலை என்ன?"* (Market view displays `"Key not set"` + dated `2026-11-28` comparison table).
5. **Voice Expense Bookkeeping:** *"Paddy ku urea 1200 rs and coolie 800 rs spent yesterday"* → read-back confirmation → *"சரி"*.
6. **Sales & Profit Engine:** *"10 quintals paddy at 2200 per quintal, received 15000 rupees"* → confirm → *"என் மொத்த லாபம் எவ்வளவு?"* (Profit view P&L, cash flow, receivables).
7. **Voice Navigation & Loop Controls:** *"Open overview"*, *"Last 7 days"*, *"Filter by paddy"*, *"Clear filters"*, *"Repeat"*, *"Stop"*.
