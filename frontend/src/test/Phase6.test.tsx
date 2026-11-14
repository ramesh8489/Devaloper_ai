import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { TestDebuggerWorkspaceView } from "../components/Testing/TestDebuggerWorkspaceView";

describe("DevForge AI Frontend Phase 6: Automated Testing & AI-Powered Debugger", () => {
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

  const mockFrameworks = [
    {
      id: "pytest",
      display_name: "pytest (Python)",
      runtime: "python3",
      default_command: "python -m pytest -v",
      config_files: ["pytest.ini"],
      description: "Leading Python test framework",
    },
    {
      id: "unittest",
      display_name: "unittest",
      runtime: "python3",
      default_command: "python -m unittest discover",
      config_files: [],
      description: "Standard library unit testing",
    },
  ];

  const mockDiscovery = {
    id: "disc-01",
    project: "proj-1",
    detected_framework: "pytest",
    test_framework_version: "pytest 9.2.0",
    total_test_files: 2,
    config_files: ["pytest.ini"],
    inventory: {
      detected_framework: "pytest",
      test_framework_version: "pytest 9.2.0",
      config_files_found: ["pytest.ini"],
      test_files: [
        { path: "tests/test_calc.py", line_count: 25, framework_hints: ["pytest"] },
        { path: "tests/test_api.py", line_count: 40, framework_hints: ["pytest"] },
      ],
      total_test_files: 2,
      detection_notes: "Discovered via pytest.ini",
      recommended_command: "python -m pytest -v",
    },
    created_at: new Date().toISOString(),
  };

  const mockTestRun = {
    id: "run-01",
    project: "proj-1",
    plan: null,
    framework: "pytest",
    command: "python -m pytest -v tests/test_calc.py",
    status: "failed",
    total_tests: 2,
    passed_tests: 1,
    failed_tests: 1,
    skipped_tests: 0,
    duration_ms: 120,
    stdout: "tests/test_calc.py::test_add PASSED\ntests/test_calc.py::test_sub FAILED",
    stderr: "",
    exit_code: 1,
    container_id: "devforge-test-run-01",
    error_message: "",
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };

  const mockTestCases = [
    {
      id: "case-01",
      test_run: "run-01",
      name: "test_add",
      file_path: "tests/test_calc.py",
      status: "passed",
      duration_ms: 45,
      error_message: "",
      stack_trace: "",
      created_at: new Date().toISOString(),
    },
    {
      id: "case-02",
      test_run: "run-01",
      name: "test_sub",
      file_path: "tests/test_calc.py",
      status: "failed",
      duration_ms: 75,
      error_message: "AssertionError: assert 5 - 2 == 4",
      stack_trace: "tests/test_calc.py:12: AssertionError\nassert 3 == 4",
      created_at: new Date().toISOString(),
    },
  ];

  const mockDebugSession = {
    id: "session-01",
    project: "proj-1",
    initial_test_run: "run-01",
    status: "active",
    current_attempt: 1,
    max_attempts: 3,
    analyses: [],
    proposals: [],
    attempts: [],
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };

  const mockAnalysis = {
    id: "analysis-01",
    debugging_session: "session-01",
    test_case: "case-02",
    target_test_case: "test_sub",
    failure_summary: "AssertionError in test_sub: expected 4, got 3",
    root_cause_hypothesis: "Subtraction logic in calc.py uses incorrect expected constant",
    relevant_source_file: "calc.py",
    relevant_function: "subtract",
    suggested_correction: "Correct calculation to return a - b",
    confidence_level: "high",
    model_id: "qwen2.5-coder:1.5b",
    created_at: new Date().toISOString(),
  };

  const mockProposal = {
    id: "prop-01",
    debugging_session: "session-01",
    failure_analysis: "analysis-01",
    proposal_number: 1,
    explanation: "Fix return value in subtract function",
    changes: [
      {
        path: "calc.py",
        operation: "modify",
        content: "def subtract(a, b):\n    return a - b\n",
        original_hash: "hash1",
        proposed_hash: "hash2",
      },
    ],
    diffs: [
      {
        path: "calc.py",
        operation: "modify",
        unified_diff: "--- calc.py\n+++ calc.py\n-    return a + b\n+    return a - b",
        lines_added: 1,
        lines_removed: 1,
      },
    ],
    status: "proposed",
    approved_hashes: { "calc.py": "hash2" },
    decision_notes: "",
    target_test_case: "test_sub",
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };

  it("renders TestDebuggerWorkspaceView with Docker status and test execution controls", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/executions/docker/status/")) {
        return new Response(JSON.stringify({ success: true, data: mockDockerStatus }), { status: 200 });
      }
      if (target.includes("/testing/frameworks/")) {
        return new Response(JSON.stringify({ success: true, data: mockFrameworks }), { status: 200 });
      }
      if (target.includes("/testing/discovery/")) {
        return new Response(JSON.stringify({ success: true, data: mockDiscovery }), { status: 201 });
      }
      if (target.includes("/testing/plans/")) {
        return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
      }
      if (target.includes("/results/")) {
        return new Response(JSON.stringify({ success: true, data: mockTestCases }), { status: 200 });
      }
      if (target.includes("/testing/runs/")) {
        return new Response(JSON.stringify({ success: true, data: [mockTestRun] }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(<TestDebuggerWorkspaceView projectId="proj-1" />);

    await waitFor(() => {
      expect(screen.getByText(/Automated Testing & AI Debugger/i)).toBeInTheDocument();
      expect(screen.getByText(/Docker Linux Sandbox/i)).toBeInTheDocument();
    });

    // Check Run Tests button is enabled
    expect(screen.getByTestId("run-tests-btn")).toBeEnabled();
  });

  it("displays test outcomes, failure details, and AI Debug button", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const target = String(url);
      if (target.includes("/executions/docker/status/")) {
        return new Response(JSON.stringify({ success: true, data: mockDockerStatus }), { status: 200 });
      }
      if (target.includes("/testing/frameworks/")) {
        return new Response(JSON.stringify({ success: true, data: mockFrameworks }), { status: 200 });
      }
      if (target.includes("/testing/discovery/")) {
        return new Response(JSON.stringify({ success: true, data: mockDiscovery }), { status: 201 });
      }
      if (target.includes("/testing/plans/")) {
        return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
      }
      if (target.includes("/results/")) {
        return new Response(JSON.stringify({ success: true, data: mockTestCases }), { status: 200 });
      }
      if (target.includes("/testing/runs/")) {
        return new Response(JSON.stringify({ success: true, data: [mockTestRun] }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(<TestDebuggerWorkspaceView projectId="proj-1" />);

    await waitFor(() => {
      expect(screen.getByText("test_add")).toBeInTheDocument();
      expect(screen.getByText("test_sub")).toBeInTheDocument();
      expect(screen.getByText(/AssertionError: assert 5 - 2 == 4/i)).toBeInTheDocument();
    });

    const debugBtn = screen.getByTestId("debug-btn-test_sub");
    expect(debugBtn).toBeInTheDocument();
  });

  it("triggers AI failure diagnosis and displays root cause hypothesis and unified diff", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      const target = String(url);
      if (target.includes("/executions/docker/status/")) {
        return new Response(JSON.stringify({ success: true, data: mockDockerStatus }), { status: 200 });
      }
      if (target.includes("/testing/frameworks/")) {
        return new Response(JSON.stringify({ success: true, data: mockFrameworks }), { status: 200 });
      }
      if (target.includes("/testing/discovery/")) {
        return new Response(JSON.stringify({ success: true, data: mockDiscovery }), { status: 201 });
      }
      if (target.includes("/testing/plans/")) {
        return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
      }
      if (target.includes("/results/")) {
        return new Response(JSON.stringify({ success: true, data: mockTestCases }), { status: 200 });
      }
      if (target.includes("/testing/runs/")) {
        return new Response(JSON.stringify({ success: true, data: [mockTestRun] }), { status: 200 });
      }
      if (target.includes("/debug/sessions/") && init?.method === "POST" && !target.includes("analyze") && !target.includes("repair-proposals")) {
        return new Response(JSON.stringify({ success: true, data: mockDebugSession }), { status: 201 });
      }
      if (target.includes("/analyze/")) {
        return new Response(JSON.stringify({ success: true, data: mockAnalysis }), { status: 201 });
      }
      if (target.includes("/repair-proposals/")) {
        return new Response(JSON.stringify({ success: true, data: mockProposal }), { status: 201 });
      }
      if (target.includes("/approve/")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              proposal: { ...mockProposal, status: "applied" },
              re_run: { ...mockTestRun, status: "completed", failed_tests: 0, passed_tests: 2 },
            },
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ success: true, data: [] }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(<TestDebuggerWorkspaceView projectId="proj-1" />);

    await waitFor(() => {
      expect(screen.getByTestId("debug-btn-test_sub")).toBeInTheDocument();
    });

    // Click AI Debug on the failed test
    fireEvent.click(screen.getByTestId("debug-btn-test_sub"));

    await waitFor(() => {
      expect(screen.getByText(/AI Root Cause Diagnosis/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Subtraction logic in calc\.py uses incorrect expected constant/i).length).toBeGreaterThan(0);
    });

    // Click Generate Proposed Code Fix
    const genFixBtn = screen.getByTestId("generate-fix-btn");
    expect(genFixBtn).toBeInTheDocument();
    fireEvent.click(genFixBtn);

    await waitFor(() => {
      expect(screen.getByTestId("repair-proposal-card")).toBeInTheDocument();
      expect(screen.getByText(/Proposed Fix #1/i)).toBeInTheDocument();
      expect(screen.getByText(/Unified Diff: calc\.py/i)).toBeInTheDocument();
    });

    // Approve the fix
    const approveBtn = screen.getByTestId("approve-fix-btn");
    expect(approveBtn).toBeInTheDocument();
    fireEvent.click(approveBtn);

    await waitFor(() => {
      expect(screen.getByText(/Repair approved and applied! Re-test passed cleanly/i)).toBeInTheDocument();
    });
  });
});
