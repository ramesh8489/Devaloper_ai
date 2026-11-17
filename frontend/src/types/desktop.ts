/**
 * Type contracts for DevForge AI Tauri 2 Desktop Shell and Local Agent Subsystem.
 */

export interface DesktopAgentStatus {
  isRunning: boolean;
  approvedFoldersCount: number;
  platform: string;
  version: string;
  isTauriShell: boolean;
}

export interface ApprovedFolder {
  path: string;
  approvedAt: string;
}

export interface LocalFileEntry {
  path: string;
  size_bytes: number;
  sha256_hash: string;
  modified_at: string;
}

export type SyncActionType = "upload" | "download" | "conflict" | "up_to_date";

export interface SyncItemPlan {
  path: string;
  action: SyncActionType;
  local_hash?: string | null;
  remote_hash?: string | null;
  reason: string;
}

export interface SyncPlanResult {
  items: SyncItemPlan[];
  to_upload_count: number;
  to_download_count: number;
  conflicts_count: number;
  up_to_date_count: number;
  remote_files?: LocalFileEntry[];
}

export interface SyncApplyResult {
  direction: "push" | "pull";
  applied_count: number;
  checkpoint_id: string;
  files?: Array<{ path: string; content: string; size_bytes: number }>;
}

export interface LocalAuditEntry {
  id: string;
  timestamp: string;
  action: string;
  path: string;
  status: string;
  details: string;
  actor: string;
}

export interface ConnectionHealth {
  isOnline: boolean;
  backendUrl: string;
  latencyMs: number;
  phase?: number;
  service?: string;
  error?: string;
}
