# DevForge AI — Enterprise-Grade Autonomous AI Software Platform

> **Describe Your Idea. AI Builds Your Software.**

DevForge AI is an advanced autonomous AI software development platform built for hybrid local (Ollama) and cloud LLM orchestration, strict user privacy, and resource-efficient execution on developer machines.

---

## Architecture Overview

- **`frontend/`**: React 18 + TypeScript + Vite + Bootstrap 5 dark developer IDE workspace with Monaco Editor, real-time Server-Sent Events (SSE) AI streaming chat, project context builder, and autonomous intelligence tooling (Requirements, Architecture, Planning).
- **`backend/`**: Python 3.13 + Django 5.2 + Django REST Framework + SimpleJWT + Django Channels + PostgreSQL/SQLite support.
- **`ai_engine/`**: Standalone Python package containing:
  - `providers`: Production-ready `OllamaProvider` (streaming `/api/chat`, tags, non-streaming, resilient timeout/error handling) and `CloudLLMProvider`.
  - `router`: `ModelRouter` enforcing execution modes (`LOCAL_ONLY`, `HYBRID`, `CLOUD_ONLY`) and privacy gates.
  - `context`: `ProjectContextEngine` providing bounded token budgeting and selective file inclusion.
  - `intelligence`: `RequirementsAnalyzer` (17-field schema), `ArchitectureGenerator` (12-section blueprint), and `DevelopmentPlanner` (ordered tasks with direct database persistence).
  - 10 specialized agent definitions (`Architect`, `FrontendDev`, `BackendDev`, `SecurityAnalyst`, `DevOpsEngineer`, etc.).
- **`desktop/`**: Tauri 2 + Rust sandboxed local workspace agent preparation (`src-tauri/`).

---

## Documentation Map

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture, real-time SSE streaming, and privacy policy
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — Complete REST, SSE streaming, and WebSocket endpoints
- [PHASE_2_REPORT.md](PHASE_2_REPORT.md) — Phase 2 implementation report, test results, and verification evidence
- [PHASE_1_REPORT.md](PHASE_1_REPORT.md) — Phase 1 technical assessment and architectural audit
- [DATABASE_DESIGN.md](DATABASE_DESIGN.md) — Database schema, relationships, and migrations
- [SECURITY.md](SECURITY.md) — Authentication, credential encryption, path sandboxing, and execution isolation
- [DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md) — Local environment setup, dependencies, and testing guide

---

## Quick Verification

```bash
# 1. Django System Check
cd backend
python manage.py check

# 2. Backend Automated Test Suite (17 Tests)
pytest -v

# 3. Frontend Unit Tests & Build
cd ../frontend
npm test -- --run
npm run build
```
