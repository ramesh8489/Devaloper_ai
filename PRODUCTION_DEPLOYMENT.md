# DevForge AI — Production Deployment Guide (v1.0.1)

## 1. Prerequisites & Environment Requirements

### Hardware Requirements
- **Minimum:** 2 CPU Cores, 4 GB RAM, 20 GB Disk Space.
- **Recommended:** 4 CPU Cores, 8 GB+ RAM, SSD Storage.

### Software Requirements
- **Docker Engine:** 26.0+ (Linux containers enabled).
- **Docker Compose:** v2.20+ (with Compose V2 syntax).
- **Python:** 3.12 or 3.13 (for local scripts and administration).
- **Node.js:** 20 LTS (if compiling frontend locally).
- **Nginx:** 1.25+ (if running host-level reverse proxy).

---

## 2. Environment Variables & Secret Configuration

Create a production `.env` file based on `.env.example`. 

> [!CRITICAL]
> Never print, log, or commit actual secrets. Store them securely in a secret manager or encrypted environment file.

```ini
# --- Django Application Core ---
DJANGO_SECRET_KEY=change-me-to-a-cryptographically-secure-random-64-character-string
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=backend,localhost,127.0.0.1,nginx,devforge.example.com

# --- Database (PostgreSQL) ---
DB_ENGINE=postgresql
DB_NAME=devforge_ai
DB_USER=devforge
DB_PASSWORD=change-me-to-a-secure-database-password-2026
DB_HOST=db
DB_PORT=5432

# --- Redis Channels & Cache ---
REDIS_URL=redis://redis:6379/0

# --- Cryptography & Symmetric Key Encryption ---
# Generate using: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# CRITICAL: Preserve your existing key! Re-generating overwrites existing user encrypted credentials.
DEVFORGE_ENCRYPTION_KEY=your-existing-fernet-encryption-key-here

# --- Dedicated Execution & Browser Microservices ---
EXECUTION_SERVICE_URL=http://execution-service:8001
EXECUTION_SERVICE_TOKEN=change-me-to-a-secure-internal-token
BROWSER_SERVICE_URL=http://browser-service:8002
BROWSER_SERVICE_TOKEN=change-me-to-a-secure-internal-token
DEVFORGE_PREVIEW_NETWORK=devforge-preview-net
DEVFORGE_BROWSER_IGNORE_HTTPS_ERRORS=False

# --- Workspace & Storage ---
DEVFORGE_WORKSPACE_ROOT=/app/workspaces

# --- Reverse Proxy & Domain ---
PORT=80
SECURE_SSL_REDIRECT=True
CORS_ALLOWED_ORIGINS=https://devforge.example.com
CSRF_TRUSTED_ORIGINS=https://devforge.example.com
```

---

## 3. Deployment Commands

### Option A: 12-Step Automated Deployment Engine (Recommended)
DevForge provides an automated, idempotent deployment orchestrator with automated rollback:
```bash
python scripts/deploy.py --target docker --confirm
```

The 12 deployment stages execute sequentially:
1. Inspect project configuration & repository state
2. Validate mandatory environment variables (`DJANGO_SECRET_KEY`, `DEVFORGE_ENCRYPTION_KEY`, `DB_PASSWORD`)
3. Static security checks (`python manage.py check --deploy`)
4. Full automated test suite verification (backend pytest + frontend vitest)
5. Production frontend compilation (`npm run build`)
6. Database migration checks (`python manage.py showmigrations`)
7. Cryptographic backup generation (`manage.py backup_system`)
8. Deployment plan display
9. Confirmation check
10. Container build & service launch (`docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`)
11. Live HTTP health probe & diagnostics
12. Audit recording (`.deployment_history.json`)

### Option B: Manual Multi-Container Compose Deployment
```bash
# 1. Verify Compose configuration
docker compose -f docker-compose.yml -f docker-compose.prod.yml config

# 2. Build and launch services in background
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# 3. Apply database migrations
docker compose exec backend python manage.py migrate --noinput

# 4. Collect static assets
docker compose exec backend python manage.py collectstatic --noinput

# 5. Verify service health
curl -f http://127.0.0.1/healthz
curl -f https://devforge.example.com/api/health/
```

---

## 4. Health Checks & Verification

| Service | Health Check Command | Expected Output |
|---|---|---|
| **Nginx** | `curl -f http://127.0.0.1/healthz` | `200 OK` |
| **Backend API** | `curl -f http://127.0.0.1:8000/api/health/` | `{"status": "healthy"}` |
| **Execution Microservice** | `curl -f http://127.0.0.1:8001/health` | `{"status": "healthy", "service": "devforge-execution-service"}` |
| **Browser Microservice** | `curl -f http://127.0.0.1:8002/health` | `{"status": "healthy", "service": "devforge-browser-service"}` |
| **PostgreSQL** | `docker exec devforge-db pg_isready -U devforge` | `accepting connections` |
| **Redis** | `docker exec devforge-redis redis-cli ping` | `PONG` |

---

## 5. Rollback Procedures

If any failure occurs during deployment:
1. **Automated Rollback:**
   The `scripts/deploy.py` engine automatically catches health probe errors and executes:
   ```bash
   python backend/manage.py restore_system <backup_path> --confirm
   docker compose down
   ```
2. **Manual Rollback:**
   ```bash
   # Revert to previous release containers
   docker compose -f docker-compose.yml -f docker-compose.prod.yml down
   
   # Restore database and workspaces from timestamped backup
   python backend/manage.py restore_system backups/backup_<timestamp> --confirm
   
   # Restart services
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
   ```

---

## 6. Known Limitations

1. **Development Host Docker Daemon Offline:**
   On development workstations without an active Docker daemon (e.g. Docker Desktop stopped), sandboxed container execution and live browser previews cleanly skip or report environment-blocked status. Host execution fallback is strictly refused.
2. **Resource Constraints on Constrained Hosts:**
   On hosts with <= 8 GB RAM, running more than 2 concurrent compilation containers or browser sessions simultaneously may cause memory pressure. The single-session browser lock and sequential deployment runner mitigate this risk.
