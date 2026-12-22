FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY job_scraper/requirements.txt /app/job_scraper/requirements.txt
COPY backend/requirements.txt /app/backend/requirements.txt

ARG INSTALL_PLAYWRIGHT=true
RUN pip install --no-cache-dir -r /app/backend/requirements.txt \
    && if [ "$INSTALL_PLAYWRIGHT" = "true" ]; then playwright install chromium --with-deps; fi

COPY job_scraper /app/job_scraper
COPY backend /app/backend

WORKDIR /app/backend
EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
