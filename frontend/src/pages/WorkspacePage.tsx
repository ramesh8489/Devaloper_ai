import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  Bot,
  Cpu,
  Eye,
  FileCode2,
  GitBranch,
  Layers,
  ListTodo,
  Play,
  Plus,
  RefreshCw,
  Save,
  Send,
  Shield,
  Square,
  Terminal,
  Trash2,
  Wand2,
  Sparkles,
  Bug,
  Laptop,
} from "lucide-react";
import { CodeEditorPanel } from "../components/Editor/CodeEditorPanel";
import { CodeGenerationWorkspaceView } from "../components/CodeGen/CodeGenerationWorkspaceView";
import { MultiAgentOrchestratorView } from "../components/Orchestration/MultiAgentOrchestratorView";
import { ExecutionConsole } from "../components/Execution/ExecutionConsole";
import { TestDebuggerWorkspaceView } from "../components/Testing/TestDebuggerWorkspaceView";
import { LivePreviewWorkspaceView } from "../components/Preview/LivePreviewWorkspaceView";
import { VersionControlWorkspaceView } from "../components/VersionControl/VersionControlWorkspaceView";
import { SecurityWorkspaceView } from "../components/Security/SecurityWorkspaceView";
import { DesktopAgentWorkspaceView } from "../components/Desktop/DesktopAgentWorkspaceView";
import { useWorkspaceRefs } from "../context/WorkspaceContext";
import { aiApi, workspaceApi } from "../services/apiClient";
import type {
  Conversation,
  ConversationMessage,
  DevelopmentPlanDoc,
  ProjectArchitectureDoc,
  ProjectFile,
  ProjectRequirementsDoc,
  WorkspaceDetail,
} from "../types/api";

export const WorkspacePage: React.FC = () => {
  const { projectId } = useParams<{ projectId: string }>();
  const [searchParams] = useSearchParams();
  const { selectedProjectId, setSelectedProjectId, selectedModelId } = useWorkspaceRefs();
  const activeId = projectId || selectedProjectId;

  // Workspace & File states
  const [workspace, setWorkspace] = useState<WorkspaceDetail | null>(null);
  const [selectedFile, setSelectedFile] = useState<ProjectFile | null>(null);
  const [editorContent, setEditorContent] = useState("");
  const [newFilePath, setNewFilePath] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Tabs
  const [bottomTab, setBottomTab] = useState<"terminal" | "preview" | "execution" | "testing" | "version_control" | "security" | "desktop_agent">("terminal");
  const [rightTab, setRightTab] = useState<"chat" | "intelligence" | "orchestrator" | "agents" | "codegen" | "testing">("chat");

  useEffect(() => {
    const tab = searchParams.get("tab");
    if (tab && ["chat", "intelligence", "orchestrator", "agents", "codegen", "testing"].includes(tab)) {
      setRightTab(tab as any);
    }
  }, [searchParams]);

  const isExpandedTab = ["codegen", "orchestrator", "testing"].includes(rightTab);

  // Context selection states
  const [includeContext, setIncludeContext] = useState<boolean>(true);
  const [selectedContextFiles, setSelectedContextFiles] = useState<string[]>(["README.md"]);
  const [cloudConsent, setCloudConsent] = useState<boolean>(false);
  const [contextPreviewText, setContextPreviewText] = useState<string | null>(null);

  // Conversation & Chat states
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [currentConversation, setCurrentConversation] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingDelta, setStreamingDelta] = useState("");
  const [chatError, setChatError] = useState<string | null>(null);
  const streamAbortRef = useRef<AbortController | null>(null);
  const chatBottomRef = useRef<HTMLDivElement | null>(null);

  // Intelligence tools states
  const [intelTool, setIntelTool] = useState<"requirements" | "architecture" | "plan">("requirements");
  const [intelIdeaInput, setIntelIdeaInput] = useState("");
  const [analyzedRequirements, setAnalyzedRequirements] = useState<ProjectRequirementsDoc | null>(null);
  const [generatedArchitecture, setGeneratedArchitecture] = useState<ProjectArchitectureDoc | null>(null);
  const [generatedPlan, setGeneratedPlan] = useState<DevelopmentPlanDoc | null>(null);
  const [intelLoading, setIntelLoading] = useState(false);
  const [intelNotice, setIntelNotice] = useState<string | null>(null);

  // -------------------------------------------------------------------------
  // 1. Load Workspace
  // -------------------------------------------------------------------------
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

      if (data.project.description) {
        setIntelIdeaInput(data.project.description);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load project workspace.");
    } finally {
      setLoading(false);
    }
  }, [activeId, setSelectedProjectId]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  // -------------------------------------------------------------------------
  // 2. Load Conversations for Active Project
  // -------------------------------------------------------------------------
  const loadConversations = useCallback(async () => {
    if (!activeId) return;
    try {
      const convList = await aiApi.listConversations(activeId);
      setConversations(convList);
      if (convList.length > 0) {
        const activeConv = convList[0];
        setCurrentConversation(activeConv);
        const msgs = await aiApi.listMessages(activeConv.id);
        setMessages(msgs);
      } else {
        // Create initial conversation automatically for the project
        const created = await aiApi.createConversation({
          project_id: activeId,
          title: "AI Development Session",
        });
        setConversations([created]);
        setCurrentConversation(created);
        setMessages([]);
      }
    } catch (err: unknown) {
      setChatError(err instanceof Error ? err.message : "Could not load conversations.");
    }
  }, [activeId]);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    chatBottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingDelta]);

  // -------------------------------------------------------------------------
  // 3. Conversation Actions
  // -------------------------------------------------------------------------
  const handleSelectConversation = async (conv: Conversation) => {
    setCurrentConversation(conv);
    setChatError(null);
    try {
      const msgs = await aiApi.listMessages(conv.id);
      setMessages(msgs);
    } catch (err: unknown) {
      setChatError(err instanceof Error ? err.message : "Could not load messages.");
    }
  };

  const handleCreateNewConversation = async () => {
    if (!activeId) return;
    try {
      const title = `Session #${conversations.length + 1}`;
      const created = await aiApi.createConversation({ project_id: activeId, title });
      setConversations((prev) => [created, ...prev]);
      setCurrentConversation(created);
      setMessages([]);
      setChatError(null);
    } catch (err: unknown) {
      setChatError(err instanceof Error ? err.message : "Failed to create conversation.");
    }
  };

  const handleDeleteConversation = async (convId: string) => {
    if (!window.confirm("Delete this conversation history?")) return;
    try {
      await aiApi.deleteConversation(convId);
      const remaining = conversations.filter((c) => c.id !== convId);
      setConversations(remaining);
      if (remaining.length > 0) {
        void handleSelectConversation(remaining[0]);
      } else {
        void handleCreateNewConversation();
      }
    } catch (err: unknown) {
      setChatError(err instanceof Error ? err.message : "Failed to delete conversation.");
    }
  };

  // -------------------------------------------------------------------------
  // 4. Real Streaming AI Chat
  // -------------------------------------------------------------------------
  const handleSendChatMessage = async (retryText?: string) => {
    const textToSend = retryText || chatInput.trim();
    if (!textToSend || !currentConversation || isStreaming) return;

    setChatError(null);
    setChatInput("");
    setIsStreaming(true);
    setStreamingDelta("");

    // Optimistically show user message in UI
    const tempUserMsg: ConversationMessage = {
      id: `temp-${Date.now()}`,
      conversation: currentConversation.id,
      role: "user",
      content: textToSend,
      model_used: "",
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);

    const abortCtrl = new AbortController();
    streamAbortRef.current = abortCtrl;

    let accumulated = "";

    await aiApi.streamChat(
      currentConversation.id,
      {
        message: textToSend,
        project_id: activeId,
        model_id: selectedModelId || undefined,
        include_project_context: includeContext,
        selected_file_paths: selectedContextFiles,
        cloud_consent: cloudConsent,
      },
      {
        onToken: (delta) => {
          accumulated += delta;
          setStreamingDelta(accumulated);
        },
        onDone: (_msgId, modelUsed) => {
          setIsStreaming(false);
          setStreamingDelta("");
          setMessages((prev) => [
            ...prev,
            {
              id: `asst-${Date.now()}`,
              conversation: currentConversation.id,
              role: "assistant",
              content: accumulated,
              model_used: modelUsed,
              created_at: new Date().toISOString(),
            },
          ]);
        },
        onError: (err) => {
          setIsStreaming(false);
          setStreamingDelta("");
          setChatError(err);
        },
      },
      abortCtrl.signal
    );
  };

  const handleStopStreaming = () => {
    if (streamAbortRef.current) {
      streamAbortRef.current.abort();
      streamAbortRef.current = null;
    }
    setIsStreaming(false);
    setStreamingDelta("");
  };

  const handleRetryLastMessage = () => {
    const lastUserMessage = [...messages].reverse().find((m) => m.role === "user");
    if (lastUserMessage) {
      void handleSendChatMessage(lastUserMessage.content);
    }
  };

  // -------------------------------------------------------------------------
  // 5. File Operations
  // -------------------------------------------------------------------------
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

  const toggleContextFile = (path: string) => {
    setSelectedContextFiles((prev) =>
      prev.includes(path) ? prev.filter((p) => p !== path) : [...prev, path]
    );
  };

  const handlePreviewContext = async () => {
    if (!activeId) return;
    try {
      const res = await aiApi.previewContext({
        project_id: activeId,
        selected_file_paths: selectedContextFiles,
        include_context: includeContext,
      });
      setContextPreviewText(
        `Sources: ${res.context_sources.join(", ")}\nTotal Chars: ${res.character_count}\nPrivate Code: ${
          res.contains_private_code ? "Yes" : "No"
        }\n\nSnippet:\n${res.preview_snippet}`
      );
    } catch (err: unknown) {
      setContextPreviewText(err instanceof Error ? err.message : "Failed to preview context.");
    }
  };

  // -------------------------------------------------------------------------
  // 6. Project AI Intelligence Tools Actions
  // -------------------------------------------------------------------------
  const handleRunRequirementsAnalysis = async () => {
    if (!intelIdeaInput.trim()) return;
    setIntelLoading(true);
    setIntelNotice(null);
    try {
      const doc = await aiApi.analyzeRequirements({
        idea: intelIdeaInput,
        project_id: activeId,
        model_id: selectedModelId || undefined,
        include_project_context: includeContext,
        cloud_consent: cloudConsent,
      });
      setAnalyzedRequirements(doc);
      setIntelNotice("Requirements analysis completed successfully.");
    } catch (err: unknown) {
      setIntelNotice(err instanceof Error ? err.message : "Requirements analysis failed.");
    } finally {
      setIntelLoading(false);
    }
  };

  const handleRunArchitectureGeneration = async () => {
    if (!analyzedRequirements) {
      setIntelNotice("Please run Requirements Analysis first to supply verified inputs.");
      return;
    }
    setIntelLoading(true);
    setIntelNotice(null);
    try {
      const doc = await aiApi.generateArchitecture({
        requirements: analyzedRequirements as unknown as Record<string, unknown>,
        project_id: activeId,
        model_id: selectedModelId || undefined,
        include_project_context: includeContext,
        cloud_consent: cloudConsent,
      });
      setGeneratedArchitecture(doc);
      setIntelNotice("System architecture blueprint generated successfully.");
    } catch (err: unknown) {
      setIntelNotice(err instanceof Error ? err.message : "Architecture generation failed.");
    } finally {
      setIntelLoading(false);
    }
  };

  const handleRunDevelopmentPlan = async (saveAsTasks: boolean = true) => {
    const inputDoc = generatedArchitecture || analyzedRequirements;
    if (!inputDoc) {
      setIntelNotice("Run Requirements Analysis or Architecture Generation first.");
      return;
    }
    setIntelLoading(true);
    setIntelNotice(null);
    try {
      const doc = await aiApi.generateDevelopmentPlan({
        requirements_or_architecture: inputDoc as unknown as Record<string, unknown>,
        project_id: activeId,
        model_id: selectedModelId || undefined,
        save_as_tasks: saveAsTasks,
        include_project_context: includeContext,
        cloud_consent: cloudConsent,
      });
      setGeneratedPlan(doc);
      setIntelNotice(
        `Plan generated with ${doc.tasks.length} tasks.${
          doc.saved_as_agent_tasks_count ? ` (${doc.saved_as_agent_tasks_count} saved to project queue)` : ""
        }`
      );
      await loadWorkspace();
    } catch (err: unknown) {
      setIntelNotice(err instanceof Error ? err.message : "Development planning failed.");
    } finally {
      setIntelLoading(false);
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
          <div className="small text-secondary d-none d-md-flex align-items-center gap-1">
            <Shield size={14} className="text-warning" />
            <span>{workspace?.workspace_policy.execution_environment}</span>
          </div>
          <div className="small text-secondary d-none d-lg-flex align-items-center gap-1">
            <Cpu size={14} className="text-primary" />
            <span>Model: {selectedModelId || "qwen2.5-coder:1.5b"}</span>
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

      {/* Main 3-column / Expanded IDE Grid */}
      <div className={`df-ide-grid ${isExpandedTab ? "df-ide-grid-expanded" : ""}`}>
        {/* File Explorer & Context Source Selector */}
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

          <div className="small text-secondary d-flex align-items-center justify-content-between mt-1">
            <span>Project Files:</span>
            <span className="text-info" style={{ fontSize: "0.72rem" }}>
              ☑ Include in Context
            </span>
          </div>

          <div className="list-group list-group-flush overflow-auto" style={{ maxHeight: 420 }}>
            {workspace?.files.map((file) => (
              <div
                key={file.id}
                className={`list-group-item list-group-item-action bg-transparent border-0 rounded px-2 py-1 small d-flex align-items-center justify-content-between gap-1 ${
                  selectedFile?.id === file.id ? "bg-primary bg-opacity-25 text-white" : "text-secondary"
                }`}
              >
                <button
                  type="button"
                  className="btn btn-sm border-0 p-0 text-start flex-grow-1 text-truncate d-flex align-items-center gap-2 text-reset"
                  onClick={() => handleSelectFile(file)}
                >
                  <FileCode2 size={13} className="flex-shrink-0" />
                  <span className="df-mono text-truncate">{file.path}</span>
                </button>
                <input
                  type="checkbox"
                  className="form-check-input flex-shrink-0 ms-1"
                  title="Include in AI prompt context"
                  checked={selectedContextFiles.includes(file.path)}
                  onChange={() => toggleContextFile(file.path)}
                />
              </div>
            ))}
          </div>
        </section>

        {/* Center: Monaco Editor + Bottom Terminal/Preview/Execution */}
        {!isExpandedTab && (
          <section className="d-flex flex-column gap-3 min-w-0">
            <CodeEditorPanel
              filename={selectedFile?.path ?? "README.md"}
              language={selectedFile?.language ?? "markdown"}
              value={editorContent}
              onChange={setEditorContent}
              height="380px"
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
                  <Play size={13} className="me-1" /> Docker Sandbox
                </button>
                <button
                  type="button"
                  className={`btn ${bottomTab === "testing" ? "btn-primary" : "btn-outline-secondary"}`}
                  onClick={() => setBottomTab("testing")}
                  data-testid="bottom-tab-testing"
                >
                  <Bug size={13} className="me-1" /> Automated Tests & Debugger
                </button>
                <button
                  type="button"
                  className={`btn ${bottomTab === "version_control" ? "btn-primary" : "btn-outline-secondary"}`}
                  onClick={() => setBottomTab("version_control")}
                  data-testid="bottom-tab-version-control"
                >
                  <GitBranch size={13} className="me-1" /> Version Control
                </button>
                <button
                  type="button"
                  className={`btn ${bottomTab === "security" ? "btn-primary" : "btn-outline-secondary"}`}
                  onClick={() => setBottomTab("security")}
                  data-testid="bottom-tab-security"
                >
                  <Shield size={13} className="me-1" /> Security & Quality
                </button>
                <button
                  type="button"
                  className={`btn ${bottomTab === "desktop_agent" ? "btn-primary" : "btn-outline-secondary"}`}
                  onClick={() => setBottomTab("desktop_agent")}
                  data-testid="bottom-tab-desktop-agent"
                >
                  <Laptop size={13} className="me-1" /> Desktop Agent
                </button>
              </div>

              {bottomTab === "terminal" && activeId && (
                <div className="h-100 rounded overflow-hidden" style={{ minHeight: 340 }}>
                  <ExecutionConsole
                    projectId={activeId}
                    projectFiles={workspace?.files || []}
                  />
                </div>
              )}

              {bottomTab === "preview" && activeId && (
                <div className="h-100 rounded overflow-hidden" style={{ minHeight: 480 }}>
                  <LivePreviewWorkspaceView projectId={activeId} />
                </div>
              )}

              {bottomTab === "execution" && activeId && (
                <div className="h-100 rounded overflow-hidden" style={{ minHeight: 340 }}>
                  <ExecutionConsole
                    projectId={activeId}
                    projectFiles={workspace?.files || []}
                  />
                </div>
              )}

              {bottomTab === "testing" && activeId && (
                <div className="h-100 rounded overflow-hidden" style={{ minHeight: 480 }}>
                  <TestDebuggerWorkspaceView
                    projectId={activeId}
                  />
                </div>
              )}

              {bottomTab === "version_control" && activeId && (
                <div className="h-100 rounded overflow-hidden" style={{ minHeight: 480 }}>
                  <VersionControlWorkspaceView
                    projectId={activeId}
                  />
                </div>
              )}

              {bottomTab === "security" && activeId && (
                <div className="h-100 rounded overflow-hidden" style={{ minHeight: 480 }}>
                  <SecurityWorkspaceView
                    projectId={activeId}
                  />
                </div>
              )}

              {bottomTab === "desktop_agent" && activeId && (
                <div className="h-100 rounded overflow-hidden" style={{ minHeight: 480 }}>
                  <DesktopAgentWorkspaceView
                    projectId={activeId}
                  />
                </div>
              )}
            </div>
          </section>
        )}

        {/* Right / Main: AI Chat Workspace + Project AI Tools + Agent Activity */}
        <section
          className={`df-card p-3 d-flex flex-column gap-2 ${
            isExpandedTab ? "flex-grow-1 min-w-0" : ""
          }`}
          style={{ minWidth: isExpandedTab ? undefined : 320 }}
        >
          {/* Right tab switch */}
          <div className="d-flex align-items-center justify-content-between mb-2 pb-1 border-bottom border-secondary-subtle">
            <div className="btn-group btn-group-sm flex-wrap">
              <button
                type="button"
                className={`btn ${rightTab === "chat" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => setRightTab("chat")}
              >
                <Bot size={13} className="me-1" /> AI Chat
              </button>
              <button
                type="button"
                className={`btn ${rightTab === "intelligence" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => setRightTab("intelligence")}
              >
                <Wand2 size={13} className="me-1" /> AI Tools
              </button>
              <button
                type="button"
                className={`btn ${rightTab === "orchestrator" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => setRightTab("orchestrator")}
              >
                <Bot size={13} className="me-1 text-info" /> Multi-Agent
              </button>
              <button
                type="button"
                className={`btn ${rightTab === "agents" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => setRightTab("agents")}
              >
                <ListTodo size={13} className="me-1" /> Agent Tasks
              </button>
              <button
                type="button"
                className={`btn ${rightTab === "codegen" ? "btn-primary fw-bold" : "btn-outline-secondary"}`}
                onClick={() => setRightTab("codegen")}
              >
                <Sparkles size={13} className="me-1 text-warning" /> CodeGen
              </button>
              <button
                type="button"
                className={`btn ${rightTab === "testing" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => setRightTab("testing")}
                data-testid="right-tab-testing"
              >
                <Bug size={13} className="me-1 text-info" /> Test & Debug
              </button>
            </div>
            {isExpandedTab && (
              <span className="badge bg-primary-subtle text-primary border border-primary-subtle d-none d-md-inline">
                Spacious Studio View
              </span>
            )}
          </div>

          {/* TAB 1: Real Streaming AI Chat */}
          {rightTab === "chat" && (
            <div className="d-flex flex-column justify-content-between flex-grow-1" style={{ minHeight: 520 }}>
              {/* Conversation Selector Strip */}
              <div className="d-flex align-items-center justify-content-between gap-1 pb-2 border-bottom border-secondary-subtle">
                <select
                  aria-label="Active conversation"
                  className="form-select form-select-sm bg-dark border-secondary-subtle text-light flex-grow-1 text-truncate"
                  value={currentConversation?.id ?? ""}
                  onChange={(e) => {
                    const match = conversations.find((c) => c.id === e.target.value);
                    if (match) void handleSelectConversation(match);
                  }}
                >
                  {conversations.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title}
                    </option>
                  ))}
                </select>

                <button
                  type="button"
                  className="btn btn-sm btn-outline-secondary"
                  title="New conversation"
                  onClick={() => void handleCreateNewConversation()}
                >
                  <Plus size={13} />
                </button>
                {currentConversation && (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-danger"
                    title="Delete conversation"
                    onClick={() => void handleDeleteConversation(currentConversation.id)}
                  >
                    <Trash2 size={13} />
                  </button>
                )}
              </div>

              {/* Context Controls Strip */}
              <div className="px-2 py-1 my-1 rounded bg-dark border border-secondary-subtle small d-flex flex-column gap-1">
                <div className="d-flex align-items-center justify-content-between">
                  <div className="form-check form-switch m-0">
                    <input
                      id="toggle-ctx"
                      type="checkbox"
                      className="form-check-input"
                      checked={includeContext}
                      onChange={(e) => setIncludeContext(e.target.checked)}
                    />
                    <label htmlFor="toggle-ctx" className="form-check-label text-secondary" style={{ fontSize: "0.75rem" }}>
                      Project Context ({selectedContextFiles.length} files)
                    </label>
                  </div>
                  <button
                    type="button"
                    className="btn btn-link btn-sm p-0 text-info text-decoration-none"
                    style={{ fontSize: "0.72rem" }}
                    onClick={() => void handlePreviewContext()}
                  >
                    Inspect Context
                  </button>
                </div>

                <div className="form-check m-0">
                  <input
                    id="chk-consent"
                    type="checkbox"
                    className="form-check-input"
                    checked={cloudConsent}
                    onChange={(e) => setCloudConsent(e.target.checked)}
                  />
                  <label htmlFor="chk-consent" className="form-check-label text-secondary" style={{ fontSize: "0.72rem" }}>
                    Explicit Cloud Privacy Consent
                  </label>
                </div>
              </div>

              {contextPreviewText && (
                <div className="p-2 mb-2 rounded bg-dark border border-info small text-light df-mono position-relative" style={{ fontSize: "0.75rem", maxHeight: 150, overflowY: "auto" }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-secondary position-absolute top-0 end-0 m-1 py-0 px-1"
                    onClick={() => setContextPreviewText(null)}
                  >
                    ✕
                  </button>
                  <pre className="m-0 text-wrap">{contextPreviewText}</pre>
                </div>
              )}

              {/* Message History List */}
              <div className="d-flex flex-column gap-2 overflow-auto flex-grow-1 my-2 pe-1" style={{ maxHeight: 380 }}>
                {messages.length === 0 && !isStreaming ? (
                  <div className="text-secondary small text-center my-auto py-4">
                    <Bot size={28} className="text-secondary mb-2 opacity-50" />
                    <div>Real local Ollama chat ready.</div>
                    <div style={{ fontSize: "0.75rem" }}>
                      Ask for software designs, code reviews, or troubleshooting.
                    </div>
                  </div>
                ) : (
                  messages.map((m) => (
                    <div
                      key={m.id}
                      className={`p-2 rounded small text-wrap ${
                        m.role === "user"
                          ? "bg-primary bg-opacity-20 border border-primary-subtle align-self-end text-light"
                          : "bg-dark border border-secondary-subtle align-self-start text-light"
                      }`}
                      style={{ maxWidth: "92%" }}
                    >
                      <div className="d-flex justify-content-between align-items-center mb-1 text-secondary" style={{ fontSize: "0.7rem" }}>
                        <span className="fw-semibold text-uppercase">{m.role}</span>
                        {m.model_used && <span className="df-mono text-info">{m.model_used}</span>}
                      </div>
                      <div className="text-light" style={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
                        {m.content}
                      </div>
                    </div>
                  ))
                )}

                {/* Live Streaming Delta Bubble */}
                {isStreaming && (
                  <div className="p-2 rounded small bg-dark border border-info align-self-start text-light" style={{ maxWidth: "92%" }}>
                    <div className="d-flex justify-content-between align-items-center mb-1 text-secondary" style={{ fontSize: "0.7rem" }}>
                      <span className="fw-semibold text-info d-flex align-items-center gap-1">
                        <span className="spinner-grow spinner-grow-sm" role="status" style={{ width: 8, height: 8 }} />
                        GENERATING RESPONSE
                      </span>
                    </div>
                    <div style={{ whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
                      {streamingDelta}
                      <span className="text-info fw-bold animate-pulse">▍</span>
                    </div>
                  </div>
                )}

                <div ref={chatBottomRef} />
              </div>

              {chatError && (
                <div className="alert alert-danger py-1 px-2 small mb-2 d-flex justify-content-between align-items-center" style={{ fontSize: "0.75rem" }}>
                  <span>{chatError}</span>
                  <button type="button" className="btn btn-sm btn-link text-danger p-0 ms-2 text-decoration-none" onClick={() => setChatError(null)}>
                    Dismiss
                  </button>
                </div>
              )}

              {/* Chat Input Area */}
              <div className="d-flex flex-column gap-1 pt-1 border-top border-secondary-subtle">
                <div className="input-group input-group-sm">
                  <textarea
                    rows={2}
                    className="form-control bg-dark border-secondary-subtle text-light"
                    placeholder="Describe your software idea or ask a question..."
                    value={chatInput}
                    disabled={isStreaming}
                    onChange={(e) => setChatInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        void handleSendChatMessage();
                      }
                    }}
                  />
                  {isStreaming ? (
                    <button
                      type="button"
                      className="btn btn-outline-danger d-flex align-items-center px-2"
                      title="Stop generation"
                      onClick={handleStopStreaming}
                    >
                      <Square size={14} className="me-1" /> Stop
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="btn btn-primary d-flex align-items-center px-2"
                      title="Send message"
                      disabled={!chatInput.trim()}
                      onClick={() => void handleSendChatMessage()}
                    >
                      <Send size={14} />
                    </button>
                  )}
                </div>

                <div className="d-flex justify-content-between align-items-center text-secondary" style={{ fontSize: "0.7rem" }}>
                  <span>Enter to send • Shift+Enter for newline</span>
                  <button
                    type="button"
                    className="btn btn-link btn-sm p-0 text-secondary text-decoration-none d-flex align-items-center gap-1"
                    style={{ fontSize: "0.7rem" }}
                    onClick={handleRetryLastMessage}
                    disabled={isStreaming || messages.length === 0}
                  >
                    <RefreshCw size={11} /> Retry Last
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: Project AI Tools (Requirements, Architecture, Planning) */}
          {rightTab === "intelligence" && (
            <div className="d-flex flex-column gap-3 overflow-auto pe-1" style={{ maxHeight: 600 }}>
              <div className="btn-group btn-group-sm w-100">
                <button
                  type="button"
                  className={`btn ${intelTool === "requirements" ? "btn-info" : "btn-outline-secondary"}`}
                  onClick={() => setIntelTool("requirements")}
                >
                  Requirements
                </button>
                <button
                  type="button"
                  className={`btn ${intelTool === "architecture" ? "btn-info" : "btn-outline-secondary"}`}
                  onClick={() => setIntelTool("architecture")}
                >
                  Architecture
                </button>
                <button
                  type="button"
                  className={`btn ${intelTool === "plan" ? "btn-info" : "btn-outline-secondary"}`}
                  onClick={() => setIntelTool("plan")}
                >
                  Dev Plan
                </button>
              </div>

              {intelNotice && (
                <div className="alert alert-info py-1 px-2 small mb-0" style={{ fontSize: "0.75rem" }}>
                  {intelNotice}
                </div>
              )}

              {/* Sub-tool 1: Requirements Analysis */}
              {intelTool === "requirements" && (
                <div className="d-flex flex-column gap-2">
                  <label htmlFor="intel-idea" className="small text-secondary fw-semibold">
                    Natural-Language Software Idea
                  </label>
                  <textarea
                    id="intel-idea"
                    rows={3}
                    className="form-control form-control-sm bg-dark border-secondary-subtle text-light"
                    placeholder="e.g. Build an autonomous invoice validation and reconciler with Django and React..."
                    value={intelIdeaInput}
                    onChange={(e) => setIntelIdeaInput(e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-primary btn-sm d-flex align-items-center justify-content-center gap-2"
                    disabled={intelLoading || !intelIdeaInput.trim()}
                    onClick={() => void handleRunRequirementsAnalysis()}
                  >
                    {intelLoading ? (
                      <>
                        <span className="spinner-border spinner-border-sm" role="status" />
                        Analyzing with Ollama...
                      </>
                    ) : (
                      <>
                        <Wand2 size={14} /> Analyze Requirements (Structured JSON)
                      </>
                    )}
                  </button>

                  {analyzedRequirements && (
                    <div className="df-card p-2 mt-2 small d-flex flex-column gap-2 bg-dark">
                      <div className="fw-bold text-white border-bottom border-secondary-subtle pb-1">
                        {analyzedRequirements.project_title}
                      </div>
                      <div className="text-secondary">{analyzedRequirements.project_overview}</div>

                      <div>
                        <strong className="text-info d-block">Functional Requirements:</strong>
                        <ul className="mb-1 ps-3 text-light">
                          {analyzedRequirements.functional_requirements.map((f, i) => (
                            <li key={i}>{f}</li>
                          ))}
                        </ul>
                      </div>

                      <div>
                        <strong className="text-warning d-block">Assumptions & Questions:</strong>
                        <ul className="mb-0 ps-3 text-secondary">
                          {analyzedRequirements.assumptions.map((a, i) => (
                            <li key={i}>Assumption: {a}</li>
                          ))}
                          {analyzedRequirements.open_questions.map((q, i) => (
                            <li key={i}>Question: {q}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Sub-tool 2: Architecture Blueprint */}
              {intelTool === "architecture" && (
                <div className="d-flex flex-column gap-2">
                  <button
                    type="button"
                    className="btn btn-primary btn-sm d-flex align-items-center justify-content-center gap-2"
                    disabled={intelLoading || !analyzedRequirements}
                    onClick={() => void handleRunArchitectureGeneration()}
                  >
                    {intelLoading ? (
                      <>
                        <span className="spinner-border spinner-border-sm" role="status" />
                        Synthesizing Architecture...
                      </>
                    ) : (
                      <>
                        <Layers size={14} /> Generate System Architecture
                      </>
                    )}
                  </button>

                  {!analyzedRequirements && (
                    <div className="alert alert-warning py-1 px-2 small" style={{ fontSize: "0.75rem" }}>
                      Run Requirements Analysis first to supply structured requirements input.
                    </div>
                  )}

                  {generatedArchitecture && (
                    <div className="df-card p-2 mt-2 small d-flex flex-column gap-2 bg-dark">
                      <div className="fw-bold text-white border-bottom border-secondary-subtle pb-1">
                        System Architecture Blueprint
                      </div>
                      <div>
                        <strong className="text-info d-block">Overview:</strong>
                        <div className="text-light">{generatedArchitecture.system_architecture_overview}</div>
                      </div>
                      <div>
                        <strong className="text-info d-block">Database Design:</strong>
                        <div className="text-light">{generatedArchitecture.database_design}</div>
                      </div>
                      <div>
                        <strong className="text-info d-block">API Design:</strong>
                        <div className="text-light">{generatedArchitecture.api_design}</div>
                      </div>
                      <div>
                        <strong className="text-info d-block">Security Architecture:</strong>
                        <div className="text-light">{generatedArchitecture.security_architecture}</div>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Sub-tool 3: Development Plan */}
              {intelTool === "plan" && (
                <div className="d-flex flex-column gap-2">
                  <button
                    type="button"
                    className="btn btn-primary btn-sm d-flex align-items-center justify-content-center gap-2"
                    disabled={intelLoading || (!analyzedRequirements && !generatedArchitecture)}
                    onClick={() => void handleRunDevelopmentPlan(true)}
                  >
                    {intelLoading ? (
                      <>
                        <span className="spinner-border spinner-border-sm" role="status" />
                        Generating Plan...
                      </>
                    ) : (
                      <>
                        <ListTodo size={14} /> Generate & Save Development Plan
                      </>
                    )}
                  </button>

                  {generatedPlan && (
                    <div className="df-card p-2 mt-2 small d-flex flex-column gap-2 bg-dark">
                      <div className="fw-bold text-white border-bottom border-secondary-subtle pb-1">
                        {generatedPlan.plan_title}
                      </div>
                      <div className="text-secondary">{generatedPlan.summary}</div>

                      <div className="d-flex flex-column gap-2 mt-1">
                        {generatedPlan.tasks.map((task) => (
                          <div key={task.task_id} className="p-2 rounded bg-black bg-opacity-40 border border-secondary-subtle">
                            <div className="d-flex justify-content-between align-items-center">
                              <span className="df-mono text-info fw-bold">{task.task_id}</span>
                              <span className="badge text-bg-secondary text-uppercase">{task.priority}</span>
                            </div>
                            <div className="fw-semibold text-white mt-1">{task.task_title}</div>
                            <div className="text-secondary mt-1">{task.description}</div>
                            {task.dependencies.length > 0 && (
                              <div className="small text-warning mt-1">
                                Prereqs: {task.dependencies.join(", ")}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* TAB 3: Multi-Agent Autonomous Orchestrator */}
          {rightTab === "orchestrator" && (
            <div className="flex-grow-1 overflow-auto pe-1" style={{ maxHeight: 600 }}>
              <MultiAgentOrchestratorView
                projectId={activeId}
                defaultIdea={workspace?.project.description || ""}
                onTasksSaved={loadWorkspace}
              />
            </div>
          )}

          {/* TAB 4: Registered Agent Tasks */}
          {rightTab === "agents" && (
            <div className="d-flex flex-column gap-2 small overflow-auto pe-1" style={{ maxHeight: 520 }}>
              {workspace?.agent_tasks.length === 0 ? (
                <div className="text-secondary p-3 text-center">
                  No agent tasks queued for this project yet. Use the <strong>AI Tools</strong> tab to
                  generate and save an actionable development plan.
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

          {/* TAB 5: Autonomous Code Generator & Workspace Modifier */}
          {rightTab === "codegen" && (
            <div className="flex-grow-1" style={{ minHeight: 520 }}>
              <CodeGenerationWorkspaceView
                projectId={activeId}
                projectName={workspace?.project.name}
                onFileApplied={() => void loadWorkspace()}
              />
            </div>
          )}

          {/* TAB 6: Automated Testing & AI-Powered Debugger */}
          {rightTab === "testing" && (
            <div className="flex-grow-1" style={{ minHeight: 520 }}>
              <TestDebuggerWorkspaceView
                projectId={activeId}
              />
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
