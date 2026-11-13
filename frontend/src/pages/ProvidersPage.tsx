import React, { useCallback, useEffect, useState } from "react";
import { Activity, Cpu, Lock, Plus, Trash2 } from "lucide-react";
import { useWorkspaceRefs } from "../context/WorkspaceContext";
import { aiApi } from "../services/apiClient";
import type { AIProvider } from "../types/api";

export const ProvidersPage: React.FC = () => {
  const { refreshWorkspaceRefs } = useWorkspaceRefs();
  const [providers, setProviders] = useState<AIProvider[]>([]);
  const [name, setName] = useState("Local Ollama");
  const [providerType, setProviderType] = useState<AIProvider["provider_type"]>("ollama");
  const [baseUrl, setBaseUrl] = useState("http://localhost:11434");
  const [apiKey, setApiKey] = useState("");
  const [cloudConsent, setCloudConsent] = useState(false);
  const [checkingId, setCheckingId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadProviders = useCallback(async () => {
    try {
      const list = await aiApi.listProviders();
      setProviders(list);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load providers.");
    }
  }, []);

  useEffect(() => {
    void loadProviders();
  }, [loadProviders]);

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
      await Promise.all([loadProviders(), refreshWorkspaceRefs()]);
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
      setMessage(`${res.status.toUpperCase()}: ${res.detail}`);
      await Promise.all([loadProviders(), refreshWorkspaceRefs()]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Health check failed.");
    } finally {
      setCheckingId(null);
    }
  };

  const handleDelete = async (id: string) => {
    await aiApi.deleteProvider(id);
    await Promise.all([loadProviders(), refreshWorkspaceRefs()]);
  };

  return (
    <div className="d-flex flex-column gap-4">
      <div>
        <h2 className="h4 fw-bold text-white mb-1">Model Providers</h2>
        <p className="text-secondary small mb-0">
          Connect local Ollama instances or pluggable cloud LLM endpoints. API keys are encrypted at
          rest and never returned to the browser.
        </p>
      </div>

      {message && <div className="alert alert-info py-2 small mb-0">{message}</div>}
      {error && <div className="alert alert-danger py-2 small mb-0">{error}</div>}

      <div className="row g-3">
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
                    API Key (Write-Only, Encrypted)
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

        <div className="col-lg-7">
          <div className="df-card p-3 h-100">
            <h3 className="h6 fw-semibold text-white mb-3">Configured Providers</h3>
            {providers.length === 0 ? (
              <div className="text-secondary small">
                No providers configured yet. Add Local Ollama (`http://localhost:11434`) or a cloud
                endpoint to test connectivity and discover models.
              </div>
            ) : (
              <div className="d-flex flex-column gap-2">
                {providers.map((p) => (
                  <div key={p.id} className="p-3 rounded bg-dark border border-secondary-subtle">
                    <div className="d-flex justify-content-between align-items-start gap-2">
                      <div>
                        <div className="fw-semibold text-white d-flex align-items-center gap-2">
                          <Cpu size={15} className="text-info" />
                          <span>{p.name}</span>
                          <span className="badge text-bg-secondary">{p.provider_type}</span>
                        </div>
                        <div className="small text-secondary df-mono mt-1">{p.base_url}</div>
                        <div className="small mt-1">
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
                            <span className="ms-2 text-info small">
                              <Lock size={12} className="me-1" />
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
                          {checkingId === p.id ? "Checking..." : "Health"}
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

