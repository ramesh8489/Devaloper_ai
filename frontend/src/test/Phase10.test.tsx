import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DesktopAgentWorkspaceView } from "../components/Desktop/DesktopAgentWorkspaceView";
import { desktopAgent } from "../services/desktopAgent";
import type {
  DesktopAgentStatus,
  ConnectionHealth,
  LocalFileEntry,
  SyncPlanResult,
  LocalAuditEntry,
} from "../types/desktop";

// Mock desktopAgent service
vi.mock("../services/desktopAgent", () => ({
  desktopAgent: {
    isTauri: vi.fn(),
    getAgentStatus: vi.fn(),
    approveFolder: vi.fn(),
    revokeFolder: vi.fn(),
    listApprovedFolders: vi.fn(),
    listLocalFiles: vi.fn(),
    readLocalFile: vi.fn(),
    writeLocalFile: vi.fn(),
    deleteLocalFile: vi.fn(),
    planSync: vi.fn(),
    getAuditHistory: vi.fn(),
    checkBackendHealth: vi.fn(),
    previewSync: vi.fn(),
    applySync: vi.fn(),
  },
}));

describe("DevForge AI Frontend Phase 10: Desktop Agent Studio", () => {
  const projectId = "test-phase10-project-id";

  const mockStatus: DesktopAgentStatus = {
    isRunning: true,
    approvedFoldersCount: 1,
    platform: "windows",
    version: "0.2.0 (Desktop Agent)",
    isTauriShell: true,
  };

  const mockFolders: string[] = ["E:/Devaloper/workspaces/sample-project"];

  const mockFiles: LocalFileEntry[] = [
    {
      path: "src/main.py",
      size_bytes: 1024,
      sha256_hash: "a1b2c3d4e5f67890",
      modified_at: "2026-11-17T12:00:00Z",
    },
    {
      path: "README.md",
      size_bytes: 256,
      sha256_hash: "b2c3d4e5f6a1b2c3",
      modified_at: "2026-11-17T12:00:00Z",
    },
  ];

  const mockHealth: ConnectionHealth = {
    isOnline: true,
    backendUrl: "http://127.0.0.1:8000/api",
    latencyMs: 14,
    phase: 10,
    service: "devforge-ai-backend",
  };

  const mockAudit: LocalAuditEntry[] = [
    {
      id: "audit-01",
      timestamp: new Date().toISOString(),
      action: "agent_startup",
      path: "E:/Devaloper/workspaces/sample-project",
      status: "success",
      details: "Tauri Desktop Agent initialized successfully",
      actor: "system",
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    (desktopAgent.getAgentStatus as any).mockResolvedValue(mockStatus);
    (desktopAgent.listApprovedFolders as any).mockResolvedValue(mockFolders);
    (desktopAgent.checkBackendHealth as any).mockResolvedValue(mockHealth);
    (desktopAgent.getAuditHistory as any).mockResolvedValue(mockAudit);
    (desktopAgent.listLocalFiles as any).mockResolvedValue(mockFiles);
  });

  it("renders Desktop Agent Studio with online status and native shell badge", async () => {
    render(<DesktopAgentWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByText(/Desktop Agent & Local Workspace Studio/i)).toBeInTheDocument();
      expect(screen.getByTestId("connection-status-badge")).toBeInTheDocument();
      expect(screen.getByTestId("agent-shell-badge")).toHaveTextContent("Tauri 2 Native Shell");
    });

    expect(screen.getByTestId("tab-folders")).toBeInTheDocument();
    expect(screen.getByTestId("tab-files")).toBeInTheDocument();
    expect(screen.getByTestId("tab-sync")).toBeInTheDocument();
    expect(screen.getByTestId("tab-connection")).toBeInTheDocument();
    expect(screen.getByTestId("tab-audit")).toBeInTheDocument();
  });

  it("allows authorizing a new workspace directory", async () => {
    const newFolder = "E:/Devaloper/workspaces/new-app";
    (desktopAgent.approveFolder as any).mockResolvedValue(newFolder);
    (desktopAgent.listApprovedFolders as any).mockResolvedValue([
      ...mockFolders,
      newFolder,
    ]);

    render(<DesktopAgentWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByTestId("folder-path-input")).toBeInTheDocument();
    });

    const input = screen.getByTestId("folder-path-input");
    const authorizeBtn = screen.getByTestId("authorize-folder-btn");

    fireEvent.change(input, { target: { value: newFolder } });
    fireEvent.click(authorizeBtn);

    await waitFor(() => {
      expect(desktopAgent.approveFolder).toHaveBeenCalledWith(newFolder);
      expect(screen.getByText(`Folder authorized: ${newFolder}`)).toBeInTheDocument();
    });
  });

  it("allows revoking access to an authorized folder", async () => {
    (desktopAgent.revokeFolder as any).mockResolvedValue(undefined);
    (desktopAgent.listApprovedFolders as any)
      .mockResolvedValueOnce(mockFolders)
      .mockResolvedValueOnce([]);

    render(<DesktopAgentWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByTestId("revoke-folder-0")).toBeInTheDocument();
    });

    const revokeBtn = screen.getByTestId("revoke-folder-0");
    fireEvent.click(revokeBtn);

    await waitFor(() => {
      expect(desktopAgent.revokeFolder).toHaveBeenCalledWith(mockFolders[0]);
      expect(screen.getByText(`Revoked authorization for: ${mockFolders[0]}`)).toBeInTheDocument();
    });
  });

  it("renders local files list in the selected workspace folder", async () => {
    render(<DesktopAgentWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByTestId("tab-files")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("tab-files"));

    await waitFor(() => {
      expect(screen.getByText("src/main.py")).toBeInTheDocument();
      expect(screen.getByText("README.md")).toBeInTheDocument();
      expect(screen.getByText("1024 B")).toBeInTheDocument();
    });
  });

  it("previews workspace synchronization and renders conflict detection", async () => {
    const mockPlan: SyncPlanResult = {
      items: [
        {
          path: "src/main.py",
          action: "up_to_date",
          reason: "Identical checksums on client and server",
        },
        {
          path: "src/conflict.py",
          action: "conflict",
          reason: "Both local and remote copies modified concurrently",
        },
      ],
      to_upload_count: 0,
      to_download_count: 0,
      conflicts_count: 1,
      up_to_date_count: 1,
    };

    (desktopAgent.previewSync as any).mockResolvedValue(mockPlan);

    render(<DesktopAgentWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByTestId("tab-sync")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("tab-sync"));

    await waitFor(() => {
      expect(screen.getByTestId("preview-sync-btn")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("preview-sync-btn"));

    await waitFor(() => {
      expect(desktopAgent.previewSync).toHaveBeenCalledWith(projectId, mockFiles);
      expect(screen.getByText("src/conflict.py")).toBeInTheDocument();
      expect(screen.getByText("CONFLICT")).toBeInTheDocument();
      expect(screen.getByText("UP_TO_DATE")).toBeInTheDocument();
    });
  });

  it("tests backend connectivity on Connection Settings tab", async () => {
    render(<DesktopAgentWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByTestId("tab-connection")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("tab-connection"));

    await waitFor(() => {
      expect(screen.getByTestId("test-connection-btn")).toBeInTheDocument();
    });

    const pingBtn = screen.getByTestId("test-connection-btn");
    fireEvent.click(pingBtn);

    await waitFor(() => {
      expect(desktopAgent.checkBackendHealth).toHaveBeenCalled();
      expect(screen.getByText("ONLINE")).toBeInTheDocument();
      expect(screen.getByText("Phase 10")).toBeInTheDocument();
    });
  });
});
