import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  HardDrive,
  Play,
  RefreshCw,
  Shield,
  Square,
  Terminal,
  Trash2,
  XCircle,
} from "lucide-react";
import { executionApi } from "../../services/apiClient";
import type {
  DockerDaemonStatus,
  ExecutionDetail,
  RuntimeSpec,
} from "../../types/api";

interface ExecutionConsoleProps {
  projectId: string;
  projectFiles?: Array<{ path: string; is_directory?: boolean }>;
}

export const ExecutionConsole: React.FC<ExecutionConsoleProps> = ({
  projectId,
  projectFiles = [],
}) => {
  // Docker state
  const [dockerStatus, setDockerStatus] = useState<DockerDaemonStatus | null>(null);
  const [loadingStatus, setLoadingStatus] = useState<boolean>(true);

  // Runtimes & configurations
  const [runtimes, setRuntimes] = useState<RuntimeSpec[]>([]);
  const [selectedRuntime, setSelectedRuntime] = useState<string>("python3");
  const [entryFile, setEntryFile] = useState<string>("");
  const [commandArgs, setCommandArgs] = useState<string>("");
  const [timeoutSeconds, setTimeoutSeconds] = useState<number>(30);

  // Execution active states
  const [running, setRunning] = useState<boolean>(false);
  const [activeExecution, setActiveExecution] = useState<ExecutionDetail | null>(null);
  const [executionHistory, setExecutionHistory] = useState<ExecutionDetail[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [cleanupNotice, setCleanupNotice] = useState<string | null>(null);

  // Fetch Docker Engine Status
  const fetchDockerStatus = useCallback(async (refresh = false) => {
    setLoadingStatus(true);
    try {
      const res = await executionApi.getDockerStatus(refresh);
      const statusObj = (res as any)?.data !== undefined ? (res as any).data : res;
      setDockerStatus(statusObj);
    } catch (err: any) {
      setDockerStatus({
        is_available: false,
        server_version: "",
        api_version: "",
        os_type: "",
        is_linux: false,
        containers_running: 0,
        images_count: 0,
        error_detail: err?.message || "Failed to query Docker Engine.",
      });
    } finally {
      setLoadingStatus(false);
    }
  }, []);

  // Fetch allowlisted runtimes
  const fetchRuntimes = useCallback(async () => {
    try {
      const res = await executionApi.getRuntimes();
      const list = Array.isArray(res) ? res : (res as any)?.data || [];
      setRuntimes(list);
      if (list.length > 0 && !selectedRuntime) {
        setSelectedRuntime(list[0].id);
      }
    } catch {
      // Fallback
    }
  }, [selectedRuntime]);

  // Fetch execution history for project
  const fetchHistory = useCallback(async () => {
    if (!projectId) return;
    try {
      const res = await executionApi.getExecutions(projectId);
      const list = Array.isArray(res) ? res : (res as any)?.data || [];
      setExecutionHistory(list);
      if (list.length > 0 && !activeExecution) {
        setActiveExecution(list[0]);
      }
    } catch {
      // Non-critical
    }
  }, [projectId, activeExecution]);

  // Filter project files to runnable candidates
  const runnableFiles = projectFiles
    .filter((f) => !f.is_directory)
    .map((f) => f.path)
    .filter((p) => {
      const lower = p.toLowerCase();
      return lower.endsWith(".py") || lower.endsWith(".js") || lower.endsWith(".mjs");
    });

  // Initial auto-select of entry file if not set
  useEffect(() => {
    if (!entryFile && runnableFiles.length > 0) {
      const preferred =
        runnableFiles.find((p) => p === "main.py" || p === "app.py" || p === "index.js") ||
        runnableFiles[0];
      setEntryFile(preferred);
    }
  }, [runnableFiles, entryFile]);

  useEffect(() => {
    fetchDockerStatus(false);
    fetchRuntimes();
    fetchHistory();
  }, [fetchDockerStatus, fetchRuntimes, fetchHistory]);

  // Trigger Execution
  const handleExecute = async () => {
    if (!entryFile.trim()) {
      setErrorMsg("Please select or enter an entry file to execute.");
      return;
    }
    if (!dockerStatus?.is_available || !dockerStatus?.is_linux) {
      setErrorMsg("Docker is not available or not running Linux containers. Cannot execute code.");
      return;
    }

    setErrorMsg(null);
    setRunning(true);

    const argsList = commandArgs
      .split(" ")
      .map((a) => a.trim())
      .filter(Boolean);

    try {
      const res = await executionApi.createExecution({
        project_id: projectId,
        runtime: selectedRuntime,
        entry_file: entryFile.trim(),
        command_args: argsList,
        timeout_seconds: timeoutSeconds,
      });

      const item = (res as any)?.data !== undefined ? (res as any).data : res;
      setActiveExecution(item);
      setExecutionHistory((prev) => [item, ...prev.filter((e) => e.id !== item.id)]);
    } catch (err: any) {
      setErrorMsg(err?.message || "Execution request failed.");
    } finally {
      setRunning(false);
    }
  };

  // Cancel running execution
  const handleCancel = async () => {
    if (!activeExecution) return;
    try {
      const res = await executionApi.cancelExecution(activeExecution.id);
      const item = (res as any)?.data !== undefined ? (res as any).data : res;
      setActiveExecution(item);
      setExecutionHistory((prev) =>
        prev.map((e) => (e.id === item.id ? item : e))
      );
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to cancel execution.");
    } finally {
      setRunning(false);
    }
  };

  // Cleanup orphaned containers
  const handleCleanup = async () => {
    setCleanupNotice(null);
    try {
      const res = await executionApi.cleanupContainers();
      const count = (res as any)?.cleaned_containers ?? (res as any)?.data?.cleaned_containers ?? 0;
      setCleanupNotice(`Cleaned up ${count} stale container(s).`);
      fetchDockerStatus(true);
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to clean containers.");
    }
  };

  const isDockerReady = Boolean(dockerStatus?.is_available && dockerStatus?.is_linux);

  return (
    <div className="h-full flex flex-col bg-slate-900 text-slate-100 font-sans select-none overflow-hidden border-t border-slate-700">
      {/* Top Banner: Docker Status & Hardened Isolation Metrics */}
      <div className="px-4 py-2 bg-slate-950 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 font-medium">
            <Shield className="w-4 h-4 text-emerald-400" />
            <span className="text-slate-300">Phase 5 Docker Isolation:</span>
          </div>

          {loadingStatus ? (
            <span className="flex items-center gap-1 text-slate-400">
              <RefreshCw className="w-3 h-3 animate-spin" /> Checking Docker...
            </span>
          ) : isDockerReady ? (
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-emerald-950/80 text-emerald-300 border border-emerald-700/60 font-mono text-[11px]">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              Docker Engine v{dockerStatus?.server_version} ({dockerStatus?.os_type})
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-rose-950/80 text-rose-300 border border-rose-700/60 font-mono text-[11px]">
              <span className="w-2 h-2 rounded-full bg-rose-500" />
              Docker Offline / Disabled
            </span>
          )}

          {isDockerReady && (
            <div className="hidden md:flex items-center gap-3 text-slate-400 text-[11px]">
              <span className="flex items-center gap-1">
                <HardDrive className="w-3 h-3 text-slate-500" />
                {dockerStatus?.images_count} images
              </span>
              <span className="flex items-center gap-1">
                <Cpu className="w-3 h-3 text-slate-500" />
                {dockerStatus?.containers_running} running
              </span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => fetchDockerStatus(true)}
            title="Refresh Docker Daemon status"
            className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={handleCleanup}
            title="Cleanup orphaned DevForge containers"
            className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition flex items-center gap-1"
          >
            <Trash2 className="w-3.5 h-3.5" />
            Cleanup
          </button>
        </div>
      </div>

      {/* Warning banner if Docker is offline */}
      {!loadingStatus && !isDockerReady && (
        <div className="px-4 py-2.5 bg-rose-950/90 border-b border-rose-800/80 text-rose-200 text-xs flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 text-rose-400 flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <span className="font-semibold text-rose-100">
              Docker Sandbox is currently unavailable:
            </span>{" "}
            {dockerStatus?.error_detail ||
              "Docker Engine is not running or not configured for Linux containers."}{" "}
            <span className="font-medium text-rose-300 block mt-0.5">
              Strict Security Policy: AI-generated code will NEVER be executed directly on the Windows host.
              Please start Docker Desktop and ensure Linux containers are selected.
            </span>
          </div>
        </div>
      )}

      {cleanupNotice && (
        <div className="px-4 py-1.5 bg-emerald-950/70 border-b border-emerald-800 text-emerald-200 text-xs flex items-center justify-between">
          <span>{cleanupNotice}</span>
          <button onClick={() => setCleanupNotice(null)} className="text-emerald-400 hover:text-white">
            ×
          </button>
        </div>
      )}

      {errorMsg && (
        <div className="px-4 py-1.5 bg-amber-950/80 border-b border-amber-800 text-amber-200 text-xs flex items-center justify-between">
          <span>{errorMsg}</span>
          <button onClick={() => setErrorMsg(null)} className="text-amber-400 hover:text-white">
            ×
          </button>
        </div>
      )}

      {/* Execution Control Bar */}
      <div className="px-4 py-2.5 bg-slate-900 border-b border-slate-800 flex flex-wrap items-center gap-3">
        {/* Runtime selection */}
        <div className="flex items-center gap-1.5">
          <label htmlFor="runtime-select" className="text-xs text-slate-400 font-medium">Runtime:</label>
          <select
            id="runtime-select"
            value={selectedRuntime}
            onChange={(e) => setSelectedRuntime(e.target.value)}
            disabled={running}
            className="bg-slate-800 text-slate-200 border border-slate-700 rounded px-2.5 py-1 text-xs focus:ring-1 focus:ring-indigo-500 focus:outline-none"
          >
            {runtimes.map((r) => (
              <option key={r.id} value={r.id}>
                {r.display_name}
              </option>
            ))}
          </select>
        </div>

        {/* Entry file selector or input */}
        <div className="flex items-center gap-1.5 flex-1 min-w-[200px]">
          <label htmlFor="entry-file-input" className="text-xs text-slate-400 font-medium">Entry File:</label>
          {runnableFiles.length > 0 ? (
            <select
              id="entry-file-input"
              value={entryFile}
              onChange={(e) => setEntryFile(e.target.value)}
              disabled={running}
              className="bg-slate-800 text-slate-200 border border-slate-700 rounded px-2.5 py-1 text-xs focus:ring-1 focus:ring-indigo-500 focus:outline-none flex-1 font-mono"
            >
              {runnableFiles.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          ) : (
            <input
              id="entry-file-input"
              type="text"
              value={entryFile}
              onChange={(e) => setEntryFile(e.target.value)}
              placeholder="e.g. main.py"
              disabled={running}
              className="bg-slate-800 text-slate-200 border border-slate-700 rounded px-2.5 py-1 text-xs focus:ring-1 focus:ring-indigo-500 focus:outline-none flex-1 font-mono"
            />
          )}
        </div>

        {/* Command Args */}
        <div className="flex items-center gap-1.5 min-w-[140px]">
          <label htmlFor="command-args-input" className="text-xs text-slate-400 font-medium">Args:</label>
          <input
            id="command-args-input"
            type="text"
            value={commandArgs}
            onChange={(e) => setCommandArgs(e.target.value)}
            placeholder="e.g. --verbose"
            disabled={running}
            className="bg-slate-800 text-slate-200 border border-slate-700 rounded px-2 py-1 text-xs focus:ring-1 focus:ring-indigo-500 focus:outline-none font-mono w-28"
          />
        </div>

        {/* Timeout */}
        <div className="flex items-center gap-1 text-xs text-slate-400">
          <Clock className="w-3.5 h-3.5 text-slate-500" />
          <input
            type="number"
            min={1}
            max={180}
            value={timeoutSeconds}
            onChange={(e) => setTimeoutSeconds(Math.max(1, parseInt(e.target.value) || 30))}
            disabled={running}
            className="bg-slate-800 text-slate-200 border border-slate-700 rounded px-1.5 py-1 text-xs w-12 text-center"
          />
          <span>s</span>
        </div>

        {/* Run / Cancel Action Button */}
        <div className="flex items-center gap-2 ml-auto">
          {running ? (
            <button
              onClick={handleCancel}
              className="px-3.5 py-1.5 rounded bg-rose-600 hover:bg-rose-500 text-white font-medium text-xs flex items-center gap-1.5 transition shadow"
            >
              <Square className="w-3.5 h-3.5" />
              Stop Container
            </button>
          ) : (
            <button
              onClick={handleExecute}
              disabled={!isDockerReady || !entryFile.trim()}
              title={!isDockerReady ? "Docker is unavailable" : "Run entry file in container"}
              className="px-3.5 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-800 disabled:text-slate-500 text-white font-medium text-xs flex items-center gap-1.5 transition shadow"
            >
              <Play className="w-3.5 h-3.5" />
              Run in Sandbox
            </button>
          )}
        </div>
      </div>

      {/* Main Execution View: Terminal Window & History */}
      <div className="flex-1 flex overflow-hidden">
        {/* Terminal Window */}
        <div className="flex-1 flex flex-col bg-[#141416] overflow-hidden">
          {/* Terminal Title Bar */}
          <div className="px-4 py-1.5 bg-[#1a1a1e] border-b border-slate-800 flex items-center justify-between text-xs font-mono">
            <div className="flex items-center gap-2 text-slate-400">
              <Terminal className="w-3.5 h-3.5 text-indigo-400" />
              <span>
                {activeExecution
                  ? `${activeExecution.runtime} ${activeExecution.entry_file}`
                  : "devforge-sandbox-terminal"}
              </span>
            </div>

            {activeExecution && (
              <div className="flex items-center gap-3">
                {/* Exit Code Pill */}
                {activeExecution.status === "succeeded" && (
                  <span className="flex items-center gap-1 text-emerald-400 font-semibold">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Exit 0
                  </span>
                )}
                {activeExecution.status === "failed" && (
                  <span className="flex items-center gap-1 text-rose-400 font-semibold">
                    <XCircle className="w-3.5 h-3.5" /> Exit {activeExecution.exit_code ?? 1}
                  </span>
                )}
                {activeExecution.status === "timeout" && (
                  <span className="flex items-center gap-1 text-amber-400 font-semibold">
                    <Clock className="w-3.5 h-3.5" /> Timed Out
                  </span>
                )}
                {activeExecution.status === "cancelled" && (
                  <span className="flex items-center gap-1 text-slate-400 font-semibold">
                    <Square className="w-3.5 h-3.5" /> Cancelled
                  </span>
                )}

                {activeExecution.duration_ms !== null && activeExecution.duration_ms !== undefined && (
                  <span className="text-slate-400 text-[11px]">
                    {activeExecution.duration_ms} ms
                  </span>
                )}

                <span className="text-[10px] text-slate-500 uppercase px-1.5 py-0.5 rounded bg-slate-800">
                  256MB RAM / 0.5 CPU / RO-ROOT
                </span>
              </div>
            )}
          </div>

          {/* Terminal Output Stream */}
          <div className="flex-1 p-4 font-mono text-xs overflow-y-auto leading-relaxed select-text space-y-2">
            {running ? (
              <div className="flex items-center gap-2 text-indigo-400 animate-pulse">
                <RefreshCw className="w-4 h-4 animate-spin" />
                <span>Container starting & executing code in isolated sandbox...</span>
              </div>
            ) : activeExecution ? (
              <>
                {/* Error Banner */}
                {activeExecution.error_message && (
                  <div className="p-2.5 rounded bg-rose-950/60 border border-rose-800/60 text-rose-300 mb-2">
                    <div className="flex items-center gap-1.5 font-semibold text-rose-200">
                      <AlertTriangle className="w-4 h-4" /> Execution Note:
                    </div>
                    <div className="mt-1 text-[11px] whitespace-pre-wrap">{activeExecution.error_message}</div>
                  </div>
                )}

                {/* Standard Output Stream */}
                {activeExecution.stdout ? (
                  <div className="whitespace-pre-wrap text-emerald-300 font-mono">
                    {activeExecution.stdout}
                  </div>
                ) : null}

                {/* Standard Error Stream */}
                {activeExecution.stderr ? (
                  <div className="whitespace-pre-wrap text-amber-300 font-mono border-t border-amber-900/40 pt-2 mt-2">
                    <div className="text-[10px] uppercase text-amber-500 font-bold mb-1">Standard Error:</div>
                    {activeExecution.stderr}
                  </div>
                ) : null}

                {!activeExecution.stdout && !activeExecution.stderr && !activeExecution.error_message && (
                  <div className="text-slate-500 italic">Process completed with no console output.</div>
                )}
              </>
            ) : (
              <div className="h-full flex flex-col items-center justify-center text-slate-500 text-center gap-2">
                <Terminal className="w-8 h-8 text-slate-600" />
                <p>No executions yet. Select an entry file above and click &quot;Run in Sandbox&quot;.</p>
                <p className="text-[11px] text-slate-600">
                  Containers execute with read-only rootfs, dropped capabilities, no network, and 256MB RAM limit.
                </p>
              </div>
            )}
          </div>
        </div>

        {/* Execution History Panel */}
        {executionHistory.length > 0 && (
          <div className="w-64 border-l border-slate-800 bg-slate-950 flex flex-col hidden sm:flex">
            <div className="px-3 py-2 border-b border-slate-800 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
              Past Executions ({executionHistory.length})
            </div>
            <div className="flex-1 overflow-y-auto divide-y divide-slate-800/60 text-xs font-mono">
              {executionHistory.map((item) => {
                const isSelected = activeExecution?.id === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => setActiveExecution(item)}
                    className={`w-full text-left px-3 py-2 flex flex-col gap-1 transition ${
                      isSelected ? "bg-slate-800/90 text-white" : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-300 truncate max-w-[130px]" title={item.entry_file}>
                        {item.entry_file}
                      </span>
                      <span
                        className={`text-[10px] px-1.5 py-0.2 rounded font-sans font-medium uppercase ${
                          item.status === "succeeded"
                            ? "bg-emerald-950 text-emerald-400 border border-emerald-800"
                            : item.status === "failed"
                            ? "bg-rose-950 text-rose-400 border border-rose-800"
                            : "bg-amber-950 text-amber-400 border border-amber-800"
                        }`}
                      >
                        {item.status}
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[10px] text-slate-500">
                      <span>{item.runtime}</span>
                      <span>{item.duration_ms ? `${item.duration_ms}ms` : "-"}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
