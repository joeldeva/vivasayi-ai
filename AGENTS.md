# Vivasayi AI — Project Instructions

## Mandatory Requirements — Apply to All Features

- The entire application must start using `docker compose up`.
- The application must build and display its main screen without a `.env` file, API keys or manual configuration.
- All environment variables must have safe defaults.
- Missing API keys must never cause startup failures or application crashes.
- Features requiring unavailable API keys must display and announce "Key not set" gracefully.
- Independent features must remain functional even if external services are unavailable.
- Provide Dockerfiles, `docker-compose.yml`, `.env.example` and clear README instructions.
- Never hardcode credentials or expose API keys to the frontend.
- Persist database records using Docker volumes.
- All farmer-facing interactions must be voice-controlled after initial browser microphone permission and activation. No mandatory typing or clicking.
- Never replace real integrations with fake responses without clearly identifying demo mode.
- Preserve existing working features when implementing new ones.

## 🚨 Mandatory Requirements — Apply to All Features

All agents and developers must strictly adhere to these requirements across all current and future features:

1. **Docker Compose Startup:** The entire application must start using `docker compose up`.
2. **Zero-Config Build & Launch:** The application must build and display its main screen without a `.env` file, API keys, or manual configuration.
3. **Safe Defaults:** All environment variables must have safe defaults across backend, frontend, and Docker services.
4. **Resilient Startup:** Missing API keys must never cause startup failures or application crashes.
5. **Graceful "Key not set" Announcement & Display:** Features requiring unavailable API keys must display and announce "Key not set" gracefully without blocking independent functionality.
6. **Fault-Tolerant Isolation:** Independent features must remain functional even if external services (e.g. Wispr Flow, external APIs) are unavailable.
7. **Complete Docker Infrastructure:** Provide `Dockerfile`s, `docker-compose.yml`, `.env.example`, and clear `README.md` instructions.
8. **Credential Security:** Never hardcode credentials or expose API keys to the frontend.
9. **Persistent Database Records:** Persist database records using Docker volumes (`vivasayi_data`).
10. **Zero Farmer Interaction after Activation:** All farmer-facing interactions must be voice-controlled after initial browser microphone permission and activation. No mandatory typing or clicking.
11. **Clear Demo Identification:** Never replace real integrations with fake responses without clearly identifying demo mode (`[DEMO] ...`).
12. **Preserve Working Features:** Always preserve existing working features when implementing new ones.
13. **Mandatory Verification Gate:** Before completing any feature, run `docker compose up --build` without a `.env` file and verify that the main application screen loads successfully.
14. **Farmer Data Isolation:** All private HTTP and WebSocket database operations must run inside the same validated opaque farmer-session boundary. Never fall back to a shared database when a private endpoint omits or supplies an invalid session ID.
15. **Non-Destructive Persistence Migration:** Preserve `/app/data/vivasayi.db` as the legacy database. New isolated farmer databases belong under `/app/data/sessions/`; any legacy assignment requires a backup and copy operation, never an implicit move or deletion.

---

Before completing any feature, run `docker compose up --build` without a .env file and verify that the main application screen loads successfully.

All future development must comply with these requirements.
