import React, { useState, useEffect } from "react";
import {
  CodeQualityReport,
  DependencyAudit,
  FindingStatus,
  RemediationProposal,
  ScanType,
  SecurityFinding,
  SecurityScan,
  SecurityScanLog,
  SeverityLevel,
} from "../../types/api";
import { securityApi } from "../../services/apiClient";

interface SecurityWorkspaceViewProps {
  projectId: string;
}

export const SecurityWorkspaceView: React.FC<SecurityWorkspaceViewProps> = ({ projectId }) => {
  const [activeTab, setActiveTab] = useState<"findings" | "quality" | "dependencies" | "remediations" | "logs">("findings");
  const [scans, setScans] = useState<SecurityScan[]>([]);
  const [selectedScan, setSelectedScan] = useState<SecurityScan | null>(null);
  const [findings, setFindings] = useState<SecurityFinding[]>([]);
  const [qualityReport, setQualityReport] = useState<CodeQualityReport | null>(null);
  const [dependencies, setDependencies] = useState<DependencyAudit[]>([]);
  const [remediations, setRemediations] = useState<RemediationProposal[]>([]);
  const [logs, setLogs] = useState<SecurityScanLog[]>([]);

  // Filter state
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");

  // UI state
  const [loading, setLoading] = useState<boolean>(false);
  const [scanning, setScanning] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Remediation Modal
  const [activeProposal, setActiveProposal] = useState<RemediationProposal | null>(null);
  const [actionLoading, setActionLoading] = useState<boolean>(false);

  // Load scans on project change
  useEffect(() => {
    loadScans();
  }, [projectId]);

  const loadScans = async () => {
    setLoading(true);
    setError(null);
    try {
      const scanList = await securityApi.getScans(projectId);
      setScans(scanList);
      if (scanList.length > 0) {
        selectScan(scanList[0]);
      } else {
        setFindings([]);
        setQualityReport(null);
        setDependencies([]);
        setRemediations([]);
      }
    } catch (err: any) {
      setError(err.message || "Failed to load security scans.");
    } finally {
      setLoading(false);
    }
  };

  const selectScan = async (scan: SecurityScan) => {
    setSelectedScan(scan);
    try {
      const [findingsData, qualityData, depData, remData, logData] = await Promise.all([
        securityApi.getFindings(projectId, { scan_id: scan.id }),
        securityApi.getQualityReport(scan.id).catch(() => null),
        securityApi.getDependencies(scan.id).catch(() => []),
        securityApi.getRemediations({ project_id: projectId }),
        securityApi.getScanLogs(scan.id).catch(() => []),
      ]);
      setFindings(findingsData);
      setQualityReport(qualityData);
      setDependencies(depData);
      setRemediations(remData);
      setLogs(logData);
    } catch (err: any) {
      setError(err.message || "Failed to load scan details.");
    }
  };

  const handleStartScan = async (scanType: ScanType = "full") => {
    setScanning(true);
    setError(null);
    setSuccessMsg(null);
    try {
      await securityApi.startScan({
        project_id: projectId,
        scan_type: scanType,
        privacy_mode: "local_only",
      });
      setSuccessMsg(`Scan initiated successfully (${scanType}).`);
      await loadScans();
    } catch (err: any) {
      setError(err.message || "Could not trigger security scan.");
    } finally {
      setScanning(false);
    }
  };

  const handleProposeFix = async (finding: SecurityFinding) => {
    setActionLoading(true);
    setError(null);
    try {
      const proposal = await securityApi.proposeRemediation({
        finding_id: finding.id,
        privacy_mode: "local_only",
      });
      setActiveProposal(proposal);
      setSuccessMsg(`Generated remediation proposal for: ${finding.title}`);
      // Refresh remediations list
      const remData = await securityApi.getRemediations({ project_id: projectId });
      setRemediations(remData);
    } catch (err: any) {
      setError(err.message || "Failed to generate remediation proposal.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleApplyRemediation = async (proposalId: string) => {
    setActionLoading(true);
    setError(null);
    try {
      const updated = await securityApi.applyRemediation(proposalId, { run_tests: false });
      setSuccessMsg(`Remediation applied successfully with Phase 8 checkpoint! Target: ${updated.target_file}`);
      setActiveProposal(null);
      // Reload scans and findings
      await loadScans();
    } catch (err: any) {
      setError(err.message || "Failed to apply remediation.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleRejectRemediation = async (proposalId: string) => {
    setActionLoading(true);
    setError(null);
    try {
      await securityApi.rejectRemediation(proposalId, { reason: "User rejected remediation proposal." });
      setSuccessMsg("Remediation proposal rejected.");
      setActiveProposal(null);
      const remData = await securityApi.getRemediations({ project_id: projectId });
      setRemediations(remData);
    } catch (err: any) {
      setError(err.message || "Failed to reject remediation.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleUpdateStatus = async (findingId: string, newStatus: FindingStatus) => {
    try {
      await securityApi.updateFindingStatus(findingId, { status: newStatus });
      setFindings((prev) =>
        prev.map((f) => (f.id === findingId ? { ...f, status: newStatus } : f))
      );
      setSuccessMsg(`Finding status updated to: ${newStatus}`);
    } catch (err: any) {
      setError(err.message || "Failed to update finding status.");
    }
  };

  const filteredFindings = findings.filter((f) => {
    if (severityFilter !== "all" && f.severity !== severityFilter) return false;
    if (statusFilter !== "all" && f.status !== statusFilter) return false;
    return true;
  });

  const getSeverityBadgeClass = (severity: SeverityLevel) => {
    switch (severity) {
      case "critical":
        return "bg-danger text-white";
      case "high":
        return "bg-warning text-dark";
      case "medium":
        return "bg-info text-dark";
      case "low":
        return "bg-secondary text-white";
      default:
        return "bg-light text-dark";
    }
  };

  return (
    <div className="security-workspace p-3 h-100 d-flex flex-column bg-dark text-light" data-testid="security-workspace-view">
      {/* Top Banner / Actions */}
      <div className="d-flex justify-content-between align-items-center mb-3 pb-2 border-bottom border-secondary">
        <div>
          <h5 className="mb-1 text-white d-flex align-items-center gap-2">
            <span>🛡️</span> Security & Code Quality Studio
          </h5>
          <small className="text-muted">
            Automated vulnerability detection, dependency audit, and verifiable code repair.
          </small>
        </div>
        <div className="d-flex gap-2 align-items-center">
          {scans.length > 1 && (
            <select
              className="form-select form-select-sm bg-dark text-light border-secondary"
              value={selectedScan?.id || ""}
              onChange={(e) => {
                const found = scans.find((s) => s.id === e.target.value);
                if (found) selectScan(found);
              }}
              style={{ maxWidth: 220 }}
            >
              {scans.map((s) => (
                <option key={s.id} value={s.id}>
                  {new Date(s.created_at).toLocaleTimeString()} ({s.scan_type})
                </option>
              ))}
            </select>
          )}
          <button
            className="btn btn-outline-light btn-sm"
            onClick={loadScans}
            disabled={loading || scanning}
            title="Refresh Scan Data"
          >
            ↻ Refresh
          </button>
          <button
            className="btn btn-primary btn-sm px-3"
            onClick={() => handleStartScan("full")}
            disabled={loading || scanning}
            data-testid="start-scan-btn"
          >
            {scanning ? "Scanning Workspace..." : "▶ Run Security & Quality Scan"}
          </button>
        </div>
      </div>

      {/* Notifications */}
      {error && (
        <div className="alert alert-danger py-2 px-3 small d-flex justify-content-between align-items-center mb-2" role="alert">
          <span>{error}</span>
          <button className="btn-close btn-close-white btn-sm" onClick={() => setError(null)} />
        </div>
      )}
      {successMsg && (
        <div className="alert alert-success py-2 px-3 small d-flex justify-content-between align-items-center mb-2" role="alert">
          <span>{successMsg}</span>
          <button className="btn-close btn-close-white btn-sm" onClick={() => setSuccessMsg(null)} />
        </div>
      )}

      {/* Metric Cards Row */}
      <div className="row g-2 mb-3">
        <div className="col-md-2">
          <div className="card bg-secondary bg-opacity-25 border-danger border-opacity-50 text-center p-2" data-testid="critical-count-card">
            <span className="text-danger fw-bold fs-4">{selectedScan?.critical_count ?? 0}</span>
            <small className="text-muted text-uppercase fw-semibold" style={{ fontSize: "0.75rem" }}>Critical</small>
          </div>
        </div>
        <div className="col-md-2">
          <div className="card bg-secondary bg-opacity-25 border-warning border-opacity-50 text-center p-2" data-testid="high-count-card">
            <span className="text-warning fw-bold fs-4">{selectedScan?.high_count ?? 0}</span>
            <small className="text-muted text-uppercase fw-semibold" style={{ fontSize: "0.75rem" }}>High</small>
          </div>
        </div>
        <div className="col-md-2">
          <div className="card bg-secondary bg-opacity-25 border-info border-opacity-50 text-center p-2" data-testid="medium-count-card">
            <span className="text-info fw-bold fs-4">{selectedScan?.medium_count ?? 0}</span>
            <small className="text-muted text-uppercase fw-semibold" style={{ fontSize: "0.75rem" }}>Medium</small>
          </div>
        </div>
        <div className="col-md-2">
          <div className="card bg-secondary bg-opacity-25 border-secondary text-center p-2">
            <span className="text-light fw-bold fs-4">{(selectedScan?.low_count ?? 0) + (selectedScan?.info_count ?? 0)}</span>
            <small className="text-muted text-uppercase fw-semibold" style={{ fontSize: "0.75rem" }}>Low / Info</small>
          </div>
        </div>
        <div className="col-md-4">
          <div className="card bg-secondary bg-opacity-25 border-success border-opacity-50 text-center p-2 d-flex flex-row justify-content-around align-items-center" data-testid="quality-score-card">
            <div>
              <span className="text-success fw-bold fs-4">{selectedScan?.quality_score?.toFixed(0) ?? 100} / 100</span>
              <div className="text-muted text-uppercase fw-semibold" style={{ fontSize: "0.75rem" }}>Quality Score</div>
            </div>
            <div className="vr border-secondary"></div>
            <div>
              <span className="badge bg-success fs-5 px-3">{qualityReport?.grade ?? "A"}</span>
              <div className="text-muted text-uppercase fw-semibold" style={{ fontSize: "0.75rem" }}>Grade</div>
            </div>
          </div>
        </div>
      </div>

      {/* Studio Navigation Tabs */}
      <ul className="nav nav-tabs nav-tabs-dark border-secondary mb-3">
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "findings" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("findings")}
            data-testid="tab-findings"
          >
            Findings ({findings.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "quality" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("quality")}
            data-testid="tab-quality"
          >
            Code Quality
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "dependencies" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("dependencies")}
            data-testid="tab-dependencies"
          >
            Dependencies ({dependencies.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "remediations" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("remediations")}
            data-testid="tab-remediations"
          >
            Remediations ({remediations.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            className={`nav-link text-light ${activeTab === "logs" ? "active bg-secondary bg-opacity-50 border-secondary" : ""}`}
            onClick={() => setActiveTab("logs")}
            data-testid="tab-logs"
          >
            Scan Logs ({logs.length})
          </button>
        </li>
      </ul>

      {/* Tab Contents */}
      <div className="tab-content flex-grow-1 overflow-auto">
        {/* FINDINGS TAB */}
        {activeTab === "findings" && (
          <div className="findings-pane">
            {/* Filter Bar */}
            <div className="d-flex gap-3 mb-3 align-items-center bg-secondary bg-opacity-10 p-2 rounded">
              <div className="d-flex align-items-center gap-2">
                <small className="text-muted">Severity:</small>
                <select
                  className="form-select form-select-sm bg-dark text-light border-secondary"
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  data-testid="severity-filter"
                >
                  <option value="all">All Severities</option>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                  <option value="informational">Informational</option>
                </select>
              </div>

              <div className="d-flex align-items-center gap-2">
                <small className="text-muted">Status:</small>
                <select
                  className="form-select form-select-sm bg-dark text-light border-secondary"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                >
                  <option value="all">All Statuses</option>
                  <option value="open">Open</option>
                  <option value="remediated">Remediated</option>
                  <option value="false_positive">False Positive</option>
                  <option value="dismissed">Dismissed</option>
                </select>
              </div>

              <div className="ms-auto text-muted small">
                Showing {filteredFindings.length} of {findings.length} findings
              </div>
            </div>

            {/* Findings List */}
            {filteredFindings.length === 0 ? (
              <div className="text-center py-5 text-muted border border-secondary border-dashed rounded">
                <p className="mb-0">No security findings matching the selected filters.</p>
              </div>
            ) : (
              <div className="d-flex flex-column gap-2" data-testid="findings-list">
                {filteredFindings.map((f) => (
                  <div key={f.id} className="card bg-secondary bg-opacity-10 border-secondary p-3">
                    <div className="d-flex justify-content-between align-items-start mb-2">
                      <div className="d-flex align-items-center gap-2">
                        <span className={`badge ${getSeverityBadgeClass(f.severity)} text-uppercase`}>
                          {f.severity}
                        </span>
                        <span className="badge bg-dark border border-secondary text-light">
                          {f.category}
                        </span>
                        <strong className="text-white fs-6">{f.title}</strong>
                      </div>
                      <div className="d-flex align-items-center gap-2">
                        <span className="badge bg-secondary">{f.status}</span>
                        {f.status === "open" && (
                          <div className="btn-group btn-group-sm">
                            <button
                              className="btn btn-outline-info btn-sm"
                              onClick={() => handleProposeFix(f)}
                              disabled={actionLoading}
                              title="Generate non-destructive patch"
                              data-testid={`propose-fix-${f.id}`}
                            >
                              💡 Propose Fix
                            </button>
                            <button
                              className="btn btn-outline-secondary btn-sm"
                              onClick={() => handleUpdateStatus(f.id, "false_positive")}
                            >
                              False Positive
                            </button>
                            <button
                              className="btn btn-outline-secondary btn-sm"
                              onClick={() => handleUpdateStatus(f.id, "dismissed")}
                            >
                              Dismiss
                            </button>
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="text-muted small mb-2">
                      📁 <code>{f.file_path}</code>
                      {f.line_start && <span> (Lines {f.line_start}{f.line_end && f.line_end !== f.line_start ? `-${f.line_end}` : ""})</span>}
                      <span className="ms-3">Source: <code>{f.scanner_source}</code></span>
                    </div>

                    <p className="small text-light mb-2">{f.description}</p>

                    {f.evidence && (
                      <div className="bg-black p-2 rounded mb-2 font-monospace small text-warning border border-dark">
                        <code>{f.evidence}</code>
                      </div>
                    )}

                    <div className="small text-info mb-1">
                      <strong>Remediation:</strong> {f.recommended_remediation}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* CODE QUALITY TAB */}
        {activeTab === "quality" && (
          <div className="quality-pane p-2">
            {qualityReport ? (
              <div className="row g-3">
                <div className="col-md-6">
                  <div className="card bg-secondary bg-opacity-10 border-secondary p-3">
                    <h6 className="text-white border-bottom border-secondary pb-2 mb-3">Maintainability & Metrics</h6>
                    <div className="mb-3">
                      <div className="d-flex justify-content-between small text-muted mb-1">
                        <span>Maintainability Index</span>
                        <strong className="text-light">{qualityReport.maintainability_index.toFixed(1)} / 100</strong>
                      </div>
                      <div className="progress bg-dark" style={{ height: "8px" }}>
                        <div
                          className="progress-bar bg-success"
                          role="progressbar"
                          style={{ width: `${qualityReport.maintainability_index}%` }}
                        />
                      </div>
                    </div>

                    <div className="d-flex justify-content-between small py-2 border-bottom border-secondary">
                      <span className="text-muted">Cyclomatic Complexity (Avg)</span>
                      <strong className="text-light">{qualityReport.cyclomatic_complexity_avg}</strong>
                    </div>
                    <div className="d-flex justify-content-between small py-2 border-bottom border-secondary">
                      <span className="text-muted">Total Lines of Code</span>
                      <strong className="text-light">{qualityReport.total_lines_of_code}</strong>
                    </div>
                    <div className="d-flex justify-content-between small py-2 border-bottom border-secondary">
                      <span className="text-muted">Files Analyzed</span>
                      <strong className="text-light">{qualityReport.total_files_analyzed}</strong>
                    </div>
                  </div>
                </div>

                <div className="col-md-6">
                  <div className="card bg-secondary bg-opacity-10 border-secondary p-3">
                    <h6 className="text-white border-bottom border-secondary pb-2 mb-3">Coverage & Health Heuristics</h6>
                    <div className="mb-3">
                      <div className="d-flex justify-content-between small text-muted mb-1">
                        <span>Documentation Coverage</span>
                        <strong className="text-light">{qualityReport.documentation_coverage_pct}%</strong>
                      </div>
                      <div className="progress bg-dark" style={{ height: "8px" }}>
                        <div
                          className="progress-bar bg-info"
                          role="progressbar"
                          style={{ width: `${qualityReport.documentation_coverage_pct}%` }}
                        />
                      </div>
                    </div>

                    <div className="mb-3">
                      <div className="d-flex justify-content-between small text-muted mb-1">
                        <span>Type Safety Coverage</span>
                        <strong className="text-light">{qualityReport.type_safety_coverage_pct}%</strong>
                      </div>
                      <div className="progress bg-dark" style={{ height: "8px" }}>
                        <div
                          className="progress-bar bg-primary"
                          role="progressbar"
                          style={{ width: `${qualityReport.type_safety_coverage_pct}%` }}
                        />
                      </div>
                    </div>

                    <div className="d-flex justify-content-between small py-2 border-bottom border-secondary">
                      <span className="text-muted">Missing Unit Test Indicators</span>
                      <strong className={qualityReport.missing_tests_count > 0 ? "text-warning" : "text-success"}>
                        {qualityReport.missing_tests_count} modules
                      </strong>
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="text-center py-5 text-muted border border-secondary border-dashed rounded">
                No code quality report available for this scan.
              </div>
            )}
          </div>
        )}

        {/* DEPENDENCIES TAB */}
        {activeTab === "dependencies" && (
          <div className="dependencies-pane">
            {dependencies.length === 0 ? (
              <div className="text-center py-5 text-muted border border-secondary border-dashed rounded">
                No dependencies manifests detected or audited in this workspace.
              </div>
            ) : (
              <div className="table-responsive">
                <table className="table table-dark table-hover border-secondary small mb-0">
                  <thead>
                    <tr>
                      <th>Package</th>
                      <th>Version</th>
                      <th>Ecosystem</th>
                      <th>Status</th>
                      <th>Advisory / Fix</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dependencies.map((dep) => (
                      <tr key={dep.id}>
                        <td className="fw-semibold text-white">{dep.package_name}</td>
                        <td><code>{dep.current_version}</code></td>
                        <td><span className="badge bg-secondary">{dep.ecosystem}</span></td>
                        <td>
                          {dep.is_vulnerable ? (
                            <span className="badge bg-danger text-white">Vulnerable</span>
                          ) : (
                            <span className="badge bg-success text-white">Safe</span>
                          )}
                        </td>
                        <td>
                          {dep.is_vulnerable ? (
                            <div>
                              <strong className="text-warning">{dep.advisory_id}: </strong>
                              <span>{dep.advisory_summary}</span>
                              <div className="text-info mt-1">💡 {dep.recommended_action}</div>
                            </div>
                          ) : (
                            <span className="text-muted">Up to date</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* REMEDIATIONS TAB */}
        {activeTab === "remediations" && (
          <div className="remediations-pane">
            {remediations.length === 0 ? (
              <div className="text-center py-5 text-muted border border-secondary border-dashed rounded">
                No remediation proposals generated yet. Click "Propose Fix" on any finding to generate a verified patch.
              </div>
            ) : (
              <div className="d-flex flex-column gap-3">
                {remediations.map((rem) => (
                  <div key={rem.id} className="card bg-secondary bg-opacity-10 border-secondary p-3">
                    <div className="d-flex justify-content-between align-items-center mb-2">
                      <div>
                        <strong className="text-white fs-6">Target: <code>{rem.target_file}</code></strong>
                        <span className={`badge ms-2 ${rem.status === "applied" ? "bg-success" : rem.status === "rejected" ? "bg-danger" : "bg-warning text-dark"}`}>
                          {rem.status.toUpperCase()}
                        </span>
                      </div>
                      {rem.status === "proposed" && (
                        <div className="btn-group btn-group-sm">
                          <button
                            className="btn btn-success"
                            onClick={() => handleApplyRemediation(rem.id)}
                            disabled={actionLoading}
                            data-testid={`apply-rem-${rem.id}`}
                          >
                            ✓ Approve & Apply
                          </button>
                          <button
                            className="btn btn-outline-danger"
                            onClick={() => handleRejectRemediation(rem.id)}
                            disabled={actionLoading}
                            data-testid={`reject-rem-${rem.id}`}
                          >
                            ✕ Reject
                          </button>
                        </div>
                      )}
                    </div>

                    <div className="text-muted small mb-2">
                      <span>Hash Verification: <code>{rem.original_hash.substring(0, 8)}...</code> ➔ <code>{rem.proposed_hash.substring(0, 8)}...</code></span>
                      {rem.checkpoint_id && <span className="ms-3 text-info">Git Checkpoint: <code>{rem.checkpoint_id}</code></span>}
                    </div>

                    <p className="small text-light mb-2">{rem.explanation}</p>

                    {/* Unified Diff */}
                    <pre className="bg-black p-3 rounded small font-monospace text-light border border-secondary mb-0 overflow-auto" style={{ maxHeight: "250px" }}>
                      {rem.diff_content.split("\n").map((line: string, idx: number) => {
                        let color = "text-muted";
                        if (line.startsWith("+")) color = "text-success";
                        else if (line.startsWith("-")) color = "text-danger";
                        else if (line.startsWith("@@")) color = "text-info";
                        return (
                          <div key={idx} className={color}>
                            {line}
                          </div>
                        );
                      })}
                    </pre>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* LOGS TAB */}
        {activeTab === "logs" && (
          <div className="logs-pane bg-black p-3 rounded font-monospace small border border-secondary" style={{ maxHeight: "400px", overflowY: "auto" }}>
            {logs.length === 0 ? (
              <span className="text-muted">No scan logs recorded.</span>
            ) : (
              logs.map((log) => (
                <div key={log.id} className="mb-1">
                  <span className="text-muted">[{new Date(log.timestamp).toLocaleTimeString()}] </span>
                  <span className={log.level === "error" ? "text-danger" : log.level === "warning" ? "text-warning" : "text-info"}>
                    [{log.level.toUpperCase()}]
                  </span>{" "}
                  <span className="text-light">{log.message}</span>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* Remediation Preview Modal */}
      {activeProposal && (
        <div className="modal d-block" tabIndex={-1} style={{ backgroundColor: "rgba(0,0,0,0.7)" }}>
          <div className="modal-dialog modal-lg modal-dialog-centered">
            <div className="modal-content bg-dark text-light border-secondary">
              <div className="modal-header border-secondary">
                <h5 className="modal-title text-white">Remediation Patch Preview</h5>
                <button type="button" className="btn-close btn-close-white" onClick={() => setActiveProposal(null)} />
              </div>
              <div className="modal-body">
                <div className="alert alert-info py-2 small mb-3">
                  <strong>Content Hash Guard:</strong> Patch is cryptographically bound to original content hash{" "}
                  <code>{activeProposal.original_hash.substring(0, 12)}...</code>. A Phase 8 Git safety checkpoint will be generated automatically before modification.
                </div>
                <div className="mb-2 text-muted small">
                  File: <strong><code>{activeProposal.target_file}</code></strong>
                </div>
                <pre className="bg-black p-3 rounded small font-monospace border border-secondary overflow-auto" style={{ maxHeight: "300px" }}>
                  {activeProposal.diff_content.split("\n").map((line: string, idx: number) => {
                    let color = "text-muted";
                    if (line.startsWith("+")) color = "text-success";
                    else if (line.startsWith("-")) color = "text-danger";
                    else if (line.startsWith("@@")) color = "text-info";
                    return (
                      <div key={idx} className={color}>
                        {line}
                      </div>
                    );
                  })}
                </pre>
              </div>
              <div className="modal-footer border-secondary">
                <button
                  type="button"
                  className="btn btn-outline-secondary"
                  onClick={() => setActiveProposal(null)}
                >
                  Close
                </button>
                <button
                  type="button"
                  className="btn btn-outline-danger"
                  onClick={() => handleRejectRemediation(activeProposal.id)}
                  disabled={actionLoading}
                >
                  Reject Patch
                </button>
                <button
                  type="button"
                  className="btn btn-success"
                  onClick={() => handleApplyRemediation(activeProposal.id)}
                  disabled={actionLoading}
                  data-testid="confirm-apply-btn"
                >
                  {actionLoading ? "Applying..." : "Approve & Apply Safe Patch"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
