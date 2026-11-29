# Vivasayi AI — Project Instructions

## Mandatory Requirements — Apply to All Features

- The entire application must start using `docker compose up`.
- The application must build and display its main screen without a `.env` file, API keys or manual configuration.
- All environment variables must have safe defaults.
- Missing API keys must never cause startup failures or application crashes.
- Features requiring unavailable API keys must display and announce "Key not set" gracefully.
- Independent features must remain functional even if external services are unavailable.
- Provide Dockerfiles, compose.yaml, .env.example and clear README instructions.
- Never hardcode credentials or expose API keys to the frontend.
- Persist database records using Docker volumes.
- All farmer-facing interactions must be voice-controlled after initial browser microphone permission and activation. No mandatory typing or clicking.
- Never replace real integrations with fake responses without clearly identifying demo mode.
- Preserve existing working features when implementing new ones.

Before completing any feature, run `docker compose up --build` without a .env file and verify that the main application screen loads successfully.

All future development must comply with these requirements.
