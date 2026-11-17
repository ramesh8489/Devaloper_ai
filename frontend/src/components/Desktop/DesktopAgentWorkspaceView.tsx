import React, { useState, useEffect } from "react";
import {
  ConnectionHealth,
  DesktopAgentStatus,
  LocalAuditEntry,
  LocalFileEntry,
  SyncPlanResult,
} from "../../types/desktop";
import { desktopAgent } from "../../services/desktopAgent";

interface DesktopAgentWorkspaceViewProps {
  projectId: string;
}

export const DesktopAgentWorkspaceView: React.FC<DesktopAgentWorkspaceViewProps> = ({ projectId }) => {
  const [activeTab, setActiveTab] = useState<"folders" | "files" | "sync" | "connection" | "audit">("folders");

  // State
  const [agentStatus, setAgentStatus] = useState<DesktopAgentStatus | null>(null);
  const [connectionHealth, setConnectionHealth] = useState<ConnectionHealth | null>(null);
  const [backendUrl, setBackendUrl] = useState<string>("http://127.0.0.1:8000/api");
  const [approvedFolders, setApprovedFolders] = useState<string[]>([]);
  const [selectedFolder, setSelectedFolder] = useState<string>("");
  const [localFiles, setLocalFiles] = useState<LocalFileEntry[]>([]);
  const [syncPlan, setSyncPlan] = useState<SyncPlanResult | null>(null);
  const [auditEntries, setAuditEntries] = useState<LocalAuditEntry[]>([]);

  // UI state
  const [loading, setLoading] = useState<boolean>(false);
  const [syncing, setSyncing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [newFolderPath, setNewFolderPath] = useState<string>("");

  useEffect(() => {
    loadInitialData();
  }, [projectId]);

  const loadInitialData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [status, folders, health, audit] = await Promise.all([
        desktopAgent.getAgentStatus(),
        desktopAgent.listApprovedFolders(),
        desktopAgent.checkBackendHealth(backendUrl),
        desktopAgent.getAuditHistory(50),
      ]);
      setAgentStatus(status);
      setApprovedFolders(folders);
      setConnectionHealth(health);
      setAuditEntries(audit);

      if (folders.length > 0) {
        setSelectedFolder(folders[0]);
        loadFolderFiles(folders[0]);
      }
    } catch (err: any) {
      setError(err.message || "Failed to initialize Desktop Agent.");
    } finally {
      setLoading(false);
    }
  };

  const loadFolderFiles = async (folder: string) => {
    try {
      const files = await desktopAgent.listLocalFiles(folder);
      setLocalFiles(files);
    } catch (err: any) {
      setError(`Failed to list files for folder ${folder}: ${err.message}`);
    }
  };

  const handleApproveFolder = async () => {
    if (!newFolderPath.trim()) return;
    setError(null);
    try {
      const approved = await desktopAgent.approveFolder(newFolderPath.trim());
      setSuccessMsg(`Folder authorized: ${approved}`);
      setNewFolderPath("");
      const updated = await desktopAgent.listApprovedFolders();
      setApprovedFolders(updated);
      setSelectedFolder(approved);
      loadFolderFiles(approved);
      // Refresh audit
      setAuditEntries(await desktopAgent.getAuditHistory());
    } catch (err: any) {
      setError(err.message || "Failed to approve folder.");
    }
  };

  const handleRevokeFolder = async (folder: string) => {
    setError(null);
    try {
      await desktopAgent.revokeFolder(folder);
      setSuccessMsg(`Revoked authorization for: ${folder}`);
      const updated = await desktopAgent.listApprovedFolders();
      setApprovedFolders(updated);
      if (selectedFolder === folder) {
        if (updated.length > 0) {
          setSelectedFolder(updated[0]);
          loadFolderFiles(updated[0]);
        } else {
          setSelectedFolder("");
          setLocalFiles([]);
        }
      }
      setAuditEntries(await desktopAgent.getAuditHistory());
    } catch (err: any) {
      setError(err.message || "Failed to revoke folder.");
    }
  };

  const handlePreviewSync = async () => {
    setSyncing(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const plan = await desktopAgent.previewSync(projectId, localFiles);
      setSyncPlan(plan);
      setSuccessMsg(`Sync preview ready: ${plan.to_upload_count} push, ${plan.to_download_count} pull, ${plan.conflicts_count} conflicts.`);
    } catch (err: any) {
      setError(err.message || "Failed to generate sync plan.");
    } finally {
      setSyncing(false);
    }
  };

  const handleApplySync = async (direction: "push" | "pull") => {
    setSyncing(true);
    setError(null);
    try {
      let filesToUpload: Array<{ path: string; content: string }> = [];
      if (direction === "push" && selectedFolder) {
        // Read file contents to push
        for (const file of localFiles) {
          try {
            const content = await desktopAgent.readLocalFile(selectedFolder, file.path);
            filesToUpload.push({ path: file.path, content });
          } catch (e) {
            // Ignore
          }
        }
      }

      const result = await desktopAgent.applySync(projectId, direction, filesToUpload);
      setSuccessMsg(`Workspace synchronized successfully (${result.direction}). Applied ${result.applied_count} file(s). Pre-sync checkpoint: ${result.checkpoint_id || "created"}`);
      setSyncPlan(null);
      // Refresh folder files
      if (selectedFolder) {
        loadFolderFiles(selectedFolder);
      }
    } catch (err: any) {
      setError(err.message || "Failed to apply synchronization.");
    } finally {
      setSyncing(false);
    }
  };

  const handleTestConnection = async () => {
    setLoading(true);
    try {
      const health = await desktopAgent.checkBackendHealth(backendUrl);
      setConnectionHealth(health);
      if (health.isOnline) {
        setSuccessMsg(`Backend connected successfully! Latency: ${health.latencyMs}ms, Phase: ${health.phase}`);
      } else {
        setError(`Backend unreachable: ${health.error}`);
      }
    } catch (err: any) {
      setError(`Connection test failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="desktop-agent-workspace p-3 h-100 d-flex flex-column bg-dark text-light" data-testid="desktop-agent-workspace-view">
      {/* Top Banner / Actions */}
      <div className="d-flex justify-content-between align-items-center mb-3 pb-2 border-bottom border-secondary">
        <div>
          <h5 className="mb-1 text-white d-flex align-items-center gap-2">
            <span>🖥️</span> Desktop Agent & Local Workspace Studio
          </h5>
          <small className="text-muted">
            Tauri 2 Sandboxed Local Agent, Workspace Allowlist & Controlled Synchronization
          </small>
        </div>
        <div className="d-flex gap-2 align-items-center">
          <span className={`badge ${connectionHealth?.isOnline ? "bg-success" : "bg-danger"}`} data-testid="connection-status-badge">
            {connectionHealth?.isOnline ? `● Online (${connectionHealth.latencyMs}ms)` : "○ Offline"}
          </span>
          <span className="badge bg-secondary border border-secondary" data-testid="agent-shell-badge">
            {agentStatus?.isTauriShell ? "Tauri 2 Native Shell" : "Browser Agent Sandbox"}
          </span>
          <button
            className="btn btn-outline-light btn-sm"
            onClick={loadInitialData}
            disabled={loading || syncing}
          >
            ↻ Refresh
          </button>
        </div>
      </div>

      {/* Notifications */}
      {error && (
        <div className="alert alert-danger py-2 px-3 small d-flex justify-content-between align-items-center mb-2" role="alert">
          <span>{error}</span>
          <button className="btn-close btn-close-white btn-sm" onClick={() => setError(null)} />
        </div>
      )}
      {successMsg && (
        <div className="alert alert-success py-2 px-3 small d-flex justify-content-between align-items-center mb-2" role="alert">
          <span>{successMsg}</span>
          <button className="btn-close btn-close-white btn-sm" onClick={() => setSuccessMsg(null)} />
        </div>
      )}

      {/* Navigation Tabs */}
      <ul className="nav nav-tabs nav-tabs-dark border-secondary mb-3">
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "folders" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("folders")}
            data-testid="tab-folders"
          >
            Approved Folders ({approvedFolders.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "files" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("files")}
            data-testid="tab-files"
          >
            Local Files ({localFiles.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "sync" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("sync")}
            data-testid="tab-sync"
          >
            Workspace Sync
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "connection" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("connection")}
            data-testid="tab-connection"
          >
            Connection Settings
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "audit" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("audit")}
            data-testid="tab-audit"
          >
            Audit Log ({auditEntries.length})
          </button>
        </li>
      </ul>

      {/* Tab Panes */}
      <div className="tab-content flex-grow-1 overflow-auto">
        {/* FOLDERS TAB */}
        {activeTab === "folders" && (
          <div className="folders-pane">
            <div className="card bg-secondary bg-opacity-10 border-secondary p-3 mb-3">
              <h6 className="text-white mb-2">Authorize New Local Folder</h6>
              <p className="text-muted small mb-2">
                DevForge enforces strict sandboxing. Only explicitly approved folders can be read or modified.
                System roots (C:\Windows, Program Files) and credential locations (.ssh, .aws) are strictly blocked.
              </p>
              <div className="input-group">
                <input
                  type="text"
                  className="form-control form-control-sm bg-dark text-light border-secondary"
                  placeholder="e.g. E:\Devaloper\workspaces\my-project or C:\Users\Admin\Projects\app"
                  value={newFolderPath}
                  onChange={(e) => setNewFolderPath(e.target.value)}
                  data-testid="folder-path-input"
                />
                <button
                  className="btn btn-primary btn-sm"
                  onClick={handleApproveFolder}
                  disabled={!newFolderPath.trim()}
                  data-testid="authorize-folder-btn"
                >
                  ✓ Authorize Folder
                </button>
              </div>
            </div>

            <h6 className="text-white mb-2">Authorized Workspace Directories</h6>
            {approvedFolders.length === 0 ? (
              <div className="text-center py-4 text-muted border border-secondary border-dashed rounded">
                No local folders authorized yet. Enter a path above to grant controlled access.
              </div>
            ) : (
              <div className="d-flex flex-column gap-2" data-testid="approved-folders-list">
                {approvedFolders.map((folder, idx) => (
                  <div key={idx} className="card bg-secondary bg-opacity-10 border-secondary p-2 d-flex flex-row justify-content-between align-items-center">
                    <div className="d-flex align-items-center gap-2">
                      <span className="text-warning">📁</span>
                      <strong className="text-light small font-monospace">{folder}</strong>
                      {folder === selectedFolder && <span className="badge bg-primary">Active</span>}
                    </div>
                    <div className="btn-group btn-group-sm">
                      <button
                        className="btn btn-outline-info btn-sm"
                        onClick={() => {
                          setSelectedFolder(folder);
                          loadFolderFiles(folder);
                          setActiveTab("files");
                        }}
                      >
                        Explore Files
                      </button>
                      <button
                        className="btn btn-outline-danger btn-sm"
                        onClick={() => handleRevokeFolder(folder)}
                        data-testid={`revoke-folder-${idx}`}
                      >
                        Revoke Access
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* LOCAL FILES TAB */}
        {activeTab === "files" && (
          <div className="files-pane">
            <div className="d-flex justify-content-between align-items-center mb-2">
              <span className="text-muted small">
                Showing files in: <strong className="text-light font-monospace">{selectedFolder || "No folder selected"}</strong>
              </span>
              <button
                className="btn btn-outline-secondary btn-sm"
                onClick={() => selectedFolder && loadFolderFiles(selectedFolder)}
                disabled={!selectedFolder}
              >
                ↻ Refresh File List
              </button>
            </div>

            {localFiles.length === 0 ? (
              <div className="text-center py-5 text-muted border border-secondary border-dashed rounded">
                No files detected in the active approved directory.
              </div>
            ) : (
              <div className="table-responsive">
                <table className="table table-dark table-hover border-secondary small mb-0" data-testid="local-files-table">
                  <thead>
                    <tr>
                      <th>File Path</th>
                      <th>Size</th>
                      <th>SHA-256 Hash</th>
                      <th>Modified</th>
                    </tr>
                  </thead>
                  <tbody>
                    {localFiles.map((f, idx) => (
                      <tr key={idx}>
                        <td className="text-white font-monospace"><code>{f.path}</code></td>
                        <td>{f.size_bytes} B</td>
                        <td><code>{(f.sha256_hash || "").substring(0, 12)}...</code></td>
                        <td className="text-muted">{f.modified_at}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* WORKSPACE SYNC TAB */}
        {activeTab === "sync" && (
          <div className="sync-pane">
            <div className="card bg-secondary bg-opacity-10 border-secondary p-3 mb-3">
              <div className="d-flex justify-content-between align-items-center mb-2">
                <h6 className="text-white mb-0">Synchronize Workspace with DevForge Backend</h6>
                <div className="btn-group btn-group-sm">
                  <button
                    className="btn btn-primary"
                    onClick={handlePreviewSync}
                    disabled={syncing || !selectedFolder}
                    data-testid="preview-sync-btn"
                  >
                    {syncing ? "Computing Diff..." : "🔍 Preview Sync & Conflicts"}
                  </button>
                </div>
              </div>
              <p className="text-muted small mb-0">
                Detects differences between your authorized local folder and the DevForge cloud/backend workspace.
                All applied changes trigger an automatic Phase 8 Git safety checkpoint.
              </p>
            </div>

            {syncPlan && (
              <div className="sync-plan-results" data-testid="sync-plan-container">
                <div className="row g-2 mb-3">
                  <div className="col-md-3">
                    <div className="card bg-dark border-success p-2 text-center">
                      <span className="text-success fw-bold fs-5">{syncPlan.to_upload_count}</span>
                      <small className="text-muted">To Push (Local ➔ Backend)</small>
                    </div>
                  </div>
                  <div className="col-md-3">
                    <div className="card bg-dark border-info p-2 text-center">
                      <span className="text-info fw-bold fs-5">{syncPlan.to_download_count}</span>
                      <small className="text-muted">To Pull (Backend ➔ Local)</small>
                    </div>
                  </div>
                  <div className="col-md-3">
                    <div className="card bg-dark border-danger p-2 text-center">
                      <span className="text-danger fw-bold fs-5">{syncPlan.conflicts_count}</span>
                      <small className="text-muted">Conflicts</small>
                    </div>
                  </div>
                  <div className="col-md-3">
                    <div className="card bg-dark border-secondary p-2 text-center">
                      <span className="text-light fw-bold fs-5">{syncPlan.up_to_date_count}</span>
                      <small className="text-muted">Up to Date</small>
                    </div>
                  </div>
                </div>

                <div className="d-flex gap-2 mb-3">
                  <button
                    className="btn btn-success btn-sm"
                    onClick={() => handleApplySync("push")}
                    disabled={syncing || syncPlan.to_upload_count === 0}
                    data-testid="apply-push-btn"
                  >
                    ↑ Push Local Changes ({syncPlan.to_upload_count})
                  </button>
                  <button
                    className="btn btn-info btn-sm"
                    onClick={() => handleApplySync("pull")}
                    disabled={syncing || syncPlan.to_download_count === 0}
                    data-testid="apply-pull-btn"
                  >
                    ↓ Pull Remote Changes ({syncPlan.to_download_count})
                  </button>
                </div>

                <h6 className="text-white small mb-2">Sync Plan Items</h6>
                <div className="table-responsive">
                  <table className="table table-dark table-hover border-secondary small">
                    <thead>
                      <tr>
                        <th>File Path</th>
                        <th>Action</th>
                        <th>Reason</th>
                      </tr>
                    </thead>
                    <tbody>
                      {syncPlan.items.map((item, idx) => (
                        <tr key={idx}>
                          <td className="font-monospace text-white">{item.path}</td>
                          <td>
                            <span className={`badge ${
                              item.action === "upload" ? "bg-success" :
                              item.action === "download" ? "bg-info text-dark" :
                              item.action === "conflict" ? "bg-danger" : "bg-secondary"
                            }`}>
                              {item.action.toUpperCase()}
                            </span>
                          </td>
                          <td className="text-muted">{item.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* CONNECTION SETTINGS TAB */}
        {activeTab === "connection" && (
          <div className="connection-pane p-2">
            <div className="card bg-secondary bg-opacity-10 border-secondary p-3 mb-3">
              <h6 className="text-white mb-2">DevForge Backend Connection Configuration</h6>
              <div className="mb-3">
                <label className="form-label small text-muted">Backend API URL</label>
                <div className="input-group">
                  <input
                    type="text"
                    className="form-control form-control-sm bg-dark text-light border-secondary font-monospace"
                    value={backendUrl}
                    onChange={(e) => setBackendUrl(e.target.value)}
                    data-testid="backend-url-input"
                  />
                  <button
                    className="btn btn-primary btn-sm"
                    onClick={handleTestConnection}
                    disabled={loading}
                    data-testid="test-connection-btn"
                  >
                    Ping Backend
                  </button>
                </div>
              </div>

              {connectionHealth && (
                <div className="bg-dark p-3 rounded border border-secondary small">
                  <div className="d-flex justify-content-between py-1 border-bottom border-secondary">
                    <span className="text-muted">Connection Status</span>
                    <strong className={connectionHealth.isOnline ? "text-success" : "text-danger"}>
                      {connectionHealth.isOnline ? "ONLINE" : "OFFLINE"}
                    </strong>
                  </div>
                  <div className="d-flex justify-content-between py-1 border-bottom border-secondary">
                    <span className="text-muted">Latency</span>
                    <strong className="text-light">{connectionHealth.latencyMs} ms</strong>
                  </div>
                  <div className="d-flex justify-content-between py-1 border-bottom border-secondary">
                    <span className="text-muted">Service Name</span>
                    <strong className="text-light">{connectionHealth.service || "devforge-ai-backend"}</strong>
                  </div>
                  <div className="d-flex justify-content-between py-1">
                    <span className="text-muted">Platform Phase</span>
                    <strong className="text-info">Phase {connectionHealth.phase ?? 10}</strong>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* AUDIT LOG TAB */}
        {activeTab === "audit" && (
          <div className="audit-pane">
            {auditEntries.length === 0 ? (
              <div className="text-center py-5 text-muted border border-secondary border-dashed rounded">
                No local audit entries recorded.
              </div>
            ) : (
              <div className="table-responsive">
                <table className="table table-dark table-hover border-secondary small mb-0" data-testid="audit-table">
                  <thead>
                    <tr>
                      <th>Timestamp</th>
                      <th>Action</th>
                      <th>Path</th>
                      <th>Status</th>
                      <th>Details</th>
                      <th>Actor</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auditEntries.map((a) => (
                      <tr key={a.id}>
                        <td className="text-muted">{new Date(a.timestamp).toLocaleTimeString()}</td>
                        <td><code>{a.action}</code></td>
                        <td className="font-monospace text-light">{a.path}</td>
                        <td>
                          <span className={`badge ${a.status === "success" ? "bg-success" : a.status === "rejected" ? "bg-danger" : "bg-warning text-dark"}`}>
                            {a.status}
                          </span>
                        </td>
                        <td className="text-muted">{a.details}</td>
                        <td><span className="badge bg-secondary">{a.actor}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
