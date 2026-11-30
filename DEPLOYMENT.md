# 🚀 Vivasayi AI — Production Deployment Guide & Infrastructure Report

## 1. Live Public Deployment Details

- **Public HTTPS Application URL:** `https://tutorials-diane-dogs-vocational.trycloudflare.com`
- **Public WebSocket Endpoint:** `wss://tutorials-diane-dogs-vocational.trycloudflare.com/ws/speech`
- **Health & Provider Status API:** `https://tutorials-diane-dogs-vocational.trycloudflare.com/api/health`
- **Dashboard Snapshot API:** `https://tutorials-diane-dogs-vocational.trycloudflare.com/api/dashboard`
- **GitHub Repository:** [`https://github.com/joeldeva/vivasayi-ai`](https://github.com/joeldeva/vivasayi-ai)

> [!IMPORTANT]
> **Quick Tunnel Uptime & Persistence Note:** The active `trycloudflare.com` HTTPS endpoint tunnels securely to this machine's hardened Docker stack (`vivasayi-frontend` + `vivasayi-backend` + `vivasayi_data` SQLite volume + `whisper_cache` + host `Ollama qwen3.5:4b`). It runs at **$0/month**, requires the host Docker Engine and `cloudflared` daemon to remain online, and assigns a new `.trycloudflare.com` URL if `cloudflared` is restarted. For a static 24/7 URL, bind a Cloudflare Named Tunnel (`cloudflared tunnel login`) or deploy to a persistent cloud host with a disk volume.

---

## 2. Deployed Production Architecture

```text
User Browser (Mobile / Desktop — Separate Incognito Session Verified)
  │  HTTPS (/)  |  HTTPS (/api/*)  |  WSS (/ws/speech)
  ▼
Cloudflare Edge TLS Termination (*.trycloudflare.com)
  ▼  (QUIC / HTTP2 encrypted tunnel)
vivasayi-frontend (Nginx Alpine :80 -> host 5173)
  │  • Gzip compression + immutable asset caching (/assets/)
  │  • Security headers: X-Content-Type-Options: nosniff, Referrer-Policy, Permissions-Policy: microphone=(self)
  │  • Forwards X-Forwarded-Proto & WebSocket Upgrade headers
  ▼
vivasayi-backend (FastAPI + single-worker Uvicorn :8000, healthy)
  ├── Faster-Whisper CPU STT (Systran/faster-whisper-tiny, int8, bounded cpu_threads=4)
  ├── Hybrid NLU: Host Ollama (qwen3.5:4b via host.docker.internal:11434) + Deterministic Rule Engine
  ├── SQLite 3 + FTS5 Persistent DB (/app/data/vivasayi.db on Docker volume `vivasayi_data`)
  ├── Open-Meteo Live Weather & Geocoding (with 30m TTL cache)
  └── AGMARKNET / data.gov.in Market Prices (dated 2026-11-28 snapshot when API key omitted)
```

---

## 3. Platform Evaluation & Hosting Cost Breakdown

| Platform Option | Estimated Cost | Suitability for Full Stack (Whisper + SQLite + 4B LLM) | Decision |
|---|---|---|---|
| **Docker Compose + Cloudflare Tunnel (Active)** | **$0.00 / month** | Runs full `faster-whisper-tiny` (`154.9 MiB` backend RAM), Nginx (`10.64 MiB` frontend RAM), SQLite persistent volume, and host `Ollama qwen3.5:4b` natively over public HTTPS/WSS. | **Selected (Best Zero-Cost Fit)** |
| Cloudflare Named Tunnel (`cloudflared tunnel login`) | **$0/mo** (+ ~$10/yr custom domain) | Gives permanent custom HTTPS domain while keeping Whisper, SQLite volume, and local LLM free on host hardware. | Recommended zero-cost permanent upgrade |
| Railway / Render Hobby + Persistent Disk | ~$5–$20/mo (RAM-bound) | Hosts backend/frontend & SQLite cleanly, **cannot** fit 4.2B local LLM on free 512MB tier without external paid LLM API or >=8GB VM. | Requires cloud billing + CLI auth |

---

## 4. Production Hardening & Performance Tuning Applied

- **Zero Reload Overhead ([`backend/run.py`](backend/run.py)):** Disabled `uvicorn --reload` in production containers (`UVICORN_RELOAD=false`), eliminating duplicate file-watcher processes.
- **CPU Thread Bounding ([`backend/app/whisper_engine.py`](backend/app/whisper_engine.py)):** Configured `cpu_threads=min(4, os.cpu_count() or 2)` and `num_workers=1` for predictable container latency (`154.9 MiB` RAM footprint).
- **CORS & WebSocket Security ([`backend/app/main.py`](backend/app/main.py), [`compose.yaml`](compose.yaml)):** Explicit local origins + `CORS_ORIGIN_REGEX=^https://[a-z0-9-]+\.trycloudflare\.com$`, with `allow_credentials` disabled whenever wildcard `*` is used. Verified disallowed origins (`https://evil.example.com`) receive no `Access-Control-Allow-Origin` header.
- **Nginx TLS Proxy & Mic Permissions ([`frontend/nginx.conf`](frontend/nginx.conf)):** Configured `Permissions-Policy: microphone=(self)`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, gzip compression, immutable Vite bundle caching, and `X-Forwarded-Proto $scheme`.
- **Docker Healthchecks ([`compose.yaml`](compose.yaml)):** Added `/health` probes on both containers with `depends_on: backend: condition: service_healthy`.
- **Zero-Config Preserved:** All `.env` requirements remain strictly optional; missing `WISPR_API_KEY` and `DATA_GOV_API_KEY` report `"Key not set"` honestly on the live deployment.

---

## 5. Production Test Verification Results (Fresh Incognito Session)

Tested directly against `https://tutorials-diane-dogs-vocational.trycloudflare.com` with fresh incognito Chrome profiles and live WSS WebSocket clients:

1. **HTTPS & Security Headers:** `GET /` and `GET /api/health` returned `200 OK`, `X-Content-Type-Options: nosniff`, `Permissions-Policy: microphone=(self)`, `active_stt: "faster-whisper"`, `registered_tools_count: 27`, and blocked `https://evil.example.com` CORS requests.
2. **WSS Full Voice Pipeline Over Edge Tunnel:**
   - **Farm Memory (`en`/`ta`):** Saved `Muthu`, `Thanjavur`, `4 acres paddy in Kaveri plot` -> verified Overview view & auto-hydration.
   - **Weather (`ta`):** `"இன்று மழை வருமா?"` -> auto-hydrated Thanjavur and navigated to `weather` view.
   - **Market (`ta`):** `"தக்காளி சந்தை விலை என்ன?"` -> navigated to `market`, confirmed `api_key_status: "Key not set"` and dated snapshot prices.
   - **Crop Advisory RAG (`ta`):** `"நெல் குலை நோய் இலைப் புள்ளி தூர் கட்டும் பருவம் தஞ்சாவூர்"` -> navigated to `advisory` with TNAU grounded citations.
   - **Tanglish Multi-Expense & Confirmation:** `"Paddy ku urea 1200 rs and coolie 800 rs spent yesterday"` -> confirmed with `"சரி"` -> saved `₹2,000.0` atomically to SQLite.
   - **Profit Engine:** `"Open profit"` -> deterministically computed `total_expenses: 2000.0`, `total_booked_revenue: 15000.0`, `total_booked_profit_loss: 13000.0`, `overall_margin_pct: 86.7%`.
   - **Cleanup:** Reverted temporary test writes cleanly via `"Undo"`, `"Delete Kaveri plot"`, and `"Delete my farm profile"`.
3. **Separate Browser UI Verification:** Fresh `--incognito` Chromium captures verified Desktop (`1440×1200`) and Mobile (`520×1100`) layouts render all 7 tabs, KPIs (`₹15,000` Booked Sales = `₹15,000` Net Profit), cream/forest-green styling, and honest provider/key badges.

---

## 6. Redeployment & Zero-Config Startup Instructions

### Option A — Re-run Zero-Config Stack + Public HTTPS Tunnel
```bash
git clone https://github.com/joeldeva/vivasayi-ai.git
cd vivasayi-ai
docker compose up --build -d
cloudflared tunnel --url http://127.0.0.1:5173 --no-autoupdate
```

### Option B — Local Judge Launch (Offline / Zero Configuration)
```bash
docker compose up --build
# Open http://localhost:5173
```

---

## 7. Final Hackathon Demo Instructions (Live HTTPS)

1. Open the public HTTPS URL in Chrome or Edge (Desktop or Mobile) — HTTPS grants browser microphone permission cleanly outside localhost.
2. Tap the **Voice Orb** once to activate hands-free continuous mode (`Listening -> Thinking -> Speaking -> Listening`).
3. Follow [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md) completely by voice: set profile & plots, ask weather, check market (`Key not set` + dated snapshot), log Tanglish expenses with `"சரி"` confirmation, inspect Profit & Loss, and switch dashboard views/date filters by voice alone.
