# 🌾 Vivasayi AI — Voice-Only Agricultural Assistant

Vivasayi AI is a voice-only conversational assistant designed for Indian farmers, starting with Tamil Nadu. It provides an accessible, mobile-first voice interface with zero required manual interaction after the initial tap to activate.

---

## ⚡ 1-Command Startup (Docker Compose)

The entire application starts with a single command with **zero manual configuration, no `.env` file, and no API keys required**:

```bash
docker compose up --build
```

- **Frontend (Web Application):** [`http://localhost:5173`](http://localhost:5173)
- **Backend API & Health:** [`http://localhost:8000/health`](http://localhost:8000/health)
- **Interactions Audit:** [`http://localhost:8000/interactions`](http://localhost:8000/interactions)

> [!NOTE]
> **Zero Configuration & Safe Defaults**: All environment variables have safe defaults. Missing API keys will **never** cause startup failures or crashes. The app automatically defaults to **faster-whisper** (local CPU engine, discovering any existing model cache first), retains **Wispr Flow** as an optional cloud engine, and uses **Web Speech API** as fallback. Active providers and fallback status are reported honestly on the UI.

---

## 🚀 Key Architectural Features

- **Multi-Engine Speech Recognition Pipeline:**
  1. **Faster-Whisper (Local CPU Engine):** Powered by [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) (CTranslate2). Discovers and reuses pre-cached or installed models first.
  2. **Wispr Flow Realtime WebSocket API:** Optional cloud provider streaming 16kHz PCM audio when `WISPR_API_KEY` is supplied.
  3. **Web Speech API Fallback:** Seamless browser-native fallback if local engines or cloud connections are unavailable.
- **Honest Active Provider Reporting:** Never misrepresents fallback usage. Displays exact active STT engine (`Faster-Whisper`, `Wispr Flow`, or `Web Speech Fallback`) and active TTS voice directly on the UI.
- **Tamil TTS Voice & Engine Detection:** Detects available browser Tamil voices (e.g. Google தமிழ், Microsoft Valluvar) and reports fallback status if native Tamil TTS is unavailable.
- **Tamil, English & Tanglish / Code-Mixed Support:** Supports Tamil (`ta`), English (`en`), and automatic language detection for Tanglish code-mixed agricultural queries.
- **Hands-Free Continuous Voice Loop:** After tapping the orb once to grant microphone permission and activate the session, no further touches are required:
  $$\text{LISTENING} \longrightarrow \text{THINKING} \longrightarrow \text{SPEAKING} \longrightarrow \text{LISTENING}$$
- **Energy-Based Voice Activity Detection (VAD):** Reuses DSP energy-based silence detection from [Rasa Voice Interface](https://github.com/RasaHQ/rasa-voice-interface), detecting 1.4s of trailing silence to finalize speech automatically.
- **Anti-Self-Hearing Mechanism:** Hardware WebRTC echo cancellation + microphone state gating during TTS playback + 350ms acoustic cooldown to avoid room reverberation and self-transcription.
- **Spoken Voice Commands:**
  - `stop` / `நிறுத்து` — Pauses the assistant, gives a goodbye response, and transitions to idle.
  - `repeat` / `மீண்டும் சொல்லு` — Re-speaks the last assistant message.
  - `continue` / `தொடர்` — Confirms and resumes active listening.
  - `change language` / `மொழி மாற்று` — Toggles active language dynamically.
- **Docker Compose & Persistent Volumes:** Multi-container deployment (`compose.yaml`) with Nginx reverse proxy, FastAPI backend, persistent SQLite database volume (`vivasayi_data`), and persistent model cache (`whisper_cache`).
- **AGMARKNET / data.gov.in Market Intelligence:** Queries live daily mandi prices via `data.gov.in` (`9ef84268-d588-465a-a308-a864a43d0070`) when `DATA_GOV_API_KEY` is provided. If the key is omitted, gracefully displays/announces `"Key not set"` and uses an attributed downloaded AGMARKNET dataset (`backend/app/data/agmarknet_tn_snapshot.json`) with visible dates, normalized Quintal & Kg prices, and cross-market comparison tables.
- **Zero-Input Agricultural UI:** Mobile-first green and cream palette (`#166534`, `#fdf9e8`), large glowing voice orb with animated audio wave rings, live transcript displays, and status indicators. **No text inputs.**

---

## 🛠️ Project Structure

```
WISPR/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── db.py                # Persistent SQLite database module
│   │   ├── whisper_engine.py    # faster-whisper engine with local model discovery
│   │   └── main.py              # FastAPI app, WebSocket routers, provider resolution
│   ├── Dockerfile               # Python 3.10-slim backend with libgomp1
│   ├── requirements.txt         # FastAPI, faster-whisper, numpy, websockets
│   └── run.py                   # Server launcher
├── frontend/
│   ├── public/
│   │   └── audioProcessorWorklet.js  # AudioWorklet processor module
│   ├── src/
│   │   ├── components/
│   │   │   ├── LanguageBadge.jsx    # Language selector badge
│   │   │   ├── StatusIndicator.jsx  # Listening/Thinking/Speaking dots
│   │   │   ├── Transcript.jsx       # Live transcript & assistant response
│   │   │   └── VoiceOrb.jsx         # Large animated glowing voice orb
│   │   ├── hooks/
│   │   │   ├── useAudioRecorder.js  # 16kHz PCM capture, base64 encoder & energy VAD
│   │   │   ├── useSpeechSynthesis.js# TTS voice scanning & Tamil voice detection
│   │   │   └── useVoiceLoop.js      # Voice loop state machine & command handler
│   │   ├── App.jsx                  # Main view with honest provider reporting
│   │   ├── index.css                # Tailwind CSS + custom orb animations
│   │   └── main.jsx                 # React root mount
│   ├── Dockerfile               # Multi-stage build (Node 20 -> Nginx alpine)
│   ├── nginx.conf               # Reverse proxy for static assets, /ws and /api
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.js
├── compose.yaml                 # Docker Compose specification with persistent volumes
├── .env.example                 # Configuration template with safe defaults
├── .gitignore
├── AGENTS.md                    # Mandatory system rules & agent context guide
├── PROGRESS.md                  # Implementation checklist and verification audit
└── README.md
```

---

## ⚙️ Running Locally (Without Docker)

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

---

## 🎙️ Testing the Voice Loop

1. Open `http://localhost:5173` on Chrome, Edge, or mobile browser.
2. Observe the active badges:
   - `STT: Faster-Whisper (Local CPU) • Cached`
   - `TTS: Browser (Tamil: <Voice Name>)`
3. Tap the large green voice orb once to activate.
4. Speak naturally in English, Tamil, or Tanglish:
   - *"What fertilizer should I use for paddy crops?"*
   - *"பயிர்களுக்கு எந்த உரம் நல்லது?"*
5. Stop speaking for 1.4 seconds. The assistant transitions automatically:
   - **Listening** $\rightarrow$ **Thinking** $\rightarrow$ **Speaking** (`[DEMO] ...`) $\rightarrow$ **Listening** (unbroken hands-free continuation!).
6. Try hands-free spoken commands:
   - *"Repeat"* $\rightarrow$ Re-speaks the answer.
   - *"Change language"* $\rightarrow$ Switches to Tamil/English.
   - *"Stop"* $\rightarrow$ Pauses the assistant.

---

## 📄 License

MIT License. Built for farmers with ❤️.
