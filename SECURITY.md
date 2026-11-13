# DevForge AI — Security Architecture

## Implemented Phase 1 Controls

1. **Authentication & Session Security**
   - Django password hashing (`PBKDF2` + validators requiring >= 8 chars, complexity checks).
   - Short-lived JWT access tokens (30m) + rotating refresh tokens (7d) with `token_blacklist` revocation on logout.
   - Auth endpoints protected with scoped DRF rate throttling (`20/min`).

2. **Private Project Ownership Isolation**
   - Every project, configuration, workspace file, agent task, AI provider, and execution queryset filters strictly by `owner=request.user` combined with `IsOwner` and `IsDeveloperOrAdmin` DRF permissions.
   - Cross-user object access returns `404 Not Found` (preventing ID enumeration) or `403 Forbidden`.

3. **Credential & Secret Protection**
   - `AIProvider.encrypted_api_key` encrypts keys using `cryptography.fernet.Fernet`.
   - `AIProviderSerializer` accepts `api_key` as `write_only=True` and exposes only `has_api_key: bool`.
   - `AuditLog` automatically redacts keys matching `password`, `api_key`, `secret`, `token`, `refresh`, `access`, `authorization`.

4. **Workspace & Path Sandboxing**
   - `sanitize_workspace_relative_path` rejects `..`, absolute paths, drive prefixes, and null bytes.
   - `ai_engine.security.WorkspaceBoundary` and `desktop/src-tauri/src/local_agent.rs` canonicalize paths and enforce prefix containment inside user-approved directories.

5. **Cloud AI Privacy Consent**
   - `CloudLLMProvider` raises `CloudConsentRequiredError` if `contains_private_code=True` unless both provider-level and request-level consent flags are explicitly granted.

6. **Container Execution Policy Preparation**
   - Arbitrary AI-generated code is never executed on the host.
   - `DockerExecutionSpec` enforces `privileged=False`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--network=none`, `--read-only`, CPU/RAM limits, and explicit human approval.

7. **HTTP & Transport Hardening**
   - `SecurityHeadersMiddleware` sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Permissions-Policy`.
   - Strict CORS & CSRF trusted origin allowlists; production SSL/HSTS flags gated behind `DJANGO_DEBUG=False`.

