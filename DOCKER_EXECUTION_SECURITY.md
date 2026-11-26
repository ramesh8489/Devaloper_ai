# DevForge AI — Docker Execution Security Architecture

## 1. Architectural Overview

DevForge AI isolates untrusted user code execution using an autonomous microservice architecture rather than granting the public-facing Django web application root-equivalent control over the Docker host daemon.

```
       +-------------------------------------------------------+
       |                  DevForge Web Backend                 |
       |  - Validates Project Ownership & File Paths           |
       |  - Resolves Sandbox Policies (CPU, RAM, PIDs)         |
       |  - Authenticates via Bearer Token                     |
       +-------------------------------------------------------+
                                   |
         Internal HTTP / REST      | (devforge-execution-net)
         X-DevForge-Execution-Token| (Port 8001, Internal Only)
                                   v
       +-------------------------------------------------------+
       |             DevForge Execution Microservice           |
       |             (devforge-execution Container)            |
       |  - Server-Side Security Policy Clamping               |
       |  - Mounts Docker Unix Socket: /var/run/docker.sock     |
       |  - Mounts Isolated Workspaces: /app/workspaces        |
       |  - Manages Ephemeral Hardened Worker Containers       |
       +-------------------------------------------------------+
                                   |
                                   v
             +-------------------------------------------+
             |    Isolated Ephemeral Container (Sandbox)  |
             |  - Non-Root User (nobody / 1000:1000)     |
             |  - Dropped Capabilities (--cap-drop=ALL)  |
             |  - Security Opt: no-new-privileges:true   |
             |  - Read-Only Root Filesystem (--read-only)|
             |  - Network Disabled by Default (--net=none|
             |  - Writable Memory Tmpfs (/tmp, max 64MB) |
             |  - Strict Cgroup Quotas (CPU, RAM, PIDs)  |
             +-------------------------------------------+
```

---

## 2. Threat Model & Mitigations

| Threat Vector | Mitigation Implemented | Invariant Enforced |
|---|---|---|
| **Host Takeover via Docker Socket** | Removed `/var/run/docker.sock` from public `backend` container; isolated inside `execution-service` on internal network `devforge-execution-net`. | Backend web container holds zero Docker daemon privileges. |
| **Daemon TCP Exposure** | No remote TCP daemon port (2375/2376) exposed. Communication uses authenticated HTTP on an internal bridge network with constant-time HMAC token validation. | Port 8001 is unpublished to the host and unreachable from the frontend or public network. |
| **Privilege Escalation** | All ephemeral execution containers execute with `--security-opt no-new-privileges:true` and `--user 1000:1000`. | Processes cannot acquire new privileges through SUID binaries. |
| **Kernel Subsystem Abuse** | Applied `--cap-drop=ALL` to drop all Linux kernel capabilities. | Root-like capabilities (such as `CAP_SYS_ADMIN`, `CAP_NET_RAW`, `CAP_SYS_PTRACE`) are completely stripped. |
| **Filesystem Tampering** | Root filesystem is mounted `--read-only`. Only `/workspace` is mounted read-only (`:ro`). Ephemeral writable scratch space is provided via memory-backed tmpfs (`--tmpfs /tmp:rw,noexec,nosuid,size=64m`). | Untrusted code cannot modify container binaries, shared libraries, or host files. |
| **Network Probing / SSRF** | Untrusted code executes with `--network=none` by default. | Outbound network egress from execution containers is completely disabled. |
| **Resource Starvation (DoS)** | Hard server-side resource clamping: CPU cores capped at 2.0, RAM capped at 1024MB, PIDs capped at 128, execution timeout capped at 180s. | Infinite loops, fork bombs, or memory exhaustion attacks are bounded and terminated. |
| **Arbitrary Host Mounting** | Workspace path is verified against `DEVFORGE_WORKSPACE_ROOT` before mounting; arbitrary host directories are rejected with HTTP 403 Forbidden. | Containers can only access their specific project directory. |

---

## 3. Communication Protocol & Authentication

Communication between the Django backend and the execution service occurs exclusively over the internal bridge network `devforge-execution-net`.

### Endpoints:
- `GET /health` — Lightweight health probe returning service and Docker readiness (used by Docker Compose health checks).
- `GET /status` — Returns full `DockerDaemonStatus` including version, containers running, and Linux container mode.
- `POST /execute` — Dispatches an `ExecutionRequest` with a `SandboxPolicy`. Clamps resource limits and returns an `ExecutionResult`.
- `POST /cancel` — Forcibly terminates and cleans up an in-flight execution container.
- `POST /cleanup` — Prunes any orphaned DevForge execution containers across the engine.

### Authentication:
All requests (excluding `/health`) must supply the internal shared secret in the `X-DevForge-Execution-Token` or `Authorization: Bearer <token>` header. Token verification utilizes constant-time string comparison (`hmac.compare_digest`) to prevent timing side-channel attacks.

---

## 4. Failure Modes & Safety Invariants

1. **Docker Daemon Offline:**
   - If the Docker daemon is offline or unreachable, `DockerCLIAdapter.ensure_ready()` raises `DockerUnavailableError`.
   - Host execution fallback is strictly forbidden. DevForge AI will **never** execute untrusted user code directly on the host operating system.
2. **Container Timeout:**
   - When execution exceeds `timeout_seconds`, the execution manager immediately stops and removes the container, returning `status: timeout` with partial captured output up to the byte limit.
3. **Execution Cancellation:**
   - Calling `/cancel` immediately issues `docker stop -t 1` followed by `docker rm -f`, freeing memory and CPU allocations immediately.
