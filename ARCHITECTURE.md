# 🏗️ Vivasayi AI — Architecture Documentation

## 1. End-to-End Voice & Tool Execution Pipeline

```text
[Browser Microphone (16kHz PCM + Energy VAD)]
        │ (Acoustic echo cancellation + TTS mic-gating + 350ms cooldown)
        ▼
[Nginx / Vite Reverse Proxy] ──(/ws/speech)──▶ [FastAPI WebSocket Router (main.py)]
                                                       │
        ┌──────────────────────────┬───────────────────┴──────────────────┬──────────────────────────┐
        ▼ (Zero-Config Local)      ▼ (STT_PROVIDER=gemini)                ▼ (WISPR_API_KEY set)      ▼ (Fallback)
[Faster-Whisper Local CPU]  [Gemini Flash Audio STT]             [Wispr Flow Realtime WS]    [Web Speech Fallback]
        │                          │                                      │                          │
        └──────────────────────────┴──────────────────┬───────────────────┴──────────────────────────┘
                                                      ▼ (Transcript text)
                                   [Hybrid NLU Engine (llm_engine.py + gemini_service.py)]
                        ┌─────────────────────────────┼─────────────────────────────┐
                        ▼                             ▼                             ▼
       [Deterministic Fast-Path]     [Gemini Flash Primary LLM]     [Ollama Fallback]
       • Confirmations / Clarify     • GEMINI_API_KEY set           • Local qwen3.5:4b
       • Financial / Memory / Nav    • 27 FunctionDeclarations      • Never invents facts
                        │                             │                             │
                        └─────────────────────────────┼─────────────────────────────┘
                                                      ▼
                                      [ToolRegistry (registry.py)]
                        ┌──────────────────────────────┼──────────────────────────────┐
                        ▼                              ▼                              ▼
           [Agronomy & Local RAG]          [External Live APIs]             [SQLite Persistent DB]
           • SQLite FTS5 BM25 Search       • Open-Meteo Forecast/Geo        • farmer_profile / farm_plots
           • TNAU Fertilizer/Yield/Water   • data.gov.in AGMARKNET API      • financial_transactions / undo
           • Strict Non-Hallucination        (with dated JSON/CSV fallback) • sales_records / sale_payments
                        │                              │                              │
                        └──────────────────────────────┴──────────────────────────────┘
                                                       │
                                                       ▼
                     [Structured Response: spoken TTS + ui_card + ui_view + view_filters]
                                                       │
                                                       ▼
                   [React Dashboard (App.jsx -> DashboardNav + DashboardViews + AgriculturalCard)]
                                   │ (Auto-navigates view, updates charts/tables)
                                   ▼
                     [Browser SpeechSynthesis (Tamil / English Voice)] ──▶ Resumes Mic Loop
```

---

## 2. Zero-Hallucination & Financial Determinism Rules

1. **No LLM Arithmetic:** Multi-expense totals, category shares, sales balances, profit margins, break-even prices, cash flows, and TNAU fertilizer weights are computed strictly in deterministic Python functions (`db.py`, `profit_engine.py`, `calculations.py`).
2. **Two-Step Financial Confirmation:** Any expense batch write (`record_expenses_batch`), farm/household transaction (`record_financial_transaction`, `record_household_expense`), or farm sale (`record_sale`) first returns a `confirmation_request` card + read-back TTS summary (`confirmed=False`) and commits atomically inside `BEGIN IMMEDIATE` SQLite transactions only after the farmer speaks `"ஆம் / சரி / Yes / Confirm"`.
3. **Strict Profile Non-Invention:** Unset fields in `farmer_profile` remain `None` in JSON and display explicitly as `"Not set"` (`"பதிவு இல்லை"`) in UI and TTS.
4. **Source-Grounded Crop Advisory:** RAG search returns BM25 matches from verified TNAU and Tamil Agri documents with source URLs; unsupported symptoms return a factual non-diagnosis disclaimer with Kisan Call Centre (`1800-180-1551`) referral.
5. **Truthful API & Cache Attribution:**
   - Weather distinguishes live Open-Meteo responses, fresh cache (`<30m`), and `CACHED (STALE Xm AGO)`.
   - Market intelligence displays `"Key not set"` + visible dataset snapshot date whenever `DATA_GOV_API_KEY` is omitted or unreachable.

---

## 3. SQLite Schema & Docker Volume Persistence

Private farmer state lives in isolated `/app/data/sessions/<opaque-id>.db` files, mounted through the Docker volume `vivasayi_data`. The browser stores a cryptographically random session ID and supplies it to both private HTTP reads and the speech WebSocket. The preserved `/app/data/vivasayi.db` remains the legacy/FTS base database:

- **`farmer_profile` & `farm_plots`**: Persistent farmer preferences, location, district, preferred language, seasonal budget, plots, acreage, crops, and sowing dates.
- **`financial_transactions` & `bookkeeping_undo_log`**: Farm/household scoped expenses with SHA-256 deduplication hash (`dedup_hash`), soft deletion (`is_deleted`), and reversible edit/delete undo stack.
- **`sales_records` & `sale_payments`**: Crop quantity/unit price sales ledger, billed totals, received cash, outstanding balances, and partial payment history.
- **`weather_cache` & `market_cache`**: Timestamped external API caches with TTL metadata.
- **`advisories_fts`**: SQLite FTS5 (`unicode61`) full-text index of agronomic guidelines.
- **`interactions` & `farm_activities`**: Historical interaction audit trail and activity log.

---

## 4. Security & Privacy Architecture

- **Zero Hardcoded Secrets:** Credentials are read exclusively from environment variables (`GEMINI_API_KEY`, `WISPR_API_KEY`, `DATA_GOV_API_KEY`) on the backend and are never exposed to the frontend bundle. API status endpoints (`/health`, `/config`) report only boolean flags and `"Key not set"` / `"configured"`.
- **CORS Hardening:** Wildcard origin `*` is excluded by default (`http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000`); `allow_credentials` is disabled automatically if an operator sets `"*"` explicitly.
- **SQL Injection Prevention:** Every SQL query binds values via parameterized `?` placeholders.
- **Sanitized Error Reporting:** Internal server exceptions are logged server-side while WebSocket clients receive safe human-readable error notices.
- **Microphone Permission Integrity:** Browser permission denials (`NotAllowedError` / `PermissionDeniedError`) and missing hardware (`NotFoundError`) surface explicit bilingual prompts instead of silently masking errors as fallback mode.
