import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useWorkspaceRefs } from "../context/WorkspaceContext";
import { aiApi, projectsApi } from "../services/apiClient";
import type { AIProvider } from "../types/api";

export const NewProjectPage: React.FC = () => {
  const navigate = useNavigate();
  const { refreshWorkspaceRefs, setSelectedProjectId } = useWorkspaceRefs();
  const [providers, setProviders] = useState<AIProvider[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [projectType, setProjectType] = useState("fullstack_web");
  const [preferredFrontend, setPreferredFrontend] = useState("React + TypeScript + Vite");
  const [preferredBackend, setPreferredBackend] = useState("Django + DRF");
  const [databaseEngine, setDatabaseEngine] = useState("PostgreSQL");
  const [workspaceMode, setWorkspaceMode] = useState<"cloud" | "local">("cloud");
  const [executionEnv, setExecutionEnv] = useState("docker_isolated");
  const [providerId, setProviderId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    aiApi
      .listProviders()
      .then(setProviders)
      .catch(() => setProviders([]));
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const created = await projectsApi.create({
        name,
        description,
        project_type: projectType,
        workspace_mode: workspaceMode,
        configuration: {
          preferred_frontend: preferredFrontend,
          preferred_backend: preferredBackend,
          database_engine: databaseEngine,
          execution_environment: executionEnv,
          ai_provider_preference: providerId || null,
        },
      });
      await refreshWorkspaceRefs();
      setSelectedProjectId(created.id);
      navigate(`/workspace/${created.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create project.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ maxWidth: 820 }}>
      <h2 className="h4 fw-bold text-white mb-1">Create New Project</h2>
      <p className="text-secondary small mb-4">
        Define your project stack, workspace mode, and isolated execution environment.
      </p>

      {error && <div className="alert alert-danger py-2 small">{error}</div>}

      <form onSubmit={handleSubmit} className="df-card p-4 d-flex flex-column gap-3">
        <div className="row g-3">
          <div className="col-md-7">
            <label htmlFor="proj-name" className="form-label small text-secondary">
              Project Name
            </label>
            <input
              id="proj-name"
              type="text"
              className="form-control bg-dark border-secondary-subtle text-light"
              placeholder="e.g. FinOps Invoice Automation"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>

          <div className="col-md-5">
            <label htmlFor="proj-type" className="form-label small text-secondary">
              Project Type
            </label>
            <select
              id="proj-type"
              className="form-select bg-dark border-secondary-subtle text-light"
              value={projectType}
              onChange={(e) => setProjectType(e.target.value)}
            >
              <option value="fullstack_web">Full-Stack Web App</option>
              <option value="api_service">Backend API Service</option>
              <option value="desktop_app">Desktop Application</option>
              <option value="cli_tool">CLI / Automation Tool</option>
              <option value="ai_agent_app">AI / Agentic Application</option>
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="proj-desc" className="form-label small text-secondary">
            Project Description
          </label>
          <textarea
            id="proj-desc"
            rows={3}
            className="form-control bg-dark border-secondary-subtle text-light"
            placeholder="Describe what software you want DevForge AI to help architect and build..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </div>

        <div className="row g-3">
          <div className="col-md-4">
            <label htmlFor="proj-fe" className="form-label small text-secondary">
              Preferred Frontend
            </label>
            <select
              id="proj-fe"
              className="form-select bg-dark border-secondary-subtle text-light"
              value={preferredFrontend}
              onChange={(e) => setPreferredFrontend(e.target.value)}
            >
              <option value="React + TypeScript + Vite">React + TypeScript + Vite</option>
              <option value="Next.js + TypeScript">Next.js + TypeScript</option>
              <option value="Vue 3 + Vite">Vue 3 + Vite</option>
              <option value="None (API Only)">None (API Only)</option>
            </select>
          </div>

          <div className="col-md-4">
            <label htmlFor="proj-be" className="form-label small text-secondary">
              Preferred Backend
            </label>
            <select
              id="proj-be"
              className="form-select bg-dark border-secondary-subtle text-light"
              value={preferredBackend}
              onChange={(e) => setPreferredBackend(e.target.value)}
            >
              <option value="Django + DRF">Django + DRF</option>
              <option value="FastAPI + Python">FastAPI + Python</option>
              <option value="Node.js + Express">Node.js + Express</option>
              <option value="Rust + Axum">Rust + Axum</option>
            </select>
          </div>

          <div className="col-md-4">
            <label htmlFor="proj-db" className="form-label small text-secondary">
              Database
            </label>
            <select
              id="proj-db"
              className="form-select bg-dark border-secondary-subtle text-light"
              value={databaseEngine}
              onChange={(e) => setDatabaseEngine(e.target.value)}
            >
              <option value="PostgreSQL">PostgreSQL</option>
              <option value="SQLite">SQLite (Local Dev)</option>
              <option value="MySQL">MySQL</option>
            </select>
          </div>
        </div>

        <div className="row g-3">
          <div className="col-md-4">
            <label htmlFor="proj-ws-mode" className="form-label small text-secondary">
              Workspace Mode
            </label>
            <select
              id="proj-ws-mode"
              className="form-select bg-dark border-secondary-subtle text-light"
              value={workspaceMode}
              onChange={(e) => setWorkspaceMode(e.target.value as "cloud" | "local")}
            >
              <option value="cloud">Cloud Workspace</option>
              <option value="local">Local Computer Workspace</option>
            </select>
          </div>

          <div className="col-md-4">
            <label htmlFor="proj-exec-env" className="form-label small text-secondary">
              Execution Environment
            </label>
            <select
              id="proj-exec-env"
              className="form-select bg-dark border-secondary-subtle text-light"
              value={executionEnv}
              onChange={(e) => setExecutionEnv(e.target.value)}
            >
              <option value="docker_isolated">Docker Isolated Sandbox</option>
              <option value="cloud_sandbox">Cloud Workspace Sandbox</option>
              <option value="local_tauri">Local Desktop (Tauri Agent)</option>
            </select>
          </div>

          <div className="col-md-4">
            <label htmlFor="proj-provider" className="form-label small text-secondary">
              AI Provider Preference
            </label>
            <select
              id="proj-provider"
              className="form-select bg-dark border-secondary-subtle text-light"
              value={providerId}
              onChange={(e) => setProviderId(e.target.value)}
            >
              <option value="">Not configured yet</option>
              {providers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.is_local ? "Local" : "Cloud"})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="d-flex justify-content-end gap-2 mt-2">
          <button
            type="button"
            className="btn btn-outline-secondary"
            onClick={() => navigate("/projects")}
          >
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? "Initializing Workspace..." : "Create Project & Open Workspace"}
          </button>
        </div>
      </form>
    </div>
  );
};

