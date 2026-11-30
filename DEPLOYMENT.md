# 🚀 Vivasayi AI — Production Deployment Guide & Infrastructure Report

## 1. Live Public Deployments

### 🏆 Primary — Railway Free Plan (Persistent Cloud, 24/7)
| | |
|---|---|
| **HTTPS App URL** | `https://vivasayi-ai-production.up.railway.app` |
| **WebSocket Endpoint** | `wss://vivasayi-ai-production.up.railway.app/ws/speech` |
| **Health API** | `https://vivasayi-ai-production.up.railway.app/api/health` |
| **Dashboard API** | `https://vivasayi-ai-production.up.railway.app/api/dashboard` |
| **LLM** | Gemini Flash (`gemini-3-flash-preview`) |
| **STT** | Gemini Audio (`gemini-3.1-flash-lite-preview`) → Web Speech fallback |
| **Cost** | **$0/month** (Railway Free plan, sleeps when idle) |
| **Volume** | `vivasayi-data` 500 MB at `/app/data` (SQLite persistent) |
| **GitHub** | [`joeldeva/vivasayi-ai`](https://github.com/joeldeva/vivasayi-ai) |

> [!IMPORTANT]
> **Railway Free Plan Sleep Mode:** The service sleeps after ~5 minutes of inactivity. The first request after idle wakes it in ~2–5 seconds. This is expected behaviour on the free tier.

### Secondary — Docker Compose + Cloudflare Tunnel (Local)
- **URL:** `https://tutorials-diane-dogs-vocational.trycloudflare.com` *(changes on cloudflared restart)*
- **Requires:** Docker Desktop running + cloudflared daemon on the host machine
- **LLM:** Gemini Flash primary → Ollama (`qwen3.5:4b`) → SemanticRuleExtractor fallback
- **STT:** Faster-Whisper (local, offline) → Gemini Audio → Web Speech

---

## 2. Railway Cloud Architecture

```text
User Browser (Mobile / Desktop)
  │  HTTPS (/)  |  HTTPS (/api/*)  |  WSS (/ws/speech)
  ▼
Railway Edge  (us-west2 → sin1 CDN hop)
  ▼  TLS terminated, forwarded to container
Single Container: vivasayi-ai (Dockerfile.railway)
  ├── Node 20 Alpine build stage → React Vite SPA bundle (/app/static/)
  ├── Python 3.10-slim runtime
  │     ├── FastAPI + Uvicorn (port $PORT, single worker)
  │     ├── Gemini Flash NLU (gemini-3-flash-preview via google-genai SDK)
  │     ├── Gemini Audio STT (gemini-3.1-flash-lite-preview) → Web Speech fallback
  │     ├── SQLite 3 + FTS5 at /app/data/vivasayi.db (Railway volume)
  │     ├── All 27 backend tools (weather, market, RAG, expenses, revenue, profit...)
  │     └── TNAU RAG corpus (12 records, FTS5 indexed on startup)
  └── Static SPA served by FastAPI StaticFiles from /app/static/
      └── SPA catch-all: any non-/api path → /app/static/index.html

Railway Volume: vivasayi-data (500 MB) → /app/data (persistent across deploys)
```

---

## 3. Railway Deployment Configuration

### Service Identifiers
| Field | Value |
|---|---|
| Project ID | `1519dbe8-228a-4005-906f-ba15379c0432` |
| Service ID | `51a3a4cb-d168-4b9a-a51e-cb1b12caa820` |
| Environment ID | `01abdbb1-a71a-431f-a231-d601efb280fe` |
| Volume ID | `d4344688-07c3-4ed6-a85d-556974ed5bde` |

### Environment Variables (Railway Production)
| Variable | Value | Notes |
|---|---|---|
| `GEMINI_API_KEY` | `****` | From Railway secret store (never committed) |
| `GEMINI_MODEL` | `gemini-3-flash-preview` | NLU + function calling |
| `GEMINI_STT_MODEL` | `gemini-3.1-flash-lite-preview` | Audio transcription |
| `STT_PROVIDER` | `gemini` | Disables Faster-Whisper (not installed in cloud image) |
| `DATABASE_PATH` | `/app/data/vivasayi.db` | Mounted on Railway volume |
| `STATIC_DIR` | `/app/static` | React SPA build output |
| `HOST` | `0.0.0.0` | Bind all interfaces |
| `PORT` | `8000` | (Railway overrides with `$PORT`) |
| `UVICORN_RELOAD` | `false` | No file-watcher in production |
| `CORS_ORIGINS` | `https://vivasayi-ai-production.up.railway.app` | |
| `CORS_ORIGIN_REGEX` | `^https://[a-z0-9-]+\.up\.railway\.app$` | |
| `GEMINI_TIMEOUT` | `12.0` | NLU request timeout (seconds) |

### Service Settings
- `sleepApplication: true` (required by Railway Free plan)
- `healthcheckPath: /health`
- `healthcheckTimeout: 60s`
- `restartPolicy: ON_FAILURE (5 retries)`
- Build: `Dockerfile.railway` (single-container, root context)
- Source: `joeldeva/vivasayi-ai@master` (auto-deploys on push)

---

## 4. Redeploy Instructions

### Option A — Railway (Cloud, Persistent, Recommended)
```bash
# 1. Clone repo
git clone https://github.com/joeldeva/vivasayi-ai.git
cd vivasayi-ai

# 2. Push changes — Railway auto-deploys from master
git push origin master

# 3. Or trigger redeploy via Railway MCP / Dashboard
# railway redeploy --service vivasayi-ai

# 4. Verify deployment
curl https://vivasayi-ai-production.up.railway.app/api/health
```

### Option B — Docker Compose Zero-Config (Local / Hackathon Judge)
```bash
git clone https://github.com/joeldeva/vivasayi-ai.git
cd vivasayi-ai
# No .env file required — all features start with safe defaults
docker compose up --build
# Open: http://localhost:5173
```

### Option C — Docker Compose + Cloudflare HTTPS Tunnel
```bash
docker compose up --build -d
cloudflared tunnel --url http://127.0.0.1:5173 --no-autoupdate
# Public HTTPS URL printed in cloudflared output
```

---

## 5. Local Architecture (compose.yaml)

```text
User Browser (Mobile / Desktop)
  │  HTTP (/)  |  HTTP (/api/*)  |  WS (/ws/speech)
  ▼
vivasayi-frontend (Nginx Alpine :80 → host 5173)
  │  • Gzip + immutable asset caching
  │  • Security headers (Permissions-Policy: microphone=(self), nosniff, Referrer-Policy)
  │  • WebSocket Upgrade proxy + X-Forwarded-Proto
  ▼
vivasayi-backend (FastAPI + Uvicorn :8000)
  ├── Faster-Whisper CPU STT (tiny, int8, cpu_threads≤4)  OR  Gemini Audio STT
  ├── Gemini Flash NLU (gemini-3-flash-preview) → Ollama (qwen3.5:4b) → SemanticRuleExtractor
  ├── SQLite 3 + FTS5 at /app/data/vivasayi.db (Docker volume vivasayi_data)
  ├── Open-Meteo Live Weather (30 min cache)
  └── AGMARKNET snapshot + data.gov.in (dated when API key omitted)
```

---

## 6. Production Hardening Applied

| Hardening | Implementation |
|---|---|
| Zero-config startup | All env vars have safe defaults; missing keys never crash the app |
| Security headers | `nosniff`, `Permissions-Policy: microphone=(self)`, `Referrer-Policy` |
| CORS lockdown | Explicit allow-list + regex; evil origins blocked (`ACAO: None`) |
| API key safety | Server-side only; never logged, never exposed to frontend |
| DB persistence | Docker volume `vivasayi_data` / Railway volume `vivasayi-data` at `/app/data` |
| Input validation | Pydantic schemas on all API endpoints; SQL parameterized queries |
| Rate limit protection | 30s cooldown on Gemini 429; 60s on auth errors; async timeouts |
| Restart policy | `ON_FAILURE (5 retries)` on Railway; `restart: unless-stopped` in compose |
| Healthcheck | `/health` → `200 OK` with provider status; Docker + Railway probe |
| CPU bounding | `cpu_threads=min(4, cpu_count)`, `num_workers=1` for predictable latency |

---

## 7. E2E Test Results — Railway Deployment

Tested against `https://vivasayi-ai-production.up.railway.app` (2026-11-30):

### HTTP & Security
| Test | Result |
|---|---|
| `GET /` → 200 OK | ✅ |
| `Permissions-Policy: microphone=(self)` | ✅ |
| `X-Content-Type-Options: nosniff` | ✅ |
| `Referrer-Policy` header present | ✅ |
| Evil origin CORS blocked | ✅ (`ACAO: None` for `evil.example.com`) |
| `GET /api/health` → 200 OK | ✅ |
| `gemini_configured: true` | ✅ |
| `gemini_model: gemini-3-flash-preview` | ✅ |
| `active_llm_model: Gemini (gemini-3-flash-preview)` | ✅ |
| `registered_tools_count: 27` | ✅ |
| `GET /api/dashboard` → 200 OK | ✅ |

### WebSocket & NLU (All 8 flows)

> [!NOTE]
> Financial, memory and navigation commands are **intentionally routed to the deterministic rule engine** (not Gemini) to guarantee correct arithmetic and prevent LLM hallucination of prices or amounts. Gemini handles open-ended natural language queries (weather, market lookups, crop info). This is a safety feature by design.

| Flow | Tool Called | NLU Provider | Notes |
|---|---|---|---|
| Farm memory save | `update_farm_memory` | ✅ rule_engine (safe) | Deterministic fast-path (by design) |
| Weather query | `get_weather` | ✅ **Gemini** | Open-ended NLU → Gemini |
| Crop advisory (RAG) | `get_crop_advisory` | ✅ rule_engine (safe) | Rule-matched for RAG slot-filling |
| Market prices | `get_market_prices` | ✅ **Gemini** | Open-ended NLU → Gemini |
| Batch expense entry | `record_expenses_batch` | ✅ rule_engine (safe) | Financial write, never LLM arithmetic |
| Sale recording | `record_sale` | ✅ rule_engine (safe) | Financial write, never LLM arithmetic |
| Dashboard navigation | `navigate_dashboard` | ✅ rule_engine (safe) | Deterministic fast-path |
| Profit analysis | `analyze_farm_profit` | ✅ rule_engine (safe) | Financial calculation, never LLM arithmetic |

### Resource Usage (Railway Free)
| Metric | Value |
|---|---|
| Memory | ~57–80 MB / 512 MB limit |
| CPU (idle) | 0.0003 vCPU |
| Disk (SQLite volume) | < 1 MB / 500 MB |
| Image size | ~296 MB (cloud profile, no Whisper) |
| Cold start | ~2–5 s (sleep mode wake) |

---

## 8. Known Limitations & Service Dependencies

| Limitation | Detail |
|---|---|
| Railway sleep mode | Free plan sleeps after ~5 min idle; first request wakes in 2–5s |
| Gemini API quota | Shared `gemini-3-flash-preview` free tier; 429 triggers 30s fallback |
| Gemini STT model | `gemini-3.1-flash-lite-preview` (confirmed working); browser Web Speech is the fallback |
| Market prices | Live data requires `DATA_GOV_API_KEY`; dated snapshot used when key absent |
| Wispr Flow | Requires `WISPR_API_KEY`; gracefully shows "Key not set" |
| Ollama / local LLM | Not available in Railway cloud image (zero disk space for model weights) |
| Faster-Whisper | Not installed in `requirements-cloud.txt`; Web Speech is the cloud STT fallback |

---

## 9. Hackathon Demo Instructions

1. Open **`https://vivasayi-ai-production.up.railway.app`** in Chrome / Edge (desktop or mobile).
2. The first load may take 3–5 seconds if the service was sleeping.
3. Grant microphone permission when prompted.
4. Tap the **Voice Orb** once to activate continuous hands-free mode.
5. Follow [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md) entirely by voice:
   - Set farm profile and plots
   - Ask weather, check market prices (shows "Key not set" for live API)
   - Log Tanglish expenses with Tamil confirmation ("சரி")
   - Inspect Profit & Loss, break-even analysis
   - Switch dashboard views by voice

---

## 10. Gemini Model Notes

> [!WARNING]
> `gemini-2.5-flash` returns **404 NOT_FOUND** for new Google AI Studio API keys.
> `gemini-3.8-flash` and `gemini-flash-latest` return **503 UNAVAILABLE** intermittently.

**Confirmed working models (2026-11-30):**
| Model | Purpose | Status |
|---|---|---|
| `gemini-3-flash-preview` | NLU / function calling | ✅ Working |
| `gemini-3.1-flash-lite-preview` | Audio STT | ✅ Working |
| `gemini-2.5-flash` | (deprecated for new keys) | ❌ 404 |
| `gemini-3.8-flash` | (intermittent) | ⚠️ 503 |

Both model names are configurable via `GEMINI_MODEL` and `GEMINI_STT_MODEL` env vars without code changes.
