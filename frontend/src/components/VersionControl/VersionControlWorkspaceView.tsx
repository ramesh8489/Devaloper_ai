import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle,
  Clock,
  FileCode,
  FileDiff,
  GitBranch,
  GitCommit,
  History,
  Plus,
  RefreshCw,
  RotateCcw,
  Shield,
  ShieldAlert,
} from "lucide-react";
import { vcsApi } from "../../services/apiClient";
import type {
  GitCheckpoint,
  GitCommitInfo,
  GitDiffEntry,
  GitOperation,
  GitRepoStatus,
  RollbackPreview,
  RollbackResult,
} from "../../types/api";

interface VersionControlWorkspaceViewProps {
  projectId: string;
}

export const VersionControlWorkspaceView: React.FC<VersionControlWorkspaceViewProps> = ({ projectId }) => {
  const [activeTab, setActiveTab] = useState<"checkpoints" | "commits" | "changes" | "operations">("checkpoints");
  const [repoStatus, setRepoStatus] = useState<GitRepoStatus | null>(null);
  const [checkpoints, setCheckpoints] = useState<GitCheckpoint[]>([]);
  const [commits, setCommits] = useState<GitCommitInfo[]>([]);
  const [diffs, setDiffs] = useState<GitDiffEntry[]>([]);
  const [operations, setOperations] = useState<GitOperation[]>([]);
  const [selectedDiffFile, setSelectedDiffFile] = useState<string | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [actionLoading, setActionLoading] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Create checkpoint modal state
  const [showCreateModal, setShowCreateModal] = useState<boolean>(false);
  const [newCheckpointMsg, setNewCheckpointMsg] = useState<string>("");

  // Rollback modal state
  const [showRollbackModal, setShowRollbackModal] = useState<boolean>(false);
  const [selectedCheckpoint, setSelectedCheckpoint] = useState<GitCheckpoint | null>(null);
  const [rollbackPreview, setRollbackPreview] = useState<RollbackPreview | null>(null);
  const [rollbackConfirmInput, setRollbackConfirmInput] = useState<string>("");
  const [rollbackResult, setRollbackResult] = useState<RollbackResult | null>(null);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      setErrorMessage(null);

      const [statusRes, cpRes, commitRes, diffRes, opsRes] = await Promise.all([
        vcsApi.getStatus(projectId).catch(() => null),
        vcsApi.listCheckpoints(projectId).catch(() => []),
        vcsApi.getCommits(projectId).catch(() => []),
        vcsApi.getDiff(projectId).catch(() => []),
        vcsApi.listOperations(projectId).catch(() => []),
      ]);

      setRepoStatus(statusRes);
      setCheckpoints(cpRes);
      setCommits(commitRes);
      setDiffs(diffRes);
      setOperations(opsRes);

      if (diffRes.length > 0 && !selectedDiffFile) {
        setSelectedDiffFile(diffRes[0].file_path);
      }
    } catch (err: any) {
      setErrorMessage(err?.message || "Failed to load version control data.");
    } finally {
      setLoading(false);
    }
  }, [projectId, selectedDiffFile]);

  useEffect(() => {
    loadData();
  }, [projectId]);

  const handleCreateCheckpoint = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCheckpointMsg.trim()) return;

    try {
      setActionLoading(true);
      setErrorMessage(null);
      await vcsApi.createCheckpoint(projectId, {
        message: newCheckpointMsg.trim(),
        trigger_reason: "manual",
      });
      setNewCheckpointMsg("");
      setShowCreateModal(false);
      setSuccessMessage("Checkpoint created successfully.");
      await loadData();
    } catch (err: any) {
      setErrorMessage(err?.message || "Failed to create checkpoint.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleOpenRollbackModal = async (cp: GitCheckpoint) => {
    try {
      setActionLoading(true);
      setErrorMessage(null);
      setSelectedCheckpoint(cp);
      setRollbackConfirmInput("");
      setRollbackResult(null);

      const preview = await vcsApi.previewRollback(projectId, cp.id);
      setRollbackPreview(preview);
      setShowRollbackModal(true);
    } catch (err: any) {
      setErrorMessage(err?.message || "Failed to generate rollback preview.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleExecuteRollback = async () => {
    if (!selectedCheckpoint || rollbackConfirmInput.trim().toUpperCase() !== "CONFIRM") {
      return;
    }

    try {
      setActionLoading(true);
      setErrorMessage(null);
      const res = await vcsApi.applyRollback(projectId, {
        checkpoint_id: selectedCheckpoint.id,
        confirmation: "CONFIRM",
      });
      setRollbackResult(res);
      setSuccessMessage(`Rolled back successfully to checkpoint ${selectedCheckpoint.short_hash}.`);
      await loadData();
    } catch (err: any) {
      setErrorMessage(err?.message || "Failed to execute safe rollback.");
    } finally {
      setActionLoading(false);
    }
  };

  const getTriggerBadge = (trigger: string) => {
    switch (trigger) {
      case "pre_codegen":
        return <span className="badge bg-info text-dark">Pre-CodeGen</span>;
      case "pre_repair":
        return <span className="badge bg-warning text-dark">Pre-Repair</span>;
      case "pre_rollback":
        return <span className="badge bg-danger">Pre-Rollback</span>;
      case "manual":
      default:
        return <span className="badge bg-primary">Manual</span>;
    }
  };

  return (
    <div className="card bg-dark text-light border-secondary h-100 d-flex flex-column" data-testid="version-control-workspace-view">
      {/* Header Bar */}
      <div className="card-header border-secondary d-flex flex-wrap align-items-center justify-content-between p-3 gap-2">
        <div className="d-flex align-items-center gap-2">
          <GitBranch size={18} className="text-primary" />
          <h6 className="mb-0 fw-bold">Version Control & Checkpoints</h6>
          {repoStatus && (
            <span className="badge bg-secondary-subtle text-secondary border border-secondary px-2">
              branch: {repoStatus.branch}
            </span>
          )}
          {repoStatus?.head_commit_short && (
            <span className="badge bg-dark border border-secondary text-info font-monospace">
              HEAD: {repoStatus.head_commit_short}
            </span>
          )}
          {repoStatus?.is_clean ? (
            <span className="badge bg-success-subtle text-success border border-success d-flex align-items-center gap-1">
              <CheckCircle size={11} /> Clean
            </span>
          ) : (
            <span className="badge bg-warning-subtle text-warning border border-warning d-flex align-items-center gap-1">
              <AlertCircle size={11} /> Uncommitted Changes
            </span>
          )}
        </div>

        <div className="d-flex align-items-center gap-2">
          <button
            type="button"
            className="btn btn-sm btn-outline-secondary d-flex align-items-center gap-1"
            onClick={loadData}
            disabled={loading || actionLoading}
          >
            <RefreshCw size={13} className={loading ? "spin" : ""} /> Refresh
          </button>
          <button
            type="button"
            className="btn btn-sm btn-primary d-flex align-items-center gap-1"
            onClick={() => setShowCreateModal(true)}
            disabled={actionLoading}
            data-testid="create-checkpoint-btn"
          >
            <Plus size={14} /> Create Checkpoint
          </button>
        </div>
      </div>

      {/* Alert Messages */}
      {errorMessage && (
        <div className="alert alert-danger m-3 mb-0 py-2 px-3 small d-flex align-items-center justify-content-between">
          <span>{errorMessage}</span>
          <button type="button" className="btn-close btn-close-white" onClick={() => setErrorMessage(null)} />
        </div>
      )}
      {successMessage && (
        <div className="alert alert-success m-3 mb-0 py-2 px-3 small d-flex align-items-center justify-content-between">
          <span>{successMessage}</span>
          <button type="button" className="btn-close btn-close-white" onClick={() => setSuccessMessage(null)} />
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="border-bottom border-secondary px-3 pt-2">
        <ul className="nav nav-tabs card-header-tabs">
          <li className="nav-item">
            <button
              type="button"
              className={`nav-link py-2 px-3 ${activeTab === "checkpoints" ? "active bg-dark text-primary border-secondary border-bottom-0 fw-bold" : "text-secondary"}`}
              onClick={() => setActiveTab("checkpoints")}
              data-testid="tab-checkpoints"
            >
              <Shield size={14} className="me-1" />
              Checkpoints ({checkpoints.length})
            </button>
          </li>
          <li className="nav-item">
            <button
              type="button"
              className={`nav-link py-2 px-3 ${activeTab === "commits" ? "active bg-dark text-primary border-secondary border-bottom-0 fw-bold" : "text-secondary"}`}
              onClick={() => setActiveTab("commits")}
              data-testid="tab-commits"
            >
              <GitCommit size={14} className="me-1" />
              Commit History ({commits.length})
            </button>
          </li>
          <li className="nav-item">
            <button
              type="button"
              className={`nav-link py-2 px-3 ${activeTab === "changes" ? "active bg-dark text-primary border-secondary border-bottom-0 fw-bold" : "text-secondary"}`}
              onClick={() => setActiveTab("changes")}
              data-testid="tab-changes"
            >
              <FileDiff size={14} className="me-1" />
              Changes & Diffs ({diffs.length})
            </button>
          </li>
          <li className="nav-item">
            <button
              type="button"
              className={`nav-link py-2 px-3 ${activeTab === "operations" ? "active bg-dark text-primary border-secondary border-bottom-0 fw-bold" : "text-secondary"}`}
              onClick={() => setActiveTab("operations")}
              data-testid="tab-operations"
            >
              <History size={14} className="me-1" />
              Operations Log ({operations.length})
            </button>
          </li>
        </ul>
      </div>

      {/* Tab Contents */}
      <div className="card-body p-3 overflow-auto flex-grow-1">
        {loading && checkpoints.length === 0 ? (
          <div className="text-center py-5 text-secondary">
            <RefreshCw size={24} className="spin mb-2" />
            <p className="small mb-0">Loading repository history...</p>
          </div>
        ) : (
          <>
            {/* Tab 1: Checkpoints */}
            {activeTab === "checkpoints" && (
              <div className="d-flex flex-column gap-2">
                {checkpoints.length === 0 ? (
                  <div className="text-center py-5 text-secondary border border-secondary border-dashed rounded">
                    <Shield size={28} className="mb-2 opacity-50" />
                    <p className="mb-1 fw-bold">No Checkpoints Yet</p>
                    <p className="small text-muted mb-3">
                      Checkpoints provide safe snapshot recovery points before code generation, repairs, or tests.
                    </p>
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-primary"
                      onClick={() => setShowCreateModal(true)}
                    >
                      <Plus size={13} className="me-1" /> Create First Checkpoint
                    </button>
                  </div>
                ) : (
                  <div className="table-responsive">
                    <table className="table table-dark table-hover table-bordered border-secondary align-middle small mb-0">
                      <thead>
                        <tr className="text-secondary text-uppercase font-monospace" style={{ fontSize: "0.75rem" }}>
                          <th style={{ width: 110 }}>Commit</th>
                          <th style={{ width: 130 }}>Trigger</th>
                          <th>Message & Description</th>
                          <th style={{ width: 160 }}>Timestamp</th>
                          <th style={{ width: 120 }}>Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {checkpoints.map((cp) => (
                          <tr key={cp.id}>
                            <td>
                              <span className="badge bg-dark border border-secondary text-info font-monospace">
                                {cp.short_hash}
                              </span>
                            </td>
                            <td>{getTriggerBadge(cp.trigger_reason)}</td>
                            <td>
                              <div className="fw-semibold text-light">{cp.message}</div>
                              {cp.affected_files && cp.affected_files.length > 0 && (
                                <div className="text-muted" style={{ fontSize: "0.75rem" }}>
                                  {cp.affected_files.length} file(s) affected
                                </div>
                              )}
                            </td>
                            <td className="text-secondary">
                              <Clock size={11} className="me-1" />
                              {new Date(cp.created_at).toLocaleString()}
                            </td>
                            <td>
                              <button
                                type="button"
                                className="btn btn-xs btn-outline-danger d-flex align-items-center gap-1"
                                onClick={() => handleOpenRollbackModal(cp)}
                                disabled={actionLoading}
                                title="Safely restore project workspace to this checkpoint"
                              >
                                <RotateCcw size={12} /> Rollback
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* Tab 2: Commit History */}
            {activeTab === "commits" && (
              <div className="d-flex flex-column gap-2">
                {commits.length === 0 ? (
                  <div className="text-center py-5 text-secondary">
                    <GitCommit size={28} className="mb-2 opacity-50" />
                    <p className="small mb-0">No commits found in this repository.</p>
                  </div>
                ) : (
                  <div className="list-group list-group-flush">
                    {commits.map((c) => (
                      <div
                        key={c.commit_hash}
                        className="list-group-item bg-dark border-secondary text-light px-3 py-2 d-flex justify-content-between align-items-start"
                      >
                        <div>
                          <div className="d-flex align-items-center gap-2 mb-1">
                            <span className="badge bg-dark border border-secondary text-info font-monospace">
                              {c.short_hash}
                            </span>
                            <span className="fw-semibold text-light">{c.message}</span>
                          </div>
                          <div className="text-secondary" style={{ fontSize: "0.75rem" }}>
                            {c.author_name} &bull; {new Date(c.timestamp).toLocaleString()}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Tab 3: Changes & Diffs */}
            {activeTab === "changes" && (
              <div className="row g-2 h-100">
                <div className="col-12 col-md-4 border-end border-secondary pe-2">
                  <h6 className="text-secondary text-uppercase font-monospace mb-2" style={{ fontSize: "0.75rem" }}>
                    Modified Files ({diffs.length})
                  </h6>
                  {diffs.length === 0 ? (
                    <div className="text-center py-4 text-secondary small">
                      <CheckCircle size={20} className="text-success mb-1" />
                      <p className="mb-0">No uncommitted changes</p>
                    </div>
                  ) : (
                    <div className="list-group list-group-flush">
                      {diffs.map((d) => (
                        <button
                          key={d.file_path}
                          type="button"
                          className={`list-group-item list-group-item-action bg-dark border-secondary text-light px-2 py-1 small d-flex align-items-center justify-content-between ${selectedDiffFile === d.file_path ? "border-primary bg-secondary-subtle" : ""}`}
                          onClick={() => setSelectedDiffFile(d.file_path)}
                        >
                          <div className="d-flex align-items-center gap-1 text-truncate">
                            <FileCode size={13} className="text-info flex-shrink-0" />
                            <span className="text-truncate">{d.file_path}</span>
                          </div>
                          <div className="d-flex gap-1 flex-shrink-0" style={{ fontSize: "0.7rem" }}>
                            <span className="text-success">+{d.additions}</span>
                            <span className="text-danger">-{d.deletions}</span>
                          </div>
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <div className="col-12 col-md-8 ps-2">
                  {selectedDiffFile && diffs.find((d) => d.file_path === selectedDiffFile) ? (
                    <div className="h-100 d-flex flex-column">
                      <div className="bg-dark border border-secondary px-2 py-1 mb-2 rounded font-monospace small text-info">
                        diff --git {selectedDiffFile}
                      </div>
                      <pre
                        className="bg-black text-light p-3 rounded border border-secondary flex-grow-1 overflow-auto font-monospace small mb-0"
                        style={{ maxHeight: 380 }}
                      >
                        {diffs
                          .find((d) => d.file_path === selectedDiffFile)
                          ?.diff_content.split("\n")
                          .map((line, idx) => {
                            let color = "#e0e0e0";
                            if (line.startsWith("+") && !line.startsWith("+++")) color = "#4ade80";
                            else if (line.startsWith("-") && !line.startsWith("---")) color = "#f87171";
                            else if (line.startsWith("@@")) color = "#60a5fa";
                            return (
                              <div key={idx} style={{ color }}>
                                {line || " "}
                              </div>
                            );
                          })}
                      </pre>
                    </div>
                  ) : (
                    <div className="text-center py-5 text-secondary small">
                      Select a file from the list to preview unified diff.
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Tab 4: Operations Audit Log */}
            {activeTab === "operations" && (
              <div className="table-responsive">
                <table className="table table-dark table-bordered border-secondary align-middle small mb-0">
                  <thead>
                    <tr className="text-secondary text-uppercase font-monospace" style={{ fontSize: "0.75rem" }}>
                      <th>Operation</th>
                      <th>Status</th>
                      <th>Initiated By</th>
                      <th>Details</th>
                      <th>Timestamp</th>
                    </tr>
                  </thead>
                  <tbody>
                    {operations.map((op) => (
                      <tr key={op.id}>
                        <td className="fw-bold font-monospace">{op.operation_type}</td>
                        <td>
                          <span
                            className={`badge ${op.status === "succeeded" ? "bg-success" : op.status === "failed" ? "bg-danger" : "bg-warning text-dark"}`}
                          >
                            {op.status}
                          </span>
                        </td>
                        <td className="text-secondary">{op.initiated_by_name || "System"}</td>
                        <td className="text-truncate text-muted" style={{ maxWidth: 300 }}>
                          {JSON.stringify(op.details)}
                        </td>
                        <td className="text-secondary">{new Date(op.created_at).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>

      {/* Modal: Create Checkpoint */}
      {showCreateModal && (
        <div className="modal d-block" style={{ backgroundColor: "rgba(0,0,0,0.7)" }}>
          <div className="modal-dialog modal-dialog-centered">
            <div className="modal-content bg-dark text-light border-secondary">
              <form onSubmit={handleCreateCheckpoint}>
                <div className="modal-header border-secondary">
                  <h6 className="modal-title d-flex align-items-center gap-2 fw-bold">
                    <Shield size={16} className="text-primary" /> Create Manual Checkpoint
                  </h6>
                  <button type="button" className="btn-close btn-close-white" onClick={() => setShowCreateModal(false)} />
                </div>
                <div className="modal-body">
                  <div className="mb-3">
                    <label className="form-label small text-secondary">Checkpoint Description / Message *</label>
                    <textarea
                      className="form-control bg-black text-light border-secondary small"
                      rows={3}
                      placeholder="e.g., Working state before refactoring authentication logic"
                      value={newCheckpointMsg}
                      onChange={(e) => setNewCheckpointMsg(e.target.value)}
                      required
                      autoFocus
                    />
                  </div>
                  <p className="text-muted small mb-0" style={{ fontSize: "0.75rem" }}>
                    DevForge AI will automatically stage your workspace files and create an immutable Git checkpoint milestone.
                  </p>
                </div>
                <div className="modal-footer border-secondary">
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-secondary"
                    onClick={() => setShowCreateModal(false)}
                    disabled={actionLoading}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="btn btn-sm btn-primary"
                    disabled={actionLoading || !newCheckpointMsg.trim()}
                    data-testid="submit-checkpoint-btn"
                  >
                    {actionLoading ? "Creating..." : "Create Checkpoint"}
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Rollback Confirmation & Preview */}
      {showRollbackModal && selectedCheckpoint && rollbackPreview && (
        <div className="modal d-block" style={{ backgroundColor: "rgba(0,0,0,0.7)" }}>
          <div className="modal-dialog modal-lg modal-dialog-centered modal-dialog-scrollable">
            <div className="modal-content bg-dark text-light border-secondary">
              <div className="modal-header border-secondary">
                <h6 className="modal-title d-flex align-items-center gap-2 fw-bold text-danger">
                  <RotateCcw size={16} /> Safe Rollback Confirmation
                </h6>
                <button
                  type="button"
                  className="btn-close btn-close-white"
                  onClick={() => setShowRollbackModal(false)}
                  disabled={actionLoading}
                />
              </div>

              <div className="modal-body">
                {rollbackResult ? (
                  <div className="alert alert-success py-3 px-3 d-flex flex-column gap-2">
                    <div className="d-flex align-items-center gap-2 fw-bold">
                      <CheckCircle size={18} /> Rollback Succeeded
                    </div>
                    <p className="mb-1 small">{rollbackResult.message}</p>
                    <div className="font-monospace small">
                      Safety checkpoint saved: <strong>{rollbackResult.safety_checkpoint_id.slice(0, 8)}</strong>
                    </div>
                  </div>
                ) : (
                  <>
                    {/* Target Information */}
                    <div className="bg-black p-3 rounded border border-secondary mb-3 small">
                      <div className="d-flex justify-content-between mb-1">
                        <span className="text-secondary">Target Checkpoint:</span>
                        <span className="font-monospace text-info">{selectedCheckpoint.short_hash}</span>
                      </div>
                      <div className="d-flex justify-content-between mb-1">
                        <span className="text-secondary">Target Message:</span>
                        <span className="fw-semibold">{selectedCheckpoint.message}</span>
                      </div>
                      <div className="d-flex justify-content-between mb-1">
                        <span className="text-secondary">Current HEAD:</span>
                        <span className="font-monospace text-warning">{rollbackPreview.current_commit_short}</span>
                      </div>
                    </div>

                    {/* Uncommitted Changes Warning */}
                    {rollbackPreview.has_uncommitted_changes && (
                      <div className="alert alert-warning py-2 px-3 small d-flex align-items-center gap-2 mb-3">
                        <ShieldAlert size={18} className="flex-shrink-0" />
                        <div>
                          <strong>Warning:</strong> {rollbackPreview.warning_message}
                        </div>
                      </div>
                    )}

                    {/* Affected Files */}
                    <h6 className="text-secondary text-uppercase font-monospace mb-2" style={{ fontSize: "0.75rem" }}>
                      Affected Files ({rollbackPreview.affected_files.length})
                    </h6>
                    <div className="bg-black p-2 rounded border border-secondary mb-3" style={{ maxHeight: 140, overflowY: "auto" }}>
                      {rollbackPreview.affected_files.length === 0 ? (
                        <p className="small text-muted mb-0">No files differ from the target checkpoint.</p>
                      ) : (
                        <ul className="list-unstyled mb-0 small">
                          {rollbackPreview.affected_files.map((file) => (
                            <li key={file} className="d-flex align-items-center gap-2 py-1">
                              <FileCode size={13} className="text-secondary" />
                              <span className="font-monospace">{file}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>

                    {/* Safety guarantee */}
                    <div className="p-2 rounded bg-primary-subtle border border-primary-subtle text-primary small mb-3">
                      <Shield size={14} className="me-1 inline" />
                      <strong>Zero Data Loss Guarantee:</strong> DevForge AI will automatically take a pre-rollback
                      safety checkpoint before restoring files, preserving complete history.
                    </div>

                    {/* Confirmation Input */}
                    <div className="mb-2">
                      <label className="form-label small text-secondary">
                        Type <strong className="text-danger">CONFIRM</strong> to authorize this rollback:
                      </label>
                      <input
                        type="text"
                        className="form-control bg-black text-light border-secondary font-monospace"
                        placeholder="CONFIRM"
                        value={rollbackConfirmInput}
                        onChange={(e) => setRollbackConfirmInput(e.target.value)}
                        disabled={actionLoading}
                        autoFocus
                      />
                    </div>
                  </>
                )}
              </div>

              <div className="modal-footer border-secondary">
                <button
                  type="button"
                  className="btn btn-sm btn-outline-secondary"
                  onClick={() => setShowRollbackModal(false)}
                  disabled={actionLoading}
                >
                  {rollbackResult ? "Close" : "Cancel"}
                </button>
                {!rollbackResult && (
                  <button
                    type="button"
                    className="btn btn-sm btn-danger d-flex align-items-center gap-1"
                    onClick={handleExecuteRollback}
                    disabled={
                      actionLoading ||
                      rollbackConfirmInput.trim().toUpperCase() !== "CONFIRM"
                    }
                  >
                    <RotateCcw size={13} /> {actionLoading ? "Restoring..." : "Confirm & Restore Checkpoint"}
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
