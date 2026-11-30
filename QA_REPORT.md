# Vivasayi AI — Production-Readiness QA Report

Audit date: 2026-11-30
Scope: zero-key and configured Docker startup, real audio, AI/tool execution, persistence, session isolation, reliability, security, and desktop/mobile browser automation.

## 1. Executive result

The application is launchable with one command and remains useful without credentials. The final no-`.env` gate started both containers, served the UI with HTTP 200, exposed all 27 tools, selected cached local Faster-Whisper, and reported Gemini, Wispr, and AGMARKNET as `Key not set`. The configured cloud profile used real Gemini Audio and Gemini NLU credentials without exposing them to the browser.

Automated result: **56/56 backend tests passed**, the Vite production build passed, and Chrome DevTools automation passed at **390×844** and **1440×1200** with no horizontal overflow, undersized buttons, or runtime errors.

## 2. Feature-wise results

| Feature | Result | Verification |
|---|---:|---|
| Zero-config `docker compose up --build` | Pass | `.env` was moved out of the repository for the gate; backend and frontend became healthy; UI and health endpoint returned 200. |
| Local STT discovery and inference | Pass | Cached `Systran/faster-whisper-tiny` was discovered and transcribed recorded WAV audio to “What is the weather in Tanjavur today?” |
| Gemini Audio cloud STT | Pass | `gemini-3.1-flash-lite-preview` transcribed recorded English and Tanglish WAV audio through the real WebSocket path. |
| Wispr Flow | Graceful unavailable | No local key was available. The service reports and announces `Key not set`; local/Gemini/Web Speech alternatives continue. |
| English/Tanglish recognition | Pass | Real generated recordings were sent as 16 kHz PCM. Tanglish output `nella ... urea ... 2 acres` resolved to paddy and executed `calculate_fertilizer`. |
| Tamil recognition | Partial | Tamil-script and Tanglish NLU paths are covered automatically; a native Tamil recording was not available on this Windows host (only English SAPI voices installed). |
| Continuous voice loop | Pass | Browser automation activated the microphone with a fake device and observed `Voice assistant is listening`; paused/listening/thinking/speaking/error states, automatic resume, stop/repeat/continue, and anti-echo cooldown are implemented. |
| Multi-intent execution | Pass | Explicit sequences execute up to three safe read-only tools in spoken order and return multiple grounded cards; financial mutations remain single-action and confirmed. |
| Crop advisory RAG | Pass | SQLite FTS5 retrieval, TNAU citations, slot filling, dosage grounding, and unknown-symptom refusal tests passed. |
| Weather | Pass | Real Open-Meteo calls, TN location disambiguation, cache freshness/staleness, and weather-to-farm implications passed. |
| Market | Pass | Local zero-key mode uses an attributed dated snapshot. Railway reports a configured data.gov.in key; live parsing and fallback behavior are tested. |
| Expenses | Pass | Multi-entry extraction, different categories/dates, clarification, confirmation, duplicate prevention, correction, deletion, undo, and summaries passed. |
| Sales/payments | Pass | Deterministic totals, partial payments, receivables, correction confirmation, and unpaid filters passed. |
| Profit/loss/break-even | Pass | Crop P&L, margin, realized cash, booked revenue, projections, missing-cost warnings, and break-even calculations passed. |
| Farm memory | Pass | Profile, plot, acreage, activity, corrections, and hydration persist in the Docker volume. |
| Session isolation | Pass | Each opaque farmer session uses a separate SQLite file. A live test wrote ₹321 in session A and observed ₹0 in session B. Private HTTP reads reject missing/invalid session IDs. |
| Dashboard/UI | Pass with localization note | All seven tabs activated on desktop/mobile, tool results navigate automatically, no overflow or small touch targets remained. Several deep result cards still use bilingual labels; see limitations. |

## 3. Bugs found and fixed

1. Gemini Audio defaulted to a quota-limited model. Audio STT now defaults to `gemini-3.1-flash-lite-preview`; NLU stays on `gemini-3-flash-preview`.
2. Unit tests silently loaded the repository `.env` and spent real Gemini quota. Backend dotenv loading is now restricted to `backend/.env`.
3. “Weather today” was misrouted as a dashboard date filter. Weather/direct-action precedence now wins.
4. Real Faster-Whisper place names lacked agricultural context. A TN agriculture prompt and independent-turn decoding were added.
5. Voice VAD could accumulate indefinite leading silence and cut off accented pauses. It now has adaptive noise floor, 500 ms pre-roll, 1.8 s silence, and a 30 s turn cap.
6. UI said “listening” during the anti-echo delay. A real `paused` state now reflects microphone activity.
7. Gemini and deterministic NLU returned only one tool. Up to three ordered, safe read-only calls are now executed and surfaced.
8. Expense corrections/deletes, sale corrections, and sale payments mutated immediately. All now require spoken confirmation.
9. Speech WebSockets accepted hostile browser origins and unbounded audio. Origin checks, strict base64 decoding, 64 KiB chunks, 960 kB turns, and 2,000-character commands were added.
10. Cloud health mislabeled Gemini details as Whisper details. `whisper_details` is now null unless Faster-Whisper is active.
11. Tanglish ASR variants such as `nella/nello/nellu`, `thakkali`, and `vengayam` lost crop context. Agricultural transcription guidance and phonetic aliases were added.
12. Farmer records were shared globally. A backward-compatible database-per-session boundary now isolates HTTP and WebSocket operations while retaining the legacy database untouched.
13. Mobile language/date buttons were below 44 px. All automated touch-target checks now pass.
14. `PROGRESS.md` contained a mixed UTF-8/UTF-16 tail. It was normalized to UTF-8.

## 4. Automated and manual evidence

- `python -m unittest discover -s tests -v`: **56 passed in 33.691 s**, 0 failed, 0 skipped.
- `npm run build`: **39 modules**, JS 351.75 kB (97.10 kB gzip), CSS 33.04 kB (6.45 kB gzip).
- `python scripts/browser_qa.py`: mobile and desktop passed; seven tabs, microphone activation, overflow, 44 px targets, and browser errors checked.
- No-key Docker gate: `backend,frontend` running; health `ok`; Faster-Whisper active; all missing keys `Key not set`; UI 200.
- Configured cloud-profile audio: Gemini transcript exact English weather question; Tanglish fertilizer request executed successfully.
- Security socket test: hostile origin rejected with HTTP 403; 65,537-byte chunk rejected as too large.

Screenshots:

- [Desktop automated screenshot](qa_artifacts/desktop-cdp-overview.png)
- [Mobile automated screenshot](qa_artifacts/mobile-cdp-overview.png)

## 5. Active providers

| Environment | STT | NLU | Weather | Market | TTS |
|---|---|---|---|---|---|
| No-key local Docker | Cached Faster-Whisper | Semantic rules; optional Ollama | Live Open-Meteo with cache | Attributed dated snapshot (`Key not set`) | Browser SpeechSynthesis |
| Configured cloud/Railway | Gemini Audio `gemini-3.1-flash-lite-preview` | Gemini `gemini-3-flash-preview`, deterministic fallback | Live Open-Meteo | data.gov.in/AGMARKNET when Railway key is valid | Browser SpeechSynthesis |
| Optional | Wispr Flow when a valid key exists | Ollama `qwen3.5:4b` | — | User-provided CSV/JSON snapshot | Native OS Tamil voice when installed |

## 6. Remaining limitations and dependencies

1. No physical Tamil speaker recording was available on the audit host. Tamil text/NLU/RAG tests pass, but native Tamil acoustic quality should be field-tested with multiple farmers and microphones.
2. Native Tamil TTS quality depends on the device/browser voice pack. The host only had Microsoft English voices; the app reports the fallback honestly.
3. Deep dashboard result cards are still partly bilingual. Navigation, status, title, date controls, and guidance follow the selected language, but full per-string Tamil/English localization remains incomplete.
4. Anonymous session IDs isolate browser data but are not user accounts. Clearing browser storage creates a new farm session. Multi-device identity/recovery requires authentication, which was not added because it would change onboarding and require an approved identity provider.
5. The preserved pre-isolation database remains at `/app/data/vivasayi.db`; new sessions live under `/app/data/sessions/`. See `DEPLOYMENT.md` before migrating legacy records.
6. Wispr Flow could not be live-tested without a valid Wispr key. Its proxy path and graceful isolation remain covered by code/tests.
7. External Gemini, Open-Meteo, data.gov.in, browser speech services, and Railway availability/quota remain external dependencies.

## 7. Exact startup instructions

```bash
git clone https://github.com/joeldeva/vivasayi-ai.git
cd vivasayi-ai
docker compose up --build
```

Open `http://localhost:5173`, tap the voice orb once, and grant microphone permission. No `.env` is required. Optional keys and models are listed in `.env.example`.

## 8. Hackathon demo script

1. Tap the orb once and say: “My name is Muthu from Thanjavur. I have four acres of paddy in Kaveri plot.”
2. Ask: “What is the weather in Thanjavur today?” Show live weather and automatic Weather navigation.
3. Ask: “Nellu ku urea fertilizer evlo venum for two acres?” Show Tanglish recognition and deterministic dosage.
4. Say: “Paddy ku urea 1200 rupees and coolie 800 rupees spent yesterday.” Let the app read back, then say “Yes, confirm.”
5. Say: “Change urea to 1500 rupees.” Demonstrate that no edit occurs until the second confirmation.
6. Say: “Sold ten quintals of paddy at 2200 per quintal to Ramesh; received 15000.” Confirm, then record a ₹2,000 balance payment.
7. Ask: “Show my profit, outstanding payments, and break-even price.”
8. Ask a sourced advisory: “My paddy has blast symptoms during tillering in Thanjavur.” Open the cited TNAU source.
9. Ask: “Show tomato prices in Oddanchatram.” Point out `LIVE API` on configured Railway or the honest dated-data badge locally.
10. Finish with: “Open overview,” “last seven days,” “filter by paddy,” “clear filters,” “repeat,” and “stop.”
