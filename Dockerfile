FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    CLOCK_MODE=realtime \
    ENABLE_WORKER=true \
    CHECK_INTERVAL_SECONDS=60

WORKDIR /app

# Create non-root user for safe 24x7 container execution
RUN addgroup --system app && adduser --system --ingroup app app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY keeper/ ./keeper/
COPY evals/ ./evals/
COPY data/ ./data/
COPY web/ ./web/
COPY server.py ./server.py

RUN mkdir -p /app/data /app/artifacts && chown -R app:app /app

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request; port = os.getenv('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/healthz', timeout=3)" || exit 1

CMD ["python", "server.py"]
