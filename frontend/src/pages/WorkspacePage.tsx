import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  Bot,
  Eye,
  FileCode2,
  GitBranch,
  Play,
  Plus,
  Save,
  Shield,
  Terminal,
} from "lucide-react";
import { CodeEditorPanel } from "../components/Editor/CodeEditorPanel";
import { useWorkspaceRefs } from "../context/WorkspaceContext";
import { workspaceApi } from "../services/apiClient";
import type { ProjectFile, WorkspaceDetail } from "../types/api";

export const WorkspacePage: React.FC = () => {
  const { projectId } = useParams<{ projectId: string }>();
  const { selectedProjectId, setSelectedProjectId } = useWorkspaceRefs();
  const activeId = projectId || selectedProjectId;

  const [workspace, setWorkspace] = useState<WorkspaceDetail | null>(null);
  const [selectedFile, setSelectedFile] = useState<ProjectFile | null>(null);
  const [editorContent, setEditorContent] = useState("");
  const [bottomTab, setBottomTab] = useState<"terminal" | "preview" | "execution">("terminal");
  const [rightTab, setRightTab] = useState<"ai" | "agents">("ai");
  const [newFilePath, setNewFilePath] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    if (!activeId) return;
    setLoading(true);
    setError(null);
    try {
      setSelectedProjectId(activeId);
      const data = await workspaceApi.getWorkspace(activeId);
      setWorkspace(data);
      const firstFile = data.files.find((f) => !f.is_directory) ?? null;
      setSelectedFile(firstFile);
      setEditorContent(firstFile?.content ?? "");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load project workspace.");
    } finally {
      setLoading(false);
    }
  }, [activeId, setSelectedProjectId]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const handleSelectFile = (file: ProjectFile) => {
    setSelectedFile(file);
    setEditorContent(file.content);
    setStatusMessage(null);
  };

  const handleSaveFile = async () => {
    if (!activeId || !selectedFile) return;
    setError(null);
    try {
      const saved = await workspaceApi.saveFile(activeId, {
        path: selectedFile.path,
        content: editorContent,
        language: selectedFile.language,
      });
      setSelectedFile(saved);
      setStatusMessage(`Saved ${saved.path}`);
      await loadWorkspace();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save file.");
    }
  };

  const handleCreateFile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeId || !newFilePath.trim()) return;
    setError(null);
    try {
      const saved = await workspaceApi.saveFile(activeId, {
        path: newFilePath.trim(),
        content: "",
        language: "plaintext",
      });
      setNewFilePath("");
      setSelectedFile(saved);
      setEditorContent(saved.content);
      await loadWorkspace();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Rejected invalid file path.");
    }
  };

  if (!activeId) {
    return (
      <div className="df-card p-5 text-center">
        <h2 className="h5 text-white mb-2">No Project Selected</h2>
        <p className="text-secondary small mb-3">
          Select a project from the top bar or create a new project to launch the AI Workspace.
        </p>
        <Link to="/projects/new" className="btn btn-primary btn-sm">
          Create New Project
        </Link>
      </div>
    );
  }

  if (loading && !workspace) {
    return <div className="text-secondary py-5 text-center">Loading IDE workspace...</div>;
  }

  return (
    <div className="d-flex flex-column gap-3">
      {/* Header status strip */}
      <div className="df-card px-3 py-2 d-flex flex-wrap align-items-center justify-content-between gap-2">
        <div className="d-flex align-items-center gap-3">
          <div>
            <span className="fw-bold text-white">{workspace?.project.name}</span>
            <span className="badge text-bg-dark border border-secondary-subtle ms-2">
              {workspace?.project.workspace_mode}
            </span>
          </div>
          <div className="small text-secondary d-flex align-items-center gap-1">
            <GitBranch size={14} className="text-info" />
            <span>{workspace?.git?.current_branch ?? "main"}</span>
            <span className="text-success">• {workspace?.git?.is_dirty ? "Modified" : "Clean"}</span>
          </div>
          <div className="small text-secondary d-none md:flex align-items-center gap-1">
            <Shield size={14} className="text-warning" />
            <span>{workspace?.workspace_policy.execution_environment}</span>
          </div>
        </div>
        <div className="d-flex align-items-center gap-2">
          {statusMessage && <span className="small text-success">{statusMessage}</span>}
          <button
            type="button"
            className="btn btn-sm btn-outline-info d-flex align-items-center gap-1"
            onClick={() => void handleSaveFile()}
            disabled={!selectedFile}
          >
            <Save size={14} /> Save File
          </button>
        </div>
      </div>

      {error && <div className="alert alert-danger py-2 small mb-0">{error}</div>}

      {/* Main 3-column IDE Grid */}
      <div className="df-ide-grid">
        {/* File Explorer */}
        <section className="df-card p-3 d-flex flex-column gap-2" aria-label="File Explorer">
          <div className="d-flex align-items-center justify-content-between">
            <h3 className="h6 fw-semibold text-white mb-0">File Explorer</h3>
            <span className="badge text-bg-dark">{workspace?.files.length ?? 0}</span>
          </div>

          <form onSubmit={handleCreateFile} className="input-group input-group-sm">
            <input
              type="text"
              className="form-control bg-dark border-secondary-subtle text-light df-mono"
              placeholder="src/app.py"
              value={newFilePath}
              onChange={(e) => setNewFilePath(e.target.value)}
            />
            <button type="submit" className="btn btn-outline-secondary" title="Add file">
              <Plus size={14} />
            </button>
          </form>

          <div className="list-group list-group-flush overflow-auto" style={{ maxHeight: 460 }}>
            {workspace?.files.map((file) => (
              <button
                key={file.id}
                type="button"
                className={`list-group-item list-group-item-action bg-transparent border-0 rounded px-2 py-1 text-start small d-flex align-items-center gap-2 ${
                  selectedFile?.id === file.id ? "bg-primary bg-opacity-25 text-white" : "text-secondary"
                }`}
                onClick={() => handleSelectFile(file)}
              >
                <FileCode2 size={14} />
                <span className="df-mono text-truncate">{file.path}</span>
              </button>
            ))}
          </div>
        </section>

        {/* Center: Editor + Bottom Terminal/Preview/Execution */}
        <section className="d-flex flex-column gap-3 min-w-0">
          <CodeEditorPanel
            filename={selectedFile?.path ?? "README.md"}
            language={selectedFile?.language ?? "markdown"}
            value={editorContent}
            onChange={setEditorContent}
            height="360px"
          />

          <div className="df-card p-3">
            <div className="btn-group btn-group-sm mb-3">
              <button
                type="button"
                className={`btn ${bottomTab === "terminal" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => setBottomTab("terminal")}
              >
                <Terminal size={13} className="me-1" /> Terminal
              </button>
              <button
                type="button"
                className={`btn ${bottomTab === "preview" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => setBottomTab("preview")}
              >
                <Eye size={13} className="me-1" /> Live Preview
              </button>
              <button
                type="button"
                className={`btn ${bottomTab === "execution" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => setBottomTab("execution")}
              >
                <Play size={13} className="me-1" /> Execution Status
              </button>
            </div>

            {bottomTab === "terminal" && (
              <div className="p-2 rounded bg-dark border border-secondary-subtle df-mono small text-secondary">
                <div>$ devforge workspace inspect --project {workspace?.project.slug}</div>
                <div className="text-info">
                  [Phase 1] Sandboxed terminal & Docker execution policy prepared. Arbitrary host execution is disabled.
                </div>
              </div>
            )}

            {bottomTab === "preview" && (
              <div className="p-3 rounded bg-dark border border-secondary-subtle small text-secondary">
                Live Preview panel ready. Isolated container preview streaming connects in Phase 3/4.
              </div>
            )}

            {bottomTab === "execution" && (
              <div className="small text-secondary">
                {workspace?.executions.length === 0 ? (
                  <div>
                    No execution runs yet. Policy: non-privileged Docker container, network=none,{" "}
                    {String(workspace?.workspace_policy.sandbox_policy?.memory_limit_mb ?? 512)}MB RAM limit,
                    explicit command approval required.
                  </div>
                ) : (
                  workspace?.executions.map((ex) => (
                    <div key={ex.id} className="d-flex justify-content-between py-1 border-bottom border-secondary-subtle">
                      <span className="df-mono">{ex.command}</span>
                      <span className="badge text-bg-secondary">{ex.status}</span>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </section>

        {/* Right: AI Conversation + Agent Activity */}
        <section className="df-card p-3 d-flex flex-column gap-3">
          <div className="btn-group btn-group-sm w-100">
            <button
              type="button"
              className={`btn ${rightTab === "ai" ? "btn-primary" : "btn-outline-secondary"}`}
              onClick={() => setRightTab("ai")}
            >
              AI Conversation
            </button>
            <button
              type="button"
              className={`btn ${rightTab === "agents" ? "btn-primary" : "btn-outline-secondary"}`}
              onClick={() => setRightTab("agents")}
            >
              <Bot size={13} className="me-1" /> Agent Activity
            </button>
          </div>

          {rightTab === "ai" ? (
            <div className="d-flex flex-column gap-3 flex-grow-1 justify-content-between">
              <div className="alert alert-warning py-2 px-3 small mb-0 d-flex gap-2 align-items-start">
                <AlertTriangle size={16} className="flex-shrink-0 mt-1" />
                <div>
                  <strong>
                    {workspace?.ai_status.configured_providers === 0
                      ? "No AI Model Configured"
                      : "Autonomous AI Generation Reserved for Phase 3"}
                  </strong>
                  <div className="mt-1">
                    {workspace?.ai_status.notice ||
                      "Provider configuration detected. Autonomous multi-agent code generation is scheduled for Phase 3."}
                  </div>
                  <Link to="/providers" className="btn btn-sm btn-outline-warning mt-2">
                    Configure Model Providers
                  </Link>
                </div>
              </div>

              <div className="small text-secondary">
                DevForge AI never produces simulated or fake AI outputs. Connect local Ollama or an
                explicitly consented cloud LLM in Model Providers.
              </div>
            </div>
          ) : (
            <div className="d-flex flex-column gap-2 small">
              {workspace?.agent_tasks.length === 0 ? (
                <div className="text-secondary">
                  No agent tasks queued for this project yet. Visit AI Agents to inspect the 10
                  registered specialist agents.
                </div>
              ) : (
                workspace?.agent_tasks.map((t) => (
                  <div key={t.id} className="p-2 rounded bg-dark border border-secondary-subtle">
                    <div className="fw-semibold text-white">{t.title}</div>
                    <div className="text-secondary d-flex justify-content-between mt-1">
                      <span>{t.agent_name}</span>
                      <span className="badge text-bg-dark border border-secondary-subtle">
                        {t.status}
                      </span>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};

