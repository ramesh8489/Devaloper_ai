# DEVFORGE AI — MASTER PROJECT REPORT & SYSTEM DOSSIER
> **Optimized Context & Knowledge Base for ChatGPT / LLM Ingestion**  
> **Project Tagline:** *Describe Your Idea. AI Builds Your Software.*  
> **Repository:** `E:\Devaloper`  
> **Platform Version:** v1.0.0 (Production-Ready)  
> **Last Updated:** November 2026  
> **Git Head:** `64fc78d` (`main`)  

---

## CONTEXT PROMPT FOR CHATGPT
> *When pasting this document into ChatGPT, prepend the following prompt:*
>
> "You are an expert Principal Full-Stack Architect, AI Systems Engineer, and DevSecOps Specialist with complete knowledge of the **DevForge AI** codebase. Below is the authoritative system dossier covering its full 11-phase architecture, multi-agent AI engine, Docker sandbox, security controls, database schema, APIs, and operational procedures. Use this context to answer questions, analyze code, troubleshoot issues, or propose enhancements with exact consistency to existing patterns and safety constraints."

---

## 1. Executive Summary & Vision

**DevForge AI** is an enterprise-grade, autonomous, multi-agent software engineering platform that transforms high-level natural language product concepts into production-ready, fully tested, containerized, and secured software applications.

Unlike simple code-completion tools or unconstrained AI wrappers, DevForge AI implements an **autonomous ten-agent software engineering team** operating inside strict architectural bounds. It incorporates:
- **Mandatory User Approval Gates** before applying any generated filesystem modification.
- **Isolated Docker Sandboxing** running non-root containers with hard CPU/memory quotas and dropped capabilities.
- **Automated Test Discovery & AI Self-Repair** running tests inside sandboxes and diagnosing failures with AST diff patches.
- **In-Browser Automation & Live Preview** via Playwright with SSRF interception, loopback port controls, and cloud metadata null-routing.
- **Immutable Git Checkpointing & Safe Rollback** allowing one-click restoration to any historical snapshot.
- **Integrated AST Security Scanner** checking for SQL injection, exposed secrets, XSS, unsafe subprocesses, and path traversal.
- **Tauri 2 + Rust Desktop Application** with a secure local agent, folder allowlisting, and bidirectional 3-way synchronization.
- **Automated Deployment & Disaster Recovery** featuring an automated 12-step deployment CLI, cryptographic SHA-256 backup manifests, and Nginx TLSv1.3 reverse proxying.

---

## 2. Complete Technology Stack

```mermaid
flowchart TD
    User([User / Browser / Desktop]) -->|HTTPS / WSS| Nginx[Nginx TLS 1.3 Reverse Proxy]
    User -->|Tauri IPC / Native| RustAgent[Tauri 2 Rust Local Agent]
    
    subgraph Frontend["Frontend Layer (React 18 + Vite)"]
        UI[Tailwind CSS + Lucide Icons]
        Monaco[Monaco Code Editor]
        Terminal[Xterm.js Terminal Stream]
        State[Zustand & React Context]
    end
    
    subgraph Backend["Backend Layer (Django 5.1 + Channels)"]
        API[Django REST Framework]
        WS[Django Channels + Redis Channel Layer]
        Auth[JWT Authentication & RBAC]
        Audit[Immutable Audit Logger]
        DB[(PostgreSQL / SQLite)]
    end

    subgraph AIEngine["AI Engine & Multi-Agent Swarm"]
        Router[Hybrid Inference Router]
        LocalLLM[Ollama: Qwen2.5-Coder]
        CloudLLM[OpenAI GPT-4o / Claude 3.5 Sonnet]
        Agents[10 Specialized Autonomous Agents]
        Pydantic[Strict Pydantic Validation Contracts]
    end

    subgraph Execution["Execution & Sandbox Layer"]
        DockerMgr[Execution Manager]
        Sandbox[Docker Isolated Container: Non-Root]
        BrowserMgr[Playwright Headless Browser + SSRF Filter]
        GitMgr[Git CLI & Checkpoint Service]
        SecScanner[AST Security & Secret Scanner]
    end

    Nginx --> Frontend
    Nginx --> Backend
    RustAgent <-->|REST API + Checkpoint Sync| API
    Frontend <-->|REST API| API
    Frontend <-->|WebSocket Events| WS
    API --> AIEngine
    AIEngine --> Router
    Router --> LocalLLM
    Router --> CloudLLM
    API --> Execution
    DockerMgr --> Sandbox
    BrowserMgr --> Sandbox
```

### Detailed Layer Breakdown
| Layer | Technologies & Libraries |
| :--- | :--- |
| **Frontend** | React 18, TypeScript 5.x, Vite, Tailwind CSS, Monaco Editor (`@monaco-editor/react`), Lucide React Icons, Xterm.js (PTY terminal emulation), Vitest & Testing Library. |
| **Backend** | Python 3.13, Django 5.1+, Django REST Framework (DRF), Django Channels (WebSockets), `channels-redis` 4.2+, PostgreSQL 16 / SQLite 3, SimpleJWT, Pydantic v2. |
| **AI Inference** | Hybrid Router: Local Ollama (`qwen2.5-coder:7b-instruct`), OpenAI API (`gpt-4o`), Anthropic API (`claude-3-5-sonnet-20241022`), Fernet symmetric secret encryption. |
| **Sandbox & Runtimes** | Docker Engine, Multi-Stage Dockerfiles, Python 3.11/3.12/3.13-slim, Node.js 18/20-alpine, Non-root `devforge:10001` user, cgroups v2 resource quotas. |
| **Browser Preview** | Playwright Chromium, headless automation, SSRF route interceptor (blocking private subnets, cloud metadata `169.254.169.254`, and unauthorized loopbacks). |
| **Desktop App** | Tauri 2.x, Rust, Tokio async runtime, native filesystem watcher, folder allowlisting, atomic writes. |
| **DevOps & Deploy** | Nginx (TLSv1.2/1.3, HSTS, HTTP/2), Systemd services, Docker Compose, automated 12-step deployment engine (`scripts/deploy.py`), Pyrefly static type checking. |

---

## 3. Phase-by-Phase Implementation History

### Phase 1: Core Foundation, Authentication & Multi-Tenant Workspaces
- **Identity & Access Management**: Custom `User` model with UUID primary keys, Argon2/PBKDF2 password hashing, JWT authentication via SimpleJWT, and RBAC (`Admin`, `Developer`, `Viewer`).
- **Workspace Isolation**: Multi-tenant `Project` model with project-scoped file hierarchies and configurable resource limits.
- **Audit Logging**: Immutable `AuditLog` service recording actor, IP, timestamp, action, and JSON payload metadata for all sensitive actions.

### Phase 2: Hybrid AI Inference Router & Privacy Protection
- **Multi-Provider Routing**: Unified AI inference router supporting local Ollama (`qwen2.5-coder:7b-instruct`) and cloud providers (`OpenAI`, `Anthropic`).
- **Cryptographic Security**: API keys encrypted at rest using Fernet symmetric encryption (`cryptography.fernet`).
- **Data Privacy Consent Gate**: Strict privacy firewall requiring explicit user opt-in before sending prompts to third-party cloud APIs.

### Phase 3 & 3.1: 10-Agent Autonomous Software Engineering Swarm
- **Specialized Multi-Agent Team**:
  1. *Requirements Analyst*: Deconstructs user vision into user stories and functional specifications.
  2. *System Architect*: Defines tech stack, database schemas, API contracts, and component topologies.
  3. *Sprint Planner*: Generates implementation tasks with dependency graphs and file ownership.
  4. *Backend Engineer*: Implements server models, controllers, services, migrations, and APIs.
  5. *Frontend Engineer*: Builds responsive UI components, state management, and API integrations.
  6. *Testing QA Specialist*: Generates unit, integration, and E2E test suites.
  7. *DevOps Engineer*: Generates Dockerfiles, CI/CD pipelines, environment configs, and health checks.
  8. *Security Auditor*: Conducts static vulnerability analysis and secret scanning.
  9. *Code Reviewer*: Evaluates code cleanliness, SOLID principles, and performance.
  10. *Technical Writer*: Generates OpenAPI specs, README, and developer setup manuals.
- **Strict Data Contracts**: All inter-agent communication enforced via Pydantic v2 validation models.
- **Live Streaming**: Server-Sent Events (SSE) and WebSocket channels for real-time thought, plan, and generation streaming.

### Phase 4: AST Code Generation & Staged File Modification
- **AST Generation Engine**: Generates valid code structures across Python, TypeScript, JavaScript, HTML, and CSS.
- **Staging & Approval Workflow**: Generated changes are staged in a staging manifest with unified Git diffs.
- **Safety Gate**: Strict human-in-the-loop requirement—zero filesystem modifications occur without explicit user approval.
- **Path Sanitization**: Comprehensive defense against directory traversal (`..`, null bytes, absolute paths).

### Phase 5: Isolated Docker Sandbox Execution
- **Sandboxed Execution**: Isolated container execution environment for user projects.
- **Zero Host Exposure**: Containers run as non-root user `devforge:10001` with `--cap-drop=ALL`.
- **Resource Enforcement**: Strict cgroup limits (e.g. 512MB RAM, 1.0 CPU core, max 64 PIDs, 30s timeout).
- **Interactive PTY Streaming**: Real-time bidirectional terminal streaming via WebSockets and Xterm.js.

### Phase 6: Automated Testing & AI Self-Repair Loop
- **Test Discovery**: Automatic scanning and execution of pytest, vitest, and jest suites inside the sandbox.
- **Structured Test Parser**: Parses test output into structured test cases, failures, and stack traces.
- **Automated AI Debugger**: When tests fail, AI analyzes stack traces, forms a hypothesis, generates a diff-based patch, stages the fix for user review, and re-executes tests upon approval.

### Phase 7: Live Application Preview & Browser Automation
- **Application Runtime Launcher**: Detects project framework (Django, FastAPI, Vite, Next.js, Flask) and boots it in an isolated container on a dynamic port.
- **Playwright Headless Automation**: Launches headless Chromium to navigate the live preview, take high-resolution screenshots, and collect console/network logs.
- **SSRF Interceptor**: Intercepts all browser network requests at the Playwright route level, immediately blocking cloud metadata endpoints (`169.254.169.254`), private IP ranges (RFC 1918), and unauthorized loopback ports.

### Phase 8: Git Version Control, Checkpoints & Rollback
- **Safe Git CLI Service**: Structured Git command execution with `shell=False` to prevent command injection.
- **Automated Checkpoints**: Creates atomic Git checkpoints before code generation, repair, or rollback.
- **Visual Commit & Diff History**: File-level diffs, commit logs, branch information, and unstaged change tracking.
- **Safe Rollback**: Reversible, additive rollbacks requiring explicit user confirmation ("CONFIRM").

### Phase 9: Advanced Security Review & Code Quality Engine
- **AST Security Analyzer**: Multi-vector security scanner evaluating:
  - SQL injection patterns (`raw()`, cursor concatenation).
  - Secret leaks (AWS keys, private keys, API tokens).
  - Cross-site scripting (XSS) and `dangerouslySetInnerHTML`.
  - Unsafe subprocess calls (`shell=True`, unsanitized exec).
  - Insecure CORS (`AllowAny`, `*`), missing headers, and insecure deserialization (`pickle.loads`).
- **Automated Remediation**: Produces structured finding cards with CVSS ratings, code references, and one-click diff remediation proposals.

### Phase 10: Tauri 2 Desktop Shell & Local Agent Synchronization
- **Tauri 2 Native App**: Cross-platform desktop application built with Rust and Tauri 2, reusing the React frontend.
- **Secure Local Agent**: High-performance local sync agent written in Rust with Tokio.
- **Folder Allowlisting & Blacklisting**: Enforces strict user-approved folder allowlists and blacklists sensitive paths (`.git`, `.ssh`, `.env`, system files).
- **3-Way Synchronization**: Bidirectional file synchronization with hash-based conflict detection.

### Phase 11: Production Deployment Automation & SRE Observability
- **12-Step Automated Deployment Engine (`scripts/deploy.py`)**: Runs pre-flight checks, full automated test suites, environment checks, migrations, asset compilation, and health probes with automated rollback upon failure.
- **Cryptographic Backup & Recovery Engine**: Django management commands (`backup_system`, `restore_system`) generating timestamped, SHA-256 verified archives of database and workspace files.
- **Deep Health Probes**: `/api/health/detailed/` monitoring database latency, disk space, Redis connectivity, and container runtimes.
- **Hardened Nginx Proxy**: Reverse proxy configuration featuring TLSv1.2/1.3, HSTS, secure cipher suites, rate limiting, and WebSocket proxying.

### Final Audit Remediation (12-Point Security & Type Hardening)
- **Docker Socket Decoupling**: Eliminated direct `/var/run/docker.sock` exposure to the Django backend web service.
- **Playwright Sandbox Restoration**: Removed `--no-sandbox` and implemented containerized browser route interception.
- **Production Secrets Validation**: Enforced startup checks (`ImproperlyConfigured`) ensuring no fallback keys run when `DJANGO_DEBUG=False`.
- **Pyrefly Type Alignment**: Resolved all static type checker warnings across models, views, and services to achieve a clean 0-error state.

---

## 4. Key Directory & File Layout

```text
E:\Devaloper\
├── ai_engine/                         # Core Autonomous AI Subsystem
│   ├── agents/                        # 10 Specialized Autonomous Agents
│   │   ├── requirements_agent.py
│   │   ├── architect_agent.py
│   │   ├── planner_agent.py
│   │   ├── backend_agent.py
│   │   ├── frontend_agent.py
│   │   ├── testing_agent.py
│   │   ├── devops_agent.py
│   │   ├── security_agent.py
│   │   ├── reviewer_agent.py
│   │   └── doc_agent.py
│   ├── browser/                       # Playwright Browser Automation & SSRF Interception
│   │   └── browser_manager.py
│   ├── code_generation/               # AST Code Generator & Staging Manifests
│   │   ├── ast_generator.py
│   │   ├── diff_engine.py
│   │   └── workspace_manager.py
│   ├── execution/                     # Docker Sandbox Manager & Resource Policies
│   │   ├── docker_adapter.py
│   │   └── execution_manager.py
│   ├── preview/                       # Dynamic App Runtime Launcher
│   │   └── preview_manager.py
│   ├── security/                      # AST Security & Vulnerability Scanner
│   │   ├── pattern_rules.py
│   │   └── security_engine.py
│   ├── testing/                       # Test Discovery, Execution & AI Repair Loop
│   │   ├── test_discovery.py
│   │   ├── test_runner.py
│   │   └── repair_agent.py
│   └── vcs/                           # Git Version Control & Checkpoint Service
│       └── git_service.py
├── backend/                           # Django REST Backend
│   ├── apps/
│   │   ├── accounts/                  # Auth, Users, Roles & Profiles
│   │   ├── ai_hub/                    # AI Providers, Tasks, Conversations & Streaming
│   │   ├── audit/                     # Immutable Audit Logging & Backup Commands
│   │   ├── preview_hub/               # Browser Preview & Screenshot Endpoints
│   │   ├── projects/                  # Projects, Files & Configurations
│   │   ├── security_hub/              # Vulnerability Scanning & Fix Proposal APIs
│   │   ├── testing_hub/               # Test Runs, Test Plans & Diagnosis APIs
│   │   ├── vcs_hub/                   # Git Operations & Rollback APIs
│   │   └── workspace/                 # Sandboxed Execution & Desktop Sync APIs
│   ├── config/                        # Django Settings, ASGI/WSGI, URL routing
│   │   ├── settings.py
│   │   └── asgi.py
│   ├── tests/                         # Pytest Suite (Phases 1-11)
│   └── requirements.txt
├── frontend/                          # React + TypeScript Frontend
│   ├── src/
│   │   ├── components/                # Modular UI Components (Workspace, Terminal, DiffView)
│   │   ├── context/                   # Auth, Project & WebSocket Contexts
│   │   ├── services/                  # Axios API Client & Endpoints
│   │   └── App.tsx
│   ├── package.json
│   └── vite.config.ts
├── src-tauri/                         # Tauri 2 Desktop Shell (Rust)
│   ├── src/
│   │   ├── local_agent.rs             # Secure Local Workspace Sync Agent
│   │   └── main.rs
│   └── Cargo.toml
├── deploy/                            # Deployment & Infrastructure Assets
│   ├── nginx/
│   │   └── nginx.conf                 # Hardened Nginx Reverse Proxy with TLS 1.3
│   └── systemd/                       # Systemd Service Units (backend, celery, beat)
├── scripts/                           # Operational & SRE Automation
│   ├── deploy.py                      # 12-Step Automated Deployment Engine
│   ├── package_release.py             # Release Sanitizer & Packager
│   └── generate_certs.py              # Self-Signed TLS Certificate Generator
├── docker-compose.yml                 # Multi-Container Production Orchestration
├── pyproject.toml                     # Pyrefly & Pyright Type Checker Config
└── pyrefly.toml                       # Standalone Pyrefly Configuration
```

---

## 5. Core Database Models & ORM Schema

| Model | Table Name | Purpose | Key Attributes |
| :--- | :--- | :--- | :--- |
| `User` | `accounts_user` | Multi-role user identity | `id` (UUID), `username`, `email`, `role` (`admin`, `developer`, `viewer`), `password` (Argon2) |
| `UserProfile` | `accounts_userprofile` | User preferences & defaults | `default_workspace_mode`, `cloud_ai_consent_default` |
| `Project` | `projects_project` | Core project workspace entity | `id` (UUID), `name`, `slug`, `owner_id`, `status`, `created_at` |
| `ProjectFile` | `projects_projectfile` | Virtual filesystem tracking | `project_id`, `path`, `content`, `size_bytes`, `sha256` |
| `ProjectConfiguration` | `projects_projectconfiguration` | Sandbox & runtime constraints | `project_id`, `max_memory_mb`, `max_cpu_cores`, `timeout_seconds`, `network_enabled` |
| `AIProvider` | `ai_hub_aiprovider` | LLM inference endpoint config | `provider_type` (`ollama`, `openai`, `anthropic`), `model_name`, `encrypted_api_key`, `is_active` |
| `AgentTask` | `ai_hub_agenttask` | Multi-agent execution task | `project_id`, `agent_role`, `status`, `input_prompt`, `output_artifacts`, `error_log` |
| `Execution` | `workspace_execution` | Sandboxed container execution | `id` (UUID), `project_id`, `runtime`, `command`, `status`, `exit_code`, `stdout`, `stderr`, `duration_ms` |
| `TestRun` | `testing_hub_testrun` | Automated test suite execution | `project_id`, `framework`, `total_tests`, `passed`, `failed`, `duration_seconds`, `raw_output` |
| `GitCheckpoint` | `vcs_hub_gitcheckpoint` | Immutable Git snapshot | `id` (UUID), `project_id`, `commit_hash`, `short_hash`, `trigger_reason`, `message`, `affected_files` |
| `GitOperation` | `vcs_hub_gitoperation` | Audit log of VCS commands | `operation_type` (`commit`, `branch`, `rollback`), `status`, `initiated_by` |
| `SecurityScan` | `security_hub_securityscan`| Security analysis run | `project_id`, `scanner_version`, `total_findings`, `critical_count`, `high_count`, `medium_count` |
| `SecurityFinding` | `security_hub_securityfinding` | Detected vulnerability instance | `scan_id`, `rule_id`, `severity`, `title`, `file_path`, `line_number`, `remediation_diff` |
| `AuditLog` | `audit_auditlog` | Immutable security audit log | `actor_id`, `action`, `resource_type`, `resource_id`, `ip_address`, `details`, `timestamp` |

---

## 6. Complete REST & WebSocket API Catalog

### Authentication & Accounts (`/api/auth/`)
- `POST /api/auth/register/` — Register new user account.
- `POST /api/auth/login/` — Obtain JWT access & refresh tokens.
- `POST /api/auth/token/refresh/` — Refresh expired JWT access token.
- `GET /api/auth/profile/` — Fetch authenticated user profile & preferences.

### Workspaces & Projects (`/api/projects/` & `/api/workspace/`)
- `GET, POST /api/projects/` — List owned projects or create a new project.
- `GET, PUT, DELETE /api/projects/{id}/` — Retrieve, update, or soft-delete a project.
- `GET /api/workspace/{project_id}/` — Full workspace tree, active files, and configuration.
- `POST /api/workspace/{project_id}/files/` — Create or update project files (subject to path safety).
- `POST /api/workspace/{project_id}/execute/` — Trigger isolated Docker execution.
- `POST /api/workspace/{project_id}/cancel/{execution_id}/` — Terminate a running container.
- `POST /api/workspace/{project_id}/sync/preview/` — Compute 3-way desktop sync diffs.
- `POST /api/workspace/{project_id}/sync/apply/` — Apply approved local-agent file synchronization.

### AI Hub & Multi-Agent Swarm (`/api/ai/`)
- `GET, POST /api/ai/providers/` — Manage Ollama, OpenAI, or Anthropic configurations.
- `POST /api/ai/consent/` — Grant or revoke consent for third-party cloud AI processing.
- `POST /api/ai/generate/` — Initiate autonomous multi-agent software generation workflow.
- `GET /api/ai/tasks/{task_id}/stream/` — SSE streaming of agent thoughts, logs, and artifacts.

### Testing & Debugging Hub (`/api/testing/`)
- `POST /api/testing/{project_id}/run/` — Discover and execute unit/integration test suites.
- `GET /api/testing/{project_id}/runs/` — Historical test execution records and coverage metrics.
- `POST /api/testing/{project_id}/diagnose/` — Trigger AI debugger on failing test cases.
- `POST /api/testing/{project_id}/apply-fix/` — Apply approved AI repair patch.

### Live Preview & Browser Automation (`/api/preview/`)
- `POST /api/preview/{project_id}/launch/` — Boot project application inside an isolated preview container.
- `POST /api/preview/{project_id}/inspect/` — Execute Playwright browser capture (screenshot, DOM, console logs).
- `POST /api/preview/{project_id}/stop/` — Terminate live preview container.

### Version Control & Checkpoints (`/api/vcs/`)
- `GET /api/vcs/{project_id}/status/` — Working tree status, modified files, and branch info.
- `GET /api/vcs/{project_id}/history/` — Paginated Git commit history and unified diffs.
- `POST /api/vcs/{project_id}/checkpoints/` — Create an atomic named milestone checkpoint.
- `POST /api/vcs/{project_id}/rollback/preview/` — Preview changes prior to rolling back.
- `POST /api/vcs/{project_id}/rollback/apply/` — Execute safe additive rollback (`CONFIRM` required).

### Security Hub (`/api/security/`)
- `POST /api/security/{project_id}/scan/` — Execute AST vulnerability analysis and dependency scan.
- `GET /api/security/{project_id}/findings/` — List discovered vulnerabilities with severity filters.
- `POST /api/security/{project_id}/remediate/` — Apply checkpoint-protected vulnerability remediation.

### System & SRE Observability (`/api/health/`)
- `GET /api/health/` — Lightweight health check for load balancer probes.
- `GET /api/health/detailed/` — Deep system probe (DB latency, Redis status, disk space, Docker daemon).

---

## 7. Security Architecture & Threat Defenses

```mermaid
flowchart LR
    subgraph Defenses["Security & Defense Perimeter"]
        direction TB
        D1["Non-Root Container (UID 10001)"]
        D2["Dropped Linux Capabilities (--cap-drop=ALL)"]
        D3["SSRF Interceptor (Blocks RFC 1918 & Cloud Metadata)"]
        D4["Path Traversal Defense (Canonical Path Sanitization)"]
        D5["Fernet Symmetric Key Encryption for Cloud Tokens"]
        D6["Git Shell=False Argument Vector Validation"]
        D7["Argon2 Password Hashing & Strict RBAC"]
        D8["Automated Pre-Flight Checkpoint Protection"]
    end
    
    Attacker([Threat Vector / Malicious Code]) --> Defenses
    Defenses --> SafeHost[Hardened Host Operating System]
```

1. **Host Isolation**: Generated code is **never executed directly on the host**. All execution is routed to unprivileged, ephemeral Docker containers with CPU/memory limits, PID restrictions, and read-only mounts where appropriate.
2. **SSRF Mitigation**: Headless browser automation intercepts every network route at the socket level. Requests to cloud metadata (`169.254.169.254`, `metadata.google.internal`), private IPv4/IPv6 subnets, or unassigned loopback ports are blocked with client aborts.
3. **Filesystem Defense**: Workspace managers use strict POSIX path normalization to reject absolute paths, null bytes, and traversal tokens (`..`).
4. **Secret Hardening**: All cloud LLM tokens are encrypted with Fernet keys. In production mode (`DJANGO_DEBUG=False`), the backend will abort startup (`ImproperlyConfigured`) if default or weak secrets are detected.
5. **No Shell Injections**: Git operations and system commands strictly use structured argument lists (`shell=False`).
6. **Audit Trail**: Every file modification, container run, rollback, and security remediation produces an immutable audit record in the database.

---

## 8. Verification & Test Metrics

### Test Suite Summary
- **Backend (Pytest)**: **168 Tests Total**
  - **156 PASSED**
  - **12 SKIPPED** (cleanly gated for offline Docker daemon environments)
  - **0 FAILED** (100% pass rate)
  - Execution Time: ~6 minutes across all 11 phases.
- **Frontend (Vitest)**: **43 PASSED** across 11 test suites (100% pass rate).
- **Cumulative Test Cases**: **211 Automated Tests Verified**.
- **Static Type Checking (Pyrefly)**: **0 ERRORS** across all backend and AI engine modules.
- **Production Check**: `python manage.py check --deploy` passes with **0 warnings**.
- **Frontend Production Build**: `npm run build` succeeds cleanly in **9.01 seconds**.

---

## 9. Operations, Deployment & Disaster Recovery

### Standard Development Commands
```bash
# Activate Python Virtual Environment
.venv\Scripts\activate

# Run Backend Development Server
python backend/manage.py runserver 0.0.0.0:8000

# Run Frontend Development Server
npm run dev --prefix frontend

# Run Full Pytest Suite
pytest backend/tests/ -q

# Run Frontend Vitest Suite
npm test --prefix frontend -- --run

# Run Static Type Check (Pyrefly)
pyrefly check backend/ ai_engine/ scripts/
```

### 12-Step Automated Deployment Engine
DevForge AI includes an automated deployment manager in `scripts/deploy.py`:
```bash
# Run local pre-flight checks, testing, migrations, and asset compilation
python scripts/deploy.py --target local

# Deploy via Docker Compose with health probing and auto-rollback
python scripts/deploy.py --target docker

# Deploy to Linux Systemd services
python scripts/deploy.py --target systemd
```

### Cryptographic Backup & Recovery
```bash
# Create an encrypted backup archive with SHA-256 manifest
python backend/manage.py backup_system --output-dir backups/

# Restore the system from a verified backup
python backend/manage.py restore_system --archive backups/devforge_backup_latest.tar.gz --confirm
```

### Release Packaging
The distribution packaging script (`scripts/package_release.py`) performs an automated secret audit, removes development artifacts (`.git`, `node_modules`, `db.sqlite3`, real `.env`), and produces a production zip package:
```bash
python scripts/package_release.py
# Output: dist_release/devforge-ai-release-v1.0.0.zip (SHA-256 verified)
```

---

## 10. Directives for ChatGPT When Answering Questions

When using this report in ChatGPT, follow these operating rules:
1. **Preserve Architectural Safety**: Always respect the mandatory human approval gate for code changes, non-root container isolation, and SSRF restrictions.
2. **Adhere to Data Contracts**: Inter-agent communication must follow existing Pydantic validation models located in `ai_engine/`.
3. **Use Safe System Calls**: Never propose `shell=True` for subprocesses or raw string concatenation for SQL or Git commands.
4. **Follow Relative App Paths**: In backend Django modules, respect the `search-path` configuration (`backend/` as the primary import root for `apps.*`).
5. **Maintain 100% Test Coverage**: When writing new features or fixing bugs, supply corresponding pytest unit/integration test cases matching the conventions established across `backend/tests/test_phase*.py`.
