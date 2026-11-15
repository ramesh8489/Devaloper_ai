import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LivePreviewWorkspaceView } from "../components/Preview/LivePreviewWorkspaceView";
import { previewApi, browserApi } from "../services/apiClient";
import type {
  AppDetection,
  BrowserConsoleLog,
  BrowserScreenshot,
  BrowserSession,
  BrowserTask,
  PreviewSession,
} from "../types/api";

// Mock API clients
vi.mock("../services/apiClient", () => ({
  previewApi: {
    detect: vi.fn(),
    launch: vi.fn(),
    list: vi.fn(),
    getStatus: vi.fn(),
    stop: vi.fn(),
    getLogs: vi.fn(),
  },
  browserApi: {
    createSession: vi.fn(),
    listSessions: vi.fn(),
    getSession: vi.fn(),
    closeSession: vi.fn(),
    runTask: vi.fn(),
    listTasks: vi.fn(),
    getScreenshots: vi.fn(),
    getLogs: vi.fn(),
  },
}));

describe("DevForge AI Frontend Phase 7: Live Preview & Browser Automation", () => {
  const projectId = "test-phase7-proj-123";

  const mockDetection: AppDetection = {
    project_id: projectId,
    runtime: "python3",
    entry_command: ["python", "-m", "http.server", "8000"],
    container_port: 8000,
    description: "Static HTML web preview",
  };

  const mockRunningPreview: PreviewSession = {
    id: "preview-sess-01",
    project: projectId,
    user: "u-1",
    container_id: "cont-12345",
    container_name: "devforge-preview-01",
    host_port: 42100,
    container_port: 8000,
    preview_url: "http://127.0.0.1:42100",
    runtime: "python3",
    entry_file: "index.html",
    command: "python -m http.server 8000",
    status: "running",
    is_healthy: true,
    error_message: "",
    started_at: new Date().toISOString(),
    stopped_at: null,
  };

  const mockBrowserSession: BrowserSession = {
    id: "browser-sess-01",
    preview_session: "preview-sess-01",
    preview_url: "http://127.0.0.1:42100",
    user: "u-1",
    status: "active",
    viewport_width: 1280,
    viewport_height: 720,
    created_at: new Date().toISOString(),
    closed_at: null,
  };

  const mockScreenshots: BrowserScreenshot[] = [
    {
      id: "sc-01",
      browser_session: "browser-sess-01",
      task: "task-01",
      caption: "Homepage Capture",
      image_base64: "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
      file_path: "/workspaces/screenshots/sc1.png",
      width: 1280,
      height: 720,
      created_at: new Date().toISOString(),
    },
  ];

  const mockConsoleLogs: BrowserConsoleLog[] = [
    {
      id: "log-01",
      browser_session: "browser-sess-01",
      task: "task-01",
      log_type: "error",
      text: "Failed to load resource: 404 (File not found)",
      location: "http://127.0.0.1:42100/bundle.js:10",
      timestamp: "2026-11-15T10:00:00Z",
      created_at: new Date().toISOString(),
    },
    {
      id: "log-02",
      browser_session: "browser-sess-01",
      task: "task-01",
      log_type: "info",
      text: "App mounted successfully",
      location: "console",
      timestamp: "2026-11-15T10:00:01Z",
      created_at: new Date().toISOString(),
    },
  ];

  const mockTasks: BrowserTask[] = [
    {
      id: "task-01",
      browser_session: "browser-sess-01",
      task_type: "full_ui_test",
      status: "completed",
      target_url: "http://127.0.0.1:42100",
      input_actions: [],
      result_summary: "Page 'Welcome' (15 elements)",
      dom_inspection: {
        url: "http://127.0.0.1:42100",
        title: "Welcome",
        dom_elements_count: 15,
        headings: ["Welcome to DevForge"],
        buttons_count: 2,
        inputs_count: 1,
        links_count: 3,
        console_errors_count: 1,
      },
      duration_ms: 1250,
      error_message: "",
      created_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();

    vi.mocked(previewApi.detect).mockResolvedValue(mockDetection);

    vi.mocked(previewApi.list).mockResolvedValue([]);

    vi.mocked(browserApi.listSessions).mockResolvedValue([]);

    vi.mocked(browserApi.getScreenshots).mockResolvedValue([]);

    vi.mocked(browserApi.getLogs).mockResolvedValue([]);

    vi.mocked(browserApi.listTasks).mockResolvedValue([]);

    vi.mocked(previewApi.getLogs).mockResolvedValue({
      session_id: "preview-sess-01",
      logs: "Container output initialized.",
      tail: 200,
    });
  });

  it("renders offline initial state with detected application runtime", async () => {
    render(<LivePreviewWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByText("Live Preview & Browser Studio")).toBeInTheDocument();
      expect(screen.getByText("Application Preview Offline")).toBeInTheDocument();
      expect(screen.getByText(/Static HTML web preview/)).toBeInTheDocument();
    });

    expect(screen.getByText("Launch Application Preview")).toBeInTheDocument();
  });

  it("launches preview container and displays running status with loopback URL", async () => {
    vi.mocked(previewApi.launch).mockResolvedValue(mockRunningPreview);

    vi.mocked(browserApi.createSession).mockResolvedValue(mockBrowserSession);

    render(<LivePreviewWorkspaceView projectId={projectId} />);

    const launchBtn = await screen.findByText("Launch Application Preview");
    fireEvent.click(launchBtn);

    await waitFor(() => {
      expect(previewApi.launch).toHaveBeenCalledWith({
        project_id: projectId,
        timeout_seconds: 12,
      });
      expect(browserApi.createSession).toHaveBeenCalledWith({
        preview_session_id: "preview-sess-01",
        viewport_width: 1280,
        viewport_height: 720,
      });
    });

    await waitFor(() => {
      expect(screen.getByText("RUNNING")).toBeInTheDocument();
      expect(screen.getByText("HEALTHY")).toBeInTheDocument();
      expect(screen.getByText("42100")).toBeInTheDocument();
      expect(screen.getByTitle("DevForge Application Live Preview")).toBeInTheDocument();
    });
  });

  it("executes browser automation task on active session", async () => {
    vi.mocked(previewApi.list).mockResolvedValue([mockRunningPreview]);

    vi.mocked(browserApi.listSessions).mockResolvedValue([mockBrowserSession]);

    vi.mocked(browserApi.runTask).mockResolvedValue(mockTasks[0]);

    render(<LivePreviewWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByText("RUNNING")).toBeInTheDocument();
    });

    const testBtn = screen.getByText(/Run UI Test/);
    fireEvent.click(testBtn);

    await waitFor(() => {
      expect(browserApi.runTask).toHaveBeenCalledWith(
        "browser-sess-01",
        expect.objectContaining({
          task_type: "full_ui_test",
          target_url: "http://127.0.0.1:42100",
        })
      );
    });
  });

  it("switches tabs and displays screenshot gallery, console logs, and container logs", async () => {
    vi.mocked(previewApi.list).mockResolvedValue([mockRunningPreview]);

    vi.mocked(browserApi.listSessions).mockResolvedValue([mockBrowserSession]);

    vi.mocked(browserApi.getScreenshots).mockResolvedValue(mockScreenshots);

    vi.mocked(browserApi.getLogs).mockResolvedValue(mockConsoleLogs);

    vi.mocked(browserApi.listTasks).mockResolvedValue(mockTasks);

    render(<LivePreviewWorkspaceView projectId={projectId} />);

    // 1. Gallery Tab
    const galleryTabBtn = await screen.findByText(/Screenshot Gallery/);
    fireEvent.click(galleryTabBtn);

    await waitFor(() => {
      expect(screen.getByText("Homepage Capture")).toBeInTheDocument();
      expect(screen.getByAltText("Homepage Capture")).toBeInTheDocument();
    });

    // 2. Console Tab
    const consoleTabBtn = screen.getByText(/Console & Network Logs/);
    fireEvent.click(consoleTabBtn);

    await waitFor(() => {
      expect(screen.getByText("Failed to load resource: 404 (File not found)")).toBeInTheDocument();
      expect(screen.getByText("App mounted successfully")).toBeInTheDocument();
    });

    // 3. Container Logs Tab
    const containerLogsTabBtn = screen.getByText("📄 Container Logs");
    fireEvent.click(containerLogsTabBtn);

    await waitFor(() => {
      expect(screen.getByText("Container output initialized.")).toBeInTheDocument();
    });

    // 4. Tasks Tab
    const tasksTabBtn = screen.getByText(/Task History/);
    fireEvent.click(tasksTabBtn);

    await waitFor(() => {
      expect(screen.getByText("full_ui_test")).toBeInTheDocument();
      expect(screen.getByText("Page 'Welcome' (15 elements)")).toBeInTheDocument();
    });
  });

  it("stops preview container and closes browser session gracefully", async () => {
    vi.mocked(previewApi.list).mockResolvedValue([mockRunningPreview]);

    vi.mocked(browserApi.listSessions).mockResolvedValue([mockBrowserSession]);

    vi.mocked(previewApi.stop).mockResolvedValue({
      ...mockRunningPreview,
      status: "stopped",
      is_healthy: false,
    });

    vi.mocked(browserApi.closeSession).mockResolvedValue({
      ...mockBrowserSession,
      status: "closed",
    });

    render(<LivePreviewWorkspaceView projectId={projectId} />);

    const stopBtn = await screen.findByText("■ Stop Container");
    fireEvent.click(stopBtn);

    await waitFor(() => {
      expect(previewApi.stop).toHaveBeenCalledWith("preview-sess-01");
      expect(browserApi.closeSession).toHaveBeenCalledWith("browser-sess-01");
    });
  });
});
