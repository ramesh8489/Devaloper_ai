# DEVFORGE AI — PRODUCTION ENVIRONMENT SPECIFICATION
## System Requirements, Configuration Matrices, Key Rotation & Hardening Standards

**Project:** DevForge AI  
**Tagline:** Describe Your Idea. AI Builds Your Software.  
**Phase:** 11 — Production Readiness  
**Release:** v1.0.0  

---

## 1. Hardware & System Requirements

### 1.1 Minimum Sizing (Development / Small Team: 1–5 Users)
- **CPU**: 4 vCPU cores (x86_64 or ARM64)
- **RAM**: 8 GB RAM (16 GB recommended if hosting local Ollama models)
- **Disk**: 40 GB SSD (NVMe preferred for database and Docker container layers)
- **OS**: Ubuntu 22.04 LTS, Debian 12, RHEL 9, or Windows 10/11 Pro with WSL2
- **Docker**: Engine 24.0+ / Docker Desktop 29.0+

### 1.2 Enterprise Sizing (Production: 10–50+ Concurrent AI Builds)
- **CPU**: 8–16 vCPU cores
- **RAM**: 32–64 GB RAM
- **Disk**: 250+ GB High-IOPS SSD / Cloud Block Storage
- **GPU**: NVIDIA GPU with 16+ GB VRAM (Optional for high-speed local LLM inference)

---

## 2. Environment Variables Matrix

| Variable | Required | Default | Purpose / Allowed Values | Security Notes |
|---|---|---|---|---|
| `DJANGO_SECRET_KEY` | **YES** | None | Cryptographic session & token signing key | Must be 64-char random string. Never commit. |
| `DJANGO_DEBUG` | **YES** | `False` | Disables debug stack traces & activates security headers | Must be `False` in production. |
| `DJANGO_ALLOWED_HOSTS` | **YES** | `localhost` | Comma-separated list of valid Host header FQDNs | Prevents HTTP Host header attacks. |
| `DB_ENGINE` | **YES** | `postgresql` | `postgresql` (production) or `sqlite` (testing) | PostgreSQL recommended for multi-worker ACID. |
| `DB_NAME` | **YES** | `devforge_ai` | Database name | Isolated database user. |
| `DB_USER` | **YES** | `devforge` | Database username | Minimal privileges on DB schema. |
| `DB_PASSWORD` | **YES** | None | Database password | Minimum 24 characters. |
| `DB_HOST` | **YES** | `localhost` / `db` | Database host | Use internal private network. |
| `DB_PORT` | No | `5432` | Database port | Standard PostgreSQL port. |
| `REDIS_URL` | No | `redis://localhost:6379/0`| Redis cache & channel layer URL | Enables horizontal scaling of WebSockets. |
| `DEVFORGE_ENCRYPTION_KEY` | **YES** | None | Fernet URL-safe base64 key | Encrypts external AI provider API tokens. |
| `DEVFORGE_WORKSPACE_ROOT`| No | `/app/workspaces` | Directory storing generated project files | Must be outside system root. |
| `OLLAMA_BASE_URL` | No | `http://localhost:11434` | Ollama inference API endpoint | Network accessible to backend container. |
| `SECURE_SSL_REDIRECT` | No | `True` | Forces HTTP to HTTPS redirect | Enable when behind TLS terminating proxy. |
| `CORS_ALLOWED_ORIGINS` | **YES** | None | Trusted SPA origins | Whitelist specific frontend domains only. |
| `CSRF_TRUSTED_ORIGINS` | **YES** | None | Trusted CSRF origins | Must include exact frontend domain. |
| `LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` | Structured JSON output in production. |

---

## 3. Cryptographic Key Generation & Rotation

### 3.1 Initial Key Generation
Execute in a secure terminal:
```bash
# Generate DJANGO_SECRET_KEY:
python -c "import secrets; print(secrets.token_urlsafe(64))"

# Generate DEVFORGE_ENCRYPTION_KEY:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 3.2 Secret Key Rotation Procedure
1. **Preparation**: Schedule a maintenance window or prepare zero-downtime rolling restart.
2. **Database Backup**: Take a verified pre-rotation backup using `python backend/manage.py backup_system`.
3. **Provider Secrets Re-encryption**: If rotating `DEVFORGE_ENCRYPTION_KEY`:
   - Decrypt stored provider tokens using the old Fernet key.
   - Re-encrypt using the new Fernet key and save back to `AIProvider` records.
4. **Update Environment**: Replace the environment variables in your secret manager (e.g., AWS Secrets Manager, HashiCorp Vault, or `.env`).
5. **Restart Backend**: Gracefully reload backend workers (`systemctl restart devforge-backend` or `docker compose restart backend`).
6. **Verify Health**: Query `GET /api/health/detailed/` to verify normal operation.

---

## 4. Production Security Hardening Standards

### 4.1 Django Security Settings
When `DJANGO_DEBUG=False`, the following settings are automatically active:
- `SECURE_SSL_REDIRECT = True` (HTTP traffic automatically upgraded to HTTPS)
- `SESSION_COOKIE_SECURE = True` (Session cookies transmitted only over HTTPS)
- `CSRF_COOKIE_SECURE = True` (CSRF tokens restricted to secure connections)
- `SECURE_HSTS_SECONDS = 31536000` (1-year Strict-Transport-Security enforced)
- `SECURE_HSTS_INCLUDE_SUBDOMAINS = True`
- `SECURE_HSTS_PRELOAD = True`
- `SECURE_CONTENT_TYPE_NOSNIFF = True`
- `X_FRAME_OPTIONS = "DENY"`
- `SECURE_REFERRER_POLICY = "same-origin"`

### 4.2 Network Isolation & Rate Limiting
- **Container Separation**: Backend and database communicate over an isolated bridge network (`devforge-backend-net`). The database is never exposed to public ports.
- **Reverse Proxy Protection**: Nginx enforces rate limits:
  - Global API: 30 requests/second with burst 50.
  - Authentication (`/api/auth/login/`): 5 requests/second with burst 10.
  - Request body limit: 64 MB (strictly enforced to prevent memory exhaustion).

### 4.3 Container Hardening (Phase 5 Docker Sandboxing)
Generated project executions in Phase 5 enforce:
- Non-root container execution (`--user 10001:10001`).
- Dropped Linux capabilities (`--cap-drop=ALL`).
- Explicit resource constraints (`--cpus=1.0 --memory=512m`).
- Internal loopback network isolation (`--network none` when network is disabled).
- Temporary filesystem limits (`--tmpfs /tmp:rw,noexec,nosuid,size=64m`).
