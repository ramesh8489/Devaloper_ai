import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { CodeGenerationWorkspaceView } from "../components/CodeGen/CodeGenerationWorkspaceView";

describe("DevForge AI Frontend Phase 4", () => {
  const mockSession = {
    id: "session-123",
    title: "CodeGen: Order Processing",
    status: "ready_for_review",
    execution_mode: "local_only",
    model_id: "qwen2.5-coder:1.5b",
    cloud_consent: false,
    user_instructions: "Generate order service",
    manifest_data: {
      files: [
        {
          path: "backend/orders.py",
          operation: "create",
          language: "python",
          purpose: "Order business logic",
        },
      ],
    },
    files: [
      {
        id: "file-1",
        path: "backend/orders.py",
        operation: "create",
        language: "python",
        original_content: "",
        generated_content: "def process_order(): return True\n",
        original_hash: "",
        generated_hash: "hash123",
        diff_content: "--- /dev/null\n+++ b/backend/orders.py\n@@ -0,0 +1,1 @@\n+def process_order(): return True",
        added_lines: 1,
        removed_lines: 0,
        is_valid: true,
        validation_errors: [],
        status: "generated",
      },
    ],
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };

  it("renders CodeGenerationWorkspaceView with manifest and diff controls", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/codegen/sessions/")) {
        return new Response(JSON.stringify({ success: true, data: [mockSession] }), { status: 200 });
      }
      if (target.includes("/orchestration/workflows/")) {
        return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <BrowserRouter>
        <CodeGenerationWorkspaceView projectId="proj-1" projectName="ShopApp" />
      </BrowserRouter>
    );

    expect(
      await screen.findByText("Autonomous Code Generator & Workspace Modifier")
    ).toBeInTheDocument();
    expect(screen.getByText("Blueprint & Task Ingestion")).toBeInTheDocument();
    expect(screen.getByText("Planned File Manifest")).toBeInTheDocument();
    expect(screen.getAllByText("backend/orders.py").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("CREATE").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("User Review & Safety Gate")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Approve/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Reject/i })).toBeInTheDocument();

    vi.unstubAllGlobals();
  });

  it("disables Apply button until changes are explicitly approved", async () => {
    const pendingSession = { ...mockSession, status: "ready_for_review" };

    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/codegen/sessions/")) {
        return new Response(JSON.stringify({ success: true, data: [pendingSession] }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <BrowserRouter>
        <CodeGenerationWorkspaceView projectId="proj-1" />
      </BrowserRouter>
    );

    const applyBtn = await screen.findByRole("button", { name: /Apply Changes to Workspace/i });
    expect(applyBtn).toBeDisabled();

    vi.unstubAllGlobals();
  });

  it("handles user approval and enables apply action", async () => {
    let currentStatus = "ready_for_review";

    const fetchMock = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      const target = String(url);
      if (init?.method === "POST" && target.includes("/approve/")) {
        currentStatus = "approved";
        return new Response(
          JSON.stringify({
            success: true,
            data: { id: "appr-1", decision: "approved", approved_hashes: { "backend/orders.py": "hash123" } },
          }),
          { status: 200 }
        );
      }
      if (target.includes("/codegen/sessions/session-123/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: { ...mockSession, status: currentStatus },
          }),
          { status: 200 }
        );
      }
      if (target.includes("/codegen/sessions/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: [{ ...mockSession, status: currentStatus }],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <BrowserRouter>
        <CodeGenerationWorkspaceView projectId="proj-1" />
      </BrowserRouter>
    );

    const approveBtn = await screen.findByRole("button", { name: /Approve/i });
    expect(approveBtn).not.toBeDisabled();

    fireEvent.click(approveBtn);

    await waitFor(() => {
      expect(
        screen.getByText(/Changes approved! Content hashes bound. Ready to apply to workspace./i)
      ).toBeInTheDocument();
    });

    const applyBtn = screen.getByRole("button", { name: /Apply Changes to Workspace/i });
    expect(applyBtn).not.toBeDisabled();

    vi.unstubAllGlobals();
  });
});
