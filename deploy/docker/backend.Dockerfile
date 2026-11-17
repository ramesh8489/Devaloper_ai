# =====================================================================
# DevForge AI Backend - Production Dockerfile
# Multi-stage secure build running as unprivileged devforge user
# =====================================================================

FROM python:3.13-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --upgrade pip && \
    pip install --user --no-warn-script-location -r requirements.txt daphne uvicorn gunicorn

# =====================================================================
# Runtime Stage
# =====================================================================
FROM python:3.13-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/home/devforge/.local/bin:${PATH}" \
    PYTHONPATH="/app:/app/backend" \
    DJANGO_SETTINGS_MODULE="config.settings" \
    PORT=8000

# Install runtime dependencies (PostgreSQL client libraries, Git for checkpoints, curl for health checks)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    git \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root dedicated devforge user and group
RUN groupadd -g 10001 devforge && \
    useradd -u 10001 -g devforge -m -s /bin/bash devforge

WORKDIR /app

# Copy installed Python packages from builder
COPY --from=builder --chown=devforge:devforge /root/.local /home/devforge/.local

# Copy application code
COPY --chown=devforge:devforge backend/ /app/backend/
COPY --chown=devforge:devforge ai_engine/ /app/ai_engine/

# Create directories for static, media, backups, and workspaces
RUN mkdir -p /app/backend/staticfiles /app/backend/media /app/workspaces /app/backups && \
    chown -R devforge:devforge /app/backend/staticfiles /app/backend/media /app/workspaces /app/backups

USER devforge

EXPOSE 8000

HEALTHCHECK --interval=20s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://127.0.0.1:8000/api/health/ || exit 1

# Launch ASGI production server using Daphne
CMD ["python", "-m", "daphne", "-b", "0.0.0.0", "-p", "8000", "backend.config.asgi:application"]
