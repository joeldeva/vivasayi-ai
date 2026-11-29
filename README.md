# 🌾 Vivasayi AI — Voice-Only Agricultural Assistant (Phase 1)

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
> **Zero Configuration & Safe Defaults**: All environment variables have safe defaults. Missing API keys will **never** cause startup failures or crashes. The app automatically operates in browser-native **Web Speech API fallback mode**, announces and displays **"Key not set"**, and remains 100% functional.

---

## 🚀 Key Architectural Features

- **Docker Compose & Persistent Volumes:** Multi-container deployment (`compose.yaml`) with Nginx reverse proxy, FastAPI backend, and persistent SQLite database volume (`vivasayi_data`).
- **Wispr Flow Realtime WebSocket API:** Streams 16kHz mono 16-bit linear PCM audio over WebSockets directly to the backend proxy, which connects upstream to Wispr Flow (`wss://platform-api.wisprflow.ai/api/v1/dash/ws`).
- **Web Speech API Fallback:** Seamless fallback when `WISPR_API_KEY` is not provided or if external networks are unreachable.
- **Graceful "Key not set" Announcement & Indicator:** When external API keys are unavailable, the assistant announces the fallback status aloud via TTS and displays a clear status badge without hindering the voice loop.
- **Multilingual & Code-Mixed Support:** Full support for Tamil (`ta-IN`), English (`en-US`), and code-mixed speech.
- **Hands-Free Continuous Voice Loop:** After tapping the orb once to grant microphone permission and activate the session, no further touches are required:
  $$\text{LISTENING} \longrightarrow \text{THINKING} \longrightarrow \text{SPEAKING} \longrightarrow \text{LISTENING}$$
- **Energy-Based Voice Activity Detection (VAD):** Reuses DSP energy-based silence detection from [Rasa Voice Interface](https://github.com/RasaHQ/rasa-voice-interface), detecting 1.4s of trailing silence to finalize speech automatically.
- **Anti-Self-Hearing Mechanism:** Hardware WebRTC echo cancellation + microphone state gating during TTS playback + 350ms acoustic cooldown to avoid room reverberation.
- **Spoken Voice Commands:**
  - `stop` / `நிறுத்து` — Pauses the assistant, gives a goodbye response, and transitions to idle.
  - `repeat` / `மீண்டும் சொல்லு` — Re-speaks the last assistant message.
  - `continue` / `தொடர்` — Confirms and resumes active listening.
  - `change language` / `மொழி மாற்று` — Toggles active language dynamically.
- **Zero-Input Agricultural UI:** Mobile-first green and cream palette (`#166534`, `#fdf9e8`), large glowing voice orb with animated audio wave rings, live transcript displays, and status indicators. **No text inputs.**

---

## 🛠️ Project Structure

```
WISPR/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── db.py                # Persistent SQLite database module
│   │   └── main.py              # FastAPI app, Wispr Flow WebSocket proxy, demo responses
│   ├── Dockerfile               # Python 3.10-slim backend container
│   ├── requirements.txt         # FastAPI, uvicorn, websockets, python-dotenv, httpx
│   └── run.py                   # Server launcher
├── frontend/
│   ├── public/
│   │   └── audioProcessorWorklet.js  # AudioWorklet processor module
│   ├── src/
│   │   ├── components/
│   │   │   ├── LanguageBadge.jsx    # Language selector badge & Key not set indicator
│   │   │   ├── StatusIndicator.jsx  # Listening/Thinking/Speaking dots
│   │   │   ├── Transcript.jsx       # Live transcript & assistant response
│   │   │   └── VoiceOrb.jsx         # Large animated glowing voice orb
│   │   ├── hooks/
│   │   │   ├── useAudioRecorder.js  # 16kHz PCM capture, base64 encoder & energy VAD
│   │   │   ├── useSpeechSynthesis.js# TTS playback & voice selection
│   │   │   └── useVoiceLoop.js      # Voice loop state machine & command handler
│   │   ├── App.jsx                  # Main view
│   │   ├── index.css                # Tailwind CSS + custom orb animations
│   │   └── main.jsx                 # React root mount
│   ├── Dockerfile               # Multi-stage build (Node 20 -> Nginx alpine)
│   ├── nginx.conf               # Reverse proxy for static assets, /ws and /api
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.js
├── compose.yaml                 # Docker Compose specification
├── .env.example                 # Configuration template with safe defaults
├── .gitignore
├── AGENTS.md                    # Mandatory system rules & agent context guide
├── PROGRESS.md                  # Implementation checklist and verification audit
└── README.md
```

---

## ⚙️ Running Locally (Without Docker)

If you prefer running without Docker:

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
2. Tap the large green voice orb once in the center.
3. Grant microphone permission when prompted.
4. If `WISPR_API_KEY` is not set, the assistant announces and displays `"Key not set • Web Speech Fallback"`.
5. Speak naturally in English, Tamil, or Tanglish:
   - *"What fertilizer should I use for paddy crops?"*
   - *"பயிர்களுக்கு எந்த உரம் நல்லது?"*
6. Pause for 1.4 seconds. The assistant transitions automatically:
   - **Listening** $\rightarrow$ **Thinking** $\rightarrow$ **Speaking** (`[DEMO] ...`) $\rightarrow$ **Listening** (hands-free auto-resume!).
7. Try hands-free spoken commands:
   - *"Repeat"* $\rightarrow$ Re-speaks the answer.
   - *"Change language"* $\rightarrow$ Switches to Tamil/English.
   - *"Stop"* $\rightarrow$ Pauses the assistant.

---

## 📄 License

MIT License. Built for farmers with ❤️.
