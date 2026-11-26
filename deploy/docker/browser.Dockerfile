# =====================================================================
# DevForge AI Browser Service - Hardened Playwright Chromium Dockerfile
# Multi-stage isolated container runner with Playwright & system dependencies
# =====================================================================

FROM python:3.13-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --upgrade pip && \
    pip install --user --no-warn-script-location playwright pydantic httpx python-dotenv

# =====================================================================
# Runtime Stage
# =====================================================================
FROM python:3.13-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/home/devforge/.local/bin:${PATH}" \
    PYTHONPATH="/app:/app/backend" \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    BROWSER_SERVICE_PORT=8002 \
    BROWSER_SERVICE_HOST=0.0.0.0

# Install runtime dependencies for Chromium & curl for healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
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
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

# Create non-root dedicated devforge user and group
RUN groupadd -g 10001 devforge && \
    useradd -u 10001 -g devforge -m -s /bin/bash devforge

WORKDIR /app

# Copy installed Python packages from builder
COPY --from=builder --chown=devforge:devforge /root/.local /home/devforge/.local

# Install Playwright Chromium browser binaries
RUN mkdir -p /ms-playwright && \
    chown -R devforge:devforge /ms-playwright && \
    su - devforge -c "python -m playwright install chromium"

# Copy application code
COPY --chown=devforge:devforge ai_engine/ /app/ai_engine/
COPY --chown=devforge:devforge backend/ /app/backend/

USER devforge

EXPOSE 8002

HEALTHCHECK --interval=15s --timeout=5s --start-period=8s --retries=3 \
    CMD curl -f http://127.0.0.1:8002/health || exit 1

# Start the authenticated browser microservice
CMD ["python", "-m", "ai_engine.browser.service_server"]
