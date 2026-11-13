import type {
  AIModel,
  AIProvider,
  Agent,
  AgentTask,
  DashboardSummary,
  Execution,
  Project,
  ProjectFile,
  User,
  WorkspaceDetail,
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
  if (!headers.has("Content-Type") && options.body) {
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
  listAgents: () => request<Agent[]>("/agents/"),
  listAgentTasks: (projectId?: string) =>
    request<AgentTask[]>(projectId ? `/agents/tasks/?project_id=${projectId}` : "/agents/tasks/"),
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

