import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FolderOpen, Plus, Trash2 } from "lucide-react";
import { useWorkspaceRefs } from "../context/WorkspaceContext";
import { projectsApi } from "../services/apiClient";
import type { Project } from "../types/api";

export const ProjectsPage: React.FC = () => {
  const { globalSearch, refreshWorkspaceRefs } = useWorkspaceRefs();
  const [projects, setProjects] = useState<Project[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await projectsApi.list({
        status: statusFilter || undefined,
        search: globalSearch || undefined,
      });
      setProjects(list);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load projects.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, globalSearch]);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  const handleStatusChange = async (id: string, status: Project["status"]) => {
    await projectsApi.update(id, { status });
    await Promise.all([loadProjects(), refreshWorkspaceRefs()]);
  };

  const handleDelete = async (id: string, name: string) => {
    if (!window.confirm(`Delete private project "${name}"? This cannot be undone.`)) return;
    await projectsApi.remove(id);
    await Promise.all([loadProjects(), refreshWorkspaceRefs()]);
  };

  return (
    <div className="d-flex flex-column gap-3">
      <div className="d-flex flex-wrap align-items-center justify-content-between gap-2">
        <div>
          <h2 className="h4 fw-bold text-white mb-1">My Projects</h2>
          <p className="text-secondary small mb-0">
            Strictly isolated private projects owned by your developer account.
          </p>
        </div>
        <div className="d-flex gap-2">
          <select
            className="form-select form-select-sm bg-dark border-secondary-subtle text-light"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
          >
            <option value="">All Statuses</option>
            <option value="active">Active</option>
            <option value="draft">Draft</option>
            <option value="completed">Completed</option>
            <option value="paused">Paused</option>
          </select>
          <Link to="/projects/new" className="btn btn-primary btn-sm d-flex align-items-center gap-1">
            <Plus size={15} /> New Project
          </Link>
        </div>
      </div>

      {error && <div className="alert alert-danger py-2 small">{error}</div>}

      {loading ? (
        <div className="text-secondary py-4 text-center">Loading projects...</div>
      ) : projects.length === 0 ? (
        <div className="df-card p-5 text-center">
          <p className="text-secondary mb-3">No matching projects found.</p>
          <Link to="/projects/new" className="btn btn-primary btn-sm">
            Create Your First Project
          </Link>
        </div>
      ) : (
        <div className="row g-3">
          {projects.map((project) => (
            <div key={project.id} className="col-md-6 col-xl-4">
              <div className="df-card p-3 h-100 d-flex flex-column justify-content-between gap-3">
                <div>
                  <div className="d-flex justify-content-between align-items-start gap-2 mb-2">
                    <h3 className="h6 fw-bold text-white mb-0">{project.name}</h3>
                    <span className="badge text-bg-dark border border-secondary-subtle">
                      {project.workspace_mode}
                    </span>
                  </div>
                  <p className="text-secondary small mb-2">
                    {project.description || "No description provided."}
                  </p>
                  <div className="small text-secondary">
                    <div>Frontend: {project.configuration?.preferred_frontend}</div>
                    <div>Backend: {project.configuration?.preferred_backend}</div>
                    <div>DB: {project.configuration?.database_engine}</div>
                  </div>
                </div>

                <div className="d-flex align-items-center justify-content-between pt-2 border-top border-secondary-subtle gap-2">
                  <select
                    aria-label={`Status for ${project.name}`}
                    className="form-select form-select-sm bg-dark border-secondary-subtle text-light"
                    style={{ maxWidth: 130 }}
                    value={project.status}
                    onChange={(e) =>
                      void handleStatusChange(project.id, e.target.value as Project["status"])
                    }
                  >
                    <option value="draft">Draft</option>
                    <option value="active">Active</option>
                    <option value="paused">Paused</option>
                    <option value="completed">Completed</option>
                    <option value="archived">Archived</option>
                  </select>

                  <div className="d-flex gap-1">
                    <Link
                      to={`/workspace/${project.id}`}
                      className="btn btn-sm btn-outline-info d-flex align-items-center gap-1"
                    >
                      <FolderOpen size={14} /> Open
                    </Link>
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-danger"
                      aria-label={`Delete ${project.name}`}
                      onClick={() => void handleDelete(project.id, project.name)}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

