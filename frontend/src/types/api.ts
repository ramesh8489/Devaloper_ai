export type AIExecutionMode = "local_only" | "cloud_only" | "hybrid";

export interface UserProfile {
  id: string;
  display_name: string;
  bio: string;
  organization: string;
  preferred_theme: string;
  default_workspace_mode: "cloud" | "local";
  ai_execution_mode: AIExecutionMode;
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
  input_context?: Record<string, unknown>;
  output_summary: string;
  metadata?: Record<string, unknown>;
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

// Phase 2 Chat & Conversation Interfaces
export interface ConversationMessage {
  id: string;
  conversation: string;
  role: "system" | "user" | "assistant" | "tool";
  content: string;
  model_used: string;
  metadata?: {
    sources?: string[];
    latency_ms?: number;
  };
  created_at: string;
}

export interface Conversation {
  id: string;
  project: string | null;
  project_name: string | null;
  title: string;
  execution_mode: string;
  provider_used: string;
  model_used: string;
  message_count: number;
  messages?: ConversationMessage[];
  created_at: string;
  updated_at: string;
}

export interface ProjectRequirementsDoc {
  project_title: string;
  project_overview: string;
  problem_statement: string;
  objectives: string[];
  target_users: string[];
  user_roles: string[];
  functional_requirements: string[];
  non_functional_requirements: string[];
  main_modules: string[];
  frontend_requirements: string[];
  backend_requirements: string[];
  database_requirements: string[];
  authentication_and_authorization: string[];
  security_requirements: string[];
  external_integrations: string[];
  constraints: string[];
  assumptions: string[];
  open_questions: string[];
}

export interface ProjectArchitectureDoc {
  system_architecture_overview: string;
  frontend_architecture: string;
  backend_architecture: string;
  ai_architecture: string;
  database_design: string;
  api_design: string;
  module_structure: string[];
  authentication_flow: string;
  security_architecture: string;
  deployment_architecture: string;
  technology_stack_recommendations: string[];
  architecture_decisions_and_explanations: string[];
}

export interface PlanTaskItem {
  task_id: string;
  task_title: string;
  description: string;
  priority: "high" | "medium" | "low";
  complexity: "small" | "medium" | "large";
  dependencies: string[];
  expected_output: string;
  acceptance_criteria: string[];
  verification_steps: string[];
}

export interface DevelopmentPlanDoc {
  plan_title: string;
  summary: string;
  tasks: PlanTaskItem[];
  saved_as_agent_tasks_count?: number;
}

export interface ContextPreviewResult {
  project_id: string | null;
  project_name: string;
  context_sources: string[];
  contains_private_code: boolean;
  character_count: number;
  preview_snippet: string;
}

export interface WorkflowAgentExecution {
  id: string;
  workflow: string;
  step_number: number;
  agent_role: string;
  agent_name: string;
  agent_key: string;
  status: "pending" | "running" | "completed" | "failed" | "skipped";
  input_summary: string;
  output_data: Record<string, any>;
  duration_seconds: number;
  retry_count: number;
  error_details: string;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface ConsolidatedWorkflowResult {
  workflow_id: string;
  project_title: string;
  executive_summary: string;
  architectural_synthesis: string;
  agent_outputs: Record<string, any>;
  ordered_development_tasks: PlanTaskItem[];
  total_estimated_complexity: string;
  ready_for_review: boolean;
}

export interface OrchestrationWorkflow {
  id: string;
  owner: string;
  project: string | null;
  project_name?: string | null;
  title: string;
  project_idea: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled";
  execution_mode: string;
  model_id?: string;
  cloud_consent?: boolean;
  is_locked?: boolean;
  current_step: number;
  total_steps: number;
  error_message: string;
  consolidated_result: ConsolidatedWorkflowResult | Record<string, any>;
  agent_executions: WorkflowAgentExecution[];
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface GeneratedFileRecord {
  id: string;
  path: string;
  operation: "create" | "modify";
  language: string;
  original_content: string;
  generated_content: string;
  original_hash: string;
  generated_hash: string;
  diff_content: string;
  added_lines: number;
  removed_lines: number;
  is_valid: boolean;
  validation_errors: string[];
  status: "pending" | "generated" | "applied" | "failed";
  created_at: string;
}

export interface FileChangeApproval {
  id: string;
  session_id: string;
  decision: "approved" | "rejected";
  approved_by: string;
  approved_by_username?: string;
  approved_hashes: Record<string, string>;
  decision_notes: string;
  created_at: string;
}

export interface CodeGenerationSession {
  id: string;
  owner: string;
  project: string;
  project_name?: string;
  workflow?: string | null;
  task?: string | null;
  task_title?: string;
  title: string;
  status:
    | "pending"
    | "generating"
    | "generated"
    | "validating"
    | "ready_for_review"
    | "approved"
    | "applying"
    | "applied"
    | "failed"
    | "cancelled"
    | "rejected";
  execution_mode: string;
  model_id: string;
  cloud_consent: boolean;
  manifest_data: Record<string, any>;
  user_instructions: string;
  error_message: string;
  files: GeneratedFileRecord[];
  approval?: FileChangeApproval | null;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateCodeGenSessionRequest {
  project_id: string;
  workflow_id?: string | null;
  task_id?: string | null;
  title?: string;
  user_instructions?: string;
  execution_mode?: string;
  model_id?: string;
  cloud_consent?: boolean;
}

export interface ApprovalRequest {
  decision: "approved" | "rejected";
  decision_notes?: string;
}

export interface FileDiffSummary {
  path: string;
  operation: "create" | "modify";
  diff: string;
  added_lines: number;
  removed_lines: number;
  original_hash: string;
  generated_hash: string;
  is_valid: boolean;
  validation_errors: string[];
}

// Phase 5 Secure Docker Container Execution Interfaces
export interface DockerDaemonStatus {
  is_available: boolean;
  server_version: string;
  api_version: string;
  os_type: string;
  is_linux: boolean;
  containers_running: number;
  images_count: number;
  error_detail: string;
}

export interface RuntimeSpec {
  id: string;
  display_name: string;
  image: string;
  default_command_prefix: string[];
  allowed_extensions: string[];
  description: string;
}

export interface ExecutionDetail {
  id: string;
  project: string;
  project_name?: string;
  environment: string;
  runtime: string;
  entry_file: string;
  command: string;
  status: "pending" | "approved" | "running" | "succeeded" | "failed" | "cancelled" | "timeout" | "blocked";
  requires_approval: boolean;
  container_id: string;
  is_timeout: boolean;
  error_message: string;
  stdout: string;
  stderr: string;
  exit_code: number | null;
  duration_ms: number | null;
  resource_limits: Record<string, any>;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateExecutionRequest {
  project_id: string;
  runtime?: string;
  entry_file: string;
  command_args?: string[];
  timeout_seconds?: number;
}

// Phase 6 Automated Testing, Failure Analysis & AI-Powered Debugging
export type TestFrameworkType = "pytest" | "unittest" | "vitest" | "jest" | "npm_test" | "unsupported" | "none";
export type TestCaseStatus = "passed" | "failed" | "skipped" | "error";
export type TestRunStatus = "pending" | "running" | "completed" | "failed" | "cancelled" | "timed_out";
export type DebuggingSessionStatus = "open" | "diagnosing" | "proposed" | "approved" | "rejected" | "retesting" | "resolved" | "limit_reached" | "failed" | "cancelled";
export type RepairProposalStatus = "proposed" | "approved" | "rejected" | "applied" | "superseded";

export interface TestFrameworkInfo {
  id: TestFrameworkType;
  display_name: string;
  runtime: string;
  default_command: string;
  config_files: string[];
  description: string;
}

export interface TestFileInfo {
  path: string;
  line_count: number;
  framework_hints: string[];
}

export interface TestInventory {
  detected_framework: TestFrameworkType;
  test_framework_version: string;
  config_files_found: string[];
  test_files: TestFileInfo[];
  total_test_files: number;
  detection_notes: string;
  recommended_command: string;
}

export interface TestDiscoverySession {
  id: string;
  project: string;
  detected_framework: TestFrameworkType;
  test_framework_version: string;
  total_test_files: number;
  config_files: string[];
  inventory: Record<string, any>;
  created_at: string;
}

export interface TestPlanDoc {
  project_name: string;
  detected_framework: string;
  runner_command: string;
  test_files: string[];
  test_suites: Array<{
    name: string;
    description: string;
    target_files: string[];
    tags: string[];
  }>;
  execution_strategy: string;
  environment_requirements: Record<string, string>;
  known_limitations: string[];
}

export interface TestPlan {
  id: string;
  project: string;
  discovery_session: string | null;
  framework: string;
  runner_command: string;
  plan_document: TestPlanDoc;
  test_files: string[];
  created_at: string;
}

export interface TestCaseResult {
  id: string;
  test_run: string;
  name: string;
  class_name?: string;
  file_path: string;
  line_number?: number;
  status: TestCaseStatus;
  duration_ms: number;
  error_message: string;
  stack_trace: string;
  created_at: string;
}

export interface TestRun {
  id: string;
  project: string;
  plan: string | null;
  framework: string;
  command: string;
  status: TestRunStatus;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  skipped_tests: number;
  error_tests?: number;
  duration_ms: number;
  stdout: string;
  stderr: string;
  exit_code: number | null;
  container_id: string;
  error_message: string;
  test_cases?: TestCaseResult[];
  created_at: string;
  updated_at: string;
}

export interface FailureAnalysisResult {
  target_test_case: string;
  failure_summary: string;
  root_cause_hypothesis: string;
  relevant_source_file: string;
  relevant_function_or_module?: string;
  error_location: string;
  stack_trace_interpretation?: string;
  suggested_correction: string;
  confidence_level: "high" | "medium" | "low";
  potential_side_effects?: string[];
  supporting_evidence: string[];
}

export interface FailureAnalysis {
  id: string;
  debugging_session: string;
  test_case: string | null;
  target_test_case: string;
  failure_summary: string;
  root_cause_hypothesis: string;
  relevant_source_file: string;
  relevant_function?: string;
  suggested_correction: string;
  confidence_level: "high" | "medium" | "low";
  analysis_payload?: FailureAnalysisResult;
  model_id: string;
  created_at: string;
}

export interface ProposedFileChange {
  path: string;
  operation: "modify" | "create" | "delete";
  content: string;
  original_hash: string;
  proposed_hash: string;
}

export interface RepairProposal {
  id: string;
  debugging_session: string;
  failure_analysis: string;
  proposal_number: number;
  explanation: string;
  changes: ProposedFileChange[];
  diffs: Array<{
    path: string;
    operation: string;
    unified_diff: string;
    original_hash: string;
    generated_hash: string;
    lines_added: number;
    lines_removed: number;
  }>;
  status: RepairProposalStatus;
  approved_hashes: Record<string, string>;
  decision_notes: string;
  target_test_case: string;
  created_at: string;
  updated_at: string;
}

export interface RepairAttempt {
  id: string;
  debugging_session: string;
  repair_proposal: string;
  attempt_number: number;
  test_run: string | null;
  outcome: "passed" | "failed" | "error";
  notes: string;
  created_at: string;
}

export interface DebuggingSession {
  id: string;
  project: string;
  initial_test_run: string;
  status: DebuggingSessionStatus;
  current_attempt: number;
  max_attempts: number;
  analyses: FailureAnalysis[];
  proposals: RepairProposal[];
  attempts: RepairAttempt[];
  created_at: string;
  updated_at: string;
}





// ==========================================
// Phase 7: Live Preview & Browser Automation
// ==========================================

export type PreviewStatus = "starting" | "running" | "stopped" | "failed" | "timeout";

export interface PreviewSession {
  id: string;
  project: string;
  project_name?: string;
  user: string;
  user_username?: string;
  container_id: string;
  container_name: string;
  host_port: number;
  container_port: number;
  preview_url: string;
  runtime: string;
  entry_file: string;
  command: string;
  status: PreviewStatus;
  is_healthy: boolean;
  error_message: string;
  started_at: string;
  stopped_at: string | null;
}

export interface AppDetection {
  project_id: string;
  runtime: string;
  entry_command: string[];
  container_port: number;
  description: string;
}

export type BrowserSessionStatus = "open" | "active" | "closed" | "timed_out" | "error";

export interface BrowserSession {
  id: string;
  preview_session: string;
  preview_url: string;
  user: string;
  status: BrowserSessionStatus;
  viewport_width: number;
  viewport_height: number;
  created_at: string;
  closed_at: string | null;
  tasks_count?: number;
  screenshots_count?: number;
  logs_count?: number;
}

export type BrowserTaskType =
  | "navigate_page"
  | "inspect_page"
  | "interaction_flow"
  | "capture_screenshot"
  | "full_ui_test";

export type BrowserTaskStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed"
  | "cancelled"
  | "timeout";

export interface BrowserAction {
  id: string;
  task: string;
  action_type: string;
  selector: string;
  value: string;
  success: boolean;
  error_message: string;
  duration_ms: number;
  executed_at: string;
}

export interface BrowserScreenshot {
  id: string;
  browser_session: string;
  task: string | null;
  caption: string;
  image_base64: string;
  file_path: string;
  width: number;
  height: number;
  created_at: string;
}

export type ConsoleLogLevel = "log" | "info" | "warning" | "error" | "network_error";

export interface BrowserConsoleLog {
  id: string;
  browser_session: string;
  task: string | null;
  log_type: ConsoleLogLevel;
  text: string;
  location: string;
  timestamp: string;
  created_at: string;
}

export interface PageInspectionData {
  url: string;
  title: string;
  dom_elements_count: number;
  headings: string[];
  buttons_count: number;
  inputs_count: number;
  links_count: number;
  console_errors_count: number;
}

export interface BrowserTask {
  id: string;
  browser_session: string;
  task_type: BrowserTaskType;
  status: BrowserTaskStatus;
  target_url: string;
  input_actions: Array<{
    action_type: string;
    selector?: string;
    value?: string;
    wait_ms?: number;
    timeout_ms?: number;
  }>;
  result_summary: string;
  dom_inspection: PageInspectionData | null;
  duration_ms: number;
  error_message: string;
  created_at: string;
  completed_at: string | null;
  actions?: BrowserAction[];
  screenshots?: BrowserScreenshot[];
  logs?: BrowserConsoleLog[];
}

// =========================================================================
// Phase 8: Version Control & Checkpoint Subsystem
// =========================================================================

export type CheckpointTrigger = "manual" | "pre_codegen" | "pre_repair" | "pre_rollback";

export interface GitRepoStatus {
  is_git_repo: boolean;
  branch: string;
  head_commit: string | null;
  head_commit_short: string | null;
  head_commit_message: string | null;
  is_clean: boolean;
  staged_files: string[];
  unstaged_files: string[];
  untracked_files: string[];
  total_commits: number;
}

export interface GitCommitInfo {
  commit_hash: string;
  short_hash: string;
  author_name: string;
  author_email: string;
  timestamp: string;
  message: string;
  parent_hashes: string[];
}

export interface GitDiffEntry {
  file_path: string;
  old_path?: string | null;
  change_type: "added" | "modified" | "deleted" | "renamed" | "untracked";
  diff_content: string;
  additions: number;
  deletions: number;
}

export interface GitCheckpoint {
  id: string;
  project_id: string;
  commit_hash: string;
  short_hash: string;
  tag_name: string;
  trigger_reason: CheckpointTrigger;
  message: string;
  user_id?: string | null;
  user_name?: string | null;
  associated_id: string;
  affected_files: string[];
  created_at: string;
}

export interface GitOperation {
  id: string;
  project_id: string;
  operation_type: "init" | "commit" | "checkpoint" | "rollback_preview" | "rollback_apply";
  status: "pending" | "running" | "succeeded" | "failed";
  details: Record<string, any>;
  error_message: string;
  initiated_by_id?: string | null;
  initiated_by_name?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface RollbackPreview {
  target_checkpoint_id: string;
  target_commit: string;
  target_commit_short: string;
  target_commit_message: string;
  current_commit: string;
  current_commit_short: string;
  affected_files: string[];
  diffs: GitDiffEntry[];
  has_uncommitted_changes: boolean;
  safe_to_rollback: boolean;
  warning_message: string;
}

export interface RollbackResult {
  success: boolean;
  target_commit: string;
  new_commit: string;
  safety_checkpoint_id: string;
  new_checkpoint_id?: string;
  affected_files: string[];
  message: string;
}

export interface CreateCheckpointRequest {
  message: string;
  trigger_reason?: CheckpointTrigger;
  associated_id?: string;
}

export interface RollbackApplyRequest {
  checkpoint_id: string;
  confirmation: string;
}

// ---------------------------------------------------------------------------
// Phase 9 Security & Code Quality Hub Types
// ---------------------------------------------------------------------------

export type SeverityLevel = "critical" | "high" | "medium" | "low" | "informational";
export type ConfidenceLevel = "confirmed" | "high" | "medium" | "low" | "tentative";
export type FindingStatus = "open" | "in_review" | "remediated" | "dismissed" | "false_positive";
export type ScanType = "full" | "security_only" | "quality_only" | "dependency_only";
export type ScanStatus = "pending" | "running" | "completed" | "failed" | "cancelled";
export type RemediationStatus = "proposed" | "approved" | "applied" | "rejected";

export interface SecurityScanLog {
  id: string;
  level: "info" | "warning" | "error";
  message: string;
  timestamp: string;
}

export interface CodeQualityReport {
  id: string;
  scan: string;
  project: string;
  maintainability_index: number;
  cyclomatic_complexity_avg: number;
  duplicated_blocks_count: number;
  missing_tests_count: number;
  documentation_coverage_pct: number;
  type_safety_coverage_pct: number;
  total_lines_of_code: number;
  total_files_analyzed: number;
  grade: "A" | "B" | "C" | "D" | "F";
  metrics_breakdown: Record<string, any>;
  created_at: string;
}

export interface DependencyAudit {
  id: string;
  scan: string;
  project: string;
  package_name: string;
  current_version: string;
  ecosystem: string;
  is_vulnerable: boolean;
  advisory_id: string;
  severity: SeverityLevel;
  advisory_summary: string;
  fixed_version: string;
  recommended_action: string;
  created_at: string;
}

export interface SecurityFinding {
  id: string;
  scan: string;
  project: string;
  finding_uid: string;
  file_path: string;
  line_start: number | null;
  line_end: number | null;
  severity: SeverityLevel;
  confidence: ConfidenceLevel;
  category: string;
  title: string;
  description: string;
  evidence: string;
  potential_impact: string;
  recommended_remediation: string;
  scanner_source: string;
  status: FindingStatus;
  dismissed_reason: string;
  metadata: Record<string, any>;
  remediations_count: number;
  created_at: string;
  updated_at: string;
}

export interface RemediationProposal {
  id: string;
  finding: string;
  project: string;
  target_file: string;
  status: RemediationStatus;
  original_hash: string;
  proposed_hash: string;
  diff_content: string;
  proposed_code: string;
  explanation: string;
  approved_by?: string | null;
  approved_at?: string | null;
  rejection_reason: string;
  checkpoint_id: string;
  created_at: string;
  updated_at: string;
}

export interface SecurityScan {
  id: string;
  project: string;
  triggered_by?: string | null;
  scan_type: ScanType;
  status: ScanStatus;
  privacy_mode: AIExecutionMode;
  cloud_consent: boolean;
  total_findings: number;
  critical_count: number;
  high_count: number;
  medium_count: number;
  low_count: number;
  info_count: number;
  quality_score: number;
  duration_seconds: number;
  summary: string;
  scanners_used: string[];
  error_message: string;
  quality_report?: CodeQualityReport | null;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
}

export interface StartScanRequest {
  project_id: string;
  scan_type?: ScanType;
  privacy_mode?: AIExecutionMode;
  cloud_consent?: boolean;
  run_ai_reviewer?: boolean;
  timeout_seconds?: number;
}

export interface UpdateFindingStatusRequest {
  status: FindingStatus;
  reason?: string;
}

export interface ProposeRemediationRequest {
  finding_id: string;
  privacy_mode?: AIExecutionMode;
  cloud_consent?: boolean;
}

export interface ApplyRemediationRequest {
  run_tests?: boolean;
}

export interface RejectRemediationRequest {
  reason?: string;
}

export interface ScannerAvailability {
  scanner_id: string;
  name: string;
  version: string;
  is_available: boolean;
  description: string;
  supported_ecosystems: string[];
}

