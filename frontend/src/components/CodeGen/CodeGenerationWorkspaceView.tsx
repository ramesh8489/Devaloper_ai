import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  FileDiff,
  FilePlus,
  Layers,
  ListTodo,
  Play,
  RefreshCw,
  Save,
  Shield,
  Sparkles,
  X,
} from "lucide-react";
import { CodeEditorPanel } from "../Editor/CodeEditorPanel";
import { codegenApi, orchestrationApi } from "../../services/apiClient";
import type {
  CodeGenerationSession,
  GeneratedFileRecord,
  OrchestrationWorkflow,
  PlanTaskItem,
} from "../../types/api";

interface CodeGenerationWorkspaceViewProps {
  projectId: string;
  projectName?: string;
  onFileApplied?: (path: string) => void;
}

export const CodeGenerationWorkspaceView: React.FC<CodeGenerationWorkspaceViewProps> = ({
  projectId,
  projectName = "Active Project",
  onFileApplied,
}) => {
  let searchParams: URLSearchParams | null = null;
  try {
    const [params] = useSearchParams();
    searchParams = params;
  } catch {
    // Fallback for tests
  }
  const taskQueryParam = searchParams?.get("task");

  // Session & History
  const [sessions, setSessions] = useState<CodeGenerationSession[]>([]);
  const [activeSession, setActiveSession] = useState<CodeGenerationSession | null>(null);
  const [selectedFile, setSelectedFile] = useState<GeneratedFileRecord | null>(null);
  const [viewMode, setViewMode] = useState<"diff" | "source">("diff");

  // Workflows & Tasks for ingestion
  const [completedWorkflows, setCompletedWorkflows] = useState<OrchestrationWorkflow[]>([]);
  const [selectedWorkflowId, setSelectedWorkflowId] = useState<string>("");
  const [availableTasks, setAvailableTasks] = useState<PlanTaskItem[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState<string>("");
  const [priorityFilter, setPriorityFilter] = useState<"all" | "high" | "medium" | "low">("all");
  const [hideCompletedTasks, setHideCompletedTasks] = useState(false);

  // Input states
  const [sessionTitle, setSessionTitle] = useState("Code Generation Session");
  const [userInstructions, setUserInstructions] = useState("");
  const [executionMode, setExecutionMode] = useState<"local_only" | "hybrid" | "cloud_only">("local_only");
  const [modelId, setModelId] = useState("qwen2.5-coder:1.5b");
  const [cloudConsent, setCloudConsent] = useState(false);

  // Status & Flags
  const [loading, setLoading] = useState(false);
  const [isPlanning, setIsPlanning] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isApplying, setIsApplying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // 1. Load Sessions & Workflows
  const loadInitialData = useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const [sessionList, wfList] = await Promise.all([
        codegenApi.listSessions(projectId),
        orchestrationApi.listWorkflows(projectId),
      ]);
      setSessions(sessionList);
      if (sessionList.length > 0) {
        setActiveSession(sessionList[0]);
        if (sessionList[0].files && sessionList[0].files.length > 0) {
          setSelectedFile(sessionList[0].files[0]);
        }
      }
      const completed = wfList.filter((w) => w.status === "completed");
      setCompletedWorkflows(completed);
      if (completed.length > 0) {
        setSelectedWorkflowId(completed[0].id);
        const tasks = (completed[0].consolidated_result as any)?.ordered_development_tasks || [];
        setAvailableTasks(tasks);
        if (tasks.length > 0) {
          const matched = taskQueryParam
            ? tasks.find((t: PlanTaskItem) => t.task_id === taskQueryParam || t.task_title === taskQueryParam)
            : null;
          const targetTask = matched || tasks[0];
          setSelectedTaskId(targetTask.task_id || targetTask.task_title);
          setSessionTitle(`CodeGen: ${targetTask.task_title}`);
          setUserInstructions(targetTask.description || "");
        }
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load code generation data.");
    } finally {
      setLoading(false);
    }
  }, [projectId, taskQueryParam]);

  useEffect(() => {
    void loadInitialData();
  }, [loadInitialData]);

  useEffect(() => {
    if (taskQueryParam && availableTasks.length > 0) {
      const matched = availableTasks.find(
        (t) => t.task_id === taskQueryParam || t.task_title === taskQueryParam
      );
      if (matched) {
        setSelectedTaskId(matched.task_id || matched.task_title);
        setSessionTitle(`CodeGen: ${matched.task_title}`);
        setUserInstructions(matched.description || "");
      }
    }
  }, [taskQueryParam, availableTasks]);

  const handleTaskSelect = (taskId: string) => {
    setSelectedTaskId(taskId);
    const task = availableTasks.find((t) => (t.task_id || t.task_title) === taskId);
    if (task) {
      setSessionTitle(`CodeGen: ${task.task_title}`);
      setUserInstructions(task.description || "");
    }
  };

  const handlePriorityFilterChange = (p: "all" | "high" | "medium" | "low") => {
    setPriorityFilter(p);
    const filtered = availableTasks.filter((t) => {
      if (p === "all") return true;
      return (t.priority || "").toLowerCase() === p;
    });
    if (filtered.length > 0) {
      const currentExists = filtered.some((t) => (t.task_id || t.task_title) === selectedTaskId);
      if (!currentExists) {
        handleTaskSelect(filtered[0].task_id || filtered[0].task_title);
      }
    }
  };

  // Handle workflow selection
  const handleWorkflowChange = (wfId: string) => {
    setSelectedWorkflowId(wfId);
    const wf = completedWorkflows.find((w) => w.id === wfId);
    if (wf) {
      const tasks = (wf.consolidated_result as any)?.ordered_development_tasks || [];
      setAvailableTasks(tasks);
      if (tasks.length > 0) {
        const firstTask = tasks[0];
        setSelectedTaskId(firstTask.task_id || firstTask.task_title);
        setSessionTitle(`CodeGen: ${firstTask.task_title}`);
        setUserInstructions(firstTask.description || "");
      }
    } else {
      setAvailableTasks([]);
      setSelectedTaskId("");
      setSessionTitle("Code Generation Session");
      setUserInstructions("");
    }
  };

  // 2. Create Session
  const handleCreateSession = async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    setSuccessMessage(null);
    try {
      const chosenTask = availableTasks.find((t) => (t.task_id || t.task_title) === selectedTaskId);
      const session = await codegenApi.createSession({
        project_id: projectId,
        workflow_id: selectedWorkflowId || null,
        task_id: null,
        title: chosenTask ? `CodeGen: ${chosenTask.task_title}` : sessionTitle,
        user_instructions: chosenTask
          ? `${chosenTask.description || chosenTask.task_title}. Expected output: ${chosenTask.expected_output || ""}\n${userInstructions}`
          : userInstructions,
        execution_mode: executionMode,
        model_id: modelId,
        cloud_consent: cloudConsent,
      });
      setActiveSession(session);
      setSessions((prev) => [session, ...prev]);
      setSuccessMessage(`Session "${session.title}" created. Click "Plan Files" to generate file manifest.`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create code generation session.");
    } finally {
      setLoading(false);
    }
  };

  // 3. Plan Files Manifest
  const handlePlanFiles = async () => {
    if (!activeSession) return;
    setIsPlanning(true);
    setError(null);
    setSuccessMessage(null);
    try {
      const updated = await codegenApi.planManifest(activeSession.id);
      setActiveSession(updated);
      if (updated.files && updated.files.length > 0) {
        setSelectedFile(updated.files[0]);
      }
      setSuccessMessage(`Planned ${updated.files?.length || 0} files. Review the manifest and click "Generate Source Code".`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to plan files.");
    } finally {
      setIsPlanning(false);
    }
  };

  // 4. Generate Code & Diffs
  const handleGenerateCode = async () => {
    if (!activeSession) return;
    setIsGenerating(true);
    setError(null);
    setSuccessMessage(null);
    try {
      const updated = await codegenApi.generateFiles(activeSession.id);
      setActiveSession(updated);
      if (updated.files && updated.files.length > 0) {
        setSelectedFile(updated.files[0]);
      }
      setSuccessMessage("Code generated successfully and staged in .devforge/staging. Review diffs and approve changes.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to generate code.");
    } finally {
      setIsGenerating(false);
    }
  };

  // 5. Approve or Reject
  const handleDecision = async (decision: "approved" | "rejected") => {
    if (!activeSession) return;
    setLoading(true);
    setError(null);
    setSuccessMessage(null);
    try {
      await codegenApi.approveSession(activeSession.id, {
        decision,
        decision_notes: decision === "approved" ? "Explicitly approved by user" : "Rejected by user",
      });
      const updated = await codegenApi.getSession(activeSession.id);
      setActiveSession(updated);
      setSuccessMessage(
        decision === "approved"
          ? "Changes approved! Content hashes bound. Ready to apply to workspace."
          : "Changes rejected. Staged changes will not be applied."
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `Failed to ${decision} changes.`);
    } finally {
      setLoading(false);
    }
  };

  // 6. Apply Changes to Workspace
  const handleApplyChanges = async () => {
    if (!activeSession) return;
    setIsApplying(true);
    setError(null);
    setSuccessMessage(null);
    try {
      const res = await codegenApi.applyChanges(activeSession.id);
      const updated = await codegenApi.getSession(activeSession.id);
      setActiveSession(updated);
      setSuccessMessage(`Successfully applied ${res.applied_files.length} files to workspace!`);
      if (onFileApplied && res.applied_files.length > 0) {
        onFileApplied(res.applied_files[0]);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to apply changes to workspace.");
    } finally {
      setIsApplying(false);
    }
  };

  const isBusy = loading || isPlanning || isGenerating || isApplying;

  const completedTaskTitles = new Set(
    sessions
      .filter((s) => s.status === "applied")
      .map((s) => s.title.replace("CodeGen: ", "").toLowerCase().trim())
  );

  const filteredTasks = availableTasks.filter((t) => {
    if (priorityFilter !== "all" && (t.priority || "").toLowerCase() !== priorityFilter) {
      return false;
    }
    const isDone = Array.from(completedTaskTitles).some(
      (title) => title.includes(t.task_title.toLowerCase().trim()) || (t.task_id && title.includes(t.task_id.toLowerCase()))
    );
    if (hideCompletedTasks && isDone) {
      return false;
    }
    return true;
  });

  const chosenTask = availableTasks.find((t) => (t.task_id || t.task_title) === selectedTaskId);

  return (
    <div className="d-flex flex-column h-100 bg-dark text-light p-3 overflow-auto">
      {/* Header */}
      <div className="d-flex align-items-center justify-content-between pb-3 border-bottom border-secondary-subtle mb-3">
        <div className="d-flex align-items-center gap-2">
          <Sparkles className="w-5 h-5 text-primary" />
          <h5 className="mb-0 fw-bold">Autonomous Code Generator & Workspace Modifier</h5>
          <span className="badge bg-secondary-subtle text-secondary small">Phase 4</span>
          <span className="text-secondary small ms-2">[{projectName}]</span>
        </div>
        <div className="d-flex align-items-center gap-2">
          <span className="text-secondary small">{sessions.length} sessions</span>
          <button
            type="button"
            className="btn btn-outline-secondary btn-sm d-flex align-items-center gap-1"
            onClick={loadInitialData}
            disabled={isBusy}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div className="alert alert-danger d-flex align-items-center gap-2 py-2 mb-3" role="alert">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" />
          <div className="small flex-grow-1">{error}</div>
          <button type="button" className="btn-close btn-close-white small" onClick={() => setError(null)} />
        </div>
      )}

      {successMessage && (
        <div className="alert alert-success d-flex align-items-center gap-2 py-2 mb-3" role="alert">
          <CheckCircle2 className="w-4 h-4 flex-shrink-0" />
          <div className="small flex-grow-1">{successMessage}</div>
          <button type="button" className="btn-close btn-close-white small" onClick={() => setSuccessMessage(null)} />
        </div>
      )}

      {/* Top Configuration & Ingestion Card */}
      <div className="card bg-dark border-secondary-subtle mb-3">
        <div className="card-header bg-dark border-secondary-subtle py-2 d-flex align-items-center justify-content-between">
          <span className="small fw-semibold text-secondary text-uppercase d-flex align-items-center gap-1.5">
            <Layers className="w-4 h-4 text-info" />
            Blueprint & Task Ingestion
          </span>
          {activeSession && (
            <span className="badge bg-primary-subtle text-primary border border-primary-subtle">
              Active Session: {activeSession.status.toUpperCase()}
            </span>
          )}
        </div>
        <div className="card-body p-3">
          <div className="row g-3">
            <div className="col-md-3">
              <label className="form-label small text-secondary">Source Orchestration Workflow</label>
              <select
                className="form-select form-select-sm bg-dark text-light border-secondary-subtle"
                value={selectedWorkflowId}
                onChange={(e) => handleWorkflowChange(e.target.value)}
                disabled={isBusy}
              >
                <option value="">-- No Workflow (Direct Task) --</option>
                {completedWorkflows.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.title} ({new Date(w.created_at).toLocaleDateString()})
                  </option>
                ))}
              </select>
            </div>

            <div className="col-md-5">
              <div className="d-flex align-items-center justify-content-between mb-1">
                <label className="form-label small text-secondary mb-0">Development Task</label>
                <div className="d-flex align-items-center gap-2">
                  <div className="btn-group btn-group-sm" role="group" aria-label="Priority filter">
                    {(["all", "high", "medium", "low"] as const).map((p) => {
                      const count = availableTasks.filter(
                        (t) => p === "all" || (t.priority || "").toLowerCase() === p
                      ).length;
                      return (
                        <button
                          key={p}
                          type="button"
                          className={`btn btn-xs py-0 px-1.5 ${
                            priorityFilter === p
                              ? p === "high"
                                ? "btn-danger"
                                : p === "medium"
                                ? "btn-warning text-dark"
                                : p === "low"
                                ? "btn-info text-dark"
                                : "btn-primary"
                              : "btn-outline-secondary"
                          }`}
                          style={{ fontSize: "11px" }}
                          onClick={() => handlePriorityFilterChange(p)}
                          title={`Filter tasks by ${p} priority`}
                        >
                          {p.toUpperCase()} ({count})
                        </button>
                      );
                    })}
                  </div>
                  <div className="form-check form-check-inline mb-0 ms-1">
                    <input
                      type="checkbox"
                      className="form-check-input"
                      id="hideCompletedChk"
                      checked={hideCompletedTasks}
                      onChange={(e) => setHideCompletedTasks(e.target.checked)}
                      style={{ cursor: "pointer" }}
                    />
                    <label
                      className="form-check-label text-secondary small"
                      htmlFor="hideCompletedChk"
                      style={{ fontSize: "11px", cursor: "pointer" }}
                    >
                      Hide Done ({completedTaskTitles.size})
                    </label>
                  </div>
                </div>
              </div>
              <select
                className="form-select form-select-sm bg-dark text-light border-secondary-subtle"
                value={selectedTaskId}
                onChange={(e) => handleTaskSelect(e.target.value)}
                disabled={isBusy || filteredTasks.length === 0}
              >
                {filteredTasks.length === 0 && <option value="">No tasks match filter</option>}
                {filteredTasks.map((t, idx) => {
                  const isDone = Array.from(completedTaskTitles).some(
                    (title) => title.includes(t.task_title.toLowerCase().trim()) || (t.task_id && title.includes(t.task_id.toLowerCase()))
                  );
                  return (
                    <option key={t.task_id || idx} value={t.task_id || t.task_title}>
                      [{isDone ? "✓ COMPLETED" : t.priority ? t.priority.toUpperCase() : "TASK"}] {t.task_title}
                    </option>
                  );
                })}
              </select>
            </div>

            <div className="col-md-2">
              <label className="form-label small text-secondary">Execution Mode</label>
              <select
                className="form-select form-select-sm bg-dark text-light border-secondary-subtle"
                value={executionMode}
                onChange={(e) => setExecutionMode(e.target.value as any)}
                disabled={isBusy}
              >
                <option value="local_only">LOCAL_ONLY (Privacy)</option>
                <option value="hybrid">HYBRID</option>
                <option value="cloud_only">CLOUD_ONLY</option>
              </select>
            </div>

            <div className="col-md-2">
              <label className="form-label small text-secondary">Target Model</label>
              <input
                type="text"
                className="form-control form-control-sm bg-dark text-light border-secondary-subtle df-mono"
                value={modelId}
                onChange={(e) => setModelId(e.target.value)}
                disabled={isBusy}
              />
            </div>

            <div className="col-md-4">
              <label className="form-label small text-secondary">Session Title</label>
              <input
                type="text"
                className="form-control form-control-sm bg-dark text-light border-secondary-subtle"
                value={sessionTitle}
                onChange={(e) => setSessionTitle(e.target.value)}
                disabled={isBusy}
              />
            </div>

            <div className="col-md-6">
              <label className="form-label small text-secondary">Additional Coding Instructions</label>
              <input
                type="text"
                className="form-control form-control-sm bg-dark text-light border-secondary-subtle"
                placeholder="e.g. Ensure strict type signatures, handle edge cases, write idiomatic models..."
                value={userInstructions}
                onChange={(e) => setUserInstructions(e.target.value)}
                disabled={isBusy}
              />
            </div>

            <div className="col-md-2 d-flex flex-column justify-content-end">
              <div className="form-check form-switch mb-1">
                <input
                  type="checkbox"
                  className="form-check-input"
                  id="cloudConsentSwitch"
                  checked={cloudConsent}
                  onChange={(e) => setCloudConsent(e.target.checked)}
                  disabled={isBusy || executionMode === "local_only"}
                />
                <label className="form-check-label small text-secondary" htmlFor="cloudConsentSwitch">
                  Cloud Consent
                </label>
              </div>
              <button
                type="button"
                className="btn btn-outline-primary btn-sm d-flex align-items-center justify-content-center gap-1"
                onClick={handleCreateSession}
                disabled={isBusy}
              >
                <FilePlus className="w-3.5 h-3.5" />
                New Session
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Main Workflow Area */}
      {activeSession ? (
        <div className="row g-3 flex-grow-1">
          {/* Left Column: Planned Manifest & Controls */}
          <div className="col-lg-4 col-md-5 d-flex flex-column gap-3">
            <div className="card bg-dark border-secondary-subtle flex-grow-1">
              <div className="card-header bg-dark border-secondary-subtle py-2 d-flex align-items-center justify-content-between">
                <span className="small fw-semibold text-secondary text-uppercase d-flex align-items-center gap-1">
                  <ListTodo className="w-3.5 h-3.5 text-warning" />
                  Planned File Manifest
                </span>
                <span className="badge bg-secondary-subtle text-light small">
                  {activeSession.files?.length || 0} Files
                </span>
              </div>
              <div className="card-body p-2 d-flex flex-column gap-2 overflow-auto" style={{ minHeight: "220px", maxHeight: "380px" }}>
                {(!activeSession.files || activeSession.files.length === 0) && (
                  <div className="text-center py-4 text-secondary small">
                    No files planned yet. Click "Plan Files" to analyze blueprint and generate manifest.
                  </div>
                )}
                {activeSession.files?.map((f) => {
                  const isSelected = selectedFile?.path === f.path;
                  return (
                    <div
                      key={f.path}
                      className={`p-2 rounded border cursor-pointer ${
                        isSelected
                          ? "border-primary bg-primary-subtle text-light"
                          : "border-secondary-subtle bg-dark text-secondary hover-bg-secondary"
                      }`}
                      onClick={() => setSelectedFile(f)}
                    >
                      <div className="d-flex align-items-center justify-content-between mb-1">
                        <span className="df-mono text-light small text-truncate" title={f.path}>
                          {f.path}
                        </span>
                        <span
                          className={`badge ${
                            f.operation === "create" ? "bg-success-subtle text-success" : "bg-warning-subtle text-warning"
                          } small`}
                        >
                          {f.operation.toUpperCase()}
                        </span>
                      </div>
                      <div className="d-flex align-items-center justify-content-between small text-secondary">
                        <span className="text-uppercase">{f.language}</span>
                        {f.added_lines > 0 || f.removed_lines > 0 ? (
                          <span className="df-mono small">
                            <span className="text-success">+{f.added_lines}</span>{" "}
                            <span className="text-danger">-{f.removed_lines}</span>
                          </span>
                        ) : (
                          <span className="badge bg-secondary text-light small">{f.status}</span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Step Action Buttons */}
              <div className="card-footer bg-dark border-secondary-subtle p-2 d-flex flex-column gap-2">
                <div className="d-flex gap-2">
                  <button
                    type="button"
                    className="btn btn-primary btn-sm flex-grow-1 d-flex align-items-center justify-content-center gap-1.5 py-1.5 fw-semibold"
                    onClick={handlePlanFiles}
                    disabled={isBusy}
                  >
                    <ListTodo className="w-4 h-4" />
                    {isPlanning ? "Planning Manifest..." : "1. Plan Files"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-success btn-sm flex-grow-1 d-flex align-items-center justify-content-center gap-1.5 py-1.5 fw-semibold"
                    onClick={handleGenerateCode}
                    disabled={isBusy || !activeSession.files || activeSession.files.length === 0}
                  >
                    <Play className="w-4 h-4" />
                    {isGenerating ? "Generating..." : "2. Generate Code"}
                  </button>
                </div>
              </div>
            </div>

            {/* Approval & Apply Card */}
            <div className="card bg-dark border-secondary-subtle">
              <div className="card-header bg-dark border-secondary-subtle py-2 d-flex align-items-center justify-content-between">
                <span className="small fw-semibold text-secondary text-uppercase d-flex align-items-center gap-1">
                  <Shield className="w-3.5 h-3.5 text-primary" />
                  User Review & Safety Gate
                </span>
                <span className={`badge ${activeSession.status === "approved" ? "bg-success" : "bg-warning text-dark"} small`}>
                  {activeSession.status}
                </span>
              </div>
              <div className="card-body p-2 d-flex flex-column gap-2">
                <div className="small text-secondary mb-1" style={{ fontSize: "0.75rem" }}>
                  Mandatory Security Rule: Generated code is staged in <code>.devforge/staging</code> and cannot be applied without explicit user approval.
                </div>
                <div className="d-flex gap-2">
                  <button
                    type="button"
                    className="btn btn-outline-success btn-sm flex-grow-1 d-flex align-items-center justify-content-center gap-1 py-1.5 fw-semibold"
                    onClick={() => handleDecision("approved")}
                    disabled={
                      isBusy ||
                      (activeSession.status !== "ready_for_review" && activeSession.status !== "generated")
                    }
                  >
                    <Check className="w-4 h-4" />
                    Approve
                  </button>
                  <button
                    type="button"
                    className="btn btn-outline-danger btn-sm flex-grow-1 d-flex align-items-center justify-content-center gap-1 py-1.5"
                    onClick={() => handleDecision("rejected")}
                    disabled={
                      isBusy ||
                      (activeSession.status !== "ready_for_review" && activeSession.status !== "generated")
                    }
                  >
                    <X className="w-4 h-4" />
                    Reject
                  </button>
                </div>
                <button
                  type="button"
                  className="btn btn-warning btn-sm w-100 d-flex align-items-center justify-content-center gap-1.5 py-2 fw-bold text-dark"
                  onClick={handleApplyChanges}
                  disabled={isBusy || activeSession.status !== "approved"}
                >
                  <Save className="w-4 h-4" />
                  {isApplying ? "Applying to Workspace..." : "Apply Changes to Workspace"}
                </button>
              </div>
            </div>
          </div>

          {/* Right Column: Diff & Code Inspector */}
          <div className="col-lg-8 col-md-7 d-flex flex-column">
            <div className="card bg-dark border-secondary-subtle flex-grow-1 d-flex flex-column">
              <div className="card-header bg-dark border-secondary-subtle py-2 d-flex align-items-center justify-content-between">
                <div className="d-flex align-items-center gap-2">
                  <FileDiff className="w-4 h-4 text-info" />
                  <span className="df-mono text-light fw-semibold small">
                    {selectedFile ? selectedFile.path : "Select a planned file to inspect"}
                  </span>
                  {selectedFile && (
                    <span className="badge bg-secondary-subtle text-secondary small">
                      {selectedFile.operation.toUpperCase()}
                    </span>
                  )}
                  {selectedFile?.is_valid ? (
                    <span className="badge bg-success-subtle text-success small">Syntax Valid</span>
                  ) : selectedFile?.validation_errors?.length ? (
                    <span className="badge bg-danger-subtle text-danger small">Validation Issues</span>
                  ) : null}
                </div>

                <div className="btn-group btn-group-sm">
                  <button
                    type="button"
                    className={`btn ${viewMode === "diff" ? "btn-primary" : "btn-outline-secondary"}`}
                    onClick={() => setViewMode("diff")}
                  >
                    Unified Diff
                  </button>
                  <button
                    type="button"
                    className={`btn ${viewMode === "source" ? "btn-primary" : "btn-outline-secondary"}`}
                    onClick={() => setViewMode("source")}
                  >
                    Full Source
                  </button>
                </div>
              </div>

              <div className="card-body p-0 flex-grow-1 d-flex flex-column overflow-hidden">
                {selectedFile ? (
                  viewMode === "diff" ? (
                    <div
                      className="bg-black text-light p-3 df-mono small flex-grow-1 overflow-auto"
                      style={{ maxHeight: "550px", whiteSpace: "pre-wrap", lineHeight: "1.4" }}
                    >
                      {selectedFile.diff_content ? (
                        selectedFile.diff_content.split("\n").map((line, idx) => {
                          let lineClass = "text-secondary";
                          if (line.startsWith("+") && !line.startsWith("+++")) {
                            lineClass = "text-success bg-success-subtle px-1";
                          } else if (line.startsWith("-") && !line.startsWith("---")) {
                            lineClass = "text-danger bg-danger-subtle px-1";
                          } else if (line.startsWith("@@")) {
                            lineClass = "text-info";
                          }
                          return (
                            <div key={idx} className={lineClass}>
                              {line}
                            </div>
                          );
                        })
                      ) : (
                        <div className="text-secondary p-4 text-center">
                          {selectedFile.generated_content
                            ? "No diff (new file or content unchanged)."
                            : "File planned but not yet generated. Click 'Generate Code' above."}
                        </div>
                      )}
                    </div>
                  ) : (
                    <CodeEditorPanel
                      filename={selectedFile.path}
                      language={selectedFile.language}
                      value={selectedFile.generated_content || selectedFile.original_content || ""}
                      onChange={() => {}}
                      readOnly={true}
                      height="550px"
                    />
                  )
                ) : (
                  <div className="d-flex align-items-center justify-content-center h-100 text-secondary small p-4">
                    Select a planned file from the manifest on the left to preview changes and diffs.
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="card bg-dark border-secondary-subtle p-4 text-center text-secondary">
          <Sparkles className="w-10 h-10 mx-auto mb-2 text-primary opacity-50" />
          <h6 className="text-white">Ready for Code Generation</h6>
          {chosenTask ? (
            <div className="my-3 p-3 rounded bg-dark border border-secondary-subtle text-start mx-auto" style={{ maxWidth: "620px" }}>
              <div className="d-flex align-items-center justify-content-between mb-2">
                <span className="badge bg-secondary-subtle text-light df-mono">{chosenTask.task_id || "TASK"}</span>
                <span
                  className={`badge ${
                    chosenTask.priority === "high"
                      ? "bg-danger"
                      : chosenTask.priority === "medium"
                      ? "bg-warning text-dark"
                      : "bg-info text-dark"
                  }`}
                >
                  {(chosenTask.priority || "Task").toUpperCase()} PRIORITY
                </span>
              </div>
              <div className="fw-semibold text-white mb-1">{chosenTask.task_title}</div>
              <div className="small text-secondary">{chosenTask.description}</div>
            </div>
          ) : (
            <p className="small mb-3">
              Select a completed workflow above or enter custom instructions to start autonomous file generation.
            </p>
          )}
          <button
            type="button"
            className="btn btn-primary btn-sm mx-auto d-flex align-items-center gap-1 mt-1"
            onClick={handleCreateSession}
            disabled={isBusy}
          >
            <FilePlus className="w-4 h-4" />
            {chosenTask ? `Start Code Generation for ${chosenTask.task_title.slice(0, 32)}...` : "Initialize Session"}
          </button>
        </div>
      )}
    </div>
  );
};
