import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SystemObservabilityView } from "../components/System/SystemObservabilityView";
import { systemApi, type SystemHealthDetailed } from "../services/apiClient";

// Mock systemApi
vi.mock("../services/apiClient", async () => {
  const actual = await vi.importActual("../services/apiClient");
  return {
    ...actual,
    systemApi: {
      getHealth: vi.fn(),
      getDetailedHealth: vi.fn(),
    },
  };
});

describe("DevForge AI Frontend Phase 11: Production Observability & Health", () => {
  const mockHealthData: SystemHealthDetailed = {
    service: "devforge-ai-backend",
    phase: 11,
    overall_status: "healthy",
    environment: "production",
    python_version: "3.13.14",
    django_version: "5.2.19",
    platform: "Windows-10-10.0.19045-SP0",
    server_time_utc: new Date().toISOString(),
    components: {
      database: {
        status: "healthy",
        engine: "postgresql",
        latency_ms: 2.45,
      },
      storage: {
        status: "healthy",
        workspace_root: "E:/Devaloper/workspaces",
        total_gb: 512.0,
        used_gb: 128.5,
        free_gb: 383.5,
        percent_used: 25.1,
      },
      docker: {
        status: "healthy",
        is_available: true,
        version: "29.9.3",
        details: "Docker daemon active",
      },
      ai_provider: {
        status: "healthy",
        provider: "ollama",
        url: "http://localhost:11434",
        version: "0.5.1",
      },
      git: {
        status: "healthy",
        available: true,
        binary_path: "C:\\Program Files\\Git\\cmd\\git.exe",
      },
    },
  };

  beforeEach(() => {
    vi.clearAllMocks();
    (systemApi.getDetailedHealth as any).mockResolvedValue(mockHealthData);
  });

  it("renders System Observability dashboard with overall status badge and Phase 11", async () => {
    render(<SystemObservabilityView />);

    await waitFor(() => {
      expect(screen.getByText(/DevForge AI Production Observability & Health/i)).toBeInTheDocument();
      expect(screen.getByTestId("overall-status-badge")).toHaveTextContent("HEALTHY (Phase 11)");
    });

    expect(screen.getByTestId("refresh-health-btn")).toBeInTheDocument();
  });

  it("renders all infrastructure component cards with detailed metrics", async () => {
    render(<SystemObservabilityView />);

    await waitFor(() => {
      expect(screen.getByTestId("component-database")).toBeInTheDocument();
      expect(screen.getByTestId("component-storage")).toBeInTheDocument();
      expect(screen.getByTestId("component-docker")).toBeInTheDocument();
      expect(screen.getByTestId("component-ai")).toBeInTheDocument();
      expect(screen.getByTestId("component-git")).toBeInTheDocument();
      expect(screen.getByTestId("component-runtime")).toBeInTheDocument();
    });

    // Check database latency
    expect(screen.getByText("2.45 ms")).toBeInTheDocument();
    expect(screen.getByText("postgresql")).toBeInTheDocument();

    // Check storage free space
    expect(screen.getByText(/383.5 GB/)).toBeInTheDocument();

    // Check Docker status
    expect(screen.getByText("29.9.3")).toBeInTheDocument();
  });

  it("allows refreshing system health probes on button click", async () => {
    render(<SystemObservabilityView />);

    await waitFor(() => {
      expect(screen.getByTestId("overall-status-badge")).toBeInTheDocument();
      expect(screen.getByTestId("refresh-health-btn")).not.toBeDisabled();
    });

    fireEvent.click(screen.getByTestId("refresh-health-btn"));

    await waitFor(() => {
      expect(systemApi.getDetailedHealth).toHaveBeenCalledTimes(2);
    });
  });

  it("displays alert if fetching health probes encounters an error", async () => {
    (systemApi.getDetailedHealth as any).mockRejectedValueOnce(
      new Error("Gateway Timeout: Backend unreachable")
    );

    render(<SystemObservabilityView />);

    await waitFor(() => {
      expect(screen.getByTestId("health-error-alert")).toBeInTheDocument();
      expect(screen.getByText("Gateway Timeout: Backend unreachable")).toBeInTheDocument();
    });
  });
});
