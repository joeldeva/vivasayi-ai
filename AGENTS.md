# 🤖 AGENTS.md — Developer & AI Agent Context Guide

This document provides system design context, component architectures, and integration specifications for AI agents and human developers maintaining or extending **Vivasayi AI**.

---

## 🌾 Project Vision & Phase 1 Scope

Vivasayi AI is a voice-first conversational AI tailored for Indian farmers, starting with Tamil Nadu. The primary UX constraint is **complete hands-free voice interaction**: after the farmer taps the screen once to activate the microphone, the system must maintain an unbroken voice loop.

### Strict Phase 1 Boundary
Phase 1 focuses exclusively on the **Voice Loop Pipeline**:
- Microphone ingestion $\rightarrow$ Streaming STT (Wispr Flow / Web Speech) $\rightarrow$ VAD $\rightarrow$ Demo agricultural response $\rightarrow$ TTS playback $\rightarrow$ Auto-resumed listening.
- **Do not introduce database layers, complex LLM chains, authentication, or external agricultural APIs in Phase 1.** All responses must be clearly labelled demo responses (`[DEMO] ...`).

---

## 🧩 Architectural Design & Component Reuse

### 1. Wispr Flow WebSocket Integration
- **Official Docs Reference:** `https://api-docs.wisprflow.ai/websocket_quickstart`
- **Protocol:**
  - WebSocket URL: `wss://platform-api.wisprflow.ai/api/v1/dash/ws?api_key=Bearer%20<KEY>`
  - Initial handshake: Client connects $\rightarrow$ backend forwards start config:
    ```json
    {
      "type": "start",
      "language": "ta",
      "context": {
        "app": { "name": "Vivasayi AI", "type": "ai" },
        "dictionary_context": ["Vivasayi", "விவசாயி", "paddy", "ragi", "urad", "neem", "drip irrigation", "NPK"]
      }
    }
    ```
  - Audio packet streaming:
    ```json
    {
      "type": "append",
      "audio": "<base64_pcm_int16_little_endian>",
      "position": 0
    }
    ```
  - Stream termination:
    ```json
    {
      "type": "commit",
      "total_packets": 24
    }
    ```
  - Incoming transcriptions:
    - Interim: `{"type": "transcription", "is_final": false, "text": "..."}`
    - Final: `{"type": "transcription", "is_final": true, "text": "..."}`
- **Security:** The `WISPR_API_KEY` is maintained strictly server-side in `backend/app/main.py` and never forwarded to client browsers.

### 2. Rasa Voice Interface Component Reuse
- **Reference:** `https://github.com/RasaHQ/rasa-voice-interface`
- **Audio Capture & PCM Conversion:** Reused the Float32-to-Int16 PCM conversion logic (`floatTo16BitPCM`) from Rasa's WebAudio recorder pattern, ensuring exact compliance with 16kHz linear16 format required by speech models.
- **Energy-Based VAD:** Reused Rasa's energy integration concept from `src/assets/lib/vad.js`: computing RMS over audio slices, tracking signal threshold offsets, and detecting 1.4s of trailing silence to finalize speech automatically.
- **Anti-Self-Hearing State Gating:** Reused Rasa's state-gating model: during the `SPEAKING` state, microphone tracks are deactivated and Web Speech recognition is aborted, preventing the microphone from transcribing the assistant's own voice.

---

## 🔄 State Machine & Voice Loop Lifecycle

The state machine is managed in `frontend/src/hooks/useVoiceLoop.js`:

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> LISTENING: User taps orb
    LISTENING --> THINKING: VAD detects 1.4s silence / commit
    THINKING --> SPEAKING: Backend sends demo response / command handled
    SPEAKING --> LISTENING: TTS onend fires + 350ms echo cooldown
    LISTENING --> IDLE: Spoken command "stop"
    SPEAKING --> IDLE: Spoken command "stop"
```

### Voice Command Parser
Commands are parsed client-side using regex in `useVoiceLoop.js`:
- **`stop`**: `/\b(stop|halt|quit|exit|நிறுத்து|நில்|முடியும்)\b/i`
- **`repeat`**: `/\b(repeat|again|say again|once more|மீண்டும் சொல்லு|மீண்டும்|மறுபடியும்)\b/i`
- **`continue`**: `/\b(continue|proceed|keep going|தொடர்|தொடருங்கள்|பேசு)\b/i`
- **`change language`**: `/\b(change language|switch language|மொழி மாற்று|மொழி|speak in tamil|speak in english|தமிழில் பேசு|ஆங்கிலத்தில் பேசு)\b/i`

---

## 🎨 UI Guidelines

- **Mobile First:** Designed for 360px–420px viewport widths commonly found on budget Android devices used by farmers.
- **Agricultural Color Palette:**
  - Background: Gradient from `#166534` (Tailwind `agri-green-800`) to `#14532d` (`agri-green-900`).
  - Text & Highlights: `#fefdf8` (`agri-cream-50`) and `#fdf9e8` (`agri-cream-100`).
  - Accent / Orb glow: `#22c55e` (`agri-green-500`) and `#4ade80` (`agri-green-400`).
- **No Text Inputs:** The interface contains **zero text input fields** or virtual keyboard triggers.

---

## 🔮 Phase 2 Roadmap & Extension Points

When transitioning to Phase 2:
1. **Agent Backend:** Replace `get_demo_response()` in `backend/app/main.py` with an async LLM pipeline (e.g. Gemini 1.5 Pro / Flash).
2. **Agricultural Tools:** Plug in Tamil Nadu agricultural datasets:
   - Market prices (Mandi API)
   - Weather forecasts (IMD / OpenWeather)
   - Crop disease identification (multimodal image analysis)
   - Government schemes (PM-KISAN, TN Agriculture Department subsidies)
3. **Audio Streaming TTS:** Integrate high-quality Tamil neural TTS (e.g., IndicTTS, ElevenLabs, or Google Cloud TTS) streamed via WebSocket binary frames.
