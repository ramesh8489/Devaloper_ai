import React, { useCallback, useEffect, useState } from "react";
import { Activity, CheckCircle2, Cpu, Globe, Lock, Plus, ShieldCheck, Trash2 } from "lucide-react";
import { useWorkspaceRefs } from "../context/WorkspaceContext";
import { aiApi } from "../services/apiClient";
import type { AIExecutionMode, AIProvider } from "../types/api";

export const ProvidersPage: React.FC = () => {
  const { refreshWorkspaceRefs } = useWorkspaceRefs();
  const [providers, setProviders] = useState<AIProvider[]>([]);
  const [executionMode, setExecutionMode] = useState<AIExecutionMode>("local_only");
  const [name, setName] = useState("Local Ollama");
  const [providerType, setProviderType] = useState<AIProvider["provider_type"]>("ollama");
  const [baseUrl, setBaseUrl] = useState("http://localhost:11434");
  const [apiKey, setApiKey] = useState("");
  const [cloudConsent, setCloudConsent] = useState(false);
  const [checkingId, setCheckingId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadProvidersAndMode = useCallback(async () => {
    try {
      const [list, modeRes] = await Promise.all([
        aiApi.listProviders(),
        aiApi.getExecutionMode().catch(() => ({ ai_execution_mode: "local_only" as AIExecutionMode })),
      ]);
      setProviders(list);
      setExecutionMode(modeRes?.ai_execution_mode || "local_only");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load providers.");
    }
  }, []);

  useEffect(() => {
    void loadProvidersAndMode();
  }, [loadProvidersAndMode]);

  const handleModeChange = async (newMode: AIExecutionMode) => {
    try {
      setError(null);
      await aiApi.updateExecutionMode(newMode);
      setExecutionMode(newMode);
      setMessage(`AI Execution Mode updated to ${newMode.toUpperCase()}.`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update execution mode.");
    }
  };

  const handleAddProvider = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await aiApi.createProvider({
        name,
        provider_type: providerType,
        base_url: baseUrl,
        api_key: apiKey,
        cloud_code_consent: providerType === "ollama" ? false : cloudConsent,
      });
      setApiKey("");
      setMessage("AI provider saved securely. Run a health check to verify connectivity.");
      await Promise.all([loadProvidersAndMode(), refreshWorkspaceRefs()]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save provider.");
    }
  };

  const handleHealthCheck = async (id: string) => {
    setCheckingId(id);
    setError(null);
    setMessage(null);
    try {
      const res = await aiApi.checkHealth(id);
      setMessage(
        `${res.status.toUpperCase()}: ${res.detail} ${
          res.discovered_models.length > 0 ? `(Models: ${res.discovered_models.join(", ")})` : ""
        }`
      );
      await Promise.all([loadProvidersAndMode(), refreshWorkspaceRefs()]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Health check failed.");
    } finally {
      setCheckingId(null);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm("Remove this provider?")) return;
    await aiApi.deleteProvider(id);
    await Promise.all([loadProvidersAndMode(), refreshWorkspaceRefs()]);
  };

  return (
    <div className="d-flex flex-column gap-4">
      <div>
        <h2 className="h4 fw-bold text-white mb-1">AI Providers & Execution Policy</h2>
        <p className="text-secondary small mb-0">
          Configure local Ollama (`qwen2.5-coder:1.5b`) or optional cloud providers. Enforce strict
          local-only or consented hybrid routing policies.
        </p>
      </div>

      {message && <div className="alert alert-info py-2 small mb-0">{message}</div>}
      {error && <div className="alert alert-danger py-2 small mb-0">{error}</div>}

      {/* Execution Mode Card */}
      <div className="df-card p-3">
        <div className="d-flex align-items-center justify-content-between mb-2">
          <div className="d-flex align-items-center gap-2">
            <ShieldCheck size={18} className="text-success" />
            <h3 className="h6 fw-semibold text-white mb-0">AI Execution Mode</h3>
          </div>
          <span className="badge df-badge-phase">{(executionMode || "local_only").toUpperCase()}</span>
        </div>
        <p className="small text-secondary mb-3">
          Determines how DevForge AI routes prompt and intelligence requests across available providers.
        </p>

        <div className="row g-2">
          <div className="col-md-4">
            <div
              className={`p-3 rounded border cursor-pointer h-100 ${
                executionMode === "local_only"
                  ? "border-primary bg-primary bg-opacity-10"
                  : "border-secondary-subtle bg-dark"
              }`}
              style={{ cursor: "pointer" }}
              onClick={() => void handleModeChange("local_only")}
            >
              <div className="fw-semibold text-white d-flex align-items-center justify-content-between">
                <span>LOCAL_ONLY (₹0)</span>
                {executionMode === "local_only" && <CheckCircle2 size={16} className="text-primary" />}
              </div>
              <small className="text-secondary d-block mt-1">
                100% private. All inference uses local Ollama. Zero code ever leaves your machine.
              </small>
            </div>
          </div>

          <div className="col-md-4">
            <div
              className={`p-3 rounded border cursor-pointer h-100 ${
                executionMode === "hybrid"
                  ? "border-primary bg-primary bg-opacity-10"
                  : "border-secondary-subtle bg-dark"
              }`}
              style={{ cursor: "pointer" }}
              onClick={() => void handleModeChange("hybrid")}
            >
              <div className="fw-semibold text-white d-flex align-items-center justify-content-between">
                <span>HYBRID</span>
                {executionMode === "hybrid" && <CheckCircle2 size={16} className="text-primary" />}
              </div>
              <small className="text-secondary d-block mt-1">
                Prioritizes local Ollama. Cloud fallback strictly gated by explicit user privacy consent.
              </small>
            </div>
          </div>

          <div className="col-md-4">
            <div
              className={`p-3 rounded border cursor-pointer h-100 ${
                executionMode === "cloud_only"
                  ? "border-primary bg-primary bg-opacity-10"
                  : "border-secondary-subtle bg-dark"
              }`}
              style={{ cursor: "pointer" }}
              onClick={() => void handleModeChange("cloud_only")}
            >
              <div className="fw-semibold text-white d-flex align-items-center justify-content-between">
                <span>CLOUD_ONLY</span>
                {executionMode === "cloud_only" && <CheckCircle2 size={16} className="text-primary" />}
              </div>
              <small className="text-secondary d-block mt-1">
                Uses external OpenAI-compatible endpoints only. Requires configured API key and consent.
              </small>
            </div>
          </div>
        </div>
      </div>

      <div className="row g-3">
        {/* Add Provider Form */}
        <div className="col-lg-5">
          <form onSubmit={handleAddProvider} className="df-card p-3 d-flex flex-column gap-3">
            <h3 className="h6 fw-semibold text-white mb-0">
              <Plus size={15} className="me-1" /> Add Model Provider
            </h3>

            <div>
              <label className="form-label small text-secondary" htmlFor="prov-type">
                Provider Type
              </label>
              <select
                id="prov-type"
                className="form-select form-select-sm bg-dark border-secondary-subtle text-light"
                value={providerType}
                onChange={(e) => {
                  const val = e.target.value as AIProvider["provider_type"];
                  setProviderType(val);
                  if (val === "ollama") {
                    setBaseUrl("http://localhost:11434");
                    setName("Local Ollama");
                  } else {
                    setBaseUrl("https://api.openai.com/v1");
                    setName("Cloud LLM Provider");
                  }
                }}
              >
                <option value="ollama">Ollama (Local, ₹0)</option>
                <option value="openai_compatible">OpenAI-Compatible Cloud</option>
                <option value="anthropic">Anthropic Cloud</option>
                <option value="gemini">Google Gemini Cloud</option>
              </select>
            </div>

            <div>
              <label className="form-label small text-secondary" htmlFor="prov-name">
                Display Name
              </label>
              <input
                id="prov-name"
                type="text"
                className="form-control form-control-sm bg-dark border-secondary-subtle text-light"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>

            <div>
              <label className="form-label small text-secondary" htmlFor="prov-url">
                Base URL
              </label>
              <input
                id="prov-url"
                type="url"
                className="form-control form-control-sm bg-dark border-secondary-subtle text-light df-mono"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                required
              />
            </div>

            {providerType !== "ollama" && (
              <>
                <div>
                  <label className="form-label small text-secondary" htmlFor="prov-key">
                    API Key (Write-Only, Fernet Encrypted)
                  </label>
                  <input
                    id="prov-key"
                    type="password"
                    className="form-control form-control-sm bg-dark border-secondary-subtle text-light"
                    placeholder="sk-..."
                    value={apiKey}
                    onChange={(e) => setApiKey(e.target.value)}
                  />
                </div>

                <div className="form-check small">
                  <input
                    id="prov-consent"
                    type="checkbox"
                    className="form-check-input"
                    checked={cloudConsent}
                    onChange={(e) => setCloudConsent(e.target.checked)}
                  />
                  <label className="form-check-label text-secondary" htmlFor="prov-consent">
                    I explicitly consent to sending private project code to this external cloud
                    provider when selected.
                  </label>
                </div>
              </>
            )}

            <button type="submit" className="btn btn-primary btn-sm">
              Save Provider Configuration
            </button>
          </form>
        </div>

        {/* Configured Providers List */}
        <div className="col-lg-7">
          <div className="df-card p-3 h-100">
            <h3 className="h6 fw-semibold text-white mb-3">Configured Providers</h3>
            {providers.length === 0 ? (
              <div className="text-secondary small">
                No providers configured yet. Local Ollama (`http://localhost:11434`) is initialized
                by default.
              </div>
            ) : (
              <div className="d-flex flex-column gap-2">
                {providers.map((p) => (
                  <div key={p.id} className="p-3 rounded bg-dark border border-secondary-subtle">
                    <div className="d-flex justify-content-between align-items-start gap-2">
                      <div>
                        <div className="fw-semibold text-white d-flex align-items-center gap-2">
                          {p.is_local ? (
                            <Cpu size={15} className="text-info" />
                          ) : (
                            <Globe size={15} className="text-warning" />
                          )}
                          <span>{p.name}</span>
                          <span className="badge text-bg-secondary">{p.provider_type}</span>
                          {p.is_local && <span className="badge text-bg-success">₹0 Local</span>}
                        </div>
                        <div className="small text-secondary df-mono mt-1">{p.base_url}</div>
                        <div className="small mt-1 d-flex align-items-center gap-2">
                          <span
                            className={`badge ${
                              p.last_health_status === "online"
                                ? "text-bg-success"
                                : p.last_health_status === "unchecked"
                                ? "text-bg-secondary"
                                : "text-bg-warning"
                            }`}
                          >
                            {p.last_health_status}
                          </span>
                          {p.has_api_key && (
                            <span className="text-info small d-flex align-items-center gap-1">
                              <Lock size={12} />
                              API key encrypted
                            </span>
                          )}
                        </div>
                        {p.last_health_detail && (
                          <div className="small text-secondary mt-1">{p.last_health_detail}</div>
                        )}
                      </div>

                      <div className="d-flex gap-1">
                        <button
                          type="button"
                          className="btn btn-sm btn-outline-info d-flex align-items-center gap-1"
                          disabled={checkingId === p.id}
                          onClick={() => void handleHealthCheck(p.id)}
                        >
                          <Activity size={13} />
                          {checkingId === p.id ? "Checking..." : "Health Check"}
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm btn-outline-danger"
                          onClick={() => void handleDelete(p.id)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
