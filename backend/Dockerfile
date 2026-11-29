FROM python:3.10-slim

WORKDIR /app

# Safe environment variable defaults
ENV HOST=0.0.0.0 \
    PORT=8000 \
    WISPR_API_KEY="" \
    STT_PROVIDER=wispr \
    CORS_ORIGINS="*" \
    DATABASE_PATH="/app/data/vivasayi.db" \
    PYTHONUNBUFFERED=1

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code
COPY app/ ./app/
COPY run.py .

# Create directory for persistent volume mount
RUN mkdir -p /app/data

EXPOSE 8000

CMD ["python", "run.py"]
