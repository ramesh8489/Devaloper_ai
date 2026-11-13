import { render, screen, waitFor } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ProvidersPage } from "../pages/ProvidersPage";
import { WorkspaceContext } from "../context/WorkspaceContext";

describe("DevForge AI Frontend Phase 2", () => {
  it("renders ProvidersPage with execution mode switches and provider status cards", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/ai/execution-mode/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: { ai_execution_mode: "local_only" },
          }),
          { status: 200 }
        );
      }
      if (target.includes("/ai/providers/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: [
              {
                id: "prov-ollama-1",
                name: "ollama-local",
                display_name: "Ollama (Local Inference)",
                provider_type: "ollama",
                is_active: true,
                is_local: true,
                base_url: "http://localhost:11434",
                health_status: "online",
                models: [
                  {
                    id: "m-1",
                    name: "qwen2.5-coder:1.5b",
                    display_name: "Qwen 2.5 Coder 1.5B",
                    is_active: true,
                    context_window: 32768,
                  },
                ],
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
        <WorkspaceContext.Provider
          value={{
            projects: [],
            selectedProjectId: "",
            setSelectedProjectId: vi.fn(),
            models: [
              {
                id: "m-1",
                provider: "prov-1",
                provider_name: "ollama-local",
                provider_type: "ollama",
                is_local: true,
                model_id: "qwen2.5-coder:1.5b",
                display_name: "Qwen 2.5 Coder 1.5B",
                context_window: 32768,
                supports_tools: true,
                is_default: true,
                is_available: true,
              },
            ],
            selectedModelId: "m-1",
            setSelectedModelId: vi.fn(),
            globalSearch: "",
            setGlobalSearch: vi.fn(),
            refreshWorkspaceRefs: vi.fn().mockResolvedValue(undefined),
          }}
        >
          <ProvidersPage />
        </WorkspaceContext.Provider>
      </BrowserRouter>
    );

    expect(await screen.findByText("AI Providers & Execution Policy")).toBeInTheDocument();
    expect(screen.getAllByText(/LOCAL_ONLY/).length).toBeGreaterThan(0);
    expect(screen.getByText("HYBRID")).toBeInTheDocument();
    expect(screen.getByText(/CLOUD_ONLY/)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("ollama-local")).toBeInTheDocument();
    });

    vi.unstubAllGlobals();
  });
});
