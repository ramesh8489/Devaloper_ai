import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SecurityWorkspaceView } from "../components/Security/SecurityWorkspaceView";
import { securityApi } from "../services/apiClient";
import type {
  CodeQualityReport,
  DependencyAudit,
  RemediationProposal,
  SecurityFinding,
  SecurityScan,
  SecurityScanLog,
} from "../types/api";

// Mock apiClient
vi.mock("../services/apiClient", () => ({
  securityApi: {
    getScanners: vi.fn(),
    getScans: vi.fn(),
    startScan: vi.fn(),
    getScan: vi.fn(),
    getScanLogs: vi.fn(),
    getFindings: vi.fn(),
    getFinding: vi.fn(),
    updateFindingStatus: vi.fn(),
    getQualityReport: vi.fn(),
    getDependencies: vi.fn(),
    getRemediations: vi.fn(),
    proposeRemediation: vi.fn(),
    applyRemediation: vi.fn(),
    rejectRemediation: vi.fn(),
  },
}));

describe("DevForge AI Frontend Phase 9: Security & Code Quality Studio", () => {
  const projectId = "test-phase9-project-id";

  const mockScan: SecurityScan = {
    id: "scan-01",
    project: projectId,
    scan_type: "full",
    status: "completed",
    privacy_mode: "local_only",
    cloud_consent: false,
    total_findings: 3,
    critical_count: 1,
    high_count: 1,
    medium_count: 1,
    low_count: 0,
    info_count: 0,
    quality_score: 85.0,
    duration_seconds: 1.25,
    summary: "Scan completed with 3 findings.",
    scanners_used: ["secret_scanner", "ast_security_analyzer"],
    error_message: "",
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };

  const mockFindings: SecurityFinding[] = [
    {
      id: "f-01",
      scan: "scan-01",
      project: projectId,
      finding_uid: "sec-leak-01",
      file_path: "config.py",
      line_start: 12,
      line_end: 12,
      severity: "critical",
      confidence: "confirmed",
      category: "secret_leak",
      title: "Hardcoded AWS Access Key exposed",
      description: "AWS key found in source code.",
      evidence: 'aws_access_key_id = "AK...***REDACTED***...EF"',
      potential_impact: "Account takeover",
      recommended_remediation: "Use environment variables.",
      scanner_source: "secret_scanner",
      status: "open",
      dismissed_reason: "",
      metadata: {},
      remediations_count: 0,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    },
    {
      id: "f-02",
      scan: "scan-01",
      project: projectId,
      finding_uid: "sec-subproc-01",
      file_path: "app/worker.py",
      line_start: 35,
      line_end: 35,
      severity: "high",
      confidence: "confirmed",
      category: "subprocess_injection",
      title: "Unsafe subprocess invocation with shell=True",
      description: "Shell injection vulnerability.",
      evidence: "subprocess.run(cmd, shell=True)",
      potential_impact: "Command execution",
      recommended_remediation: "Set shell=False",
      scanner_source: "ast_security_analyzer",
      status: "open",
      dismissed_reason: "",
      metadata: {},
      remediations_count: 1,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    },
    {
      id: "f-03",
      scan: "scan-01",
      project: projectId,
      finding_uid: "qual-cplx-01",
      file_path: "app/calculator.py",
      line_start: 5,
      line_end: 45,
      severity: "medium",
      confidence: "confirmed",
      category: "complexity",
      title: "High cyclomatic complexity in 'evaluate_formula'",
      description: "Too many branches.",
      evidence: "def evaluate_formula(x, y):",
      potential_impact: "Maintainability debt",
      recommended_remediation: "Break into smaller functions",
      scanner_source: "ast_quality_analyzer",
      status: "open",
      dismissed_reason: "",
      metadata: {},
      remediations_count: 0,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    },
  ];

  const mockQualityReport: CodeQualityReport = {
    id: "qr-01",
    scan: "scan-01",
    project: projectId,
    maintainability_index: 85.0,
    cyclomatic_complexity_avg: 4.2,
    duplicated_blocks_count: 0,
    missing_tests_count: 1,
    documentation_coverage_pct: 75.0,
    type_safety_coverage_pct: 80.0,
    total_lines_of_code: 350,
    total_files_analyzed: 8,
    grade: "B",
    metrics_breakdown: {},
    created_at: new Date().toISOString(),
  };

  const mockDependencies: DependencyAudit[] = [
    {
      id: "dep-01",
      scan: "scan-01",
      project: projectId,
      package_name: "requests",
      current_version: "2.28.0",
      ecosystem: "pypi",
      is_vulnerable: true,
      advisory_id: "CVE-2023-32681",
      severity: "medium",
      advisory_summary: "Header leakage on redirect",
      fixed_version: "2.31.0",
      recommended_action: "Upgrade to >= 2.31.0",
      created_at: new Date().toISOString(),
    },
  ];

  const mockRemediationProposal: RemediationProposal = {
    id: "rem-01",
    finding: "f-02",
    project: projectId,
    target_file: "app/worker.py",
    status: "proposed",
    original_hash: "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
    proposed_hash: "123456abcdef7890123456abcdef7890123456abcdef7890123456abcdef7890",
    diff_content: "--- a/app/worker.py\n+++ b/app/worker.py\n@@ -35,1 +35,1 @@\n-subprocess.run(cmd, shell=True)\n+subprocess.run(cmd, shell=False)\n",
    proposed_code: "import subprocess\nsubprocess.run(cmd, shell=False)\n",
    explanation: "Changed shell=True to shell=False.",
    rejection_reason: "",
    checkpoint_id: "",
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };

  const mockLogs: SecurityScanLog[] = [
    {
      id: "log-01",
      level: "info",
      message: "Security scan started",
      timestamp: new Date().toISOString(),
    },
    {
      id: "log-02",
      level: "info",
      message: "Scan completed successfully",
      timestamp: new Date().toISOString(),
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(securityApi.getScans).mockResolvedValue([mockScan]);
    vi.mocked(securityApi.getFindings).mockResolvedValue(mockFindings);
    vi.mocked(securityApi.getQualityReport).mockResolvedValue(mockQualityReport);
    vi.mocked(securityApi.getDependencies).mockResolvedValue(mockDependencies);
    vi.mocked(securityApi.getRemediations).mockResolvedValue([mockRemediationProposal]);
    vi.mocked(securityApi.getScanLogs).mockResolvedValue(mockLogs);
  });

  it("renders Security & Code Quality Studio with severity metric cards and quality score", async () => {
    render(<SecurityWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByText("Security & Code Quality Studio")).toBeInTheDocument();
    });

    // Check metric cards
    expect(screen.getByTestId("critical-count-card")).toHaveTextContent("1");
    expect(screen.getByTestId("high-count-card")).toHaveTextContent("1");
    expect(screen.getByTestId("medium-count-card")).toHaveTextContent("1");
    expect(screen.getByTestId("quality-score-card")).toHaveTextContent("85 / 100");
  });

  it("displays findings list with severity badges and allows filtering", async () => {
    render(<SecurityWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByText("Hardcoded AWS Access Key exposed")).toBeInTheDocument();
      expect(screen.getByText("Unsafe subprocess invocation with shell=True")).toBeInTheDocument();
    });

    // Filter by Critical severity
    const select = screen.getByTestId("severity-filter");
    fireEvent.change(select, { target: { value: "critical" } });

    expect(screen.getByText("Hardcoded AWS Access Key exposed")).toBeInTheDocument();
    expect(screen.queryByText("Unsafe subprocess invocation with shell=True")).not.toBeInTheDocument();
  });

  it("switches to Code Quality and Dependencies tabs", async () => {
    render(<SecurityWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByTestId("tab-quality")).toBeInTheDocument();
    });

    // Switch to Code Quality tab
    fireEvent.click(screen.getByTestId("tab-quality"));
    expect(screen.getByText("Maintainability & Metrics")).toBeInTheDocument();
    expect(screen.getByText("Coverage & Health Heuristics")).toBeInTheDocument();
    expect(screen.getByText("75%")).toBeInTheDocument();

    // Switch to Dependencies tab
    fireEvent.click(screen.getByTestId("tab-dependencies"));
    expect(screen.getByText("requests")).toBeInTheDocument();
    expect(screen.getByText("CVE-2023-32681:")).toBeInTheDocument();
  });

  it("opens remediation patch preview modal upon clicking Propose Fix", async () => {
    vi.mocked(securityApi.proposeRemediation).mockResolvedValue(mockRemediationProposal);

    render(<SecurityWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByTestId("propose-fix-f-02")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("propose-fix-f-02"));

    await waitFor(() => {
      expect(securityApi.proposeRemediation).toHaveBeenCalledWith({
        finding_id: "f-02",
        privacy_mode: "local_only",
      });
      expect(screen.getByText("Remediation Patch Preview")).toBeInTheDocument();
      expect(screen.getByText("Content Hash Guard:")).toBeInTheDocument();
    });
  });

  it("applies remediation proposal with Phase 8 safety checkpoint confirmation", async () => {
    vi.mocked(securityApi.proposeRemediation).mockResolvedValue(mockRemediationProposal);
    vi.mocked(securityApi.applyRemediation).mockResolvedValue({
      ...mockRemediationProposal,
      status: "applied",
      checkpoint_id: "cp-sec-01",
    });

    render(<SecurityWorkspaceView projectId={projectId} />);

    await waitFor(() => {
      expect(screen.getByTestId("propose-fix-f-02")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("propose-fix-f-02"));

    await waitFor(() => {
      expect(screen.getByTestId("confirm-apply-btn")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("confirm-apply-btn"));

    await waitFor(() => {
      expect(securityApi.applyRemediation).toHaveBeenCalledWith("rem-01", { run_tests: false });
    });
  });
});

