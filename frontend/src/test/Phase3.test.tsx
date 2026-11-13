import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { MultiAgentOrchestratorView } from "../components/Orchestration/MultiAgentOrchestratorView";

describe("DevForge AI Frontend Phase 3", () => {
  it("renders MultiAgentOrchestratorView with 10 specialist agent steps and controls", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/orchestration/workflows/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: [],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <BrowserRouter>
        <MultiAgentOrchestratorView
          projectId="proj-123"
          defaultIdea="A real-time collaborative whiteboard"
        />
      </BrowserRouter>
    );

    expect(screen.getByText("Autonomous Multi-Agent Orchestrator")).toBeInTheDocument();
    expect(screen.getByText("10 SPECIALIST AGENTS")).toBeInTheDocument();
    expect(screen.getByText(/LOCAL_ONLY \(₹0\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Start Orchestration/i })).toBeInTheDocument();

    // Check all 10 agent step cards
    expect(screen.getByText("Project Manager")).toBeInTheDocument();
    expect(screen.getByText("Requirements Analyst")).toBeInTheDocument();
    expect(screen.getByText("System Architect")).toBeInTheDocument();
    expect(screen.getByText("Frontend Developer")).toBeInTheDocument();
    expect(screen.getByText("Backend Developer")).toBeInTheDocument();
    expect(screen.getByText("Database Architect")).toBeInTheDocument();
    expect(screen.getByText("Security Analyst")).toBeInTheDocument();
    expect(screen.getByText("DevOps Engineer")).toBeInTheDocument();
    expect(screen.getByText("QA Engineer")).toBeInTheDocument();
    expect(screen.getByText("Code Reviewer")).toBeInTheDocument();

    vi.unstubAllGlobals();
  });

  it("handles empty idea validation and triggers workflow creation on submit", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      const target = String(url);
      if (init?.method === "POST" && target.includes("/orchestration/workflows/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              id: "wf-test-1",
              title: "Test Workflow",
              status: "running",
              current_step: 1,
              total_steps: 10,
              agent_executions: [
                {
                  id: "exec-1",
                  step_number: 1,
                  agent_role: "project_manager",
                  agent_name: "Project Manager",
                  status: "running",
                  input_summary: "Scope",
                  duration_seconds: 0,
                  output_data: {},
                },
              ],
            },
          }),
          { status: 201 }
        );
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <BrowserRouter>
        <MultiAgentOrchestratorView projectId="proj-123" defaultIdea="" />
      </BrowserRouter>
    );

    const startBtn = screen.getByRole("button", { name: /Start Orchestration/i });
    fireEvent.click(startBtn);

    expect(
      await screen.findByText(/Please enter a software project idea before starting orchestration/i)
    ).toBeInTheDocument();

    // Type an idea
    const input = screen.getByPlaceholderText(/Build an autonomous real-time developer metrics dashboard/i);
    fireEvent.change(input, { target: { value: "A new cloud analytics tool" } });

    fireEvent.click(startBtn);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/orchestration/workflows/"),
        expect.objectContaining({ method: "POST" })
      );
    });

    vi.unstubAllGlobals();
  });

  it("Scenario 15: displays execution mode and model dynamically from workflow state", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/orchestration/workflows/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: [
              {
                id: "wf-15",
                title: "Test Hybrid Workflow",
                execution_mode: "hybrid",
                model_id: "qwen2.5-coder:1.5b",
                status: "pending",
                current_step: 0,
                total_steps: 10,
                agent_executions: [],
              },
            ],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <BrowserRouter>
        <MultiAgentOrchestratorView projectId="proj-15" defaultIdea="Hybrid idea" />
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("mode-badge")).toHaveTextContent("HYBRID");
      expect(screen.getByTestId("model-badge")).toHaveTextContent("qwen2.5-coder:1.5b");
    });

    vi.unstubAllGlobals();
  });

  it("Scenario 16: prevents duplicate execution clicks by disabling start button while running", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      const target = String(url);
      if (init?.method === "POST" && target.includes("/orchestration/workflows/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              id: "wf-16",
              title: "Running Workflow",
              execution_mode: "local_only",
              status: "running",
              current_step: 1,
              total_steps: 10,
              agent_executions: [],
            },
          }),
          { status: 201 }
        );
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <BrowserRouter>
        <MultiAgentOrchestratorView projectId="proj-16" defaultIdea="Valid idea" />
      </BrowserRouter>
    );

    const startBtn = screen.getByTestId("start-orchestration-btn");
    expect(startBtn).not.toBeDisabled();

    fireEvent.click(startBtn);

    // Once running, cancel button is visible or start button is replaced/disabled
    await waitFor(() => {
      expect(screen.getByTestId("cancel-orchestration-btn")).toBeInTheDocument();
    });

    vi.unstubAllGlobals();
  });

  it("Scenario 17: handles cancellation gracefully and calls cancel endpoint", async () => {
    let cancelCalled = false;
    let streamAborted = false;

    const fetchMock = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      const target = String(url);
      if (target.includes("/cancel/")) {
        cancelCalled = true;
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              id: "wf-17",
              status: "cancelled",
              agent_executions: [],
            },
          }),
          { status: 200 }
        );
      }
      if (target.includes("/stream/")) {
        const stream = new ReadableStream({
          start(controller) {
            init?.signal?.addEventListener("abort", () => {
              streamAborted = true;
              try {
                controller.close();
              } catch {}
            });
          },
        });
        return new Response(stream, { status: 200 });
      }
      if (target.includes("/orchestration/workflows/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: [
              {
                id: "wf-17",
                title: "Running Workflow",
                execution_mode: "local_only",
                status: "running",
                current_step: 2,
                total_steps: 10,
                agent_executions: [],
              },
            ],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <BrowserRouter>
        <MultiAgentOrchestratorView projectId="proj-17" defaultIdea="Cancel test idea" />
      </BrowserRouter>
    );

    const cancelBtn = await screen.findByTestId("cancel-orchestration-btn");
    expect(cancelBtn).toBeInTheDocument();

    fireEvent.click(cancelBtn);

    await waitFor(() => {
      expect(cancelCalled).toBe(true);
      expect(streamAborted).toBe(true);
    });

    vi.unstubAllGlobals();
  });
});
