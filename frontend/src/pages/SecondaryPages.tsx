import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { GitBranch, History, Save, Settings as SettingsIcon } from "lucide-react";
import { CodeEditorPanel } from "../components/Editor/CodeEditorPanel";
import { useAuth } from "../context/AuthContext";
import { useWorkspaceRefs } from "../context/WorkspaceContext";
import { authApi, workspaceApi } from "../services/apiClient";
import type { Execution, ProjectFile } from "../types/api";

export const CodeEditorPage: React.FC = () => {
  const { selectedProjectId } = useWorkspaceRefs();
  const [files, setFiles] = useState<ProjectFile[]>([]);
  const [activeFile, setActiveFile] = useState<ProjectFile | null>(null);
  const [content, setContent] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedProjectId) return;
    workspaceApi.listFiles(selectedProjectId).then((list) => {
      setFiles(list);
      const first = list.find((f) => !f.is_directory) ?? null;
      setActiveFile(first);
      setContent(first?.content ?? "");
    });
  }, [selectedProjectId]);

  if (!selectedProjectId) {
    return (
      <div className="df-card p-4">
        <p className="text-secondary mb-2">Select a project in the top bar to edit its workspace files.</p>
        <Link to="/projects" className="btn btn-primary btn-sm">
          Go to My Projects
        </Link>
      </div>
    );
  }

  const handleSave = async () => {
    if (!activeFile) return;
    const saved = await workspaceApi.saveFile(selectedProjectId, {
      path: activeFile.path,
      content,
      language: activeFile.language,
    });
    setActiveFile(saved);
    setNotice(`Saved ${saved.path}`);
  };

  return (
    <div className="d-flex flex-column gap-3">
      <div className="d-flex justify-content-between align-items-center">
        <div>
          <h2 className="h4 fw-bold text-white mb-0">Code Editor</h2>
          <small className="text-secondary">Monaco-powered workspace file editor</small>
        </div>
        <div className="d-flex align-items-center gap-2">
          {notice && <span className="small text-success">{notice}</span>}
          <button type="button" className="btn btn-sm btn-primary" onClick={() => void handleSave()}>
            <Save size={14} className="me-1" /> Save
          </button>
        </div>
      </div>

      <div className="row g-3">
        <div className="col-md-3">
          <div className="df-card p-2">
            {files.map((f) => (
              <button
                key={f.id}
                type="button"
                className={`btn btn-sm w-100 text-start df-mono mb-1 ${
                  activeFile?.id === f.id ? "btn-primary" : "btn-dark text-secondary"
                }`}
                onClick={() => {
                  setActiveFile(f);
                  setContent(f.content);
                  setNotice(null);
                }}
              >
                {f.path}
              </button>
            ))}
          </div>
        </div>
        <div className="col-md-9">
          <CodeEditorPanel
            filename={activeFile?.path ?? "README.md"}
            language={activeFile?.language ?? "markdown"}
            value={content}
            onChange={setContent}
            height="520px"
          />
        </div>
      </div>
    </div>
  );
};

export const ExecutionHistoryPage: React.FC = () => {
  const [executions, setExecutions] = useState<Execution[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    workspaceApi
      .listExecutions()
      .then(setExecutions)
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="d-flex flex-column gap-3">
      <div>
        <h2 className="h4 fw-bold text-white mb-1">
          <History size={20} className="me-2 text-info" />
          Execution History
        </h2>
        <p className="text-secondary small mb-0">
          Audit of sandboxed Docker and local execution requests. Arbitrary host execution is blocked.
        </p>
      </div>

      <div className="df-card p-3">
        {loading ? (
          <div className="text-secondary small">Loading execution logs...</div>
        ) : executions.length === 0 ? (
          <div className="text-secondary small">
            No executions recorded yet. Isolated container execution activates in Phase 3/4.
          </div>
        ) : (
          <div className="table-responsive">
            <table className="table table-dark table-sm align-middle mb-0 small">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Environment</th>
                  <th>Command</th>
                  <th>Status</th>
                  <th>Exit Code</th>
                </tr>
              </thead>
              <tbody>
                {executions.map((ex) => (
                  <tr key={ex.id}>
                    <td>{ex.project_name}</td>
                    <td>{ex.environment}</td>
                    <td className="df-mono">{ex.command}</td>
                    <td>
                      <span className="badge text-bg-secondary">{ex.status}</span>
                    </td>
                    <td>{ex.exit_code ?? "—"}</td>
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

export const GitHistoryPage: React.FC = () => {
  const { projects, selectedProjectId } = useWorkspaceRefs();
  const project = projects.find((p) => p.id === selectedProjectId) ?? projects[0] ?? null;

  return (
    <div className="d-flex flex-column gap-3">
      <div>
        <h2 className="h4 fw-bold text-white mb-1">
          <GitBranch size={20} className="me-2 text-info" />
          Git History & Checkpoints
        </h2>
        <p className="text-secondary small mb-0">
          Repository branch state and recovery checkpoint preparation.
        </p>
      </div>

      {!project ? (
        <div className="df-card p-4 text-secondary small">Create a project to inspect Git repository metadata.</div>
      ) : (
        <div className="df-card p-4">
          <h3 className="h6 fw-bold text-white mb-3">{project.name}</h3>
          <div className="row g-3 small">
            <div className="col-md-4">
              <div className="text-secondary">Default Branch</div>
              <div className="df-mono text-white">{project.git_repository?.default_branch ?? "main"}</div>
            </div>
            <div className="col-md-4">
              <div className="text-secondary">Current Branch</div>
              <div className="df-mono text-info">{project.git_repository?.current_branch ?? "main"}</div>
            </div>
            <div className="col-md-4">
              <div className="text-secondary">Working Tree</div>
              <div className="text-success">{project.git_repository?.is_dirty ? "Dirty" : "Clean"}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export const SettingsPage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const [displayName, setDisplayName] = useState(user?.profile?.display_name ?? "");
  const [organization, setOrganization] = useState(user?.profile?.organization ?? "");
  const [defaultMode, setDefaultMode] = useState<"cloud" | "local">(
    user?.profile?.default_workspace_mode ?? "cloud"
  );
  const [approvedRoot, setApprovedRoot] = useState(user?.profile?.approved_local_root ?? "");
  const [cloudConsent, setCloudConsent] = useState(user?.profile?.cloud_ai_consent_default ?? false);
  const [saved, setSaved] = useState<string | null>(null);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(null);
    await authApi.updateProfile({
      display_name: displayName,
      organization,
      default_workspace_mode: defaultMode,
      approved_local_root: approvedRoot,
      cloud_ai_consent_default: cloudConsent,
    });
    await refreshUser();
    setSaved("Profile and workspace security settings updated.");
  };

  return (
    <div style={{ maxWidth: 720 }}>
      <h2 className="h4 fw-bold text-white mb-1">
        <SettingsIcon size={20} className="me-2 text-info" />
        Settings & Security Profile
      </h2>
      <p className="text-secondary small mb-4">
        Manage developer profile, approved local workspace root, and default cloud privacy policy.
      </p>

      {saved && <div className="alert alert-success py-2 small">{saved}</div>}

      <form onSubmit={handleSave} className="df-card p-4 d-flex flex-column gap-3">
        <div className="row g-3">
          <div className="col-md-6">
            <label className="form-label small text-secondary">Username</label>
            <input
              type="text"
              className="form-control bg-dark border-secondary-subtle text-secondary"
              value={user?.username ?? ""}
              disabled
            />
          </div>
          <div className="col-md-6">
            <label className="form-label small text-secondary">Role</label>
            <input
              type="text"
              className="form-control bg-dark border-secondary-subtle text-secondary text-uppercase"
              value={user?.role ?? "developer"}
              disabled
            />
          </div>
        </div>

        <div className="row g-3">
          <div className="col-md-6">
            <label htmlFor="set-display" className="form-label small text-secondary">
              Display Name
            </label>
            <input
              id="set-display"
              type="text"
              className="form-control bg-dark border-secondary-subtle text-light"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
          </div>
          <div className="col-md-6">
            <label htmlFor="set-org" className="form-label small text-secondary">
              Organization
            </label>
            <input
              id="set-org"
              type="text"
              className="form-control bg-dark border-secondary-subtle text-light"
              value={organization}
              onChange={(e) => setOrganization(e.target.value)}
            />
          </div>
        </div>

        <div className="row g-3">
          <div className="col-md-6">
            <label htmlFor="set-mode" className="form-label small text-secondary">
              Default Workspace Mode
            </label>
            <select
              id="set-mode"
              className="form-select bg-dark border-secondary-subtle text-light"
              value={defaultMode}
              onChange={(e) => setDefaultMode(e.target.value as "cloud" | "local")}
            >
              <option value="cloud">Cloud Workspace</option>
              <option value="local">Local Computer Workspace</option>
            </select>
          </div>
          <div className="col-md-6">
            <label htmlFor="set-root" className="form-label small text-secondary">
              Approved Local Directory Root
            </label>
            <input
              id="set-root"
              type="text"
              className="form-control bg-dark border-secondary-subtle text-light df-mono"
              placeholder="e.g. D:\Projects\Approved"
              value={approvedRoot}
              onChange={(e) => setApprovedRoot(e.target.value)}
            />
          </div>
        </div>

        <div className="form-check small">
          <input
            id="set-consent"
            type="checkbox"
            className="form-check-input"
            checked={cloudConsent}
            onChange={(e) => setCloudConsent(e.target.checked)}
          />
          <label htmlFor="set-consent" className="form-check-label text-secondary">
            Allow explicit opt-in for cloud LLM code review when cloud provider is selected
          </label>
        </div>

        <div className="d-flex justify-content-end">
          <button type="submit" className="btn btn-primary btn-sm">
            Save Settings
          </button>
        </div>
      </form>
    </div>
  );
};

