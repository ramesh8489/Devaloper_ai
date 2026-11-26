import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  Bot,
  CheckCircle2,
  Clock,
  ListTodo,
  Play,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  StopCircle,
} from "lucide-react";
import { orchestrationApi } from "../../services/apiClient";
import { useWorkspaceRefs } from "../../context/WorkspaceContext";
import type {
  OrchestrationWorkflow,
  PlanTaskItem,
} from "../../types/api";

interface Props {
  projectId?: string;
  defaultIdea?: string;
  onTasksSaved?: () => void;
}

const STEP_DEFINITIONS = [
  { step: 1, role: "project_manager", title: "Project Manager", desc: "Scope & Feasibility" },
  { step: 2, role: "requirements_analyst", title: "Requirements Analyst", desc: "User Stories & Constraints" },
  { step: 3, role: "system_architect", title: "System Architect", desc: "Topology & Modular Design" },
  { step: 4, role: "frontend_developer", title: "Frontend Developer", desc: "Pages, Components & State" },
  { step: 5, role: "backend_developer", title: "Backend Developer", desc: "REST APIs & Services" },
  { step: 6, role: "database_architect", title: "Database Architect", desc: "Schema, Entities & Indexes" },
  { step: 7, role: "security_analyst", title: "Security Analyst", desc: "OWASP & Threat Assessment" },
  { step: 8, role: "devops_engineer", title: "DevOps Engineer", desc: "Container & Deployment Spec" },
  { step: 9, role: "qa_engineer", title: "QA Engineer", desc: "Test Cases & Acceptance Criteria" },
  { step: 10, role: "code_reviewer", title: "Code Reviewer", desc: "Architecture Review & Sign-Off" },
];

export const MultiAgentOrchestratorView: React.FC<Props> = ({
  projectId,
  defaultIdea = "",
  onTasksSaved,
}) => {
  let workspaceRefs: any = null;
  try {
    workspaceRefs = useWorkspaceRefs();
  } catch {
    // Unit tests fallback
  }

  const [idea, setIdea] = useState(defaultIdea);
  const [workflow, setWorkflow] = useState<OrchestrationWorkflow | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [selectedStep, setSelectedStep] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);
  const [savingTasks, setSavingTasks] = useState(false);
  const [tasksSaved, setTasksSaved] = useState(false);

  const effectiveProjectId =
    projectId ||
    (workflow as any)?.project_id ||
    workspaceRefs?.selectedProjectId ||
    workspaceRefs?.projects?.[0]?.id ||
    "";
  const [executionMode, setExecutionMode] = useState<"local_only" | "hybrid" | "cloud_only">("local_only");
  const [modelId, setModelId] = useState<string>("qwen2.5-coder:1.5b");
  const [cloudConsent, setCloudConsent] = useState<boolean>(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  // Update idea if defaultIdea changes and idea is empty
  useEffect(() => {
    if (defaultIdea && !idea) {
      setIdea(defaultIdea);
    }
  }, [defaultIdea, idea]);

  // Load existing workflow if available
  useEffect(() => {
    orchestrationApi
      .listWorkflows(projectId || undefined)
      .then((list) => {
        if (list && list.length > 0) {
          const wf = list[0];
          setWorkflow(wf);
          if (wf.execution_mode) {
            setExecutionMode(wf.execution_mode.toLowerCase() as any);
          }
          if (wf.model_id) {
            setModelId(wf.model_id);
          }
          if (wf.cloud_consent !== undefined) {
            setCloudConsent(wf.cloud_consent);
          }
          if (wf.status === "running") {
            startListeningToWorkflow(wf.id);
          }
        }
      })
      .catch(() => {
        // No prior workflow
      });
  }, [projectId]);

  // Background status sync to preserve running state across page/tab navigation
  useEffect(() => {
    if (!workflow || workflow.status !== "running") return;
    const timer = setInterval(() => {
      orchestrationApi
        .getWorkflow(workflow.id)
        .then((latest) => {
          if (latest) {
            setWorkflow((prev) => (prev ? { ...prev, ...latest } : latest));
            if (latest.status !== "running") {
              setIsRunning(false);
            }
          }
        })
        .catch(() => {});
    }, 4000);
    return () => clearInterval(timer);
  }, [workflow?.id, workflow?.status]);

  const startListeningToWorkflow = async (workflowId: string) => {
    setIsRunning(true);
    setErrorMessage(null);
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      await orchestrationApi.streamWorkflow(
        workflowId,
        (event) => {
          if (event.type === "step_start") {
            setWorkflow((prev) => {
              if (!prev) return prev;
              const updated = { ...prev, current_step: event.step_number, status: "running" as const };
              const executions = [...prev.agent_executions];
              const idx = executions.findIndex((e) => e.step_number === event.step_number);
              if (idx >= 0) {
                executions[idx] = { ...executions[idx], status: "running" };
              }
              return { ...updated, agent_executions: executions };
            });
          } else if (event.type === "step_complete") {
            setWorkflow((prev) => {
              if (!prev) return prev;
              const executions = [...prev.agent_executions];
              const idx = executions.findIndex((e) => e.step_number === event.step_number);
              if (idx >= 0) {
                executions[idx] = {
                  ...executions[idx],
                  status: "completed",
                  duration_seconds: event.duration_seconds,
                  output_data: event.output_data,
                };
              }
              return { ...prev, agent_executions: executions };
            });
          } else if (event.type === "workflow_complete") {
            setWorkflow((prev) =>
              prev
                ? {
                    ...prev,
                    status: "completed",
                    consolidated_result: event.consolidated_result,
                  }
                : null
            );
            setIsRunning(false);
            setSuccessNotice("All 10 specialist agents completed successfully! Consolidated plan ready.");
          } else if (event.type === "step_failed" || event.type === "workflow_failed") {
            setErrorMessage(event.error || "An agent step failed.");
            setIsRunning(false);
          } else if (event.type === "workflow_cancelled") {
            setWorkflow((prev) => (prev ? { ...prev, status: "cancelled" } : null));
            setIsRunning(false);
          }
        },
        controller.signal
      );
    } catch (err: unknown) {
      if ((err as Error).name !== "AbortError") {
        setErrorMessage(err instanceof Error ? err.message : "Workflow stream error.");
      }
    } finally {
      setIsRunning(false);
    }
  };

  const handleStartWorkflow = async () => {
    if (isRunning) return; // Prevent duplicate execution
    if (!idea.trim()) {
      setErrorMessage("Please enter a software project idea before starting orchestration.");
      return;
    }
    if (executionMode === "cloud_only" && !cloudConsent) {
      setErrorMessage(
        "Cloud consent is required for CLOUD_ONLY execution mode. Please check the consent box or switch to LOCAL_ONLY."
      );
      return;
    }
    setErrorMessage(null);
    setSuccessNotice(null);
    setIsRunning(true);
    setTasksSaved(false);

    try {
      const created = await orchestrationApi.createWorkflow({
        project_idea: idea,
        title: idea.slice(0, 40) + "...",
        project_id: projectId,
        execution_mode: executionMode,
        model_id: modelId,
        cloud_consent: cloudConsent,
      });
      setWorkflow(created);
      await startListeningToWorkflow(created.id);
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to initialize workflow.");
      setIsRunning(false);
    }
  };

  const handleCancelWorkflow = async () => {
    if (!workflow) return;
    try {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      const updated = await orchestrationApi.cancelWorkflow(workflow.id);
      setWorkflow(updated);
      setIsRunning(false);
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to cancel workflow.");
    }
  };

  const handleSaveTasks = async () => {
    const targetProjId = effectiveProjectId;
    if (!workflow || !targetProjId || savingTasks || tasksSaved) return; // Prevent duplicate task saving
    setSavingTasks(true);
    setErrorMessage(null);
    try {
      const tasks = await orchestrationApi.saveTasks(workflow.id, targetProjId);
      setSuccessNotice(`Successfully persisted ${tasks.length} development tasks to this project!`);
      setTasksSaved(true);
      if (onTasksSaved) {
        onTasksSaved();
      }
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to save tasks.");
    } finally {
      setSavingTasks(false);
    }
  };

  const selectedExecution = workflow?.agent_executions?.find((e) => e.step_number === selectedStep);
  const consolidated = workflow?.consolidated_result as any;
  const developmentTasks: PlanTaskItem[] = consolidated?.ordered_development_tasks || [];

  const activeMode = (workflow?.execution_mode || executionMode).toLowerCase();
  const activeModel = workflow?.model_id || modelId;

  return (
    <div className="d-flex flex-column gap-3">
      {/* Header and Mode Strip */}
      <div className="d-flex align-items-center justify-content-between p-2 rounded bg-dark border border-secondary-subtle">
        <div className="d-flex align-items-center gap-2">
          <Bot size={18} className="text-info" />
          <span className="fw-bold text-white small">Autonomous Multi-Agent Orchestrator</span>
          <span className="badge df-badge-phase">10 SPECIALIST AGENTS</span>
        </div>
        <div className="d-flex align-items-center gap-2">
          {activeMode === "local_only" ? (
            <span className="badge text-bg-success d-flex align-items-center gap-1" data-testid="mode-badge">
              <ShieldCheck size={12} /> LOCAL_ONLY (₹0)
            </span>
          ) : activeMode === "hybrid" ? (
            <span className="badge text-bg-primary d-flex align-items-center gap-1" data-testid="mode-badge">
              <ShieldCheck size={12} /> HYBRID
            </span>
          ) : (
            <span className="badge text-bg-warning d-flex align-items-center gap-1" data-testid="mode-badge">
              <ShieldAlert size={12} /> CLOUD_ONLY
            </span>
          )}
          <span className="badge text-bg-secondary df-mono" data-testid="model-badge">
            {activeModel}
          </span>
          {workflow && (
            <span
              className={`badge ${
                workflow.status === "completed"
                  ? "text-bg-success"
                  : workflow.status === "running"
                  ? "text-bg-warning"
                  : workflow.status === "failed"
                  ? "text-bg-danger"
                  : workflow.status === "cancelled"
                  ? "text-bg-secondary"
                  : "text-bg-dark"
              } text-uppercase`}
            >
              {workflow.status}
            </span>
          )}
        </div>
      </div>

      {errorMessage && (
        <div className="alert alert-danger py-2 small d-flex align-items-center gap-2 mb-0" data-testid="error-alert">
          <ShieldAlert size={16} />
          <span>{errorMessage}</span>
        </div>
      )}

      {successNotice && (
        <div className="alert alert-success py-2 small d-flex align-items-center gap-2 mb-0">
          <CheckCircle2 size={16} />
          <span>{successNotice}</span>
        </div>
      )}

      {/* Idea Input Card */}
      <div className="p-3 rounded bg-dark border border-secondary-subtle">
        {/* Execution Mode & Model Configuration */}
        <div className="row g-2 mb-2">
          <div className="col-12 col-md-5">
            <label className="form-label text-secondary small mb-1">Execution Mode</label>
            <select
              className="form-select form-select-sm bg-black text-light border-secondary-subtle"
              value={executionMode}
              onChange={(e) => setExecutionMode(e.target.value as any)}
              disabled={isRunning}
              data-testid="execution-mode-select"
            >
              <option value="local_only">LOCAL_ONLY (Local Ollama, ₹0, Zero Leakage)</option>
              <option value="hybrid">HYBRID (Local Context + Optional Cloud)</option>
              <option value="cloud_only">CLOUD_ONLY (External Cloud LLM)</option>
            </select>
          </div>
          <div className="col-12 col-md-4">
            <label className="form-label text-secondary small mb-1">Model ID</label>
            <input
              type="text"
              className="form-control form-control-sm bg-black text-light border-secondary-subtle df-mono"
              value={modelId}
              onChange={(e) => setModelId(e.target.value)}
              placeholder="qwen2.5-coder:1.5b"
              disabled={isRunning}
              data-testid="model-id-input"
            />
          </div>
          {executionMode !== "local_only" && (
            <div className="col-12 col-md-3 d-flex align-items-end">
              <div className="form-check form-switch mb-1">
                <input
                  className="form-check-input"
                  type="checkbox"
                  id="cloudConsentSwitch"
                  checked={cloudConsent}
                  onChange={(e) => setCloudConsent(e.target.checked)}
                  disabled={isRunning}
                  data-testid="cloud-consent-checkbox"
                />
                <label className="form-check-label text-warning small" htmlFor="cloudConsentSwitch">
                  Grant Cloud Consent
                </label>
              </div>
            </div>
          )}
        </div>

        <label htmlFor="orchestrator-idea-input" className="form-label text-secondary small fw-semibold mb-1">
          Project Specification / Natural Language Idea:
        </label>
        <textarea
          id="orchestrator-idea-input"
          className="form-control form-control-sm bg-black border-secondary-subtle text-light df-mono mb-2"
          rows={3}
          value={idea}
          onChange={(e) => setIdea(e.target.value)}
          placeholder="e.g. Build an autonomous real-time developer metrics dashboard with WebSocket notifications and JWT auth..."
          disabled={isRunning}
        />
        <div className="d-flex align-items-center justify-content-between">
          <div className="text-secondary small">
            {isRunning ? (
              <span className="text-warning d-flex align-items-center gap-1">
                <Activity size={14} className="spin" /> Coordinating multi-agent sequential pipeline on local CPU...
              </span>
            ) : workflow ? (
              <span>Workflow Status: <strong className="text-white text-uppercase">{workflow.status}</strong></span>
            ) : (
              <span>Ready to coordinate 10 specialized agents</span>
            )}
          </div>
          <div className="d-flex gap-2">
            {isRunning ? (
              <button
                type="button"
                className="btn btn-sm btn-outline-danger d-flex align-items-center gap-1"
                onClick={handleCancelWorkflow}
                data-testid="cancel-orchestration-btn"
              >
                <StopCircle size={14} /> Cancel
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-sm btn-primary d-flex align-items-center gap-1"
                disabled={isRunning}
                onClick={handleStartWorkflow}
                data-testid="start-orchestration-btn"
              >
                <Play size={14} /> {workflow ? "Re-Run Orchestration" : "Start Orchestration"}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* 10-Step Sequential Agent Pipeline */}
      <div className="p-3 rounded bg-dark border border-secondary-subtle">
        <div className="d-flex align-items-center justify-content-between mb-2 pb-1 border-bottom border-secondary-subtle">
          <span className="fw-semibold text-white small">Agent Execution Pipeline (Sequential Hardware Safe)</span>
          <span className="text-secondary small">Click any agent to inspect outputs</span>
        </div>

        <div className="row g-2">
          {STEP_DEFINITIONS.map((def) => {
            const exec = workflow?.agent_executions?.find((e) => e.step_number === def.step);
            const status = exec?.status || "pending";
            const isSelected = selectedStep === def.step;

            let borderClass = "border-secondary-subtle bg-black";
            let badgeBg = "text-bg-secondary";

            if (status === "running") {
              borderClass = "border-warning bg-warning bg-opacity-10";
              badgeBg = "text-bg-warning";
            } else if (status === "completed") {
              borderClass = "border-success bg-success bg-opacity-10";
              badgeBg = "text-bg-success";
            } else if (status === "failed") {
              borderClass = "border-danger bg-danger bg-opacity-10";
              badgeBg = "text-bg-danger";
            } else if (status === "skipped") {
              borderClass = "border-secondary bg-black opacity-50";
              badgeBg = "text-bg-dark";
            }

            return (
              <div key={def.step} className="col-12 col-md-6 col-lg-4 col-xl-3">
                <div
                  className={`p-2 rounded border cursor-pointer h-100 ${borderClass} ${isSelected ? "ring-2 ring-primary" : ""}`}
                  style={{ cursor: "pointer", transition: "all 0.15s ease" }}
                  onClick={() => setSelectedStep(def.step)}
                >
                  <div className="d-flex align-items-center justify-content-between mb-1">
                    <span className="fw-bold text-white small d-flex align-items-center gap-1">
                      <span className="df-mono text-secondary">#{def.step}</span> {def.title}
                    </span>
                    <span className={`badge ${badgeBg} small text-uppercase`}>{status}</span>
                  </div>
                  <div className="text-secondary small text-truncate" style={{ fontSize: "0.75rem" }}>
                    {def.desc}
                  </div>
                  {exec && exec.duration_seconds > 0 && (
                    <div className="text-secondary df-mono mt-1" style={{ fontSize: "0.7rem" }}>
                      <Clock size={10} className="me-1" />
                      {exec.duration_seconds}s {exec.retry_count > 0 && `(retried ${exec.retry_count}x)`}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Selected Agent Output Inspector */}
      {selectedStep && (
        <div className="p-3 rounded bg-dark border border-secondary-subtle">
          <div className="d-flex align-items-center justify-content-between mb-2">
            <span className="fw-semibold text-white small">
              Step {selectedStep}: {STEP_DEFINITIONS[selectedStep - 1]?.title} Output Inspector
            </span>
            <button
              type="button"
              className="btn btn-sm btn-link text-secondary p-0"
              onClick={() => setSelectedStep(null)}
            >
              Close
            </button>
          </div>
          {selectedExecution && selectedExecution.status === "completed" ? (
            <pre
              className="p-2 rounded bg-black text-info df-mono small mb-0 overflow-auto"
              style={{ maxHeight: 250 }}
            >
              {JSON.stringify(selectedExecution.output_data, null, 2)}
            </pre>
          ) : selectedExecution && selectedExecution.status === "failed" ? (
            <div className="alert alert-danger py-2 small mb-0">
              <strong>Error Details:</strong> {selectedExecution.error_details || "Step failed"}
            </div>
          ) : (
            <div className="text-secondary small p-2 bg-black rounded">
              Agent execution pending or not yet started.
            </div>
          )}
        </div>
      )}

      {/* Consolidated Blueprint & Ordered Tasks */}
      {workflow && workflow.status === "completed" && (
        <div className="p-3 rounded bg-dark border border-success border-opacity-50">
          <div className="d-flex align-items-center justify-content-between mb-2 pb-1 border-bottom border-secondary-subtle">
            <div className="d-flex align-items-center gap-2">
              <CheckCircle2 size={18} className="text-success" />
              <span className="fw-bold text-white small">Consolidated Engineering Blueprint & Ordered Tasks</span>
            </div>
            <div className="d-flex align-items-center gap-2">
              <button
                type="button"
                className={`btn btn-sm ${tasksSaved ? "btn-secondary" : "btn-success"} d-flex align-items-center gap-1`}
                disabled={savingTasks || tasksSaved || developmentTasks.length === 0}
                onClick={handleSaveTasks}
                data-testid="save-tasks-btn"
              >
                <ListTodo size={14} /> {savingTasks ? "Persisting..." : tasksSaved ? "Tasks Saved (Idempotent)" : "Save as Project Tasks"}
              </button>
              <button
                type="button"
                className="btn btn-sm btn-primary d-flex align-items-center gap-1"
                onClick={() => {
                  window.location.href = effectiveProjectId ? `/workspace/${effectiveProjectId}?tab=codegen` : `/workspace?tab=codegen`;
                }}
                data-testid="generate-code-nav-btn"
              >
                <Sparkles size={14} className="text-warning" /> Generate Code in Workspace
              </button>
            </div>
          </div>

          {consolidated?.executive_summary && (
            <div className="p-2 rounded bg-black mb-3">
              <div className="text-secondary small fw-semibold mb-1">Executive Summary:</div>
              <p className="text-light small mb-0">{consolidated.executive_summary}</p>
            </div>
          )}

          {consolidated?.architectural_synthesis && (
            <div className="p-2 rounded bg-black mb-3">
              <div className="text-secondary small fw-semibold mb-1">Architectural Synthesis:</div>
              <pre className="text-info df-mono small mb-0 whitespace-pre-wrap">
                {consolidated.architectural_synthesis}
              </pre>
            </div>
          )}

          <div className="d-flex align-items-center justify-content-between text-secondary small fw-semibold mb-2">
            <span>Ordered Development Tasks ({developmentTasks.length} tasks ready):</span>
            <span className="text-info" style={{ fontSize: "0.8rem" }}>
              💡 Click "Generate Code" on any task to start coding
            </span>
          </div>

          <div className="d-flex flex-column gap-2" style={{ maxHeight: 340, overflowY: "auto" }}>
            {developmentTasks.map((task) => (
              <div
                key={task.task_id}
                className="p-2.5 rounded bg-black border border-secondary-subtle small transition-all"
                style={{ cursor: "pointer" }}
                onClick={() => {
                  window.location.href = effectiveProjectId
                    ? `/workspace/${effectiveProjectId}?tab=codegen&task=${task.task_id}`
                    : `/workspace?tab=codegen&task=${task.task_id}`;
                }}
              >
                <div className="d-flex align-items-center justify-content-between mb-1">
                  <div className="fw-bold text-white d-flex align-items-center gap-2">
                    <span className="badge text-bg-primary df-mono">{task.task_id}</span>
                    <span>{task.task_title}</span>
                  </div>
                  <div className="d-flex align-items-center gap-1.5">
                    <span
                      className={`badge text-uppercase ${
                        (task.priority || "").toLowerCase() === "high"
                          ? "bg-danger text-white"
                          : (task.priority || "").toLowerCase() === "medium"
                          ? "bg-warning text-dark"
                          : "bg-info text-dark"
                      }`}
                    >
                      {task.priority}
                    </span>
                    <span className="badge text-bg-secondary text-uppercase">{task.complexity}</span>
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-primary py-0 px-2 ms-1 d-flex align-items-center gap-1"
                      style={{ fontSize: "11px", height: "22px" }}
                      onClick={(e) => {
                        e.stopPropagation();
                        window.location.href = effectiveProjectId
                          ? `/workspace/${effectiveProjectId}?tab=codegen&task=${task.task_id}`
                          : `/workspace?tab=codegen&task=${task.task_id}`;
                      }}
                    >
                      <Sparkles size={11} className="text-warning" /> Generate Code
                    </button>
                  </div>
                </div>
                <div className="text-secondary mb-1">{task.description}</div>
                {task.dependencies && task.dependencies.length > 0 && (
                  <div className="text-info df-mono" style={{ fontSize: "0.75rem" }}>
                    Dependencies: {task.dependencies.join(", ")}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
