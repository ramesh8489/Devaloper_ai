import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  Bot,
  CheckCircle2,
  Cpu,
  FolderKanban,
  PlayCircle,
  Plus,
  Zap,
} from "lucide-react";
import { projectsApi } from "../services/apiClient";
import type { DashboardSummary } from "../types/api";

export const DashboardPage: React.FC = () => {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    projectsApi
      .dashboard()
      .then(setSummary)
      .catch((err) => setError(err.message || "Failed to load dashboard summary."))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="text-secondary py-5 text-center">Loading DevForge AI dashboard...</div>;
  }

  if (error || !summary) {
    return (
      <div className="alert alert-danger" role="alert">
        {error || "Unable to load dashboard."}
      </div>
    );
  }

  const kpis = [
    {
      label: "Total Projects",
      value: summary.stats.total_projects,
      icon: FolderKanban,
      accent: "text-info",
    },
    {
      label: "Active Projects",
      value: summary.stats.active_projects,
      icon: Zap,
      accent: "text-primary",
    },
    {
      label: "Completed Projects",
      value: summary.stats.completed_projects,
      icon: CheckCircle2,
      accent: "text-success",
    },
    {
      label: "Registered AI Agents",
      value: summary.stats.registered_agents,
      icon: Bot,
      accent: "text-warning",
    },
  ];

  return (
    <div className="d-flex flex-column gap-4">
      <div className="d-flex flex-wrap align-items-center justify-content-between gap-2">
        <div>
          <h2 className="h4 fw-bold text-white mb-1">Developer Command Center</h2>
          <p className="text-secondary small mb-0">
            Real-time overview of your private projects, registered agents, and sandbox usage.
          </p>
        </div>
        <Link to="/projects/new" className="btn btn-primary btn-sm d-flex align-items-center gap-2">
          <Plus size={16} /> New Project
        </Link>
      </div>

      {/* KPI Cards */}
      <div className="row g-3">
        {kpis.map(({ label, value, icon: Icon, accent }) => (
          <div key={label} className="col-sm-6 col-xl-3">
            <div className="df-card p-3 h-100">
              <div className="d-flex align-items-center justify-content-between mb-2">
                <span className="small text-secondary">{label}</span>
                <Icon size={18} className={accent} />
              </div>
              <div className="df-kpi-value text-white">{value}</div>
            </div>
          </div>
        ))}
      </div>

      <div className="row g-3">
        {/* Recent Projects */}
        <div className="col-lg-7">
          <div className="df-card p-3 h-100">
            <div className="d-flex align-items-center justify-content-between mb-3">
              <h3 className="h6 fw-semibold text-white mb-0">Recent Projects</h3>
              <Link to="/projects" className="small text-info text-decoration-none">
                View all
              </Link>
            </div>
            {summary.recent_projects.length === 0 ? (
              <div className="text-secondary small py-4 text-center">
                No projects created yet. Create your first project to initialize a workspace.
              </div>
            ) : (
              <div className="list-group list-group-flush">
                {summary.recent_projects.map((p) => (
                  <Link
                    key={p.id}
                    to={`/workspace/${p.id}`}
                    className="list-group-item list-group-item-action bg-transparent border-secondary-subtle text-light d-flex align-items-center justify-content-between px-2"
                  >
                    <div>
                      <div className="fw-medium">{p.name}</div>
                      <small className="text-secondary">
                        {p.configuration?.preferred_frontend} • {p.configuration?.preferred_backend}
                      </small>
                    </div>
                    <span className="badge text-bg-dark border border-secondary-subtle text-uppercase">
                      {p.status}
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* AI Agent Status & Resource Usage */}
        <div className="col-lg-5 d-flex flex-column gap-3">
          <div className="df-card p-3">
            <div className="d-flex align-items-center justify-content-between mb-2">
              <h3 className="h6 fw-semibold text-white mb-0">AI Agent Status</h3>
              <Link to="/agents" className="small text-info text-decoration-none">
                Inspect registry
              </Link>
            </div>
            <div className="small text-secondary">
              {summary.stats.registered_agents} specialized agents registered. Active task queue:{" "}
              <strong className="text-white">{summary.stats.active_agent_tasks}</strong>. Autonomous
              agent execution unlocks in Phase 3.
            </div>
          </div>

          <div className="df-card p-3">
            <div className="d-flex align-items-center gap-2 mb-2">
              <Cpu size={16} className="text-info" />
              <h3 className="h6 fw-semibold text-white mb-0">Resource Usage</h3>
            </div>
            <div className="row text-center g-2 mt-1">
              <div className="col-4">
                <div className="p-2 rounded bg-dark border border-secondary-subtle">
                  <div className="small text-secondary">Total Tokens</div>
                  <div className="fw-bold text-white">{summary.resource_usage.total_tokens}</div>
                </div>
              </div>
              <div className="col-4">
                <div className="p-2 rounded bg-dark border border-secondary-subtle">
                  <div className="small text-secondary">Prompt</div>
                  <div className="fw-bold text-white">{summary.resource_usage.prompt_tokens}</div>
                </div>
              </div>
              <div className="col-4">
                <div className="p-2 rounded bg-dark border border-secondary-subtle">
                  <div className="small text-secondary">Completion</div>
                  <div className="fw-bold text-white">{summary.resource_usage.completion_tokens}</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Recent Executions & Recent Activities */}
      <div className="row g-3">
        <div className="col-lg-6">
          <div className="df-card p-3 h-100">
            <div className="d-flex align-items-center gap-2 mb-3">
              <PlayCircle size={16} className="text-info" />
              <h3 className="h6 fw-semibold text-white mb-0">Recent Executions</h3>
            </div>
            {summary.recent_executions.length === 0 ? (
              <p className="text-secondary small mb-0">
                No sandbox executions recorded yet. Isolated execution runs in Phase 3/4.
              </p>
            ) : (
              <ul className="list-unstyled mb-0 small d-flex flex-column gap-2">
                {summary.recent_executions.map((ex) => (
                  <li key={ex.id} className="d-flex justify-content-between border-bottom border-secondary-subtle pb-1">
                    <span className="df-mono text-light">{ex.command}</span>
                    <span className="badge text-bg-secondary">{ex.status}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <div className="col-lg-6">
          <div className="df-card p-3 h-100">
            <div className="d-flex align-items-center gap-2 mb-3">
              <Activity size={16} className="text-success" />
              <h3 className="h6 fw-semibold text-white mb-0">Recent Activities</h3>
            </div>
            {summary.recent_activities.length === 0 ? (
              <p className="text-secondary small mb-0">No recent audit events recorded.</p>
            ) : (
              <ul className="list-unstyled mb-0 small d-flex flex-column gap-2">
                {summary.recent_activities.map((act) => (
                  <li key={act.id} className="d-flex justify-content-between border-bottom border-secondary-subtle pb-1">
                    <span className="text-light">{act.action}</span>
                    <span className="text-secondary">{act.resource_type}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

