# DEVFORGE AI — PRODUCTION DEPLOYMENT GUIDE
## Architecture, Workflows, Configuration, and Cloud Deployment Procedures

**Project:** DevForge AI  
**Tagline:** Describe Your Idea. AI Builds Your Software.  
**Phase:** 11 — Deployment Automation & Final Production Readiness  
**Release:** v1.0.0  

---

## 1. Overview & Architecture

DevForge AI is an autonomous, multi-agent AI software development platform. The system architecture consists of:
- **Frontend SPA**: React 18, TypeScript, Vite, Monaco Editor, Tailwind/Bootstrap CSS, served via hardened Nginx.
- **Backend ASGI**: Django 5.2, Django REST Framework, Django Channels (Daphne ASGI server), running under an unprivileged `devforge` system user.
- **AI Engine**: Hybrid local (Ollama) and cloud AI inference engine with 10 specialized agent roles, Pydantic contracts, and privacy consent gates.
- **Database**: PostgreSQL 16 (production) with selectable SQLite (local dev/testing).
- **Cache & Channel Layer**: Redis 7 for real-time WebSocket channels, rate limiting, and caching.
- **Execution Sandbox**: Docker CLI client providing Linux container isolation with CPU/RAM limits, cgroup constraints, and read-only mounts.
- **Browser Automation**: Playwright headless browser for live preview, UI verification, screenshot gallery, and console log capture.
- **Version Control**: Git CLI service for automated safety checkpoints and reversible rollbacks.
- **Reverse Proxy**: Nginx with rate limiting, TLS termination, HSTS, security headers, and request ID correlation.

```
                                      [ Internet / Client ]
                                                │
                                                ▼ (HTTPS / 443)
                                     [ Nginx Reverse Proxy ]
                                                │
                       ┌────────────────────────┴────────────────────────┐
                       ▼ (HTTP /assets, /)                               ▼ (HTTP /api, WS /ws)
               [ Frontend Container ]                           [ Backend ASGI (Daphne) ]
               (Nginx Alpine Static)                            (Django 5.2 + Channels)
                                                                         │
                                                ┌────────────────────────┼────────────────────────┐
                                                ▼                        ▼                        ▼
                                      [ PostgreSQL 16 ]            [ Redis 7 ]             [ AI Engine ]
                                      (devforge_ai db)          (Cache & Pub/Sub)     (Ollama & Cloud Providers)
                                                                                                  │
                                                                         ┌────────────────────────┴────────┐
                                                                         ▼                                 ▼
                                                                [ Docker Sandbox ]              [ Browser Automation ]
                                                                (Linux Container)               (Headless Playwright)
```

---

## 2. Deployment Options

### 2.1 Option A: Docker Compose (Recommended for Production & Local Servers)

The root repository contains `docker-compose.yml` and `docker-compose.prod.yml`.

#### Prerequisites
- Docker Engine 24+ and Docker Compose v2+
- 4+ CPU cores, 8+ GB RAM, 20+ GB free SSD storage
- Linux host (Ubuntu 22.04 LTS / Debian 12 / RHEL 9) or Windows with WSL2

#### Quick Start
```bash
# 1. Clone repository
git clone https://github.com/devforge/devforge-ai.git
cd devforge-ai

# 2. Configure environment
cp .env.example .env
# Edit .env and supply strong secrets (see Section 3)

# 3. Launch full stack
docker compose up -d --build

# 4. View logs and monitor status
docker compose logs -f backend
```

#### Production Hardened Profile
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

---

### 2.2 Option B: Native Host Deployment (Bare-Metal / Linux VM)

#### Prerequisites
- Ubuntu 22.04 LTS or Debian 12
- Python 3.12 or 3.13
- Node.js 22 LTS
- PostgreSQL 16 & Redis 7
- Git & Docker CE

#### Step-by-Step Procedure

```bash
# 1. Create system user
sudo useradd -r -s /bin/bash -d /opt/devforge devforge
sudo usermod -aG docker devforge

# 2. Extract release package to /opt/devforge
sudo mkdir -p /opt/devforge
sudo chown devforge:devforge /opt/devforge

# 3. Setup Python Virtual Environment
cd /opt/devforge
python3.13 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt
pip install daphne uvicorn

# 4. Setup Frontend
cd /opt/devforge/frontend
npm ci
npm run build

# 5. Configure Systemd Service
sudo cp /opt/devforge/deploy/systemd/devforge-backend.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable devforge-backend
sudo systemctl start devforge-backend

# 6. Configure Nginx
sudo cp /opt/devforge/deploy/nginx/nginx.conf /etc/nginx/sites-available/devforge
sudo ln -s /etc/nginx/sites-available/devforge /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

---

### 2.3 Option C: Cloud Platform Deployment

| Provider | Backend Hosting | Database | Object/Workspace Storage | Cache |
|---|---|---|---|---|
| **AWS** | ECS Fargate / EKS | AWS RDS (PostgreSQL 16) | EBS / EFS | ElastiCache (Redis) |
| **GCP** | Cloud Run / GKE | Cloud SQL (PostgreSQL 16) | Persistent Disks | Cloud Memorystore |
| **DigitalOcean**| App Platform / Droplet | Managed PostgreSQL | Block Storage | Managed Redis |

---

## 3. Mandatory Environment Variables

Before deploying, configure `.env` based on `.env.example`:

```ini
# Core Django Security
# Generate: python -c "import secrets; print(secrets.token_urlsafe(64))"
DJANGO_SECRET_KEY=A_STRONG_RANDOM_64_CHARACTER_KEY_HERE
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=yourdomain.com,api.yourdomain.com,127.0.0.1

# Database
DB_ENGINE=postgresql
DB_NAME=devforge_ai
DB_USER=devforge
DB_PASSWORD=YOUR_STRONG_DB_PASSWORD
DB_HOST=localhost
DB_PORT=5432

# Redis
REDIS_URL=redis://localhost:6379/0

# Provider Secrets Encryption Key
# Generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
DEVFORGE_ENCRYPTION_KEY=YOUR_BASE64_FERNET_KEY

# Workspace Storage
DEVFORGE_WORKSPACE_ROOT=/opt/devforge/workspaces

# Security Enforcement
SECURE_SSL_REDIRECT=True
CORS_ALLOWED_ORIGINS=https://yourdomain.com
CSRF_TRUSTED_ORIGINS=https://yourdomain.com
```

---

## 4. Controlled 12-Step Deployment Automation

DevForge AI provides an automated, guarded deployment engine: `scripts/deploy.py`.

```bash
# Preview deployment without altering production (Dry Run)
python scripts/deploy.py

# Execute deployment with explicit authorization
python scripts/deploy.py --confirm --target docker
```

### The 12-Step Verification Sequence
1. **Inspect project configuration**: Validates repository integrity and paths.
2. **Validate environment**: Ensures `DJANGO_SECRET_KEY` and production flags meet security standards.
3. **Run static checks**: Executes `python manage.py check --deploy`.
4. **Run automated tests**: Executes Pytest backend suite and Vitest frontend suite.
5. **Run production builds**: Compiles Vite bundle into `frontend/dist`.
6. **Check migrations**: Detects unapplied Django database migrations.
7. **Create pre-deployment backup**: Takes an ACID database snapshot and workspace archive before changes.
8. **Display deployment plan**: Outlines all pending operations.
9. **Require explicit user approval**: Prompts for `CONFIRM` or requires `--confirm`.
10. **Execute deployment**: Applies `migrate` and `collectstatic`.
11. **Verify health**: Queries `/api/health/detailed/` to verify DB, storage, Docker, and AI status.
12. **Record deployment result**: Logs completion metadata in `.deployment_history.json` and `AuditLog`.

---

## 5. Health Checks & Monitoring Endpoints

- **Lightweight Health Check (Load Balancers & Monitors)**:  
  `GET /api/health/` → Returns HTTP 200 with `{ "status": "healthy", "service": "devforge-ai-backend", "phase": 11 }`.

- **Deep Infrastructure Observability**:  
  `GET /api/health/detailed/` → Returns HTTP 200 with component health metrics:
  - Database connectivity and query latency (ms).
  - Workspace storage free space and utilization percentage.
  - Docker daemon availability and version.
  - AI engine (Ollama/Cloud) status.
  - Git CLI availability.
  - Server time (UTC) and request ID correlation.
