import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ExecutionConsole } from "../components/Execution/ExecutionConsole";

describe("DevForge AI Frontend Phase 5: Secure Execution Console", () => {
  const mockDockerStatus = {
    is_available: true,
    server_version: "29.9.3",
    api_version: "1.56",
    os_type: "linux",
    is_linux: true,
    containers_running: 1,
    images_count: 3,
    error_detail: "",
  };

  const mockRuntimes = [
    {
      id: "python3",
      display_name: "Python 3.13 (Slim)",
      image: "python:3.13-slim",
      default_command_prefix: ["python", "-u"],
      allowed_extensions: [".py"],
      description: "Official Python 3.13 Linux sandbox",
    },
    {
      id: "node20",
      display_name: "Node.js 20 (Slim)",
      image: "node:20-slim",
      default_command_prefix: ["node"],
      allowed_extensions: [".js", ".mjs"],
      description: "Official Node.js 20 Linux sandbox",
    },
  ];

  const mockExecutionSuccess = {
    id: "exec-success-01",
    project: "proj-1",
    environment: "docker",
    runtime: "python3",
    entry_file: "main.py",
    command: "python3 main.py",
    status: "succeeded",
    requires_approval: false,
    container_id: "devforge-exec-exec-succ",
    is_timeout: false,
    error_message: "",
    stdout: "DevForge Phase 5 Docker OK\nExecution complete.",
    stderr: "",
    exit_code: 0,
    duration_ms: 450,
    resource_limits: { memory_limit_mb: 256, cpu_quota: 0.5 },
    started_at: new Date().toISOString(),
    completed_at: new Date().toISOString(),
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };

  it("renders ExecutionConsole with active Docker status and runtime options", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/executions/docker/status/")) {
        return new Response(JSON.stringify({ success: true, data: mockDockerStatus }), { status: 200 });
      }
      if (target.includes("/executions/runtimes/")) {
        return new Response(JSON.stringify({ success: true, data: mockRuntimes }), { status: 200 });
      }
      if (target.includes("/executions/")) {
        return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <ExecutionConsole
        projectId="proj-1"
        projectFiles={[{ path: "main.py", is_directory: false }]}
      />
    );

    await waitFor(() => {
      expect(screen.getByText(/Docker Engine v29.9.3/i)).toBeInTheDocument();
      expect(screen.getByText(/Python 3.13 \(Slim\)/i)).toBeInTheDocument();
      expect(screen.getByText(/Node\.js 20 \(Slim\)/i)).toBeInTheDocument();
    });

    expect(screen.getByRole("button", { name: /Run in Sandbox/i })).toBeEnabled();
  });

  it("displays strict warning banner and disables Run button when Docker is offline", async () => {
    const offlineStatus = {
      is_available: false,
      server_version: "",
      api_version: "",
      os_type: "",
      is_linux: false,
      containers_running: 0,
      images_count: 0,
      error_detail: "Docker daemon connection failed: daemon offline",
    };

    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/executions/docker/status/")) {
        return new Response(JSON.stringify({ success: true, data: offlineStatus }), { status: 200 });
      }
      if (target.includes("/executions/runtimes/")) {
        return new Response(JSON.stringify({ success: true, data: mockRuntimes }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <ExecutionConsole
        projectId="proj-1"
        projectFiles={[{ path: "main.py", is_directory: false }]}
      />
    );

    await waitFor(() => {
      expect(screen.getByText(/Docker Offline \/ Disabled/i)).toBeInTheDocument();
      expect(screen.getByText(/Docker Sandbox is currently unavailable/i)).toBeInTheDocument();
      expect(
        screen.getByText(/Strict Security Policy: AI-generated code will NEVER be executed directly on the Windows host/i)
      ).toBeInTheDocument();
    });

    const runBtn = screen.getByRole("button", { name: /Run in Sandbox/i });
    expect(runBtn).toBeDisabled();
  });

  it("triggers container execution and displays terminal stdout and exit code", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      const target = String(url);
      if (target.includes("/executions/docker/status/")) {
        return new Response(JSON.stringify({ success: true, data: mockDockerStatus }), { status: 200 });
      }
      if (target.includes("/executions/runtimes/")) {
        return new Response(JSON.stringify({ success: true, data: mockRuntimes }), { status: 200 });
      }
      if (target.includes("/executions/") && init?.method === "POST") {
        return new Response(JSON.stringify({ success: true, data: mockExecutionSuccess }), { status: 201 });
      }
      if (target.includes("/executions/")) {
        return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <ExecutionConsole
        projectId="proj-1"
        projectFiles={[{ path: "main.py", is_directory: false }]}
      />
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Run in Sandbox/i })).toBeEnabled();
    });

    fireEvent.click(screen.getByRole("button", { name: /Run in Sandbox/i }));

    await waitFor(() => {
      expect(screen.getByText(/DevForge Phase 5 Docker OK/i)).toBeInTheDocument();
      expect(screen.getByText(/Exit 0/i)).toBeInTheDocument();
      expect(screen.getByText(/450 ms/i)).toBeInTheDocument();
    });
  });

  it("renders non-zero exit code and stderr on execution failure", async () => {
    const mockExecutionFailure = {
      ...mockExecutionSuccess,
      id: "exec-fail-02",
      status: "failed",
      exit_code: 42,
      stdout: "",
      stderr: "Fatal runtime traceback error on line 12",
      error_message: "Process terminated with non-zero exit code: 42",
      duration_ms: 120,
    };

    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/executions/docker/status/")) {
        return new Response(JSON.stringify({ success: true, data: mockDockerStatus }), { status: 200 });
      }
      if (target.includes("/executions/runtimes/")) {
        return new Response(JSON.stringify({ success: true, data: mockRuntimes }), { status: 200 });
      }
      if (target.includes("/executions/")) {
        return new Response(JSON.stringify({ success: true, data: [mockExecutionFailure] }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <ExecutionConsole
        projectId="proj-1"
        projectFiles={[{ path: "main.py", is_directory: false }]}
      />
    );

    await waitFor(() => {
      expect(screen.getByText(/Exit 42/i)).toBeInTheDocument();
      expect(screen.getByText(/Fatal runtime traceback error/i)).toBeInTheDocument();
      expect(screen.getByText(/Process terminated with non-zero exit code: 42/i)).toBeInTheDocument();
    });
  });
});
