# DevForge AI — Database Design

## Database Engine Strategy

- **Primary Production Target**: PostgreSQL (`psycopg[binary]`, configured via `DB_ENGINE=postgresql`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`).
- **Zero-Cost Local Dev/CI Mode**: SQLite (`DB_ENGINE=sqlite`) when PostgreSQL is not installed on the local workstation.

## Normalized Entities (16 Models)

| # | Entity | Django App | Purpose & Key Constraints |
|---|---|---|---|
| 1 | `User` | `accounts` | UUID PK, unique `email`, `role` (`admin`/`developer`/`viewer`) |
| 2 | `UserProfile` | `accounts` | 1:1 with `User`; `default_workspace_mode`, `approved_local_root`, `cloud_ai_consent_default` |
| 3 | `Project` | `projects` | UUID PK, `owner` FK, unique `(owner, slug)`, indexed `(owner, status)` |
| 4 | `ProjectConfiguration` | `projects` | 1:1 with `Project`; stack prefs, `execution_environment`, AI provider/model prefs, CPU/RAM limits |
| 5 | `ProjectFile` | `projects` | UUID PK, `project` FK, unique `(project, path)`, SHA-256 checksum & size |
| 6 | `AIProvider` | `ai_hub` | UUID PK, `owner` FK, unique `(owner, name)`, Fernet `encrypted_api_key`, `cloud_code_consent` |
| 7 | `AIModel` | `ai_hub` | UUID PK, `provider` FK, unique `(provider, model_id)` |
| 8 | `Agent` | `ai_hub` | UUID PK, unique `agent_key`, `allowed_tools`, `permission_config` |
| 9 | `AgentTask` | `ai_hub` | UUID PK, `project` FK, `agent` FK, `assigned_by` FK, indexed `(project, -created_at)` |
| 10 | `Conversation` | `ai_hub` | UUID PK, `project` FK, `owner` FK |
| 11 | `ConversationMessage` | `ai_hub` | UUID PK, `conversation` FK, `role`, `model_used` |
| 12 | `Execution` | `workspace` | UUID PK, `project` FK, `triggered_by` FK, `approved_by` FK, `requires_approval`, limits |
| 13 | `Checkpoint` | `projects` | UUID PK, `project` FK, `snapshot_manifest`, `git_commit_hash` |
| 14 | `GitRepository` | `projects` | 1:1 with `Project`; branch & status metadata |
| 15 | `UsageLog` | `ai_hub` | UUID PK, `user` FK, `project` FK, `provider` FK, token counts, latency |
| 16 | `AuditLog` | `audit` | UUID PK, `actor` FK, `action`, `resource_type`, IP, sanitized `details` |

