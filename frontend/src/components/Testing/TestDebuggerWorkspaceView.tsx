import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  Bug,
  CheckCircle2,
  Clock,
  Code2,
  FileCode,
  FileSearch,
  Layers,
  Play,
  RefreshCw,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Square,
  Terminal,
  ThumbsDown,
  ThumbsUp,
  XCircle,
} from "lucide-react";
import { debugApi, executionApi, testingApi } from "../../services/apiClient";
import type {
  DebuggingSession,
  DockerDaemonStatus,
  FailureAnalysis,
  RepairProposal,
  TestCaseResult,
  TestDiscoverySession,
  TestFrameworkInfo,
  TestInventory,
  TestPlan,
  TestRun,
} from "../../types/api";

interface TestDebuggerWorkspaceViewProps {
  projectId: string;
}

export const TestDebuggerWorkspaceView: React.FC<TestDebuggerWorkspaceViewProps> = ({
  projectId,
}) => {
  // Navigation tabs
  const [activeTab, setActiveTab] = useState<"results" | "debugger" | "plan">("results");

  // Docker status
  const [dockerStatus, setDockerStatus] = useState<DockerDaemonStatus | null>(null);

  // Frameworks & Discovery
  const [frameworks, setFrameworks] = useState<TestFrameworkInfo[]>([]);
  const [discovery, setDiscovery] = useState<TestDiscoverySession | null>(null);
  const [discovering, setDiscovering] = useState<boolean>(false);
  const [selectedFiles, setSelectedFiles] = useState<string[]>([]);

  // Plans & Runs
  const [plans, setPlans] = useState<TestPlan[]>([]);
  const [activePlan, setActivePlan] = useState<TestPlan | null>(null);
  const [generatingPlan, setGeneratingPlan] = useState<boolean>(false);

  const [testRuns, setTestRuns] = useState<TestRun[]>([]);
  const [activeRun, setActiveRun] = useState<TestRun | null>(null);
  const [testCases, setTestCases] = useState<TestCaseResult[]>([]);
  const [runningTests, setRunningTests] = useState<boolean>(false);
  const [rawOutputOpen, setRawOutputOpen] = useState<boolean>(false);

  // Debugging Session State
  const [debugSession, setDebugSession] = useState<DebuggingSession | null>(null);
  const [selectedTestCaseForDebug, setSelectedTestCaseForDebug] = useState<TestCaseResult | null>(null);
  const [analyzingFailure, setAnalyzingFailure] = useState<boolean>(false);
  const [activeAnalysis, setActiveAnalysis] = useState<FailureAnalysis | null>(null);
  const [proposingRepair, setProposingRepair] = useState<boolean>(false);
  const [activeProposal, setActiveProposal] = useState<RepairProposal | null>(null);
  const [decisionNotes, setDecisionNotes] = useState<string>("");
  const [applyingRepair, setApplyingRepair] = useState<boolean>(false);
  const [rejectingRepair, setRejectingRepair] = useState<boolean>(false);

  // General alert messages
  const [alertNotice, setAlertNotice] = useState<{ type: "success" | "danger" | "info" | "warning"; message: string } | null>(null);

  // 1. Initial Load: Fetch Docker status, frameworks, plans, and historical runs
  const loadInitialData = useCallback(async () => {
    try {
      const [dockRes, fwRes, planRes, runRes] = await Promise.allSettled([
        executionApi.getDockerStatus(),
        testingApi.getFrameworks(),
        testingApi.getPlans(projectId),
        testingApi.getRuns(projectId),
      ]);

      if (dockRes.status === "fulfilled") {
        const d = (dockRes.value as any)?.data !== undefined ? (dockRes.value as any).data : dockRes.value;
        setDockerStatus(d);
      }
      if (fwRes.status === "fulfilled") {
        const fw = (fwRes.value as any)?.data !== undefined ? (fwRes.value as any).data : fwRes.value;
        setFrameworks(Array.isArray(fw) ? fw : []);
      }
      if (planRes.status === "fulfilled") {
        const pl = (planRes.value as any)?.data !== undefined ? (planRes.value as any).data : planRes.value;
        const plList = Array.isArray(pl) ? pl : [];
        setPlans(plList);
        if (plList.length > 0) setActivePlan(plList[0]);
      }
      if (runRes.status === "fulfilled") {
        const rn = (runRes.value as any)?.data !== undefined ? (runRes.value as any).data : runRes.value;
        const rnList = Array.isArray(rn) ? rn : [];
        setTestRuns(rnList);
        if (rnList.length > 0) {
          setActiveRun(rnList[0]);
          loadTestCases(rnList[0].id);
        }
      }
    } catch (err: any) {
      setAlertNotice({ type: "danger", message: err?.message || "Failed to load testing suite data." });
    }
  }, [projectId]);

  useEffect(() => {
    loadInitialData();
  }, [loadInitialData]);

  // Load individual test case results for a test run
  const loadTestCases = async (runId: string) => {
    try {
      const res = await testingApi.getRunResults(runId);
      const cases = (res as any)?.data !== undefined ? (res as any).data : res;
      setTestCases(Array.isArray(cases) ? cases : []);
    } catch (err) {
      setTestCases([]);
    }
  };

  // 2. Discover tests in workspace
  const handleDiscoverTests = async () => {
    setDiscovering(true);
    setAlertNotice(null);
    try {
      const res = await testingApi.discoverTests(projectId);
      const disc = (res as any)?.data !== undefined ? (res as any).data : res;
      setDiscovery(disc);
      const inventory = disc.inventory as TestInventory;
      if (inventory?.test_files) {
        setSelectedFiles(inventory.test_files.map((t) => t.path));
      }
      setAlertNotice({
        type: "success",
        message: `Discovered ${disc.total_test_files} test files. Framework detected: ${disc.detected_framework}.`,
      });
    } catch (err: any) {
      setAlertNotice({ type: "danger", message: err?.message || "Test discovery failed." });
    } finally {
      setDiscovering(false);
    }
  };

  // 3. Generate AI Test Plan
  const handleGeneratePlan = async () => {
    setGeneratingPlan(true);
    setAlertNotice(null);
    try {
      const res = await testingApi.generatePlan(projectId, discovery?.id);
      const plan = (res as any)?.data !== undefined ? (res as any).data : res;
      setPlans((prev) => [plan, ...prev]);
      setActivePlan(plan);
      setActiveTab("plan");
      setAlertNotice({ type: "success", message: `AI Test Plan generated successfully for ${plan.framework}.` });
    } catch (err: any) {
      setAlertNotice({ type: "danger", message: err?.message || "Failed to generate test plan." });
    } finally {
      setGeneratingPlan(false);
    }
  };

  // 4. Trigger Isolated Docker Test Run
  const handleRunTests = async (filesToRun?: string[]) => {
    if (!dockerStatus?.is_available) {
      setAlertNotice({
        type: "danger",
        message: "Docker engine is offline. DevForge strictly isolates test execution inside Linux containers.",
      });
      return;
    }

    setRunningTests(true);
    setAlertNotice(null);
    try {
      const targetFiles = filesToRun || (selectedFiles.length > 0 ? selectedFiles : undefined);
      const res = await testingApi.runTests({
        project_id: projectId,
        plan_id: activePlan?.id,
        selected_test_files: targetFiles,
        timeout_seconds: 60,
      });

      const newRun = (res as any)?.data !== undefined ? (res as any).data : res;
      setTestRuns((prev) => [newRun, ...prev]);
      setActiveRun(newRun);
      await loadTestCases(newRun.id);

      if (newRun.status === "completed" && newRun.failed_tests === 0) {
        setAlertNotice({
          type: "success",
          message: `All tests passed cleanly in ${newRun.duration_ms}ms! (${newRun.passed_tests}/${newRun.total_tests} passed)`,
        });
      } else {
        setAlertNotice({
          type: "warning",
          message: `Test run finished with ${newRun.failed_tests} failure(s). Launch AI Debugger to analyze and fix.`,
        });
      }
    } catch (err: any) {
      setAlertNotice({ type: "danger", message: err?.message || "Test execution error." });
    } finally {
      setRunningTests(false);
    }
  };

  // 5. Cancel active test run
  const handleCancelRun = async () => {
    if (!activeRun) return;
    try {
      const res = await testingApi.cancelRun(activeRun.id);
      const updated = (res as any)?.data !== undefined ? (res as any).data : res;
      setActiveRun(updated);
      setTestRuns((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      setAlertNotice({ type: "info", message: "Test run cancelled." });
    } catch (err: any) {
      setAlertNotice({ type: "danger", message: err?.message || "Failed to cancel test execution." });
    }
  };

  // 6. Launch AI Debugger for a failed test case
  const handleStartDebugging = async (testCase: TestCaseResult) => {
    if (!activeRun) return;
    setSelectedTestCaseForDebug(testCase);
    setActiveTab("debugger");
    setAnalyzingFailure(true);
    setActiveAnalysis(null);
    setActiveProposal(null);
    setAlertNotice(null);

    try {
      // 1. Create Debugging Session if not exists
      const sessRes = await debugApi.createSession({
        project_id: projectId,
        test_run_id: activeRun.id,
        max_attempts: 3,
      });
      const sess = (sessRes as any)?.data !== undefined ? (sessRes as any).data : sessRes;
      setDebugSession(sess);

      // 2. Trigger AI Failure Diagnosis
      const anRes = await debugApi.analyzeFailure(sess.id, testCase.id);
      const analysis = (anRes as any)?.data !== undefined ? (anRes as any).data : anRes;
      setActiveAnalysis(analysis);

      setAlertNotice({
        type: "info",
        message: `Failure diagnosed. Root cause identified: ${analysis.root_cause_hypothesis}`,
      });
    } catch (err: any) {
      setAlertNotice({ type: "danger", message: err?.message || "Failed to initiate AI failure analysis." });
    } finally {
      setAnalyzingFailure(false);
    }
  };

  // 7. Generate AI Code Repair Proposal
  const handleGenerateRepair = async () => {
    if (!debugSession || !activeAnalysis) return;
    setProposingRepair(true);
    setAlertNotice(null);
    try {
      const propRes = await debugApi.createRepairProposal(debugSession.id, activeAnalysis.id);
      const prop = (propRes as any)?.data !== undefined ? (propRes as any).data : propRes;
      setActiveProposal(prop);
      setAlertNotice({
        type: "success",
        message: `AI code repair proposal #${prop.proposal_number} generated. Review unified diff below.`,
      });
    } catch (err: any) {
      setAlertNotice({ type: "danger", message: err?.message || "Failed to generate repair proposal." });
    } finally {
      setProposingRepair(false);
    }
  };

  // 8. Approve and apply code repair patch with automatic re-testing
  const handleApproveRepair = async () => {
    if (!activeProposal) return;
    setApplyingRepair(true);
    setAlertNotice(null);
    try {
      const res = await debugApi.approveRepair(activeProposal.id, decisionNotes || "User approved code fix.");
      const data = (res as any)?.data !== undefined ? (res as any).data : res;

      setActiveProposal(data.proposal);
      if (data.re_run) {
        setActiveRun(data.re_run);
        setTestRuns((prev) => [data.re_run, ...prev]);
        await loadTestCases(data.re_run.id);

        if (data.re_run.status === "completed" && data.re_run.failed_tests === 0) {
          setAlertNotice({
            type: "success",
            message: "Repair approved and applied! Re-test passed cleanly in Docker container.",
          });
        } else {
          setAlertNotice({
            type: "warning",
            message: `Repair applied, but re-test still reported ${data.re_run.failed_tests} failure(s).`,
          });
        }
      }
      // Refresh debugging session details
      if (debugSession) {
        const refreshed = await debugApi.getSession(debugSession.id);
        setDebugSession((refreshed as any)?.data || refreshed);
      }
    } catch (err: any) {
      setAlertNotice({ type: "danger", message: err?.message || "Failed to apply repair proposal." });
    } finally {
      setApplyingRepair(false);
    }
  };

  // 9. Reject repair proposal
  const handleRejectRepair = async () => {
    if (!activeProposal) return;
    setRejectingRepair(true);
    setAlertNotice(null);
    try {
      const res = await debugApi.rejectRepair(activeProposal.id, decisionNotes || "User rejected repair proposal.");
      const updated = (res as any)?.data !== undefined ? (res as any).data : res;
      setActiveProposal(updated);
      setAlertNotice({
        type: "info",
        message: "Repair proposal rejected. No modifications were made to workspace files.",
      });
      if (debugSession) {
        const refreshed = await debugApi.getSession(debugSession.id);
        setDebugSession((refreshed as any)?.data || refreshed);
      }
    } catch (err: any) {
      setAlertNotice({ type: "danger", message: err?.message || "Failed to reject repair proposal." });
    } finally {
      setRejectingRepair(false);
    }
  };

  const detectedFw = discovery?.detected_framework || activeRun?.framework || (frameworks.length > 0 ? frameworks[0].id : "pytest");
  const passPercent = activeRun && activeRun.total_tests > 0
    ? Math.round((activeRun.passed_tests / activeRun.total_tests) * 100)
    : 0;

  return (
    <div className="card h-100 border-0 bg-dark text-light shadow-sm d-flex flex-column" data-testid="test-debugger-workspace">
      {/* Top Header & Isolation Banner */}
      <div className="card-header border-secondary border-opacity-25 bg-black bg-opacity-40 py-2 px-3">
        <div className="d-flex flex-wrap align-items-center justify-content-between gap-2">
          {/* Framework and Status */}
          <div className="d-flex align-items-center gap-2">
            <ShieldCheck className="text-success" size={20} />
            <span className="fw-semibold">Automated Testing & AI Debugger</span>
            <span className="badge bg-secondary bg-opacity-50 text-white text-uppercase font-monospace px-2 py-1">
              {detectedFw}
            </span>
            {dockerStatus?.is_available ? (
              <span className="badge bg-success bg-opacity-25 text-success border border-success border-opacity-50 d-inline-flex align-items-center gap-1">
                <Shield size={12} /> Docker Linux Sandbox
              </span>
            ) : (
              <span className="badge bg-danger bg-opacity-25 text-danger border border-danger border-opacity-50 d-inline-flex align-items-center gap-1">
                <AlertCircle size={12} /> Docker Offline
              </span>
            )}
          </div>

          {/* Controls */}
          <div className="d-flex align-items-center gap-2">
            <button
              className="btn btn-sm btn-outline-secondary d-flex align-items-center gap-1"
              onClick={handleDiscoverTests}
              disabled={discovering || runningTests}
              title="Scan workspace for test files"
            >
              <FileSearch size={14} className={discovering ? "spin" : ""} />
              {discovering ? "Scanning..." : "Scan Tests"}
            </button>

            <button
              className="btn btn-sm btn-outline-info d-flex align-items-center gap-1"
              onClick={handleGeneratePlan}
              disabled={generatingPlan || runningTests}
              title="Generate comprehensive AI test plan"
            >
              <Layers size={14} className={generatingPlan ? "spin" : ""} />
              {generatingPlan ? "Planning..." : "AI Test Plan"}
            </button>

            {runningTests ? (
              <button
                className="btn btn-sm btn-danger d-flex align-items-center gap-1"
                onClick={handleCancelRun}
                title="Cancel running test container"
              >
                <Square size={14} /> Stop
              </button>
            ) : (
              <button
                className="btn btn-sm btn-success d-flex align-items-center gap-1 px-3 fw-semibold"
                onClick={() => handleRunTests()}
                disabled={runningTests || !dockerStatus?.is_available}
                data-testid="run-tests-btn"
              >
                <Play size={14} /> Run Tests
              </button>
            )}
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="nav nav-tabs border-secondary border-opacity-25 mt-2">
          <button
            className={`nav-link text-white py-1 px-3 ${activeTab === "results" ? "active bg-secondary bg-opacity-25 fw-semibold border-bottom-0" : "bg-transparent text-secondary"}`}
            onClick={() => setActiveTab("results")}
            data-testid="tab-test-results"
          >
            <span className="d-flex align-items-center gap-2">
              <Code2 size={15} />
              Test Results
              {activeRun && (
                <span className={`badge rounded-pill ${activeRun.failed_tests > 0 ? "bg-danger" : "bg-success"} ms-1`}>
                  {activeRun.passed_tests}/{activeRun.total_tests}
                </span>
              )}
            </span>
          </button>

          <button
            className={`nav-link text-white py-1 px-3 ${activeTab === "debugger" ? "active bg-secondary bg-opacity-25 fw-semibold border-bottom-0" : "bg-transparent text-secondary"}`}
            onClick={() => setActiveTab("debugger")}
            data-testid="tab-ai-debugger"
          >
            <span className="d-flex align-items-center gap-2">
              <Bug size={15} className="text-warning" />
              AI Debugger & Fix
              {activeRun && activeRun.failed_tests > 0 && (
                <span className="badge bg-warning text-dark rounded-pill ms-1">
                  {activeRun.failed_tests}
                </span>
              )}
            </span>
          </button>

          <button
            className={`nav-link text-white py-1 px-3 ${activeTab === "plan" ? "active bg-secondary bg-opacity-25 fw-semibold border-bottom-0" : "bg-transparent text-secondary"}`}
            onClick={() => setActiveTab("plan")}
            data-testid="tab-test-plan"
          >
            <span className="d-flex align-items-center gap-2">
              <Layers size={15} />
              Test Plan Doc
            </span>
          </button>
        </div>
      </div>

      {/* Global Alert Notification */}
      {alertNotice && (
        <div className={`alert alert-${alertNotice.type} alert-dismissible m-2 mb-0 py-2 px-3 fade show d-flex align-items-center justify-content-between`} role="alert">
          <div className="d-flex align-items-center gap-2">
            {alertNotice.type === "success" && <CheckCircle2 size={16} />}
            {alertNotice.type === "danger" && <AlertCircle size={16} />}
            {alertNotice.type === "warning" && <AlertTriangle size={16} />}
            {alertNotice.type === "info" && <Shield size={16} />}
            <span className="small">{alertNotice.message}</span>
          </div>
          <button type="button" className="btn-close btn-close-white small p-2" onClick={() => setAlertNotice(null)} />
        </div>
      )}

      {/* Main Content Area */}
      <div className="card-body p-3 overflow-auto flex-grow-1">
        {/* ========================================================================= */}
        {/* TAB 1: TEST RESULTS & RUNS */}
        {/* ========================================================================= */}
        {activeTab === "results" && (
          <div className="d-flex flex-column gap-3">
            {/* Top Summary Banner */}
            {activeRun && (
              <div className="p-3 rounded bg-black bg-opacity-50 border border-secondary border-opacity-25">
                <div className="d-flex flex-wrap align-items-center justify-content-between gap-3 mb-2">
                  <div className="d-flex align-items-center gap-3">
                    <div className="text-center">
                      <div className="display-6 fw-bold text-white mb-0">{activeRun.total_tests}</div>
                      <div className="text-secondary small text-uppercase">Total</div>
                    </div>
                    <div className="vr bg-secondary opacity-50" />
                    <div className="text-center">
                      <div className="display-6 fw-bold text-success mb-0">{activeRun.passed_tests}</div>
                      <div className="text-secondary small text-uppercase">Passed</div>
                    </div>
                    <div className="vr bg-secondary opacity-50" />
                    <div className="text-center">
                      <div className="display-6 fw-bold text-danger mb-0">{activeRun.failed_tests}</div>
                      <div className="text-secondary small text-uppercase">Failed</div>
                    </div>
                    <div className="vr bg-secondary opacity-50" />
                    <div className="text-center">
                      <div className="display-6 fw-bold text-warning mb-0">{activeRun.skipped_tests}</div>
                      <div className="text-secondary small text-uppercase">Skipped</div>
                    </div>
                  </div>

                  <div className="d-flex align-items-center gap-3">
                    <div className="text-end small text-secondary">
                      <div>Duration: <span className="text-white font-monospace">{activeRun.duration_ms}ms</span></div>
                      <div>Status: <span className={`badge ${activeRun.status === "completed" ? "bg-success" : activeRun.status === "running" ? "bg-primary" : "bg-danger"}`}>{activeRun.status}</span></div>
                    </div>
                    <button
                      className="btn btn-sm btn-outline-secondary"
                      onClick={() => setRawOutputOpen(!rawOutputOpen)}
                      title="Toggle raw container console logs"
                    >
                      <Terminal size={14} className="me-1" />
                      {rawOutputOpen ? "Hide Console" : "View Console"}
                    </button>
                  </div>
                </div>

                {/* Progress bar */}
                <div className="progress bg-dark" style={{ height: 6 }}>
                  <div
                    className="progress-bar bg-success"
                    style={{ width: `${passPercent}%` }}
                    role="progressbar"
                  />
                  <div
                    className="progress-bar bg-danger"
                    style={{ width: `${100 - passPercent}%` }}
                    role="progressbar"
                  />
                </div>
              </div>
            )}

            {/* Raw Terminal Console Accordion */}
            {rawOutputOpen && activeRun && (
              <div className="card bg-black border-secondary border-opacity-50">
                <div className="card-header py-1 px-3 d-flex justify-content-between align-items-center text-secondary font-monospace small">
                  <span>Isolated Container Stdout / Stderr</span>
                  <span>Exit Code: {activeRun.exit_code ?? "N/A"}</span>
                </div>
                <div className="card-body p-2 font-monospace small bg-black text-light overflow-auto" style={{ maxHeight: 220 }}>
                  <pre className="mb-0 text-white-50" style={{ whiteSpace: "pre-wrap" }}>
                    {activeRun.stdout || activeRun.stderr || "(No console output recorded)"}
                  </pre>
                </div>
              </div>
            )}

            {/* Test Case Items List */}
            <div className="card border-secondary border-opacity-25 bg-black bg-opacity-30">
              <div className="card-header py-2 px-3 d-flex justify-content-between align-items-center">
                <span className="fw-semibold small text-uppercase text-secondary">Test Case Outcomes</span>
                <span className="small text-secondary">{testCases.length} cases recorded {testRuns.length > 0 ? `(${testRuns.length} runs)` : ""}</span>
              </div>
              <div className="card-body p-0">
                {testCases.length === 0 ? (
                  <div className="p-4 text-center text-secondary small">
                    <FileSearch size={32} className="mb-2 opacity-50" />
                    <p className="mb-1">No test cases executed yet.</p>
                    <p className="mb-0">Click <strong>"Run Tests"</strong> above to execute inside the Docker sandbox.</p>
                  </div>
                ) : (
                  <ul className="list-group list-group-flush">
                    {testCases.map((tc) => (
                      <li
                        key={tc.id}
                        className={`list-group-item bg-transparent text-light border-secondary border-opacity-25 p-3 ${tc.status === "failed" ? "bg-danger bg-opacity-10" : ""}`}
                        data-testid={`test-case-${tc.name}`}
                      >
                        <div className="d-flex flex-wrap align-items-center justify-content-between gap-2">
                          <div className="d-flex align-items-center gap-2">
                            {tc.status === "passed" && <CheckCircle2 size={16} className="text-success" />}
                            {tc.status === "failed" && <XCircle size={16} className="text-danger" />}
                            {tc.status === "skipped" && <Clock size={16} className="text-warning" />}
                            <span className="fw-semibold">{tc.name}</span>
                            <span className="badge bg-secondary bg-opacity-50 text-white font-monospace small">
                              {tc.file_path}
                            </span>
                          </div>

                          <div className="d-flex align-items-center gap-2">
                            <span className="small text-secondary font-monospace">{tc.duration_ms}ms</span>
                            {tc.status === "failed" && (
                              <button
                                className="btn btn-sm btn-warning d-flex align-items-center gap-1 py-0 px-2 fw-semibold"
                                onClick={() => handleStartDebugging(tc)}
                                title="Send test failure to AI Debugger for root cause analysis & code fix"
                                data-testid={`debug-btn-${tc.name}`}
                              >
                                <Bug size={13} /> AI Debug
                              </button>
                            )}
                          </div>
                        </div>

                        {/* Error Message & Stack Trace on failure */}
                        {tc.status === "failed" && (
                          <div className="mt-2 p-2 rounded bg-black bg-opacity-70 border border-danger border-opacity-30 small">
                            <div className="text-danger fw-semibold mb-1 font-monospace">{tc.error_message}</div>
                            {tc.stack_trace && (
                              <pre className="mb-0 text-white-50 font-monospace overflow-auto" style={{ maxHeight: 120 }}>
                                {tc.stack_trace}
                              </pre>
                            )}
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 2: AI DEBUGGER & CODE REPAIR */}
        {/* ========================================================================= */}
        {activeTab === "debugger" && (
          <div className="d-flex flex-column gap-3">
            {/* Debugging Session Header */}
            <div className="d-flex flex-wrap align-items-center justify-content-between p-3 rounded bg-black bg-opacity-50 border border-secondary border-opacity-25 gap-2">
              <div className="d-flex align-items-center gap-2">
                <Bug size={20} className="text-warning" />
                <div>
                  <h6 className="mb-0 fw-semibold text-white">
                    AI Autonomous Debugger
                    {selectedTestCaseForDebug && ` — ${selectedTestCaseForDebug.name}`}
                  </h6>
                  <span className="small text-secondary">
                    Max 3 repair attempts per session. Explicit user approval is mandatory before disk modification.
                  </span>
                </div>
              </div>

              {debugSession && (
                <div className="d-flex align-items-center gap-2">
                  <span className="badge bg-secondary bg-opacity-50">
                    Attempt {debugSession.current_attempt} of {debugSession.max_attempts}
                  </span>
                  <span className={`badge ${debugSession.status === "resolved" ? "bg-success" : debugSession.status === "open" ? "bg-primary" : "bg-warning"}`}>
                    {debugSession.status}
                  </span>
                </div>
              )}
            </div>

            {/* AI Diagnosis Card */}
            {analyzingFailure ? (
              <div className="card border-secondary border-opacity-25 bg-black bg-opacity-30 p-4 text-center">
                <RefreshCw size={28} className="spin text-warning mx-auto mb-2" />
                <p className="mb-1 text-white">AI Diagnostic Agent is analyzing stack trace & source context...</p>
                <span className="small text-secondary">Isolating root cause hypothesis and formulating fix recommendation</span>
              </div>
            ) : activeAnalysis ? (
              <div className="card border-warning border-opacity-50 bg-black bg-opacity-40">
                <div className="card-header bg-warning bg-opacity-10 border-warning border-opacity-25 d-flex justify-content-between align-items-center">
                  <span className="fw-semibold text-warning d-flex align-items-center gap-1">
                    <ShieldAlert size={16} /> AI Root Cause Diagnosis
                  </span>
                  <span className="badge bg-warning text-dark text-uppercase small">
                    Confidence: {activeAnalysis.confidence_level}
                  </span>
                </div>
                <div className="card-body d-flex flex-column gap-2">
                  <div>
                    <span className="text-secondary small text-uppercase">Summary:</span>
                    <div className="fw-semibold text-white">{activeAnalysis.failure_summary}</div>
                  </div>

                  <div className="p-2 rounded bg-black bg-opacity-60 border border-secondary border-opacity-25">
                    <span className="text-warning small text-uppercase fw-semibold d-block mb-1">
                      AI Hypothesis (Distinguished from Verified Stack Trace):
                    </span>
                    <p className="mb-0 small text-light">{activeAnalysis.root_cause_hypothesis}</p>
                  </div>

                  <div className="d-flex flex-wrap gap-3 small text-secondary">
                    <div>Target File: <span className="text-info font-monospace">{activeAnalysis.relevant_source_file}</span></div>
                    {activeAnalysis.relevant_function && (
                      <div>Function / Symbol: <span className="text-info font-monospace">{activeAnalysis.relevant_function}</span></div>
                    )}
                  </div>

                  <div>
                    <span className="text-secondary small text-uppercase">Suggested Correction:</span>
                    <p className="mb-0 small text-light">{activeAnalysis.suggested_correction}</p>
                  </div>

                  {/* Trigger Proposal Button */}
                  <div className="mt-2 pt-2 border-top border-secondary border-opacity-25 d-flex justify-content-end">
                    <button
                      className="btn btn-sm btn-primary d-flex align-items-center gap-1 px-3"
                      onClick={handleGenerateRepair}
                      disabled={proposingRepair || (debugSession?.current_attempt || 0) >= (debugSession?.max_attempts || 3)}
                      data-testid="generate-fix-btn"
                    >
                      <Code2 size={14} className={proposingRepair ? "spin" : ""} />
                      {proposingRepair ? "Generating Code Fix..." : "Generate Proposed Code Fix"}
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <div className="card border-secondary border-opacity-25 bg-black bg-opacity-30 p-4 text-center text-secondary small">
                <Bug size={32} className="mb-2 opacity-50" />
                <p className="mb-1">No test failure currently selected for debugging.</p>
                <p className="mb-0">Go to <strong>"Test Results"</strong> and click <strong>"AI Debug"</strong> next to any failing test.</p>
              </div>
            )}

            {/* Proposed Repair Review Panel */}
            {activeProposal && (
              <div className="card border-info border-opacity-50 bg-black bg-opacity-40" data-testid="repair-proposal-card">
                <div className="card-header bg-info bg-opacity-10 border-info border-opacity-25 d-flex justify-content-between align-items-center">
                  <div className="d-flex align-items-center gap-2">
                    <FileCode size={16} className="text-info" />
                    <span className="fw-semibold text-info">
                      Proposed Fix #{activeProposal.proposal_number}
                    </span>
                    <span className={`badge ${activeProposal.status === "applied" ? "bg-success" : activeProposal.status === "rejected" ? "bg-danger" : "bg-info text-dark"}`}>
                      {activeProposal.status}
                    </span>
                  </div>
                  <span className="small text-secondary font-monospace">
                    SHA-256 Approval Binding
                  </span>
                </div>

                <div className="card-body d-flex flex-column gap-3">
                  <div className="small text-light">
                    <strong>Explanation: </strong> {activeProposal.explanation}
                  </div>

                  {/* Unified Diff Viewer */}
                  {activeProposal.diffs && activeProposal.diffs.length > 0 && (
                    <div className="card bg-black border-secondary border-opacity-30">
                      <div className="card-header py-1 px-2 d-flex justify-content-between text-secondary small font-monospace">
                        <span>Unified Diff: {activeProposal.diffs[0].path}</span>
                        <span>
                          <span className="text-success">+{activeProposal.diffs[0].lines_added}</span> /{" "}
                          <span className="text-danger">-{activeProposal.diffs[0].lines_removed}</span>
                        </span>
                      </div>
                      <div className="card-body p-2 font-monospace small text-light overflow-auto" style={{ maxHeight: 200 }}>
                        <pre className="mb-0" style={{ whiteSpace: "pre-wrap" }}>
                          {activeProposal.diffs[0].unified_diff}
                        </pre>
                      </div>
                    </div>
                  )}

                  {/* Decision Controls */}
                  {activeProposal.status === "proposed" && (
                    <div className="p-3 rounded bg-dark border border-secondary border-opacity-25 d-flex flex-column gap-2">
                      <label className="form-label small text-secondary mb-0">Decision Notes (Optional):</label>
                      <input
                        type="text"
                        className="form-control form-control-sm bg-black text-light border-secondary border-opacity-50"
                        placeholder="e.g. Approved fix for subtraction logic"
                        value={decisionNotes}
                        onChange={(e) => setDecisionNotes(e.target.value)}
                      />
                      <div className="d-flex justify-content-end gap-2 mt-1">
                        <button
                          className="btn btn-sm btn-outline-danger d-flex align-items-center gap-1"
                          onClick={handleRejectRepair}
                          disabled={rejectingRepair || applyingRepair}
                        >
                          <ThumbsDown size={14} /> Reject Fix
                        </button>
                        <button
                          className="btn btn-sm btn-success d-flex align-items-center gap-1 px-3 fw-semibold"
                          onClick={handleApproveRepair}
                          disabled={applyingRepair || rejectingRepair}
                          data-testid="approve-fix-btn"
                        >
                          <ThumbsUp size={14} className={applyingRepair ? "spin" : ""} />
                          {applyingRepair ? "Applying & Re-testing..." : "Approve & Re-test in Docker"}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 3: TEST PLAN DOCUMENTATION */}
        {/* ========================================================================= */}
        {activeTab === "plan" && (
          <div className="d-flex flex-column gap-3">
            {activePlan ? (
              <div className="card border-secondary border-opacity-25 bg-black bg-opacity-40 p-3">
                <div className="d-flex justify-content-between align-items-center mb-3 pb-2 border-bottom border-secondary border-opacity-25">
                  <div>
                    <h5 className="fw-semibold text-white mb-0">{activePlan.plan_document?.project_name || "Project Test Plan"}</h5>
                    <span className="small text-secondary">
                      Framework: <span className="text-info font-monospace">{activePlan.framework}</span> | Runner:{" "}
                      <span className="text-warning font-monospace">{activePlan.runner_command}</span>
                    </span>
                  </div>
                  <span className="badge bg-secondary bg-opacity-50">
                    {activePlan.test_files?.length || 0} Test Files {plans.length > 1 ? `(${plans.length} plans)` : ""}
                  </span>
                </div>

                <div className="d-flex flex-column gap-3">
                  {/* Strategy */}
                  <div>
                    <h6 className="small text-uppercase text-secondary fw-semibold">Execution Strategy</h6>
                    <p className="small text-light mb-0">{activePlan.plan_document?.execution_strategy}</p>
                  </div>

                  {/* Test Suites */}
                  {activePlan.plan_document?.test_suites && (
                    <div>
                      <h6 className="small text-uppercase text-secondary fw-semibold">Test Suites</h6>
                      <div className="row g-2">
                        {activePlan.plan_document.test_suites.map((st, idx) => (
                          <div key={idx} className="col-md-6">
                            <div className="p-2 rounded bg-black bg-opacity-60 border border-secondary border-opacity-25">
                              <div className="fw-semibold small text-white">{st.name}</div>
                              <div className="small text-secondary mb-1">{st.description}</div>
                              <div className="d-flex flex-wrap gap-1">
                                {st.tags?.map((t, tidx) => (
                                  <span key={tidx} className="badge bg-secondary bg-opacity-30 text-white-50 small">
                                    #{t}
                                  </span>
                                ))}
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Known Limitations */}
                  {activePlan.plan_document?.known_limitations && (
                    <div>
                      <h6 className="small text-uppercase text-secondary fw-semibold">Known Limitations & Constraints</h6>
                      <ul className="list-unstyled mb-0 small text-secondary">
                        {activePlan.plan_document.known_limitations.map((lim, lidx) => (
                          <li key={lidx} className="d-flex align-items-center gap-1 mb-1">
                            <Shield size={12} className="text-warning" />
                            {lim}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="card border-secondary border-opacity-25 bg-black bg-opacity-30 p-4 text-center text-secondary small">
                <Layers size={32} className="mb-2 opacity-50" />
                <p className="mb-1">No test plan generated yet.</p>
                <p className="mb-0">Click <strong>"AI Test Plan"</strong> above to generate a structured testing blueprint.</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
