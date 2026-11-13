import React, { useEffect, useState } from "react";
import { Bot, Shield } from "lucide-react";
import { aiApi } from "../services/apiClient";
import type { Agent, AgentTask } from "../types/api";

export const AgentsPage: React.FC = () => {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [tasks, setTasks] = useState<AgentTask[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([aiApi.listAgents(), aiApi.listAgentTasks()])
      .then(([a, t]) => {
        setAgents(a);
        setTasks(t);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="text-secondary py-5 text-center">Loading multi-agent registry...</div>;
  }

  return (
    <div className="d-flex flex-column gap-4">
      <div>
        <h2 className="h4 fw-bold text-white mb-1">Multi-Agent Foundation Registry</h2>
        <p className="text-secondary small mb-0">
          10 specialized autonomous agent interfaces with explicit tool allowlists and human-approval
          gates. Autonomous execution activates in Phase 3.
        </p>
      </div>

      <div className="row g-3">
        {agents.map((agent) => (
          <div key={agent.id} className="col-md-6 col-xl-4">
            <div className="df-card p-3 h-100 d-flex flex-column justify-content-between gap-2">
              <div>
                <div className="d-flex align-items-center justify-content-between mb-2">
                  <div className="d-flex align-items-center gap-2">
                    <Bot size={18} className="text-info" />
                    <h3 className="h6 fw-bold text-white mb-0">{agent.name}</h3>
                  </div>
                  <span className="badge df-badge-phase">{agent.role}</span>
                </div>
                <p className="text-secondary small mb-2">{agent.description}</p>
              </div>

              <div>
                <div className="small text-secondary mb-1">Allowed Tools:</div>
                <div className="d-flex flex-wrap gap-1">
                  {agent.allowed_tools.map((tool) => (
                    <span
                      key={tool}
                      className="badge text-bg-dark border border-secondary-subtle df-mono fw-normal"
                    >
                      {tool}
                    </span>
                  ))}
                </div>
                <div className="small text-secondary mt-2 d-flex align-items-center gap-1">
                  <Shield size={13} className="text-warning" />
                  <span>
                    Write Approval:{" "}
                    {agent.permission_config?.requires_human_approval_for_writes
                      ? "Required"
                      : "Optional"}
                  </span>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="df-card p-3">
        <h3 className="h6 fw-semibold text-white mb-2">Orchestrator Task Queue</h3>
        {tasks.length === 0 ? (
          <p className="text-secondary small mb-0">No tasks assigned yet.</p>
        ) : (
          <div className="table-responsive">
            <table className="table table-dark table-sm align-middle mb-0 small">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Agent</th>
                  <th>Project</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((t) => (
                  <tr key={t.id}>
                    <td>{t.title}</td>
                    <td>{t.agent_name}</td>
                    <td>{t.project_name}</td>
                    <td>
                      <span className="badge text-bg-secondary">{t.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

