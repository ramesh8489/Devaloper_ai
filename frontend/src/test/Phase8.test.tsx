import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { VersionControlWorkspaceView } from "../components/VersionControl/VersionControlWorkspaceView";
import { vcsApi } from "../services/apiClient";
import type {
  GitCheckpoint,
  GitCommitInfo,
  GitDiffEntry,
  GitOperation,
  GitRepoStatus,
  RollbackPreview,
  RollbackResult,
} from "../types/api";

// Mock apiClient
vi.mock("../services/apiClient", () => ({
  vcsApi: {
    getStatus: vi.fn(),
    init: vi.fn(),
    getCommits: vi.fn(),
    getDiff: vi.fn(),
    listCheckpoints: vi.fn(),
    createCheckpoint: vi.fn(),
    previewRollback: vi.fn(),
    applyRollback: vi.fn(),
    listOperations: vi.fn(),
  },
}));

describe("DevForge AI Frontend Phase 8: Version Control & Checkpoint Studio", () => {
  const projectId = "test-phase8-project-id";

  const mockRepoStatus: GitRepoStatus = {
    is_git_repo: true,
    branch: "main",
    head_commit: "a1b2c3d4e5f67890123456789abcdef012345678",
    head_commit_short: "a1b2c3d4",
    head_commit_message: "Add core features",
    is_clean: true,
    staged_files: [],
    unstaged_files: [],
    untracked_files: [],
    total_commits: 4,
  };

  const mockCheckpoints: GitCheckpoint[] = [
    {
      id: "cp-01",
      project_id: projectId,
      commit_hash: "a1b2c3d4e5f67890123456789abcdef012345678",
      short_hash: "a1b2c3d4",
      tag_name: "checkpoint-a1b2c3d4",
      trigger_reason: "manual",
      message: "Initial working foundation",
      user_name: "admin",
      associated_id: "",
      affected_files: ["src/App.tsx", "README.md"],
      created_at: new Date().toISOString(),
    },
    {
      id: "cp-02",
      project_id: projectId,
      commit_hash: "b2c3d4e5f67890123456789abcdef012345678a",
      short_hash: "b2c3d4e5",
      tag_name: "checkpoint-b2c3d4e5",
      trigger_reason: "pre_codegen",
      message: "Pre-codegen checkpoint for session gen-1",
      user_name: "admin",
      associated_id: "gen-1",
      affected_files: ["src/services/api.ts"],
      created_at: new Date().toISOString(),
    },
  ];

  const mockCommits: GitCommitInfo[] = [
    {
      commit_hash: "a1b2c3d4e5f67890123456789abcdef012345678",
      short_hash: "a1b2c3d4",
      author_name: "DevForge AI",
      author_email: "agent@devforge.local",
      timestamp: new Date().toISOString(),
      message: "Add core features",
      parent_hashes: [],
    },
  ];

  const mockDiffs: GitDiffEntry[] = [
    {
      file_path: "src/calc.ts",
      change_type: "modified",
      diff_content: "--- a/src/calc.ts\n+++ b/src/calc.ts\n@@ -1,2 +1,3 @@\n+export const multiply = (a, b) => a * b;\n",
      additions: 1,
      deletions: 0,
    },
  ];

  const mockOperations: GitOperation[] = [
    {
      id: "op-01",
      project_id: projectId,
      operation_type: "checkpoint",
      status: "succeeded",
      details: { message: "Initial working foundation" },
      error_message: "",
      initiated_by_name: "admin",
      created_at: new Date().toISOString(),
    },
  ];

  const mockRollbackPreview: RollbackPreview = {
    target_checkpoint_id: "cp-01",
    target_commit: "a1b2c3d4e5f67890123456789abcdef012345678",
    target_commit_short: "a1b2c3d4",
    target_commit_message: "Initial working foundation",
    current_commit: "b2c3d4e5f67890123456789abcdef012345678a",
    current_commit_short: "b2c3d4e5",
    affected_files: ["src/services/api.ts"],
    diffs: mockDiffs,
    has_uncommitted_changes: false,
    safe_to_rollback: true,
    warning_message: "",
  };

  const mockRollbackResult: RollbackResult = {
    success: true,
    target_commit: "a1b2c3d4e5f67890123456789abcdef012345678",
    new_commit: "c3d4e5f67890123456789abcdef012345678a1b",
    safety_checkpoint_id: "safety-cp-123",
    affected_files: ["src/services/api.ts"],
    message: "Successfully rolled back project to checkpoint a1b2c3d4.",
  };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(vcsApi.getStatus).mockResolvedValue(mockRepoStatus);
    vi.mocked(vcsApi.listCheckpoints).mockResolvedValue(mockCheckpoints);
    vi.mocked(vcsApi.getCommits).mockResolvedValue(mockCommits);
    vi.mocked(vcsApi.getDiff).mockResolvedValue(mockDiffs);
    vi.mocked(vcsApi.listOperations).mockResolvedValue(mockOperations);
    vi.mocked(vcsApi.previewRollback).mockResolvedValue(mockRollbackPreview);
    vi.mocked(vcsApi.applyRollback).mockResolvedValue(mockRollbackResult);
  });

  it("renders repository status bar with branch, commit, and clean badges", async () => {
    render(<VersionControlWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByText("Version Control & Checkpoints")).toBeInTheDocument();
      expect(screen.getByText("branch: main")).toBeInTheDocument();
      expect(screen.getByText("HEAD: a1b2c3d4")).toBeInTheDocument();
      expect(screen.getByText("Clean")).toBeInTheDocument();
    });
  });

  it("displays existing checkpoints with trigger badges and metadata", async () => {
    render(<VersionControlWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByText("Initial working foundation")).toBeInTheDocument();
      expect(screen.getByText("Pre-codegen checkpoint for session gen-1")).toBeInTheDocument();
      expect(screen.getByText("Pre-CodeGen")).toBeInTheDocument();
      expect(screen.getByText("Manual")).toBeInTheDocument();
    });
  });

  it("opens create checkpoint modal and triggers checkpoint creation", async () => {
    vi.mocked(vcsApi.createCheckpoint).mockResolvedValue({
      id: "cp-new",
      project_id: projectId,
      commit_hash: "new123",
      short_hash: "new123",
      tag_name: "checkpoint-new123",
      trigger_reason: "manual",
      message: "Refactored UI components",
      associated_id: "",
      affected_files: [],
      created_at: new Date().toISOString(),
    });

    render(<VersionControlWorkspaceView projectId={projectId} />);

    const createBtn = await screen.findByTestId("create-checkpoint-btn");
    fireEvent.click(createBtn);

    expect(screen.getByText("Create Manual Checkpoint")).toBeInTheDocument();

    const input = screen.getByPlaceholderText(/Working state before refactoring/);
    fireEvent.change(input, { target: { value: "Refactored UI components" } });

    const submitBtn = screen.getByTestId("submit-checkpoint-btn");
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(vcsApi.createCheckpoint).toHaveBeenCalledWith(projectId, {
        message: "Refactored UI components",
        trigger_reason: "manual",
      });
    });
  });

  it("switches to Commit History and Changes tabs to view logs and diffs", async () => {
    render(<VersionControlWorkspaceView projectId={projectId} />);

    // 1. Commits Tab
    const commitsTab = await screen.findByTestId("tab-commits");
    fireEvent.click(commitsTab);

    await waitFor(() => {
      expect(screen.getByText("Add core features")).toBeInTheDocument();
      expect(screen.getByText(/DevForge AI/)).toBeInTheDocument();
    });

    // 2. Changes Tab
    const changesTab = screen.getByTestId("tab-changes");
    fireEvent.click(changesTab);

    await waitFor(() => {
      expect(screen.getByText("src/calc.ts")).toBeInTheDocument();
      expect(screen.getByText("+1")).toBeInTheDocument();
    });
  });

  it("opens safe rollback modal, enforces explicit CONFIRM input, and executes rollback", async () => {
    render(<VersionControlWorkspaceView projectId={projectId} />);

    const rollbackBtns = await screen.findAllByText("Rollback");
    fireEvent.click(rollbackBtns[0]);

    await waitFor(() => {
      expect(vcsApi.previewRollback).toHaveBeenCalledWith(projectId, "cp-01");
      expect(screen.getByText("Safe Rollback Confirmation")).toBeInTheDocument();
      expect(screen.getByText("src/services/api.ts")).toBeInTheDocument();
    });

    // Button should be disabled until CONFIRM is typed
    const confirmBtn = screen.getByText("Confirm & Restore Checkpoint");
    expect(confirmBtn).toBeDisabled();

    // Type arbitrary text -> still disabled
    const confirmInput = screen.getByPlaceholderText("CONFIRM");
    fireEvent.change(confirmInput, { target: { value: "yes" } });
    expect(confirmBtn).toBeDisabled();

    // Type CONFIRM -> enabled
    fireEvent.change(confirmInput, { target: { value: "CONFIRM" } });
    expect(confirmBtn).not.toBeDisabled();

    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(vcsApi.applyRollback).toHaveBeenCalledWith(projectId, {
        checkpoint_id: "cp-01",
        confirmation: "CONFIRM",
      });
      expect(screen.getByText("Rollback Succeeded")).toBeInTheDocument();
    });
  });
});
