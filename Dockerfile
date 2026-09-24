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

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
