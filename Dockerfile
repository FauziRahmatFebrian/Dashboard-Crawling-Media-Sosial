FROM mcr.microsoft.com/playwright/python:v1.61.0-noble

WORKDIR /app

# Install Google Chrome & Xvfb (required for nodriver / Cloudflare bypass)
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget \
    xvfb \
    ca-certificates \
    && wget -q https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb \
    && apt-get install -y --no-install-recommends ./google-chrome-stable_current_amd64.deb \
    && rm google-chrome-stable_current_amd64.deb \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1
ENV GUNICORN_WORKERS=2
ENV GUNICORN_TIMEOUT=600

EXPOSE 8000

CMD ["sh", "-c", "exec gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w ${GUNICORN_WORKERS:-2} -b 0.0.0.0:8000 --timeout ${GUNICORN_TIMEOUT:-600} --graceful-timeout 30 --max-requests 500 --max-requests-jitter 50 --worker-tmp-dir /dev/shm"]

