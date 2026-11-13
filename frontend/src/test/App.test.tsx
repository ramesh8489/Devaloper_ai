import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "../App";

describe("DevForge AI Frontend Phase 1", () => {
  it("renders authentication landing page when no session token exists", async () => {
    localStorage.clear();
    render(<App />);
    expect(await screen.findByText(/Describe Your Idea\./i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign In to DevForge AI/i })).toBeInTheDocument();
  });

  it("renders authenticated workspace shell with required sidebar navigation", async () => {
    localStorage.setItem("devforge_access_token", "fake-jwt-for-component-test");
    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/auth/me/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              id: "u1",
              username: "devuser",
              email: "dev@example.com",
              role: "developer",
              profile: { display_name: "Dev User", default_workspace_mode: "cloud" },
            },
          }),
          { status: 200 }
        );
      }
      if (target.includes("/projects/dashboard/summary/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              stats: {
                total_projects: 2,
                active_projects: 1,
                completed_projects: 1,
                registered_agents: 10,
                active_agent_tasks: 0,
              },
              recent_projects: [],
              recent_executions: [],
              recent_activities: [],
              resource_usage: { total_tokens: 0, prompt_tokens: 0, completion_tokens: 0 },
            },
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    expect(await screen.findByText("Developer Command Center")).toBeInTheDocument();
    const sidebar = screen.getByLabelText("Primary Navigation");
    for (const navLabel of [
      "Dashboard",
      "My Projects",
      "New Project",
      "AI Workspace",
      "AI Agents",
      "Model Providers",
      "Code Editor",
      "Execution History",
      "Git History",
      "Settings",
    ]) {
      expect(within(sidebar).getByRole("link", { name: navLabel })).toBeInTheDocument();
    }
    vi.unstubAllGlobals();
  });
});
