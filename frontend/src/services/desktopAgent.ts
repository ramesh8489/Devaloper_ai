/**
 * Desktop Agent Bridge Service
 * Interacts with Tauri 2 IPC commands when running inside the native Tauri shell,
 * and seamlessly provides full local-sandbox fallback for web browser testing.
 */

import {
  ConnectionHealth,
  DesktopAgentStatus,
  LocalAuditEntry,
  LocalFileEntry,
  SyncApplyResult,
  SyncPlanResult,
} from "../types/desktop";

// Check if running inside Tauri 2 native shell
export const isTauriShell = (): boolean => {
  return typeof window !== "undefined" && ("__TAURI_INTERNALS__" in window || "__TAURI__" in window);
};

// Safe invoke wrapper
async function invokeTauri<T>(cmd: string, args?: Record<string, any>): Promise<T> {
  if (isTauriShell()) {
    try {
      const { invoke } = await import("@tauri-apps/api/core");
      return await invoke<T>(cmd, args);
    } catch (err) {
      console.warn(`[Tauri] invoke failed for command '${cmd}':`, err);
      throw err;
    }
  }
  throw new Error("Not running inside Tauri desktop shell.");
}

// In-memory fallback state for web/test mode
let mockApprovedFolders: string[] = ["E:/Devaloper/workspaces/sample-project"];
const mockAuditLog: LocalAuditEntry[] = [
  {
    id: "audit-init-01",
    timestamp: new Date().toISOString(),
    action: "agent_startup",
    path: "E:/Devaloper/workspaces/sample-project",
    status: "success",
    details: "Desktop Agent initialized with default allowlist",
    actor: "system",
  },
];

export const desktopAgent = {
  isTauri: isTauriShell,

  getAgentStatus: async (): Promise<DesktopAgentStatus> => {
    if (isTauriShell()) {
      try {
        const status = await invokeTauri<{
          is_running: boolean;
          approved_folders_count: number;
          platform: string;
          version: string;
        }>("get_agent_status");
        return {
          isRunning: status.is_running,
          approvedFoldersCount: status.approved_folders_count,
          platform: status.platform,
          version: status.version,
          isTauriShell: true,
        };
      } catch (e) {
        // Fallback
      }
    }
    return {
      isRunning: true,
      approvedFoldersCount: mockApprovedFolders.length,
      platform: "windows",
      version: "0.2.0 (Browser Sandbox)",
      isTauriShell: false,
    };
  },

  approveFolder: async (folderPath: string): Promise<string> => {
    if (!folderPath || folderPath.trim() === "") {
      throw new Error("Folder path cannot be empty.");
    }
    if (isTauriShell()) {
      return await invokeTauri<string>("approve_workspace_folder", { folderPath });
    }
    const clean = folderPath.replace(/\\/g, "/");
    if (!mockApprovedFolders.includes(clean)) {
      mockApprovedFolders.push(clean);
    }
    mockAuditLog.unshift({
      id: `audit-${Date.now()}`,
      timestamp: new Date().toISOString(),
      action: "approve_folder",
      path: clean,
      status: "success",
      details: "Approved folder via browser sandbox",
      actor: "user",
    });
    return clean;
  },

  revokeFolder: async (folderPath: string): Promise<boolean> => {
    if (isTauriShell()) {
      return await invokeTauri<boolean>("revoke_workspace_folder", { folderPath });
    }
    const clean = folderPath.replace(/\\/g, "/");
    mockApprovedFolders = mockApprovedFolders.filter((f) => f !== clean);
    mockAuditLog.unshift({
      id: `audit-${Date.now()}`,
      timestamp: new Date().toISOString(),
      action: "revoke_folder",
      path: clean,
      status: "success",
      details: "Revoked folder via browser sandbox",
      actor: "user",
    });
    return true;
  },

  listApprovedFolders: async (): Promise<string[]> => {
    if (isTauriShell()) {
      return await invokeTauri<string[]>("list_approved_folders");
    }
    return [...mockApprovedFolders];
  },

  listLocalFiles: async (rootPath: string): Promise<LocalFileEntry[]> => {
    if (isTauriShell()) {
      return await invokeTauri<LocalFileEntry[]>("list_local_files", { rootPath });
    }
    // Realistic fallback file list for the approved workspace
    return [
      {
        path: "src/App.tsx",
        size_bytes: 1420,
        sha256_hash: "a1b2c3d4e5f67890abcdef1234567890abcdef1234567890abcdef1234567890",
        modified_at: new Date().toISOString(),
      },
      {
        path: "src/main.tsx",
        size_bytes: 520,
        sha256_hash: "b2c3d4e5f67890abcdef1234567890abcdef1234567890abcdef1234567890a1",
        modified_at: new Date().toISOString(),
      },
      {
        path: "package.json",
        size_bytes: 780,
        sha256_hash: "c3d4e5f67890abcdef1234567890abcdef1234567890abcdef1234567890a1b2",
        modified_at: new Date().toISOString(),
      },
    ];
  },

  readLocalFile: async (rootPath: string, relativePath: string): Promise<string> => {
    if (isTauriShell()) {
      return await invokeTauri<string>("read_local_file", { rootPath, relativePath });
    }
    return `// Local file: ${relativePath}\nconsole.log("Local workspace content");`;
  },

  writeLocalFile: async (
    rootPath: string,
    relativePath: string,
    content: string,
    expectedHash?: string
  ): Promise<LocalFileEntry> => {
    if (isTauriShell()) {
      return await invokeTauri<LocalFileEntry>("write_local_file", {
        rootPath,
        relativePath,
        content,
        expectedHash,
      });
    }
    return {
      path: relativePath,
      size_bytes: content.length,
      sha256_hash: "mock_sha256_hash_12345",
      modified_at: new Date().toISOString(),
    };
  },

  deleteLocalFile: async (rootPath: string, relativePath: string): Promise<void> => {
    if (isTauriShell()) {
      return await invokeTauri<void>("delete_local_file", { rootPath, relativePath });
    }
  },

  previewSync: async (
    projectId: string,
    localFiles: LocalFileEntry[],
    baseHashes?: Record<string, string>
  ): Promise<SyncPlanResult> => {
    const res = await fetch(`/api/workspace/${projectId}/sync/preview/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${localStorage.getItem("devforge_access_token") || ""}`,
      },
      body: JSON.stringify({
        local_files: localFiles,
        base_hashes: baseHashes || {},
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err?.error?.message || err?.message || "Sync preview failed.");
    }
    const data = await res.json();
    return data.data;
  },

  applySync: async (
    projectId: string,
    direction: "push" | "pull",
    files?: Array<{ path: string; content: string }>
  ): Promise<SyncApplyResult> => {
    const res = await fetch(`/api/workspace/${projectId}/sync/apply/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${localStorage.getItem("devforge_access_token") || ""}`,
      },
      body: JSON.stringify({
        direction,
        files: files || [],
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err?.error?.message || err?.message || "Sync execution failed.");
    }
    const data = await res.json();
    return data.data;
  },

  getAuditHistory: async (limit: number = 50): Promise<LocalAuditEntry[]> => {
    if (isTauriShell()) {
      try {
        return await invokeTauri<LocalAuditEntry[]>("get_audit_history", { limit });
      } catch (e) {
        // Fallback
      }
    }
    return mockAuditLog.slice(0, limit);
  },

  checkBackendHealth: async (backendUrl?: string): Promise<ConnectionHealth> => {
    const start = performance.now();
    const url = (backendUrl || "/api").replace(/\/$/, "");
    try {
      const res = await fetch(`${url}/health/`);
      const latency = Math.round(performance.now() - start);
      if (res.ok) {
        const json = await res.json();
        return {
          isOnline: true,
          backendUrl: url,
          latencyMs: latency,
          phase: json?.data?.phase ?? 10,
          service: json?.data?.service ?? "devforge-ai-backend",
        };
      }
      return {
        isOnline: false,
        backendUrl: url,
        latencyMs: latency,
        error: `Server responded with status ${res.status}`,
      };
    } catch (err: any) {
      const latency = Math.round(performance.now() - start);
      return {
        isOnline: false,
        backendUrl: url,
        latencyMs: latency,
        error: err.message || "Network error: backend unreachable",
      };
    }
  },
};
