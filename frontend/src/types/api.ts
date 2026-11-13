export interface UserProfile {
  id: string;
  display_name: string;
  bio: string;
  organization: string;
  preferred_theme: string;
  default_workspace_mode: "cloud" | "local";
  approved_local_root: string;
  cloud_ai_consent_default: boolean;
  updated_at: string;
}

export interface User {
  id: string;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  role: "admin" | "developer" | "viewer";
  is_active: boolean;
  date_joined: string;
  last_login: string | null;
  profile: UserProfile;
}

export interface ProjectConfiguration {
  id: string;
  preferred_frontend: string;
  preferred_backend: string;
  database_engine: string;
  execution_environment: "docker_isolated" | "cloud_sandbox" | "local_tauri";
  ai_provider_preference: string | null;
  ai_provider_name: string | null;
  ai_model_preference: string | null;
  local_directory_path: string;
  docker_cpu_limit: number;
  docker_memory_mb: number;
  updated_at: string;
}

export interface GitRepository {
  id: string;
  remote_url: string;
  default_branch: string;
  current_branch: string;
  last_commit_hash: string;
  is_dirty: boolean;
  status_summary: Record<string, unknown>;
  updated_at: string;
}

export interface Project {
  id: string;
  name: string;
  slug: string;
  description: string;
  project_type: "fullstack_web" | "api_service" | "desktop_app" | "cli_tool" | "ai_agent_app";
  status: "draft" | "active" | "paused" | "completed" | "archived";
  workspace_mode: "cloud" | "local";
  is_private: boolean;
  file_count: number;
  configuration: ProjectConfiguration;
  git_repository: GitRepository | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectFile {
  id: string;
  path: string;
  content: string;
  language: string;
  size_bytes: number;
  checksum_sha256: string;
  is_directory: boolean;
  created_at: string;
  updated_at: string;
}

export interface AIProvider {
  id: string;
  name: string;
  provider_type: "ollama" | "openai_compatible" | "anthropic" | "gemini";
  base_url: string;
  has_api_key: boolean;
  is_local: boolean;
  is_active: boolean;
  cloud_code_consent: boolean;
  timeout_seconds: number;
  max_retries: number;
  last_health_status: string;
  last_health_detail: string;
  last_checked_at: string | null;
}

export interface AIModel {
  id: string;
  provider: string;
  provider_name: string;
  provider_type: string;
  is_local: boolean;
  model_id: string;
  display_name: string;
  context_window: number;
  supports_tools: boolean;
  is_default: boolean;
  is_available: boolean;
}

export interface Agent {
  id: string;
  agent_key: string;
  name: string;
  role: string;
  description: string;
  allowed_tools: string[];
  permission_config: Record<string, boolean>;
  is_active: boolean;
}

export interface AgentTask {
  id: string;
  project: string;
  project_name: string;
  agent: string;
  agent_key: string;
  agent_name: string;
  title: string;
  instructions: string;
  status: string;
  output_summary: string;
  created_at: string;
}

export interface Execution {
  id: string;
  project: string;
  project_name: string;
  environment: string;
  command: string;
  status: string;
  requires_approval: boolean;
  stdout: string;
  stderr: string;
  exit_code: number | null;
  duration_ms: number | null;
  created_at: string;
}

export interface DashboardSummary {
  stats: {
    total_projects: number;
    active_projects: number;
    completed_projects: number;
    registered_agents: number;
    active_agent_tasks: number;
  };
  recent_projects: Project[];
  recent_executions: Array<{
    id: string;
    project_id: string;
    project__name: string;
    environment: string;
    command: string;
    status: string;
    created_at: string;
  }>;
  recent_activities: Array<{
    id: string;
    action: string;
    resource_type: string;
    resource_id: string;
    status: string;
    created_at: string;
  }>;
  resource_usage: {
    total_tokens: number;
    prompt_tokens: number;
    completion_tokens: number;
  };
}

export interface WorkspaceDetail {
  project: Project;
  git: GitRepository | null;
  files: ProjectFile[];
  agent_tasks: Array<{
    id: string;
    agent_name: string;
    title: string;
    status: string;
    created_at: string;
  }>;
  executions: Execution[];
  checkpoints: Array<{
    id: string;
    label: string;
    summary: string;
    created_at: string;
  }>;
  workspace_policy: {
    mode: string;
    execution_environment: string;
    sandbox_policy: Record<string, unknown>;
  };
  ai_status: {
    configured_providers: number;
    autonomous_execution_enabled: boolean;
    notice: string | null;
  };
}

