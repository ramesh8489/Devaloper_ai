# DevForge AI — Phase 1 Foundation

> **Describe Your Idea. AI Builds Your Software.**

DevForge AI is an enterprise-grade autonomous AI software development platform designed for hybrid local (Ollama) and cloud LLM orchestration, strict ownership isolation, and sandboxed execution.

## Phase 1 Architecture Overview

- **`frontend/`**: React 18 + TypeScript + Vite + Bootstrap 5 dark developer IDE workspace + Monaco Editor integration + Vitest + Playwright preparation.
- **`backend/`**: Python 3.13 + Django 5.2 + Django REST Framework + SimpleJWT + Django Channels + PostgreSQL/SQLite support.
- **`ai_engine/`**: Independent Python orchestration package (`providers`, `router`, 10 specialized `agents`, `orchestration`, `memory`, `security`, `workspace` & `DockerExecutionSpec`).
- **`desktop/`**: Tauri 2 + Rust sandboxed local workspace agent preparation (`src-tauri/`).

## Documentation Map

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture, boundaries, and future phase roadmap
- [DATABASE_DESIGN.md](DATABASE_DESIGN.md) — Normalized 16-entity schema, indexes, and constraints
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — REST & WebSocket endpoint reference
- [SECURITY.md](SECURITY.md) — Authentication, encryption, path sandboxing, and Docker policy
- [DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md) — Local environment setup, run commands, and testing
- [PHASE_1_REPORT.md](PHASE_1_REPORT.md) — Technical audit, verification results, and Phase 2 readiness

## Quick Start

See [DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md) for exact installation, migration, and startup commands.

