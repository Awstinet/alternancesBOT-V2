FROM python:3.11-slim

# Chromium + chromedriver pour LinkedIn (Selenium), lancé sans fenêtre (HEADLESS).
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium chromium-driver \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    HEADLESS=true \
    CHROME_BIN=/usr/bin/chromium \
    CHROMEDRIVER_PATH=/usr/bin/chromedriver \
    DATA_DIR=/app/data

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src

# Base SQLite + profils navigateur (session LinkedIn) : à monter en volume.
VOLUME /app/data

CMD ["python", "-m", "src.main"]
