# Multi-stage production Dockerfile for Multi-tenant AI Chatbot Backend
FROM python:3.11-slim AS base

# Prevent Python from writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

# Install system dependencies for psycopg, PyMuPDF, and Playwright / Crawl4AI headless browser
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libpq-dev \
    libmagic1 \
    ca-certificates \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers for Crawl4AI (headless Chromium only to save disk space)
RUN playwright install --with-deps chromium || python -m crawl4ai.setup || true

# Create non-root application user and persistent storage mountpoint
RUN groupadd -r chatbot && useradd -r -g chatbot -u 1001 chatbot && \
    mkdir -p /app/storage/tenants && \
    chown -R chatbot:chatbot /app

# Copy application source code (excluding tests, storage, and local secrets via .dockerignore)
COPY --chown=chatbot:chatbot app/ /app/app/
COPY --chown=chatbot:chatbot migrations/ /app/migrations/
COPY --chown=chatbot:chatbot alembic.ini /app/alembic.ini
COPY --chown=chatbot:chatbot pyproject.toml /app/pyproject.toml

# Switch to non-root user
USER chatbot

# Expose API port
EXPOSE 8000

# Default entrypoint runs the FastAPI web API
# To run worker instead: docker run <image> python -m app.workers.worker_runner
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
