import React, { useState, useEffect, useRef } from "react";
import type {
  PreviewSession,
  BrowserSession,
  BrowserTask,
  BrowserScreenshot,
  BrowserConsoleLog,
  AppDetection,
} from "../../types/api";
import { previewApi, browserApi } from "../../services/apiClient";

interface LivePreviewWorkspaceViewProps {
  projectId: string;
}

type ActiveTab = "preview" | "gallery" | "console" | "container_logs" | "tasks";
type ViewportMode = "desktop" | "tablet" | "mobile";

export const LivePreviewWorkspaceView: React.FC<LivePreviewWorkspaceViewProps> = ({ projectId }) => {
  const [activeTab, setActiveTab] = useState<ActiveTab>("preview");
  const [viewport, setViewport] = useState<ViewportMode>("desktop");

  // State
  const [detection, setDetection] = useState<AppDetection | null>(null);
  const [previewSession, setPreviewSession] = useState<PreviewSession | null>(null);
  const [browserSession, setBrowserSession] = useState<BrowserSession | null>(null);
  const [tasks, setTasks] = useState<BrowserTask[]>([]);
  const [screenshots, setScreenshots] = useState<BrowserScreenshot[]>([]);
  const [consoleLogs, setConsoleLogs] = useState<BrowserConsoleLog[]>([]);
  const [containerLogs, setContainerLogs] = useState<string>("");

  // UI state
  const [isDetecting, setIsDetecting] = useState<boolean>(false);
  const [isLaunching, setIsLaunching] = useState<boolean>(false);
  const [isStopping, setIsStopping] = useState<boolean>(false);
  const [isExecutingTask, setIsExecutingTask] = useState<boolean>(false);
  const [isLoadingLogs, setIsLoadingLogs] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string>("");
  const [selectedScreenshot, setSelectedScreenshot] = useState<BrowserScreenshot | null>(null);
  const [logFilter, setLogFilter] = useState<string>("all");

  const iframeRef = useRef<HTMLIFrameElement>(null);

  // Load preview session and detection on mount
  useEffect(() => {
    loadPreviewState();
  }, [projectId]);

  const loadPreviewState = async () => {
    setErrorMessage("");
    try {
      setIsDetecting(true);
      const det = await previewApi.detect(projectId);
      if (det) {
        setDetection(det);
      }
    } catch {
      // Detection might be empty for blank workspaces
    } finally {
      setIsDetecting(false);
    }

    try {
      const list = await previewApi.list(projectId);
      if (list && list.length > 0) {
        const latest = list[0];
        setPreviewSession(latest);
        if (latest.status === "running" || latest.status === "starting") {
          loadBrowserSession(latest.id);
          loadContainerLogs(latest.id);
        }
      }
    } catch (err: any) {
      console.warn("Failed to load preview list", err);
    }
  };

  const loadBrowserSession = async (previewSessionId: string) => {
    try {
      const bSessions = await browserApi.listSessions(previewSessionId);
      if (bSessions && bSessions.length > 0) {
        const active = bSessions.find((s: BrowserSession) => s.status === "active") || bSessions[0];
        setBrowserSession(active);
        refreshBrowserData(active.id);
      }
    } catch (err) {
      console.warn("Failed to list browser sessions", err);
    }
  };

  const refreshBrowserData = async (bSessionId: string) => {
    try {
      const [sc, logs, tks] = await Promise.all([
        browserApi.getScreenshots(bSessionId),
        browserApi.getLogs(bSessionId),
        browserApi.listTasks(bSessionId),
      ]);

      if (sc) setScreenshots(sc);
      if (logs) setConsoleLogs(logs);
      if (tks) setTasks(tks);
    } catch (err) {
      console.warn("Error refreshing browser data", err);
    }
  };

  const loadContainerLogs = async (sessionId: string) => {
    try {
      setIsLoadingLogs(true);
      const res = await previewApi.getLogs(sessionId, 200);
      if (res && res.logs) {
        setContainerLogs(res.logs);
      }
    } catch {
      // ignore
    } finally {
      setIsLoadingLogs(false);
    }
  };

  // Launch Preview
  const handleLaunchPreview = async () => {
    setIsLaunching(true);
    setErrorMessage("");
    try {
      const res = await previewApi.launch({
        project_id: projectId,
        timeout_seconds: 12,
      });

      if (res) {
        setPreviewSession(res);
        // Automatically create or connect browser session
        const bRes = await browserApi.createSession({
          preview_session_id: res.id,
          viewport_width: 1280,
          viewport_height: 720,
        });
        if (bRes) {
          setBrowserSession(bRes);
          refreshBrowserData(bRes.id);
        }
      }
    } catch (err: any) {
      setErrorMessage(err.message || "Failed to launch application preview container.");
    } finally {
      setIsLaunching(false);
    }
  };

  // Stop Preview
  const handleStopPreview = async () => {
    if (!previewSession) return;
    setIsStopping(true);
    try {
      const res = await previewApi.stop(previewSession.id);
      if (res) {
        setPreviewSession(res);
      }
      if (browserSession) {
        await browserApi.closeSession(browserSession.id);
        setBrowserSession((prev) => (prev ? { ...prev, status: "closed" } : null));
      }
    } catch (err: any) {
      setErrorMessage(err.message || "Failed to stop preview container.");
    } finally {
      setIsStopping(false);
    }
  };

  // Run Browser Automation Task
  const handleRunTask = async (taskType: "inspect_page" | "capture_screenshot" | "full_ui_test") => {
    if (!browserSession || !previewSession) return;
    setIsExecutingTask(true);
    setErrorMessage("");
    try {
      const res = await browserApi.runTask(browserSession.id, {
        task_type: taskType,
        target_url: previewSession.preview_url,
        capture_screenshot: true,
        inspect_dom: true,
      });

      if (res) {
        await refreshBrowserData(browserSession.id);
        if (taskType === "capture_screenshot") {
          setActiveTab("gallery");
        }
      }
    } catch (err: any) {
      setErrorMessage(err.message || "Browser task execution encountered an error.");
    } finally {
      setIsExecutingTask(false);
    }
  };

  const handleReloadIframe = () => {
    if (iframeRef.current && previewSession?.preview_url) {
      iframeRef.current.src = previewSession.preview_url;
    }
  };

  // Filter logs
  const filteredLogs = consoleLogs.filter((log) => {
    if (logFilter === "all") return true;
    if (logFilter === "error") return log.log_type === "error" || log.log_type === "network_error";
    if (logFilter === "warning") return log.log_type === "warning";
    if (logFilter === "info") return log.log_type === "info" || log.log_type === "log";
    return true;
  });

  const getViewportWidth = (): string => {
    switch (viewport) {
      case "mobile":
        return "375px";
      case "tablet":
        return "768px";
      default:
        return "100%";
    }
  };

  return (
    <div className="d-flex flex-column h-100 bg-dark text-light overflow-hidden">
      {/* Top Header & Container Controls */}
      <div className="p-3 border-bottom border-secondary d-flex flex-wrap align-items-center justify-content-between gap-2 bg-black bg-opacity-40">
        <div className="d-flex align-items-center gap-3">
          <div className="d-flex align-items-center gap-2">
            <span className="fs-5 fw-bold text-info">Live Preview & Browser Studio</span>
            <span className="badge bg-secondary text-uppercase small">Phase 7</span>
          </div>

          {previewSession ? (
            <div className="d-flex align-items-center gap-2">
              <span
                className={`badge ${
                  previewSession.status === "running"
                    ? "bg-success"
                    : previewSession.status === "starting"
                    ? "bg-warning text-dark"
                    : "bg-secondary"
                }`}
              >
                {previewSession.status.toUpperCase()}
              </span>
              {previewSession.status === "running" && (
                <span className={`badge ${previewSession.is_healthy ? "bg-info text-dark" : "bg-danger"}`}>
                  {previewSession.is_healthy ? "HEALTHY" : "PROBING"}
                </span>
              )}
              <span className="text-muted small">
                Port: <code className="text-light">{previewSession.host_port}</code>
              </span>
              <span className="text-muted small">
                Runtime: <code className="text-light">{previewSession.runtime}</code>
              </span>
            </div>
          ) : (
            detection && (
              <span className="text-muted small">
                Detected: <span className="text-light fw-medium">{detection.description}</span> (Port{" "}
                {detection.container_port})
              </span>
            )
          )}
        </div>

        <div className="d-flex align-items-center gap-2">
          {(!previewSession || previewSession.status !== "running") && (
            <button
              className="btn btn-primary btn-sm d-flex align-items-center gap-1"
              onClick={handleLaunchPreview}
              disabled={isLaunching || isDetecting}
            >
              {isLaunching ? (
                <>
                  <span className="spinner-border spinner-border-sm" role="status" />
                  <span>Launching Sandbox...</span>
                </>
              ) : (
                <>
                  <span>&#9654;</span>
                  <span>Launch Preview Container</span>
                </>
              )}
            </button>
          )}

          {previewSession && previewSession.status === "running" && (
            <>
              <button
                className="btn btn-outline-danger btn-sm d-flex align-items-center gap-1"
                onClick={handleStopPreview}
                disabled={isStopping}
              >
                {isStopping ? (
                  <span className="spinner-border spinner-border-sm" role="status" />
                ) : (
                  <span>&#9632; Stop Container</span>
                )}
              </button>

              <button
                className="btn btn-outline-secondary btn-sm"
                onClick={handleReloadIframe}
                title="Reload Frame"
              >
                &#8635; Reload
              </button>

              <a
                href={previewSession.preview_url}
                target="_blank"
                rel="noreferrer"
                className="btn btn-outline-info btn-sm d-flex align-items-center gap-1"
                title="Open in external browser window"
              >
                <span>&#8599; Open {previewSession.preview_url}</span>
              </a>
            </>
          )}
        </div>
      </div>

      {/* Error notification banner */}
      {errorMessage && (
        <div className="alert alert-danger mb-0 py-2 px-3 rounded-0 d-flex justify-content-between align-items-center">
          <span className="small">{errorMessage}</span>
          <button
            type="button"
            className="btn-close btn-close-white small"
            onClick={() => setErrorMessage("")}
          />
        </div>
      )}

      {/* Browser Automation Action Bar (when active) */}
      {previewSession && previewSession.status === "running" && (
        <div className="px-3 py-2 bg-dark border-bottom border-secondary d-flex align-items-center justify-content-between">
          <div className="d-flex align-items-center gap-2">
            <span className="text-muted small fw-semibold">Automation Actions:</span>
            <button
              className="btn btn-sm btn-outline-success"
              onClick={() => handleRunTask("full_ui_test")}
              disabled={isExecutingTask}
            >
              {isExecutingTask ? "Running Test..." : "&#10003; Run UI Test"}
            </button>
            <button
              className="btn btn-sm btn-outline-warning text-light"
              onClick={() => handleRunTask("capture_screenshot")}
              disabled={isExecutingTask}
            >
              &#128247; Take Screenshot
            </button>
            <button
              className="btn btn-sm btn-outline-info"
              onClick={() => handleRunTask("inspect_page")}
              disabled={isExecutingTask}
            >
              &#128269; Inspect DOM
            </button>
          </div>

          {/* Viewport switchers for Preview tab */}
          {activeTab === "preview" && (
            <div className="btn-group btn-group-sm">
              <button
                className={`btn ${viewport === "desktop" ? "btn-secondary" : "btn-outline-secondary"}`}
                onClick={() => setViewport("desktop")}
                title="Desktop (100%)"
              >
                Desktop
              </button>
              <button
                className={`btn ${viewport === "tablet" ? "btn-secondary" : "btn-outline-secondary"}`}
                onClick={() => setViewport("tablet")}
                title="Tablet (768px)"
              >
                Tablet
              </button>
              <button
                className={`btn ${viewport === "mobile" ? "btn-secondary" : "btn-outline-secondary"}`}
                onClick={() => setViewport("mobile")}
                title="Mobile (375px)"
              >
                Mobile
              </button>
            </div>
          )}
        </div>
      )}

      {/* Secondary Tab Bar */}
      <div className="d-flex border-bottom border-secondary bg-black bg-opacity-20 px-3">
        <button
          className={`btn btn-link text-decoration-none px-3 py-2 small fw-medium ${
            activeTab === "preview" ? "text-info border-bottom border-2 border-info" : "text-muted"
          }`}
          onClick={() => setActiveTab("preview")}
        >
          &#128187; Live Preview
        </button>
        <button
          className={`btn btn-link text-decoration-none px-3 py-2 small fw-medium ${
            activeTab === "gallery" ? "text-info border-bottom border-2 border-info" : "text-muted"
          }`}
          onClick={() => setActiveTab("gallery")}
        >
          &#128444; Screenshot Gallery ({screenshots.length})
        </button>
        <button
          className={`btn btn-link text-decoration-none px-3 py-2 small fw-medium ${
            activeTab === "console" ? "text-info border-bottom border-2 border-info" : "text-muted"
          }`}
          onClick={() => setActiveTab("console")}
        >
          &#9888; Console & Network Logs ({consoleLogs.length})
        </button>
        <button
          className={`btn btn-link text-decoration-none px-3 py-2 small fw-medium ${
            activeTab === "container_logs" ? "text-info border-bottom border-2 border-info" : "text-muted"
          }`}
          onClick={() => {
            setActiveTab("container_logs");
            if (previewSession) loadContainerLogs(previewSession.id);
          }}
        >
          &#128196; Container Logs
        </button>
        <button
          className={`btn btn-link text-decoration-none px-3 py-2 small fw-medium ${
            activeTab === "tasks" ? "text-info border-bottom border-2 border-info" : "text-muted"
          }`}
          onClick={() => setActiveTab("tasks")}
        >
          &#9201; Task History ({tasks.length})
        </button>
      </div>

      {/* Tab Panels */}
      <div className="flex-grow-1 overflow-auto p-3 position-relative">
        {/* TAB 1: LIVE PREVIEW IFRAME */}
        {activeTab === "preview" && (
          <div className="h-100 d-flex flex-column align-items-center justify-content-center">
            {previewSession && previewSession.status === "running" ? (
              <div
                className="h-100 bg-white rounded shadow-sm overflow-hidden d-flex flex-column transition-all"
                style={{ width: getViewportWidth(), maxWidth: "100%" }}
              >
                <div className="bg-light p-2 border-bottom d-flex align-items-center gap-2 small text-dark">
                  <span className="badge bg-secondary">URL</span>
                  <input
                    type="text"
                    readOnly
                    value={previewSession.preview_url}
                    className="form-control form-control-sm font-monospace py-0"
                  />
                  <button
                    className="btn btn-sm btn-outline-secondary py-0"
                    onClick={() => navigator.clipboard.writeText(previewSession.preview_url)}
                    title="Copy URL"
                  >
                    Copy
                  </button>
                </div>
                <iframe
                  ref={iframeRef}
                  src={previewSession.preview_url}
                  title="DevForge Application Live Preview"
                  className="w-100 flex-grow-1 border-0"
                  sandbox="allow-scripts allow-forms allow-same-origin allow-modals"
                />
              </div>
            ) : (
              <div className="text-center p-5 text-muted">
                <div className="fs-1 mb-3">&#128640;</div>
                <h5>Application Preview Offline</h5>
                <p className="small mb-4">
                  Launch your generated project inside an isolated Docker container with local loopback port isolation.
                </p>
                <button
                  className="btn btn-primary"
                  onClick={handleLaunchPreview}
                  disabled={isLaunching || isDetecting}
                >
                  {isLaunching ? "Launching Container..." : "Launch Application Preview"}
                </button>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: SCREENSHOT GALLERY */}
        {activeTab === "gallery" && (
          <div className="h-100">
            {screenshots.length === 0 ? (
              <div className="text-center py-5 text-muted">
                <div className="fs-1 mb-2">&#128247;</div>
                <p>No screenshots captured yet.</p>
                <p className="small">
                  Click &ldquo;Take Screenshot&rdquo; or &ldquo;Run UI Test&rdquo; in the automation bar to capture page visuals.
                </p>
              </div>
            ) : (
              <div className="row g-3">
                {screenshots.map((sc) => (
                  <div key={sc.id} className="col-12 col-sm-6 col-md-4 col-lg-3">
                    <div
                      className="card bg-dark border-secondary h-100 cursor-pointer hover-shadow"
                      onClick={() => setSelectedScreenshot(sc)}
                    >
                      <img
                        src={`data:image/png;base64,${sc.image_base64}`}
                        alt={sc.caption}
                        className="card-img-top bg-black object-fit-contain"
                        style={{ height: "160px" }}
                      />
                      <div className="card-body p-2">
                        <p className="card-text small mb-1 fw-medium text-truncate">{sc.caption}</p>
                        <div className="d-flex justify-content-between text-muted extra-small">
                          <span>{sc.width} &times; {sc.height}</span>
                          <span>{new Date(sc.created_at).toLocaleTimeString()}</span>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 3: CONSOLE & NETWORK LOGS */}
        {activeTab === "console" && (
          <div className="h-100 d-flex flex-column">
            <div className="d-flex align-items-center justify-content-between mb-2">
              <span className="small text-muted">Page runtime events & errors:</span>
              <div className="btn-group btn-group-sm">
                <button
                  className={`btn ${logFilter === "all" ? "btn-secondary" : "btn-outline-secondary"}`}
                  onClick={() => setLogFilter("all")}
                >
                  All ({consoleLogs.length})
                </button>
                <button
                  className={`btn ${logFilter === "error" ? "btn-danger" : "btn-outline-danger"}`}
                  onClick={() => setLogFilter("error")}
                >
                  Errors ({consoleLogs.filter((l) => l.log_type === "error" || l.log_type === "network_error").length})
                </button>
                <button
                  className={`btn ${logFilter === "warning" ? "btn-warning text-dark" : "btn-outline-warning"}`}
                  onClick={() => setLogFilter("warning")}
                >
                  Warnings ({consoleLogs.filter((l) => l.log_type === "warning").length})
                </button>
              </div>
            </div>

            <div className="flex-grow-1 bg-black p-3 font-monospace small rounded border border-secondary overflow-auto">
              {filteredLogs.length === 0 ? (
                <div className="text-muted text-center py-4">No console or network events recorded.</div>
              ) : (
                filteredLogs.map((log) => (
                  <div
                    key={log.id}
                    className={`mb-1 py-1 px-2 rounded ${
                      log.log_type === "error" || log.log_type === "network_error"
                        ? "bg-danger bg-opacity-25 text-danger"
                        : log.log_type === "warning"
                        ? "bg-warning bg-opacity-25 text-warning"
                        : "text-light"
                    }`}
                  >
                    <span className="badge bg-secondary me-2">{log.log_type.toUpperCase()}</span>
                    <span>{log.text}</span>
                    {log.location && <span className="text-muted ms-2 small">({log.location})</span>}
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {/* TAB 4: CONTAINER LOGS */}
        {activeTab === "container_logs" && (
          <div className="h-100 d-flex flex-column">
            <div className="d-flex justify-content-between align-items-center mb-2">
              <span className="small text-muted">Docker stdout / stderr:</span>
              <button
                className="btn btn-sm btn-outline-secondary"
                onClick={() => previewSession && loadContainerLogs(previewSession.id)}
                disabled={isLoadingLogs || !previewSession}
              >
                {isLoadingLogs ? "Loading..." : "Refresh Logs"}
              </button>
            </div>
            <pre className="flex-grow-1 bg-black text-light p-3 font-monospace small rounded border border-secondary overflow-auto mb-0">
              {containerLogs || (previewSession ? "No logs output yet." : "Preview container not running.")}
            </pre>
          </div>
        )}

        {/* TAB 5: BROWSER TASKS HISTORY */}
        {activeTab === "tasks" && (
          <div className="h-100 overflow-auto">
            {tasks.length === 0 ? (
              <div className="text-center py-5 text-muted">No browser tasks executed yet.</div>
            ) : (
              <div className="table-responsive">
                <table className="table table-dark table-striped table-hover small">
                  <thead>
                    <tr>
                      <th>Status</th>
                      <th>Task Type</th>
                      <th>Summary</th>
                      <th>Duration</th>
                      <th>Time</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tasks.map((t) => (
                      <tr key={t.id}>
                        <td>
                          <span
                            className={`badge ${
                              t.status === "completed"
                                ? "bg-success"
                                : t.status === "failed"
                                ? "bg-danger"
                                : "bg-warning text-dark"
                            }`}
                          >
                            {t.status.toUpperCase()}
                          </span>
                        </td>
                        <td className="fw-medium">{t.task_type}</td>
                        <td>{t.result_summary || t.error_message || "-"}</td>
                        <td>{t.duration_ms} ms</td>
                        <td className="text-muted">{new Date(t.created_at).toLocaleTimeString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Lightbox Modal for Screenshots */}
      {selectedScreenshot && (
        <div
          className="modal show d-block bg-black bg-opacity-75"
          tabIndex={-1}
          onClick={() => setSelectedScreenshot(null)}
        >
          <div className="modal-dialog modal-xl modal-dialog-centered" onClick={(e) => e.stopPropagation()}>
            <div className="modal-content bg-dark text-light border-secondary">
              <div className="modal-header border-secondary py-2">
                <h6 className="modal-title">{selectedScreenshot.caption}</h6>
                <button
                  type="button"
                  className="btn-close btn-close-white"
                  onClick={() => setSelectedScreenshot(null)}
                />
              </div>
              <div className="modal-body p-0 text-center bg-black">
                <img
                  src={`data:image/png;base64,${selectedScreenshot.image_base64}`}
                  alt={selectedScreenshot.caption}
                  className="img-fluid max-vh-75"
                />
              </div>
              <div className="modal-footer border-secondary py-2 justify-content-between">
                <span className="small text-muted">
                  {selectedScreenshot.width} &times; {selectedScreenshot.height} &bull;{" "}
                  {new Date(selectedScreenshot.created_at).toLocaleString()}
                </span>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setSelectedScreenshot(null)}
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
