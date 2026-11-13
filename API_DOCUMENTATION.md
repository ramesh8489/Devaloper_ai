# DevForge AI — API Documentation (Phase 1)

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

## Health
- `GET /api/health/` — Public backend health check.

## Authentication (`/api/auth/`)
- `POST /api/auth/register/` — Register developer account, create `UserProfile`, issue JWT access + refresh tokens.
- `POST /api/auth/login/` — Authenticate via username or email, issue JWT pair.
- `POST /api/auth/logout/` — Blacklist refresh token & write audit event.
- `POST /api/auth/refresh/` — Rotate refresh token and issue new access token.
- `GET /api/auth/me/` — Return authenticated user & profile.
- `PATCH /api/auth/me/` — Update user names & profile preferences.
- `GET /api/auth/sessions/` — List active non-blacklisted JWT sessions.

## Projects (`/api/projects/`)
- `GET /api/projects/` — Paginated list of projects owned by `request.user` (supports `?status=` and `?search=`).
- `POST /api/projects/` — Create project + `ProjectConfiguration` + `GitRepository` + baseline `ProjectFile`s + `Checkpoint`.
- `GET /api/projects/{id}/` — Retrieve owned project.
- `PATCH /api/projects/{id}/` — Update owned project & configuration.
- `DELETE /api/projects/{id}/` — Delete owned project.
- `GET /api/projects/dashboard/summary/` — Aggregated project counts, recent projects, executions, activities, and token usage.

## AI Providers, Models & Agents
- `GET /api/ai/providers/` — List user's configured providers (never returns API keys).
- `POST /api/ai/providers/` — Create provider (API key encrypted at rest).
- `PATCH /api/ai/providers/{id}/` — Update provider configuration.
- `DELETE /api/ai/providers/{id}/` — Delete provider.
- `POST /api/ai/providers/{id}/health/` — Execute live health check & model discovery.
- `GET /api/ai/models/` — List discovered/configured models for user's providers.
- `GET /api/agents/` — List the 10 registered specialist agents.
- `GET /api/agents/tasks/` — List tasks for user's projects (`?project_id=`).
- `POST /api/agents/tasks/` — Register an agent task on an owned project.

## Workspace & Executions
- `GET /api/workspace/{project_id}/` — Full IDE workspace payload (project, git, files, tasks, executions, checkpoints, policy, AI status).
- `GET /api/workspace/{project_id}/files/` — List workspace files.
- `POST /api/workspace/{project_id}/files/` — Create/update file with strict path-traversal validation.
- `GET /api/executions/` — List execution history for user's projects.
- `GET /api/executions/{id}/` — Retrieve execution detail.

## WebSocket (Django Channels)
- `ws://<host>/ws/workspace/{project_id}/` — Authenticated WebSocket consumer prepared for Phase 2/3 streaming.

