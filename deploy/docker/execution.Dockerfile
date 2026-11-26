# =====================================================================
# DevForge AI Execution Service - Hardened Dockerfile
# Multi-stage isolated container runner with Docker CLI & Python runtime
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
    pip install --user --no-warn-script-location pydantic httpx python-dotenv

# =====================================================================
# Runtime Stage
# =====================================================================
FROM python:3.13-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/home/devforge/.local/bin:${PATH}" \
    PYTHONPATH="/app:/app/backend" \
    EXECUTION_SERVICE_PORT=8001 \
    EXECUTION_SERVICE_HOST=0.0.0.0

# Install Docker CLI, Git, curl, ca-certificates
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    git \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install official static Docker CLI binary (Docker client only, not daemon)
ARG DOCKER_CLI_VERSION=27.3.1
RUN curl -fsSL https://download.docker.com/linux/static/stable/x86_64/docker-${DOCKER_CLI_VERSION}.tgz \
    | tar -xz -C /usr/local/bin --strip-components=1 docker/docker && \
    chmod 755 /usr/local/bin/docker && \
    docker --version

# Create non-root dedicated devforge user and group
RUN groupadd -g 10001 devforge && \
    useradd -u 10001 -g devforge -m -s /bin/bash devforge

WORKDIR /app

# Copy installed Python packages from builder
COPY --from=builder --chown=devforge:devforge /root/.local /home/devforge/.local

# Copy application code
COPY --chown=devforge:devforge ai_engine/ /app/ai_engine/
COPY --chown=devforge:devforge backend/ /app/backend/

# Create workspaces directory
RUN mkdir -p /app/workspaces && \
    chown -R devforge:devforge /app/workforge /app/workspaces 2>/dev/null || true

USER devforge

EXPOSE 8001

HEALTHCHECK --interval=15s --timeout=4s --start-period=5s --retries=3 \
    CMD curl -f http://127.0.0.1:8001/health || exit 1

# Start the authenticated execution microservice
CMD ["python", "-m", "ai_engine.execution.service_server"]
