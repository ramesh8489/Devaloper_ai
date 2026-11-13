# DevForge AI — System Architecture (Phase 1)

## 1. High-Level Layered Design

```text
+-------------------------------------------------------------------+
|  Presentation Layer                                               |
|  - Web UI: React + TypeScript + Vite + Bootstrap 5 + Monaco       |
|  - Desktop Shell (Prepared): Tauri 2 + Rust Local Agent           |
+---------------------------------+---------------------------------+
                                  | REST (JWT) + Channels WebSockets
+---------------------------------v---------------------------------+
|  Backend API & Control Plane (`backend/`)                         |
|  - `apps.accounts`: Auth, JWT rotation, UserProfile, RBAC         |
|  - `apps.projects`: Project CRUD, Config, Files, Git, Checkpoints |
|  - `apps.ai_hub`: Encrypted Providers, Models, Agents, UsageLog   |
|  - `apps.workspace`: Safe File API, Execution Policy, Channels    |
|  - `apps.audit`: Immutable redacted AuditLog                      |
+---------------------------------+---------------------------------+
                                  | Service Layer Bridge
+---------------------------------v---------------------------------+
|  Independent AI Engine (`ai_engine/`)                             |
|  - `providers/`: BaseLLMProvider, OllamaProvider, CloudLLMProvider|
|  - `router/`: ModelRouter (priority selection, fallback, metrics) |
|  - `agents/`: 10 specialized agent interfaces + AgentOrchestrator |
|  - `security/`: WorkspaceBoundary, PermissionManager              |
|  - `workspace/`: CloudWorkspaceInterface, LocalWorkspaceInterface,|
|                  DockerExecutionSpec                              |
+-------------------------------------------------------------------+
```

## 2. Cloud vs Local Workspace Boundary

| Aspect | Cloud Workspace | Local Workspace (Tauri 2) |
|---|---|---|
| Storage | `ProjectFile` in database / cloud object store | User-approved local directory only |
| Path Safety | `sanitize_workspace_relative_path` | `WorkspaceBoundary` + Rust `canonicalize()` prefix check |
| AI Inference | Local Ollama or consented Cloud LLM | Local Ollama first; cloud requires explicit consent |
| Execution | `DockerExecutionSpec` (no-priv, net-none, limits) | Local sandboxed Tauri command approval gate |

## 3. Phase Separation

- **Phase 1 (Implemented)**: Foundation platform, auth, normalized 16-entity DB, REST API, `ai_engine` interfaces, 10 agent definitions, IDE workspace UI, security controls, and test suite.
- **Phase 2 (Next)**: Live Ollama/cloud interactive chat streaming over Channels WebSockets, PostgreSQL production deployment, and Tauri desktop build pipeline.
- **Phase 3**: Autonomous LangGraph multi-agent planning, code generation, and human-approved patch application.
- **Phase 4**: Live Docker sandboxed build/test execution and automated debugger feedback loop.

