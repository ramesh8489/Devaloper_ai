import React, { useEffect, useState } from "react";
import { systemApi, SystemHealthDetailed } from "../../services/apiClient";

export const SystemObservabilityView: React.FC = () => {
  const [health, setHealth] = useState<SystemHealthDetailed | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchHealth = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await systemApi.getDetailedHealth();
      setHealth(data);
    } catch (err: any) {
      setError(err.message || "Failed to fetch system observability status.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHealth();
  }, []);

  return (
    <div className="system-observability-view p-3 bg-dark text-light rounded border border-secondary" data-testid="system-observability-view">
      <div className="d-flex justify-content-between align-items-center mb-3 pb-2 border-bottom border-secondary">
        <div>
          <h5 className="mb-1 text-white d-flex align-items-center gap-2">
            <span>🛡️</span> DevForge AI Production Observability & Health
          </h5>
          <small className="text-muted">
            End-to-End System Probes, Container Sandboxes, Database Latency & Infrastructure Status
          </small>
        </div>
        <div className="d-flex align-items-center gap-2">
          {health && (
            <span
              className={`badge ${health.overall_status === "healthy" ? "bg-success" : "bg-warning text-dark"}`}
              data-testid="overall-status-badge"
            >
              ● {health.overall_status.toUpperCase()} (Phase {health.phase})
            </span>
          )}
          <button
            className="btn btn-outline-light btn-sm"
            onClick={fetchHealth}
            disabled={loading}
            data-testid="refresh-health-btn"
          >
            {loading ? "Probing..." : "↻ Refresh Probes"}
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-danger py-2 px-3 small" role="alert" data-testid="health-error-alert">
          {error}
        </div>
      )}

      {health && (
        <div className="row g-3">
          {/* Database Card */}
          <div className="col-md-6 col-lg-4">
            <div className="card bg-secondary bg-opacity-10 border-secondary p-3 h-100" data-testid="component-database">
              <div className="d-flex justify-content-between align-items-center mb-2">
                <strong className="text-light">🗄️ Database</strong>
                <span className={`badge ${health.components.database.status === "healthy" ? "bg-success" : "bg-danger"}`}>
                  {health.components.database.status.toUpperCase()}
                </span>
              </div>
              <div className="small text-muted">
                <div>Engine: <span className="text-light">{health.components.database.engine}</span></div>
                {health.components.database.latency_ms !== undefined && (
                  <div>Latency: <span className="text-info">{health.components.database.latency_ms} ms</span></div>
                )}
                {health.components.database.error && (
                  <div className="text-danger">{health.components.database.error}</div>
                )}
              </div>
            </div>
          </div>

          {/* Storage Card */}
          <div className="col-md-6 col-lg-4">
            <div className="card bg-secondary bg-opacity-10 border-secondary p-3 h-100" data-testid="component-storage">
              <div className="d-flex justify-content-between align-items-center mb-2">
                <strong className="text-light">💾 Workspace Storage</strong>
                <span className={`badge ${health.components.storage.status === "healthy" ? "bg-success" : "bg-warning text-dark"}`}>
                  {health.components.storage.status.toUpperCase()}
                </span>
              </div>
              <div className="small text-muted">
                <div>Free Space: <span className="text-light">{health.components.storage.free_gb} GB</span> / {health.components.storage.total_gb} GB</div>
                <div className="progress mt-2" style={{ height: "6px" }}>
                  <div
                    className="progress-bar bg-info"
                    role="progressbar"
                    style={{ width: `${health.components.storage.percent_used}%` }}
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Docker Card */}
          <div className="col-md-6 col-lg-4">
            <div className="card bg-secondary bg-opacity-10 border-secondary p-3 h-100" data-testid="component-docker">
              <div className="d-flex justify-content-between align-items-center mb-2">
                <strong className="text-light">🐳 Docker Sandbox</strong>
                <span className={`badge ${health.components.docker.is_available ? "bg-success" : "bg-secondary"}`}>
                  {health.components.docker.is_available ? "ACTIVE" : "STANDBY"}
                </span>
              </div>
              <div className="small text-muted">
                <div>Version: <span className="text-light">{health.components.docker.version}</span></div>
                <div className="text-truncate">{health.components.docker.details}</div>
              </div>
            </div>
          </div>

          {/* AI Provider Card */}
          <div className="col-md-6 col-lg-4">
            <div className="card bg-secondary bg-opacity-10 border-secondary p-3 h-100" data-testid="component-ai">
              <div className="d-flex justify-content-between align-items-center mb-2">
                <strong className="text-light">🧠 AI Inference</strong>
                <span className={`badge ${health.components.ai_provider.status === "healthy" ? "bg-success" : "bg-info text-dark"}`}>
                  {health.components.ai_provider.status.toUpperCase()}
                </span>
              </div>
              <div className="small text-muted">
                <div>Provider: <span className="text-light">{health.components.ai_provider.provider.toUpperCase()}</span></div>
                <div className="text-truncate">{health.components.ai_provider.details || health.components.ai_provider.url}</div>
              </div>
            </div>
          </div>

          {/* VCS Git Card */}
          <div className="col-md-6 col-lg-4">
            <div className="card bg-secondary bg-opacity-10 border-secondary p-3 h-100" data-testid="component-git">
              <div className="d-flex justify-content-between align-items-center mb-2">
                <strong className="text-light">🌿 Version Control</strong>
                <span className={`badge ${health.components.git.available ? "bg-success" : "bg-danger"}`}>
                  {health.components.git.available ? "AVAILABLE" : "UNAVAILABLE"}
                </span>
              </div>
              <div className="small text-muted">
                <div>Git CLI: <span className="text-light">{health.components.git.available ? "Installed" : "Missing"}</span></div>
              </div>
            </div>
          </div>

          {/* Host Runtime Card */}
          <div className="col-md-6 col-lg-4">
            <div className="card bg-secondary bg-opacity-10 border-secondary p-3 h-100" data-testid="component-runtime">
              <div className="d-flex justify-content-between align-items-center mb-2">
                <strong className="text-light">⚙️ Runtime Info</strong>
                <span className="badge bg-primary">v1.0.0</span>
              </div>
              <div className="small text-muted">
                <div>Python: <span className="text-light">{health.python_version}</span> | Django: <span className="text-light">{health.django_version}</span></div>
                <div>Env: <span className="text-light">{health.environment}</span></div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
