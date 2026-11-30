FROM python:3.10-slim

WORKDIR /app

# Safe environment variable defaults
ENV HOST=0.0.0.0 \
    PORT=8000 \
    WISPR_API_KEY="" \
    DATA_GOV_API_KEY="" \
    DATA_GOV_RESOURCE_ID=9ef84268-d588-465a-a308-a864a43d0070 \
    STT_PROVIDER=faster-whisper \
    WHISPER_MODEL_SIZE=tiny \
    CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000" \
    CORS_ORIGIN_REGEX="^https://[a-z0-9-]+\\.trycloudflare\\.com$" \
    UVICORN_RELOAD="false" \
    DATABASE_PATH="/app/data/vivasayi.db" \
    PYTHONUNBUFFERED=1

# Install system dependencies (libgomp1 required for CTranslate2 / OpenMP)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code
COPY app/ ./app/
COPY run.py .

# Create directory for persistent volume mount
RUN mkdir -p /app/data /root/.cache/huggingface

EXPOSE 8000

CMD ["python", "run.py"]
