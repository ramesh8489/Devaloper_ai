# DevForge AI — Preview Container Network Isolation

## 1. Architectural Overview

DevForge AI Phase 7 allows users to preview running web applications (Django, FastAPI, Flask, Vite, Node.js) inside isolated Docker containers. Preview containers must be strictly quarantined from internal infrastructure:

```
+--------------------------------------------------------------------------------------------------+
|                                    DOCKER HOST NETWORK MESH                                      |
|                                                                                                  |
|   [devforge-backend-net] (internal: true)                                                         |
|   +-----------------------+     +-----------------------+     +-------------------------------+   |
|   | devforge-db (Postgres)|     | devforge-redis (Redis)|     | devforge-backend (Django/WS)  |   |
|   +-----------------------+     +-----------------------+     +-------------------------------+   |
|                                                                               |                   |
|   [devforge-execution-net] (internal: true)                                   |                   |
|   +---------------------------+                                               |                   |
|   | devforge-execution        |<----------------------------------------------+                   |
|   +---------------------------+                                                                   |
|                 |                                                                                 |
|                 v (Spawns Preview Containers)                                                     |
|   [devforge-preview-net] (Isolated Bridge Network)                                               |
|   +-------------------------------------------------------------------------------------------+   |
|   | devforge-preview-{user}-{project}-{session}                                               |   |
|   |                                                                                           |   |
|   | - Loopback Bound Port: 127.0.0.1:{host_port}:{container_port}                             |   |
|   | - Read-Only Root Filesystem (--read-only)                                                 |   |
|   | - Dropped Capabilities (--cap-drop=ALL)                                                   |   |
|   | - Process Limit (--pids-limit=64)                                                         |   |
|   | - Null-Routed DNS (--add-host for metadata, db, redis, backend, execution, browser)        |   |
|   | - No route to devforge-backend-net or devforge-execution-net                              |   |
|   +-------------------------------------------------------------------------------------------+   |
+--------------------------------------------------------------------------------------------------+
```

---

## 2. Network Isolation Controls

### 2.1 Dedicated Preview Network (`devforge-preview-net`)
- In Docker Compose and standalone deployments, preview containers attach exclusively to `devforge-preview-net`.
- Preview containers **do not** attach to `devforge-backend-net`, `devforge-execution-net`, or `devforge-browser-net`.
- Because `devforge-backend-net` is marked `internal: true`, containers on `devforge-preview-net` have no routing path to Postgres (port 5432) or Redis (port 6379).

### 2.2 Loopback Port Binding (`127.0.0.1:{host_port}:{container_port}`)
- Container port mappings are strictly bound to `127.0.0.1` on the host:
  ```bash
  -p 127.0.0.1:{host_port}:{container_port}
  ```
- No preview container binds to `0.0.0.0` or public network adapters.
- Port numbers are dynamically allocated from the non-privileged safe range `41000–48999` by `PortManager`.

### 2.3 Comprehensive Hostname & Metadata Null-Routing (`--add-host`)
To prevent preview applications (or malicious code executing within them) from probing internal microservices or cloud metadata endpoints via DNS, the container launch vector injects explicit loopback null-routes:
```bash
--add-host=metadata.google.internal:127.0.0.1
--add-host=169.254.169.254:127.0.0.1
--add-host=169.254.169.253:127.0.0.1
--add-host=100.100.100.200:127.0.0.1
--add-host=metadata:127.0.0.1
--add-host=instance-data:127.0.0.1
--add-host=devforge-backend:127.0.0.1
--add-host=backend:127.0.0.1
--add-host=devforge-db:127.0.0.1
--add-host=db:127.0.0.1
--add-host=devforge-redis:127.0.0.1
--add-host=redis:127.0.0.1
--add-host=devforge-execution:127.0.0.1
--add-host=execution-service:127.0.0.1
--add-host=devforge-browser:127.0.0.1
--add-host=browser-service:127.0.0.1
--add-host=host.docker.internal:127.0.0.1
--add-host=gateway.docker.internal:127.0.0.1
```
Any attempt by a preview container to resolve or connect to these internal services loops back harmlessly onto the container's own internal loopback interface where no listeners exist.

---

## 3. Container Resource Limits & Isolation

Every preview container is bounded by strict cgroup constraints:
- **CPU Quota:** Capped at 1.0 CPU core (default 0.5 cores).
- **RAM Limit:** Capped at 512 MB (default 384 MB).
- **PID Limit:** `--pids-limit=64` (prevents fork-bombing).
- **Filesystem Hardening:** `--read-only` root filesystem.
- **Temporary Storage:** Memory-backed tmpfs `--tmpfs /tmp:rw,noexec,nosuid,size=64m`.
- **Privilege Separation:** Runs as non-root user `--user 1000:1000`.
- **Kernel Capabilities:** Dropped with `--cap-drop=ALL`.
- **Privilege Escalation:** Blocked with `--security-opt no-new-privileges:true`.

---

## 4. Multi-Tenant User Isolation & Lifecycle Management

1. **Scoped Container Naming:**
   - Container names are generated deterministically using sanitized user and project identifiers:
     `devforge-preview-{user_id[:8]}-{project_id[:8]}-{session_id[:16]}`
   - All input identifiers are regex-sanitized (`^[a-zA-Z0-9_-]+$`) to prevent CLI argument injection.
2. **Access Control Enforcement:**
   - In `backend/apps/preview_hub/views.py` and `services.py`, all preview operations (`launch`, `stop`, `logs`, `status`) strictly require that `request.user` owns the associated project (`project__owner=request.user`).
   - Cross-user preview manipulation raises `rest_framework.exceptions.PermissionDenied` (HTTP 403).
3. **Automated Port & Container Cleanup:**
   - When a preview is stopped or times out, the container is forcibly removed (`docker rm -f`) and the allocated loopback port is returned to the `PortManager` pool.
   - Preview containers are labeled with `devforge.preview=true` for automated stale container pruning.
