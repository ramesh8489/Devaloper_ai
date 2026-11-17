import type {
  AIExecutionMode,
  AIModel,
  AIProvider,
  Agent,
  AgentTask,
  ApprovalRequest,
  CodeGenerationSession,
  ContextPreviewResult,
  Conversation,
  ConversationMessage,
  CreateCodeGenSessionRequest,
  CreateExecutionRequest,
  DashboardSummary,
  DevelopmentPlanDoc,
  DockerDaemonStatus,
  Execution,
  ExecutionDetail,
  FileChangeApproval,
  FileDiffSummary,
  OrchestrationWorkflow,
  Project,
  ProjectArchitectureDoc,
  ProjectFile,
  ProjectRequirementsDoc,
  RuntimeSpec,
  User,
  WorkspaceDetail,
  TestFrameworkInfo,
  TestDiscoverySession,
  TestPlan,
  TestRun,
  TestCaseResult,
  DebuggingSession,
  FailureAnalysis,
  RepairProposal,
  AppDetection,
  PreviewSession,
  BrowserSession,
  BrowserTask,
  BrowserScreenshot,
  BrowserConsoleLog,
  GitRepoStatus,
  GitCommitInfo,
  GitDiffEntry,
  GitCheckpoint,
  GitOperation,
  RollbackPreview,
  RollbackResult,
  CreateCheckpointRequest,
  RollbackApplyRequest,
  ApplyRemediationRequest,
  CodeQualityReport,
  DependencyAudit,
  ProposeRemediationRequest,
  RejectRemediationRequest,
  RemediationProposal,
  ScannerAvailability,
  SecurityFinding,
  SecurityScan,
  SecurityScanLog,
  StartScanRequest,
  UpdateFindingStatusRequest,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api";

const ACCESS_KEY = "devforge_access_token";
const REFRESH_KEY = "devforge_refresh_token";

export const tokenStorage = {
  getAccess: () => localStorage.getItem(ACCESS_KEY),
  getRefresh: () => localStorage.getItem(REFRESH_KEY),
  setTokens: (access: string, refresh: string) => {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear: () => {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export class ApiError extends Error {
  status: number;
  details: unknown;

  constructor(message: string, status: number, details?: unknown) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

async function request<T>(path: string, options: RequestInit = {}, retryAuth = true): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const access = tokenStorage.getAccess();
  if (access) {
    headers.set("Authorization", `Bearer ${access}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (res.status === 401 && retryAuth && tokenStorage.getRefresh()) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      return request<T>(path, options, false);
    }
  }

  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    const msg =
      payload?.error?.message ||
      payload?.detail ||
      `Request failed with status ${res.status}`;
    throw new ApiError(msg, res.status, payload?.error?.details ?? payload);
  }

  return (payload?.data !== undefined ? payload.data : payload) as T;
}

async function tryRefreshToken(): Promise<boolean> {
  const refresh = tokenStorage.getRefresh();
  if (!refresh) return false;
  try {
    const res = await fetch(`${API_BASE}/auth/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
    });
    if (!res.ok) {
      tokenStorage.clear();
      return false;
    }
    const data = await res.json();
    if (data?.access) {
      tokenStorage.setTokens(data.access, data.refresh ?? refresh);
      return true;
    }
    return false;
  } catch {
    return false;
  }
}

export const authApi = {
  register: (body: { username: string; email: string; password: string; display_name?: string }) =>
    request<{ user: User; tokens: { access: string; refresh: string } }>("/auth/register/", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  login: (body: { username: string; password: string }) =>
    request<{ user: User; tokens: { access: string; refresh: string } }>("/auth/login/", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  logout: (refresh: string | null) =>
    request<null>("/auth/logout/", {
      method: "POST",
      body: JSON.stringify({ refresh }),
    }),
  me: () => request<User>("/auth/me/"),
  updateProfile: (body: Record<string, unknown>) =>
    request<User>("/auth/me/", { method: "PATCH", body: JSON.stringify(body) }),
};

export const projectsApi = {
  dashboard: () => request<DashboardSummary>("/projects/dashboard/summary/"),
  list: async (params?: { status?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    const res = await request<{ results: Project[]; count: number } | Project[]>(`/projects/${suffix}`);
    return Array.isArray(res) ? res : res.results;
  },
  get: (id: string) => request<Project>(`/projects/${id}/`),
  create: (body: Record<string, unknown>) =>
    request<Project>("/projects/", { method: "POST", body: JSON.stringify(body) }),
  update: (id: string, body: Record<string, unknown>) =>
    request<Project>(`/projects/${id}/`, { method: "PATCH", body: JSON.stringify(body) }),
  remove: (id: string) => request<null>(`/projects/${id}/`, { method: "DELETE" }),
};

export const aiApi = {
  // Provider settings & Execution Mode
  listProviders: async () => {
    const res = await request<{ results: AIProvider[] } | AIProvider[]>("/ai/providers/");
    return Array.isArray(res) ? res : res.results;
  },
  createProvider: (body: Record<string, unknown>) =>
    request<AIProvider>("/ai/providers/", { method: "POST", body: JSON.stringify(body) }),
  deleteProvider: (id: string) =>
    request<null>(`/ai/providers/${id}/`, { method: "DELETE" }),
  checkHealth: (id: string) =>
    request<{
      provider_id: string;
      healthy: boolean;
      status: string;
      detail: string;
      latency_ms: number | null;
      models_detected: number;
      discovered_models: string[];
    }>(`/ai/providers/${id}/health/`, { method: "POST" }),
  listModels: () => request<AIModel[]>("/ai/models/"),
  getExecutionMode: () => request<{ ai_execution_mode: AIExecutionMode }>("/ai/execution-mode/"),
  updateExecutionMode: (mode: AIExecutionMode) =>
    request<{ ai_execution_mode: AIExecutionMode }>("/ai/execution-mode/", {
      method: "PATCH",
      body: JSON.stringify({ ai_execution_mode: mode }),
    }),

  // Agent Registry
  listAgents: () => request<Agent[]>("/agents/"),
  listAgentTasks: (projectId?: string) =>
    request<AgentTask[]>(projectId ? `/agents/tasks/?project_id=${projectId}` : "/agents/tasks/"),

  // Conversation Management
  listConversations: (projectId?: string) =>
    request<Conversation[]>(projectId ? `/ai/conversations/?project_id=${projectId}` : "/ai/conversations/"),
  createConversation: (body: { project_id?: string; title?: string; execution_mode?: string }) =>
    request<Conversation>("/ai/conversations/", { method: "POST", body: JSON.stringify(body) }),
  getConversation: (id: string) => request<Conversation>(`/ai/conversations/${id}/`),
  renameConversation: (id: string, title: string) =>
    request<Conversation>(`/ai/conversations/${id}/`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }),
  deleteConversation: (id: string) =>
    request<null>(`/ai/conversations/${id}/`, { method: "DELETE" }),
  listMessages: (conversationId: string) =>
    request<ConversationMessage[]>(`/ai/conversations/${conversationId}/messages/`),

  // Non-streaming chat
  sendMessage: (
    conversationId: string,
    body: {
      message: string;
      provider_id?: string;
      model_id?: string;
      project_id?: string;
      include_project_context?: boolean;
      selected_file_paths?: string[];
      cloud_consent?: boolean;
    }
  ) =>
    request<ConversationMessage>(`/ai/conversations/${conversationId}/messages/`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Streaming AI Chat via Server-Sent Events (SSE)
  streamChat: async (
    conversationId: string,
    body: {
      message: string;
      provider_id?: string;
      model_id?: string;
      project_id?: string;
      include_project_context?: boolean;
      selected_file_paths?: string[];
      cloud_consent?: boolean;
    },
    callbacks: {
      onToken: (delta: string) => void;
      onDone: (messageId: string, modelUsed: string) => void;
      onError: (err: string) => void;
    },
    signal?: AbortSignal
  ) => {
    const access = tokenStorage.getAccess();
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };
    if (access) headers["Authorization"] = `Bearer ${access}`;

    try {
      const response = await fetch(`${API_BASE}/ai/conversations/${conversationId}/stream/`, {
        method: "POST",
        headers,
        body: JSON.stringify({ ...body, stream: true }),
        signal,
      });

      if (!response.ok) {
        const errorJson = await response.json().catch(() => null);
        throw new Error(errorJson?.error?.message || `Streaming request failed with HTTP ${response.status}`);
      }

      if (!response.body) throw new Error("No response body received from server.");

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed.startsWith("data:")) continue;
          const jsonStr = trimmed.slice(5).trim();
          try {
            const data = JSON.parse(jsonStr);
            if (data.type === "token") {
              callbacks.onToken(data.delta);
            } else if (data.type === "done") {
              callbacks.onDone(data.message_id, data.model_used);
            } else if (data.type === "error") {
              callbacks.onError(data.error);
            }
          } catch {
            // ignore non-json SSE heartbeats
          }
        }
      }
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === "AbortError") {
        callbacks.onError("Generation stopped by user.");
      } else {
        callbacks.onError(err instanceof Error ? err.message : "Streaming connection failure.");
      }
    }
  },

  // Project Context Preview
  previewContext: (body: {
    project_id: string;
    selected_file_paths?: string[];
    include_context?: boolean;
  }) =>
    request<ContextPreviewResult>("/ai/context/preview/", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // AI Intelligence Tools
  analyzeRequirements: (body: {
    idea: string;
    project_id?: string;
    provider_id?: string;
    model_id?: string;
    include_project_context?: boolean;
    cloud_consent?: boolean;
  }) =>
    request<ProjectRequirementsDoc>("/ai/intelligence/requirements/", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  generateArchitecture: (body: {
    requirements: Record<string, unknown>;
    project_id?: string;
    provider_id?: string;
    model_id?: string;
    include_project_context?: boolean;
    cloud_consent?: boolean;
  }) =>
    request<ProjectArchitectureDoc>("/ai/intelligence/architecture/", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  generateDevelopmentPlan: (body: {
    requirements_or_architecture: Record<string, unknown>;
    project_id?: string;
    provider_id?: string;
    model_id?: string;
    save_as_tasks?: boolean;
    include_project_context?: boolean;
    cloud_consent?: boolean;
  }) =>
    request<DevelopmentPlanDoc>("/ai/intelligence/plan/", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

export const workspaceApi = {
  getWorkspace: (projectId: string) => request<WorkspaceDetail>(`/workspace/${projectId}/`),
  listFiles: (projectId: string) => request<ProjectFile[]>(`/workspace/${projectId}/files/`),
  saveFile: (projectId: string, body: { path: string; content: string; language?: string }) =>
    request<ProjectFile>(`/workspace/${projectId}/files/`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listExecutions: () => request<Execution[]>("/executions/"),
};

export const orchestrationApi = {
  listWorkflows: (projectId?: string) =>
    request<OrchestrationWorkflow[]>(
      projectId ? `/orchestration/workflows/?project_id=${projectId}` : "/orchestration/workflows/"
    ),
  createWorkflow: (body: {
    project_idea: string;
    title?: string;
    project_id?: string;
    execution_mode?: string;
    model_id?: string;
    cloud_consent?: boolean;
  }) =>
    request<OrchestrationWorkflow>("/orchestration/workflows/", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getWorkflow: (id: string) => request<OrchestrationWorkflow>(`/orchestration/workflows/${id}/`),
  cancelWorkflow: (id: string) =>
    request<OrchestrationWorkflow>(`/orchestration/workflows/${id}/cancel/`, { method: "POST" }),
  saveTasks: (id: string, projectId: string) =>
    request<AgentTask[]>(`/orchestration/workflows/${id}/save-tasks/`, {
      method: "POST",
      body: JSON.stringify({ project_id: projectId }),
    }),
  streamWorkflow: async (
    workflowId: string,
    onEvent: (event: any) => void,
    signal?: AbortSignal
  ): Promise<void> => {
    const access = tokenStorage.getAccess();
    const headers = new Headers();
    if (access) headers.set("Authorization", `Bearer ${access}`);

    const res = await fetch(`${API_BASE}/orchestration/workflows/${workflowId}/stream/`, {
      method: "GET",
      headers,
      signal,
    });

    if (!res.ok) {
      if (res.status === 409) {
        throw new Error("Workflow is currently running in another process.");
      }
      const errJson = await res.json().catch(() => null);
      throw new Error(errJson?.error || `Failed to stream orchestration workflow: ${res.statusText}`);
    }

    const reader = res.body?.getReader();
    if (!reader) return;
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";

      for (const line of lines) {
        const trimmed = line.trim();
        if (trimmed.startsWith("data: ")) {
          try {
            const data = JSON.parse(trimmed.slice(6));
            onEvent(data);
          } catch {
            // Ignore partial/non-JSON chunks
          }
        }
      }
    }
  },
};

export const codegenApi = {
  listSessions: (projectId?: string) =>
    request<CodeGenerationSession[]>(`/codegen/sessions/${projectId ? `?project_id=${projectId}` : ""}`),

  createSession: (data: CreateCodeGenSessionRequest) =>
    request<CodeGenerationSession>("/codegen/sessions/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getSession: (sessionId: string) =>
    request<CodeGenerationSession>(`/codegen/sessions/${sessionId}/`),

  planManifest: (sessionId: string) =>
    request<CodeGenerationSession>(`/codegen/sessions/${sessionId}/plan/`, {
      method: "POST",
    }),

  generateFiles: (sessionId: string) =>
    request<CodeGenerationSession>(`/codegen/sessions/${sessionId}/generate/`, {
      method: "POST",
    }),

  getDiffs: (sessionId: string) =>
    request<{ session_id: string; status: string; diffs: FileDiffSummary[] }>(`/codegen/sessions/${sessionId}/diff/`),

  approveSession: (sessionId: string, data: ApprovalRequest) =>
    request<FileChangeApproval>(`/codegen/sessions/${sessionId}/approve/`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  applyChanges: (sessionId: string) =>
    request<{ session_id: string; status: string; applied_files: string[]; failed_files: string[] }>(
      `/codegen/sessions/${sessionId}/apply/`,
      {
        method: "POST",
      }
    ),

  discardSession: (sessionId: string) =>
    request<{ id: string; status: string }>(`/codegen/sessions/${sessionId}/`, {
      method: "DELETE",
    }),
};

export const executionApi = {
  getDockerStatus: (refresh = false) =>
    request<DockerDaemonStatus>(`/executions/docker/status/?refresh=${refresh}`),

  getRuntimes: () =>
    request<RuntimeSpec[]>("/executions/runtimes/"),

  getExecutions: (projectId?: string) =>
    request<ExecutionDetail[]>(`/executions/${projectId ? `?project_id=${projectId}` : ""}`),

  getExecution: (executionId: string) =>
    request<ExecutionDetail>(`/executions/${executionId}/`),

  createExecution: (data: CreateExecutionRequest) =>
    request<ExecutionDetail>("/executions/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  cancelExecution: (executionId: string) =>
    request<ExecutionDetail>(`/executions/${executionId}/cancel/`, {
      method: "POST",
    }),

  cleanupContainers: () =>
    request<{ cleaned_containers: number }>("/executions/cleanup/", {
      method: "POST",
    }),
};

export const testingApi = {
  getFrameworks: () =>
    request<TestFrameworkInfo[]>("/testing/frameworks/"),

  discoverTests: (projectId: string) =>
    request<TestDiscoverySession>("/testing/discovery/", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId }),
    }),

  getPlans: (projectId: string) =>
    request<TestPlan[]>(`/testing/plans/?project_id=${projectId}`),

  generatePlan: (projectId: string, discoverySessionId?: string) =>
    request<TestPlan>("/testing/plans/", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId, discovery_session_id: discoverySessionId }),
    }),

  getPlan: (planId: string) =>
    request<TestPlan>(`/testing/plans/${planId}/`),

  getRuns: (projectId: string) =>
    request<TestRun[]>(`/testing/runs/?project_id=${projectId}`),

  runTests: (data: {
    project_id: string;
    plan_id?: string;
    framework?: string;
    selected_test_files?: string[];
    custom_args?: string[];
    timeout_seconds?: number;
  }) =>
    request<TestRun>("/testing/runs/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getRun: (runId: string) =>
    request<TestRun>(`/testing/runs/${runId}/`),

  getRunResults: (runId: string) =>
    request<TestCaseResult[]>(`/testing/runs/${runId}/results/`),

  cancelRun: (runId: string) =>
    request<TestRun>(`/testing/runs/${runId}/cancel/`, {
      method: "POST",
    }),
};

export const debugApi = {
  getSessions: (projectId: string) =>
    request<DebuggingSession[]>(`/debug/sessions/?project_id=${projectId}`),

  createSession: (data: { project_id: string; test_run_id: string; max_attempts?: number }) =>
    request<DebuggingSession>("/debug/sessions/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getSession: (sessionId: string) =>
    request<DebuggingSession>(`/debug/sessions/${sessionId}/`),

  cancelSession: (sessionId: string) =>
    request<DebuggingSession>(`/debug/sessions/${sessionId}/cancel/`, {
      method: "POST",
    }),

  analyzeFailure: (sessionId: string, testCaseId: string, modelId?: string) =>
    request<FailureAnalysis>(`/debug/sessions/${sessionId}/analyze/`, {
      method: "POST",
      body: JSON.stringify({ test_case_id: testCaseId, model_id: modelId }),
    }),

  createRepairProposal: (sessionId: string, failureAnalysisId: string, modelId?: string) =>
    request<RepairProposal>(`/debug/sessions/${sessionId}/repair-proposals/`, {
      method: "POST",
      body: JSON.stringify({ failure_analysis_id: failureAnalysisId, model_id: modelId }),
    }),

  getRepairDiff: (repairId: string) =>
    request<{
      proposal_id: string;
      status: string;
      diffs: Array<{
        path: string;
        operation: string;
        unified_diff: string;
        lines_added: number;
        lines_removed: number;
      }>;
      approved_hashes: Record<string, string>;
      decision_notes: string;
    }>(`/debug/repairs/${repairId}/diff/`),

  approveRepair: (repairId: string, decisionNotes?: string) =>
    request<{ proposal: RepairProposal; re_run: TestRun }>(`/debug/repairs/${repairId}/approve/`, {
      method: "POST",
      body: JSON.stringify({ decision_notes: decisionNotes }),
    }),

  rejectRepair: (repairId: string, decisionNotes?: string) =>
    request<RepairProposal>(`/debug/repairs/${repairId}/reject/`, {
      method: "POST",
      body: JSON.stringify({ decision_notes: decisionNotes }),
    }),
};




export const previewApi = {
  detect: (projectId: string) =>
    request<AppDetection>("/preview/detect/", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId }),
    }),

  launch: (data: {
    project_id: string;
    entry_file?: string;
    command?: string[];
    port?: number;
    timeout_seconds?: number;
  }) =>
    request<PreviewSession>("/preview/launch/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  list: (projectId: string) =>
    request<PreviewSession[]>(`/preview/?project_id=${projectId}`),

  getStatus: (sessionId: string) =>
    request<PreviewSession>(`/preview/${sessionId}/status/`),

  stop: (sessionId: string) =>
    request<PreviewSession>(`/preview/${sessionId}/stop/`, {
      method: "POST",
    }),

  getLogs: (sessionId: string, tail: number = 200) =>
    request<{ session_id: string; logs: string; tail: number }>(
      `/preview/${sessionId}/logs/?tail=${tail}`
    ),
};

export const browserApi = {
  createSession: (data: {
    preview_session_id: string;
    viewport_width?: number;
    viewport_height?: number;
    user_agent?: string;
  }) =>
    request<BrowserSession>("/browser/sessions/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  listSessions: (previewSessionId?: string) => {
    const qs = previewSessionId ? `?preview_session_id=${previewSessionId}` : "";
    return request<BrowserSession[]>(`/browser/sessions/${qs}`);
  },

  getSession: (sessionId: string) =>
    request<BrowserSession>(`/browser/sessions/${sessionId}/`),

  closeSession: (sessionId: string) =>
    request<BrowserSession>(`/browser/sessions/${sessionId}/close/`, {
      method: "POST",
    }),

  runTask: (
    sessionId: string,
    data: {
      task_type: string;
      target_url?: string;
      actions?: Array<{
        action_type: string;
        selector?: string;
        value?: string;
        wait_ms?: number;
        timeout_ms?: number;
      }>;
      capture_screenshot?: boolean;
      inspect_dom?: boolean;
      timeout_seconds?: number;
    }
  ) =>
    request<BrowserTask>(`/browser/sessions/${sessionId}/tasks/`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  listTasks: (sessionId: string) =>
    request<BrowserTask[]>(`/browser/sessions/${sessionId}/tasks/list/`),

  getScreenshots: (sessionId: string) =>
    request<BrowserScreenshot[]>(`/browser/sessions/${sessionId}/screenshots/`),

  getLogs: (sessionId: string) =>
    request<BrowserConsoleLog[]>(`/browser/sessions/${sessionId}/logs/`),
};

export const vcsApi = {
  getStatus: (projectId: string) =>
    request<GitRepoStatus>(`/vcs/${projectId}/status/`),

  init: (projectId: string) =>
    request<{ id: string; default_branch: string }>(`/vcs/${projectId}/init/`, {
      method: "POST",
    }),

  getCommits: (projectId: string, limit: number = 50) =>
    request<GitCommitInfo[]>(`/vcs/${projectId}/commits/?limit=${limit}`),

  getDiff: (
    projectId: string,
    params?: { path?: string; commit_a?: string; commit_b?: string }
  ) => {
    const qs = new URLSearchParams();
    if (params?.path) qs.append("path", params.path);
    if (params?.commit_a) qs.append("commit_a", params.commit_a);
    if (params?.commit_b) qs.append("commit_b", params.commit_b);
    const query = qs.toString() ? `?${qs.toString()}` : "";
    return request<GitDiffEntry[]>(`/vcs/${projectId}/diff/${query}`);
  },

  listCheckpoints: (projectId: string) =>
    request<GitCheckpoint[]>(`/vcs/${projectId}/checkpoints/`),

  createCheckpoint: (projectId: string, data: CreateCheckpointRequest) =>
    request<GitCheckpoint>(`/vcs/${projectId}/checkpoints/`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  previewRollback: (projectId: string, checkpointId: string) =>
    request<RollbackPreview>(`/vcs/${projectId}/rollback/preview/`, {
      method: "POST",
      body: JSON.stringify({ checkpoint_id: checkpointId }),
    }),

  applyRollback: (projectId: string, data: RollbackApplyRequest) =>
    request<RollbackResult>(`/vcs/${projectId}/rollback/apply/`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  listOperations: (projectId: string) =>
    request<GitOperation[]>(`/vcs/${projectId}/operations/`),
};

export const securityApi = {
  getScanners: () =>
    request<ScannerAvailability[]>("/security/scanners/"),

  getScans: (projectId: string) =>
    request<SecurityScan[]>(`/security/scans/?project_id=${projectId}`),

  startScan: (data: StartScanRequest) =>
    request<SecurityScan>("/security/scans/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getScan: (scanId: string) =>
    request<SecurityScan>(`/security/scans/${scanId}/`),

  getScanLogs: (scanId: string) =>
    request<SecurityScanLog[]>(`/security/scans/${scanId}/logs/`),

  getFindings: (
    projectId: string,
    params?: { scan_id?: string; severity?: string; category?: string; status?: string }
  ) => {
    const qs = new URLSearchParams({ project_id: projectId });
    if (params?.scan_id) qs.append("scan_id", params.scan_id);
    if (params?.severity) qs.append("severity", params.severity);
    if (params?.category) qs.append("category", params.category);
    if (params?.status) qs.append("status", params.status);
    return request<SecurityFinding[]>(`/security/findings/?${qs.toString()}`);
  },

  getFinding: (findingId: string) =>
    request<SecurityFinding>(`/security/findings/${findingId}/`),

  updateFindingStatus: (findingId: string, data: UpdateFindingStatusRequest) =>
    request<SecurityFinding>(`/security/findings/${findingId}/`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  getQualityReport: (scanId: string) =>
    request<CodeQualityReport>(`/security/reports/quality/?scan_id=${scanId}`),

  getDependencies: (scanId: string) =>
    request<DependencyAudit[]>(`/security/dependencies/?scan_id=${scanId}`),

  getRemediations: (params: { project_id?: string; finding_id?: string }) => {
    const qs = new URLSearchParams();
    if (params.project_id) qs.append("project_id", params.project_id);
    if (params.finding_id) qs.append("finding_id", params.finding_id);
    const query = qs.toString() ? `?${qs.toString()}` : "";
    return request<RemediationProposal[]>(`/security/remediations/${query}`);
  },

  proposeRemediation: (data: ProposeRemediationRequest) =>
    request<RemediationProposal>("/security/remediations/propose/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  applyRemediation: (remediationId: string, data?: ApplyRemediationRequest) =>
    request<RemediationProposal>(`/security/remediations/${remediationId}/apply/`, {
      method: "POST",
      body: JSON.stringify(data || {}),
    }),

  rejectRemediation: (remediationId: string, data?: RejectRemediationRequest) =>
    request<RemediationProposal>(`/security/remediations/${remediationId}/reject/`, {
      method: "POST",
      body: JSON.stringify(data || {}),
    }),
};

export interface SystemHealthDetailed {
  service: string;
  phase: number;
  overall_status: string;
  environment: string;
  python_version: string;
  django_version: string;
  platform: string;
  server_time_utc: string;
  components: {
    database: { status: string; engine: string; latency_ms?: number; error?: string };
    storage: { status: string; workspace_root: string; total_gb: number; used_gb: number; free_gb: number; percent_used: number };
    docker: { status: string; is_available: boolean; version: string; details: string };
    ai_provider: { status: string; provider: string; url: string; version?: string; details?: string };
    git: { status: string; available: boolean; binary_path: string };
  };
}

export const systemApi = {
  getHealth: () => request<{ status: string; service: string; phase: number }>("/health/"),
  getDetailedHealth: () => request<SystemHealthDetailed>("/health/detailed/"),
};

