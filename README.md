# 🌾 Vivasayi AI — Voice-Only Agricultural Assistant (Phase 1)

Vivasayi AI is a voice-only conversational assistant designed for farmers. It provides an accessible, mobile-first voice interface with zero required manual interaction after the initial tap to activate.

Phase 1 establishes the complete, production-grade **end-to-end voice loop** supporting Tamil, English, and code-mixed speech, powered by the **Wispr Flow WebSocket API** with automatic **Web Speech API fallback**.

---

## 🚀 Key Highlights & Architecture

- **Wispr Flow Realtime WebSocket API:** Streams 16kHz mono 16-bit linear PCM audio over WebSockets directly to the backend proxy, which streams to Wispr Flow (`wss://platform-api.wisprflow.ai/api/v1/dash/ws`).
- **Web Speech API Fallback:** When a Wispr API key is not configured, or if network disruption occurs, the assistant seamlessly falls back to the browser-native Web Speech API (`SpeechRecognition`).
- **Multilingual & Code-Mixed Support:** Full support for Tamil (`ta-IN`), English (`en-US`), and code-mixed Tamil/English speech.
- **Hands-Free Continuous Voice Loop:** After tapping the orb once to grant microphone permission and activate the session, no further touches are required. The assistant continuously cycles:
  $$\text{LISTENING} \longrightarrow \text{THINKING} \longrightarrow \text{SPEAKING} \longrightarrow \text{LISTENING}$$
- **Energy-Based Voice Activity Detection (VAD):** Reuses and modernizes the DSP energy-based silence detection patterns from [Rasa Voice Interface](https://github.com/RasaHQ/rasa-voice-interface), detecting 1.4s of trailing silence to finalize speech automatically.
- **Anti-Self-Hearing & Echo Cancellation:**
  1. **Hardware WebRTC Echo Cancellation:** `echoCancellation: true`, `noiseSuppression: true`, and `autoGainControl: true` configured on `getUserMedia`.
  2. **State Gating:** The microphone track and audio processor are detached or silenced during TTS playback, guaranteeing that the assistant never transcribes its own synthesized voice.
  3. **350ms Acoustic Cooldown:** A post-playback delay before resuming microphone ingestion guards against room reverberations and speaker tail echoes.
- **Spoken Voice Commands:**
  - `stop` / `நிறுத்து` — Pauses the assistant, gives a goodbye response, and transitions to idle.
  - `repeat` / `மீண்டும் சொல்லு` — Re-speaks the last assistant message.
  - `continue` / `தொடர்` — Confirms and resumes active listening for farm questions.
  - `change language` / `மொழி மாற்று` / `switch to Tamil` / `English` — Toggles active language dynamically.
- **Mobile-First Agricultural UI:** Green and cream palette (`#166534`, `#fdf9e8`), large glowing voice orb with animated audio wave rings, live partial and final transcript displays, and listening/thinking/speaking status indicators. **No text inputs.**
- **Server-Side API Key Protection:** The Wispr API key is kept securely on the FastAPI backend and never exposed to the client.

---

## 🛠️ Tech Stack

- **Frontend:** React 19, Vite, Tailwind CSS, Web Audio API (`AudioContext`, `ScriptProcessorNode`), Web Speech API (`SpeechSynthesis`, `SpeechRecognition`).
- **Backend:** Python 3.10+, FastAPI, WebSockets (`websockets`, `uvicorn`), `python-dotenv`.
- **Speech Recognition:** Wispr Flow WebSocket API (`wss://platform-api.wisprflow.ai`) with Web Speech API fallback.

---

## 📂 Project Structure

```
WISPR/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   └── main.py              # FastAPI app, Wispr Flow WebSocket proxy, demo responses
│   ├── .env.example             # Backend configuration template
│   ├── .env                     # Local environment settings
│   ├── requirements.txt         # Python dependencies
│   └── run.py                   # Server entrypoint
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
│   │   │   ├── useSpeechSynthesis.js# TTS playback & voice selection
│   │   │   └── useVoiceLoop.js      # Voice loop state machine & command handler
│   │   ├── App.jsx                  # Main application view
│   │   ├── index.css                # Tailwind base + custom orb animations
│   │   └── main.jsx                 # React root mount
│   ├── index.html                   # Mobile viewport, Tamil & Inter Google fonts
│   ├── package.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   └── vite.config.js               # Dev server with proxy to FastAPI WebSocket
├── .env.example
├── .gitignore
├── AGENTS.md                        # Architecture & agent maintenance guide
├── PROGRESS.md                      # Phase 1 milestones and status checklist
└── README.md
```

---

## ⚙️ Installation & Setup

### 1. Prerequisites

- Python 3.10 or higher
- Node.js 18 or higher (with npm)
- A modern web browser with microphone access (Chrome, Edge, Safari, Firefox)

### 2. Backend Setup

```bash
# Navigate to backend directory
cd backend

# Create a Python virtual environment (optional but recommended)
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment variables (optional: add your WISPR_API_KEY)
cp .env.example .env
```

To configure Wispr Flow, open `backend/.env` and insert your key:
```env
WISPR_API_KEY=Bearer fl-your_actual_key_here
STT_PROVIDER=wispr
```
*Note: If `WISPR_API_KEY` is omitted or empty, the backend and frontend automatically operate in **Web Speech API fallback mode** without error.*

Run the backend:
```bash
python run.py
```
Backend will start on `http://localhost:8000` with WebSocket endpoint at `ws://localhost:8000/ws/speech`.

### 3. Frontend Setup

In a new terminal window:
```bash
# Navigate to frontend directory
cd frontend

# Install Node dependencies
npm install

# Start Vite development server
npm run dev
```
Frontend will be available at `http://localhost:5173`.

---

## 🎙️ Testing the Voice Loop

1. Open `http://localhost:5173` on your browser or mobile device.
2. Tap the large green voice orb in the center.
3. Grant microphone permission when prompted.
4. **Speak naturally in English, Tamil, or Tanglish:**
   - *"What fertilizer should I use for paddy crops?"*
   - *"பயிர்களுக்கு எந்த உரம் நல்லது?"*
5. Stop speaking for ~1.4 seconds.
6. Observe the transition:
   - **Listening** (pulsing green rings) $\rightarrow$ **Thinking** (golden spinning ring) $\rightarrow$ **Speaking** (glowing audio wave, speaks labelled demo response: `[DEMO] ...`) $\rightarrow$ **Listening** (automatically resumes!).
7. Try spoken commands without touching the screen:
   - *"Repeat"* $\rightarrow$ re-speaks the answer.
   - *"Change language"* $\rightarrow$ toggles to Tamil/English.
   - *"Stop"* $\rightarrow$ says goodbye and pauses the assistant.

---

## 📄 License

MIT License. Built for farmers with ❤️.
