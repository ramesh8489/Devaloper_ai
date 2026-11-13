# DevForge AI — System Architecture (Phase 1 & Phase 2)

## 1. High-Level Layered Design

```text
+-----------------------------------------------------------------------------------------+
|  Presentation Layer (React 18 + TypeScript + Vite + Bootstrap 5 + Monaco Editor)        |
|  - Real-Time AI Workspace: Streaming Chat (SSE), Context Panel, Intelligence Toolset    |
|  - Providers Console: Execution Policy (LOCAL_ONLY / HYBRID / CLOUD_ONLY), Ollama Health|
|  - Desktop Shell (Prepared): Tauri 2 + Rust Local Agent                                 |
+--------------------------------------------+--------------------------------------------+
                                             | REST (JWT) + Server-Sent Events (SSE)
+--------------------------------------------v--------------------------------------------+
|  Backend API & Control Plane (`backend/`)                                               |
|  - `apps.accounts`: Auth, JWT rotation, UserProfile (`ai_execution_mode`), RBAC         |
|  - `apps.projects`: Project CRUD, Config, Files, Git, Checkpoints                       |
|  - `apps.ai_hub`: AI Providers, Models, Conversation/Messages, SSE stream generator     |
|  - `apps.workspace`: Safe File API, Execution Policy, Channels WebSockets               |
|  - `apps.audit`: Immutable redacted AuditLog                                            |
+--------------------------------------------+--------------------------------------------+
                                             | Direct Service Bridge
+--------------------------------------------v--------------------------------------------+
|  Independent AI Engine (`ai_engine/`)                                                   |
|  - `providers/`: BaseLLMProvider, OllamaProvider (streaming/tags), CloudLLMProvider    |
|  - `router/`: ModelRouter (LOCAL_ONLY, HYBRID, CLOUD_ONLY, strict privacy gates)        |
|  - `context/`: ProjectContextEngine (bounded character budgets, privacy flags)           |
|  - `intelligence/`:                                                                     |
|      * RequirementsAnalyzer (17-field JSON schema extraction & bounded retry)           |
|      * ArchitectureGenerator (12-section technical blueprint generation)                |
|      * DevelopmentPlanner (Ordered task breakdown, dependencies, DB task creator)       |
|  - `agents/`: 10 specialized agent interfaces + AgentOrchestrator                       |
|  - `security/`: WorkspaceBoundary, PermissionManager                                    |
|  - `workspace/`: CloudWorkspaceInterface, LocalWorkspaceInterface, DockerExecutionSpec  |
+--------------------------------------------+--------------------------------------------+
                                             | HTTP (Localhost / Zero Network Latency)
+--------------------------------------------v--------------------------------------------+
|  Local Inference Engine: Ollama v0.40.16 (`http://localhost:11434`)                     |
|  - Active Model: `qwen2.5-coder:1.5b` (986 MB, optimized for 8 GB RAM / CPU)           |
|  - Streaming Endpoints: `/api/chat` (stream=True), `/api/generate`, `/api/tags`         |
+-----------------------------------------------------------------------------------------+
```

---

## 2. Real-Time Streaming Architecture

Browser frontend connects exclusively through the Django backend control plane to ensure centralized authentication, token usage logging, and conversation persistence:

```text
[ Browser / WorkspacePage ]
       │  GET /api/ai/conversations/{id}/stream/?message=...
       │  (Authorization: Bearer <jwt>)
       ▼
[ Django Backend: ConversationStreamView ]
       │  validates conversation ownership & project context
       │  yields StreamingHttpResponse(content_type="text/event-stream")
       ▼
[ ai_engine.router: ModelRouter ]
       │  evaluates UserProfile.ai_execution_mode & provider availability
       │  enforces privacy invariant: no silent cloud fallback
       ▼
[ ai_engine.providers: OllamaProvider ]
       │  POST http://localhost:11434/api/chat (stream=true)
       ▼
[ Local Ollama Engine: qwen2.5-coder:1.5b ]
       │
       │  (SSE line chunks: data: {"type": "token", "delta": "..."}\n\n)
       ▼
[ Browser ReadableStream Reader ]  --> Real-time UI token display
```

---

## 3. Privacy & Execution Policy Enforcement

DevForge AI implements a strict three-tier AI routing policy:

1. **`LOCAL_ONLY`**:
   - All prompts, files, context, and intelligence requests are routed exclusively to local Ollama.
   - Zero outbound cloud network requests.
   - Strict ₹0 cost guarantee.

2. **`HYBRID`**:
   - Prioritizes local Ollama for zero-cost, private inference.
   - Cloud providers are considered only when explicitly configured and only if `cloud_code_consent=True` is verified.
   - **Invariant**: If a user has not provided explicit privacy consent, requests never leave the host machine.

3. **`CLOUD_ONLY`**:
   - Routes requests to configured external providers only when explicitly selected by the user.

---

## 4. Resource-Constrained Host Optimization (8 GB RAM / Intel CPU)

To ensure smooth operation on development machines with 8 GB RAM and dual-core CPUs:
- **Default Character Budget**: Set to 12,000 characters (~3,000 tokens) in `ProjectContextEngine`.
- **Targeted File Selection**: Context is assembled strictly from project metadata, stack configuration, and files specifically checked by the user in the UI checklist.
- **Truncation Markers**: Large files are safely truncated with line numbers and truncation notices (`[Content truncated to ... characters]`).
- **Stream Throttling**: Line-buffered SSE events prevent memory accumulation in Django or browser process memory.

---

## 5. Multi-Agent Orchestration Pipeline (Phase 3)

The `MultiAgentOrchestrationEngine` coordinates the 10 specialist agents through a controlled sequential workflow:

```text
[ Project Idea ]
       │
       ▼
[ Step 1: Project Manager ] ──> Scope & Feasibility
       │
       ▼
[ Step 2: Requirements Analyst ] ──> Functional & Non-Functional Specs
       │
       ▼
[ Step 3: System Architect ] ──> Modular Topology & Tech Stack
       │
       ├─────────────────────────┬─────────────────────────┐
       ▼                         ▼                         ▼
[ Step 4: Frontend Dev ]  [ Step 5: Backend Dev ]   [ Step 6: Database Architect ]
 (Pages, Components)       (REST APIs, Services)     (Schema, Entities, Indexes)
       │                         │                         │
       └─────────────────────────┼─────────────────────────┘
                                 ▼
                     [ Step 7: Security Analyst ] ──> Threat Model & OWASP Defenses
                                 │
                                 ▼
                     [ Step 8: DevOps Engineer ] ──> Containerization & CI/CD
                                 │
                                 ▼
                     [ Step 9: QA Engineer ] ──> Test Matrix & Acceptance Checks
                                 │
                                 ▼
                     [ Step 10: Code Reviewer ] ──> Technical Audit & Sign-Off
                                 │
                                 ▼
             [ Project Manager: Consolidated Blueprint ]
                                 │
                                 ▼
                   [ Save Tasks to Project: AgentTask ]
```

---

## 6. Phase Separation

- **Phase 1 (Completed)**: Foundation platform, authentication, normalized database models, REST API, `ai_engine` interfaces, 10 agent definitions, Monaco IDE workspace UI, security controls, and unit test suite.
- **Phase 2 (Completed)**: Real local Ollama provider integration (`qwen2.5-coder:1.5b`), hybrid execution mode routing, persistent conversations, real-time SSE streaming, bounded context engine, structured intelligence engines (Requirements, Architecture, Planning with direct DB persistence), and upgraded React developer workspace.
- **Phase 3 (Completed)**: Autonomous Multi-Agent Orchestration Engine coordinating the 10 specialist agents, sequential CPU-safe execution, structured Pydantic contracts, SSE progress streaming, cancellation, output inspector, and direct `AgentTask` DB persistence.
- **Phase 4 (Next)**: Autonomous File Synthesis, Diff Generation, Human Approval Modals, and Workspace File Modification Engine.
- **Phase 5**: Docker execution sandboxing, live terminal command runner, and environment isolation.
- **Phase 6**: Automated testing, linting runner, and iterative debugger feedback loop.
