# DevForge AI — API Documentation (Phase 1 & Phase 2)

All responses use a consistent envelope:

```json
{
  "success": true,
  "message": "ok",
  "data": { ... }
}
```

Errors return:

```json
{
  "success": false,
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "details": { ... }
  }
}
```

---

## 1. System Health
- `GET /api/health/` — Public backend health check.

---

## 2. Authentication & User Profile (`/api/auth/`)
- `POST /api/auth/register/` — Register developer account, create `UserProfile` (with default `ai_execution_mode="local_only"`), issue JWT access + refresh tokens.
- `POST /api/auth/login/` — Authenticate via username or email, issue JWT pair.
- `POST /api/auth/logout/` — Blacklist refresh token & write audit event.
- `POST /api/auth/refresh/` — Rotate refresh token and issue new access token.
- `GET /api/auth/me/` — Return authenticated user, profile, and active execution mode.
- `PATCH /api/auth/me/` — Update user names & profile preferences.
- `GET /api/auth/sessions/` — List active non-blacklisted JWT sessions.

---

## 3. Projects & Workspaces (`/api/projects/`)
- `GET /api/projects/` — Paginated list of projects owned by `request.user` (supports `?status=` and `?search=`).
- `POST /api/projects/` — Create project + `ProjectConfiguration` + `GitRepository` + baseline `ProjectFile`s + `Checkpoint`.
- `GET /api/projects/{id}/` — Retrieve owned project.
- `PATCH /api/projects/{id}/` — Update owned project & configuration.
- `DELETE /api/projects/{id}/` — Delete owned project.
- `GET /api/projects/dashboard/summary/` — Aggregated project counts, recent projects, executions, activities, and token usage.

---

## 4. AI Providers & Execution Policies (`/api/ai/`)
- `GET /api/ai/providers/` — List user's configured providers (never returns plaintext API keys).
- `POST /api/ai/providers/` — Create provider (API key encrypted at rest; Ollama local default auto-provisioned).
- `PATCH /api/ai/providers/{id}/` — Update provider configuration.
- `DELETE /api/ai/providers/{id}/` — Delete provider.
- `POST /api/ai/providers/{id}/health/` — Execute live health check & model discovery (calls Ollama `/api/tags`).
- `GET /api/ai/models/` — List discovered/configured models for user's providers.
- `GET /api/ai/execution-mode/` — Retrieve user's configured AI execution mode (`local_only`, `hybrid`, `cloud_only`).
- `PUT /api/ai/execution-mode/` — Update user's configured AI execution mode.

---

## 5. AI Conversations & Real-Time Streaming (`/api/ai/conversations/`)
- `GET /api/ai/conversations/?project_id={id}` — List conversations owned by authenticated user (filtered optionally by project or standalone).
- `POST /api/ai/conversations/` — Create new AI conversation with optional project binding, title, execution mode.
- `GET /api/ai/conversations/{id}/` — Retrieve conversation detail.
- `PATCH /api/ai/conversations/{id}/` — Rename conversation or update model/execution mode.
- `DELETE /api/ai/conversations/{id}/` — Delete conversation & cascade messages with strict ownership verification.
- `GET /api/ai/conversations/{id}/messages/` — List all ordered messages in conversation.
- `POST /api/ai/conversations/{id}/messages/` — Send non-streaming chat message, routes through `ModelRouter`, persists user & assistant messages, returns updated conversation history.
- `GET /api/ai/conversations/{id}/stream/?message=...` — Server-Sent Events (SSE) streaming endpoint returning `text/event-stream`. Streams chunk tokens (`data: {"type": "token", "delta": "..."}\n\n`) and finalizes with `data: {"type": "done", "full_text": "...", "provider": "...", "model": "..."}\n\n`. Supports client-side aborting.

---

## 6. Project Context Engine (`/api/ai/context/preview/`)
- `POST /api/ai/context/preview/` — Assemble and preview bounded context payload. Accepts `project_id`, `include_tree` (bool), `selected_file_ids` (uuid list), `max_context_chars` (default 12,000 chars / ~3,000 tokens for 8GB RAM host). Returns preview text, character/token count, truncated indicators, and privacy flags.

---

## 7. Autonomous Intelligence Engines (`/api/ai/`)
- `POST /api/ai/analyze-requirements/` — Natural Language Idea to 17-field structured JSON document (`ProjectRequirementsDoc`) with schema validation & bounded retries.
- `POST /api/ai/generate-architecture/` — Generates 12-section technical blueprint (`ProjectArchitectureDoc`) covering system components, data flow, API contracts, deployment, scaling, and security.
- `POST /api/ai/generate-plan/` — Generates prioritized, dependency-ordered development task breakdown (`DevelopmentPlanDoc`).
- `POST /api/ai/generate-plan/save-tasks/` — Persists generated plan items directly to database `AgentTask` records under the project.

---

## 8. Multi-Agent Orchestration Engine (`/api/orchestration/`)
- `POST /api/orchestration/workflows/` — Initialize a new multi-agent orchestration workflow. Accepts `project_idea` (str), `title` (str), `project_id` (uuid, optional), `execution_mode` ("local_only" | "hybrid" | "cloud_only"), `cloud_consent` (bool). Pre-allocates all 10 specialist agent steps.
- `GET /api/orchestration/workflows/` — List user's orchestration workflows (filterable by `?project_id=`).
- `GET /api/orchestration/workflows/{id}/` — Retrieve workflow details, current step, agent execution records, outputs, and consolidated development blueprint.
- `POST /api/orchestration/workflows/{id}/cancel/` — Cancel a running workflow; immediately halts downstream execution and marks pending/running steps as `skipped`.
- `POST /api/orchestration/workflows/{id}/save-tasks/` — Persist the workflow's consolidated development tasks directly into `AgentTask` records under the project.
- `GET /api/orchestration/workflows/{id}/stream/` — Server-Sent Events (SSE) streaming endpoint returning `text/event-stream`. Streams live step lifecycle events (`step_start`, `step_complete`, `step_failed`, `workflow_complete`, `workflow_cancelled`).

---

## 9. Multi-Agent Registry & Tasks (`/api/agents/`)
- `GET /api/agents/` — List the 10 registered specialist agents.
- `GET /api/agents/tasks/` — List tasks for user's projects (`?project_id=`).
- `POST /api/agents/tasks/` — Register an agent task on an owned project.

---

## 9. Workspace & Executions (`/api/workspace/`)
- `GET /api/workspace/{project_id}/` — Full IDE workspace payload (project, git, files, tasks, executions, checkpoints, policy, AI status).
- `GET /api/workspace/{project_id}/files/` — List workspace files.
- `POST /api/workspace/{project_id}/files/` — Create/update file with strict path-traversal validation.
- `GET /api/executions/` — List execution history for user's projects.
- `GET /api/executions/{id}/` — Retrieve execution detail.

---

## 10. WebSocket (Django Channels)
- `ws://<host>/ws/workspace/{project_id}/` — Authenticated WebSocket consumer prepared for Phase 3 agent coordination and real-time execution events.
