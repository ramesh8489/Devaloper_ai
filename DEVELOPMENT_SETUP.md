# DevForge AI — Development Setup Guide

## Prerequisites

- **Verified Installed on This Host**:
  - Python 3.13+ (`venv`, `pip`)
  - Node.js 20+ (`npm`)
  - Git 2.56+
- **Optional / Production Services (Not Installed on Current Host)**:
  - PostgreSQL 15+ (for `DB_ENGINE=postgresql`; SQLite is active by default for zero-cost local dev)
  - Ollama (for local zero-cost LLM inference at `http://localhost:11434`)
  - Docker Engine (for Phase 3/4 isolated container execution)
  - Rust + Cargo (for compiling the `desktop/src-tauri` Tauri 2 shell)

## 1. Backend Setup

```powershell
cd e:\Devaloper
python -m venv .venv
.\.venv\Scripts\pip.exe install -r backend\requirements.txt
.\.venv\Scripts\pip.exe install --no-deps -e ai_engine

cd backend
Copy-Item .env.example .env
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

To switch to PostgreSQL, update `backend/.env`:
```env
DB_ENGINE=postgresql
DB_NAME=devforge_ai
DB_USER=devforge
DB_PASSWORD=your-password
DB_HOST=localhost
DB_PORT=5432
```

## 2. Frontend Setup

```powershell
cd e:\Devaloper\frontend
npm install
npm run dev
```
The Vite dev server starts at `http://localhost:5173` and proxies `/api/*` to `http://127.0.0.1:8000`.

## 3. Running Tests & Verification

Backend + AI Engine tests:
```powershell
cd e:\Devaloper\backend
..\.venv\Scripts\python.exe manage.py check
..\.venv\Scripts\pytest.exe -v
```

Frontend tests + Production build:
```powershell
cd e:\Devaloper\frontend
npm test
npm run build
```

