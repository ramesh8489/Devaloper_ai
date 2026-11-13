"""Local Ollama LLM provider adapter using direct HTTP REST endpoints."""

from __future__ import annotations

import time
from typing import Any

import httpx

from ai_engine.providers.base import (
    BaseLLMProvider,
    GenerationRequest,
    GenerationResponse,
    HealthCheckResult,
    ModelInfo,
    ProviderConfig,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderTimeoutError,
    UsageStats,
)


class OllamaProvider(BaseLLMProvider):
    """Connects to a local or LAN Ollama daemon (default http://localhost:11434)."""

    DEFAULT_BASE_URL = "http://localhost:11434"

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = (config.base_url or self.DEFAULT_BASE_URL).rstrip("/")

    def _client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self.base_url,
            timeout=self.config.timeout_seconds,
            headers=self.config.extra_headers,
        )

    def health_check(self) -> HealthCheckResult:
        start = time.perf_counter()
        try:
            with self._client() as client:
                resp = client.get("/api/tags")
                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                if resp.status_code == 200:
                    payload = resp.json()
                    models = payload.get("models", [])
                    return HealthCheckResult(
                        provider_id=self.config.provider_id,
                        healthy=True,
                        status="online",
                        detail=f"Connected to Ollama at {self.base_url}.",
                        latency_ms=latency_ms,
                        models_detected=len(models),
                    )
                return HealthCheckResult(
                    provider_id=self.config.provider_id,
                    healthy=False,
                    status="error",
                    detail=f"Ollama responded with HTTP {resp.status_code}.",
                    latency_ms=latency_ms,
                )
        except httpx.TimeoutException:
            return HealthCheckResult(
                provider_id=self.config.provider_id,
                healthy=False,
                status="timeout",
                detail=f"Timed out connecting to Ollama at {self.base_url}.",
            )
        except httpx.HTTPError as exc:
            return HealthCheckResult(
                provider_id=self.config.provider_id,
                healthy=False,
                status="unreachable",
                detail=(
                    f"Ollama is not reachable at {self.base_url} ({exc.__class__.__name__}). "
                    "Install and start Ollama locally, then pull a model (e.g. `ollama pull qwen2.5-coder`)."
                ),
            )

    def list_models(self) -> list[ModelInfo]:
        try:
            with self._client() as client:
                resp = client.get("/api/tags")
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"Ollama timed out listing models at {self.base_url}.") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                f"Unable to reach Ollama at {self.base_url} to list models.",
                code="ollama_unreachable",
                retryable=True,
            ) from exc

        results: list[ModelInfo] = []
        for item in data.get("models", []):
            name = item.get("name", "")
            if not name:
                continue
            results.append(
                ModelInfo(
                    model_id=name,
                    display_name=name,
                    provider_id=self.config.provider_id,
                    is_local=True,
                    available=True,
                    metadata={
                        "size": item.get("size"),
                        "digest": item.get("digest"),
                        "details": item.get("details", {}),
                    },
                )
            )
        return results

    def is_model_available(self, model_id: str) -> bool:
        if not model_id:
            return False
        try:
            models = self.list_models()
        except ProviderError:
            return False
        return any(m.model_id == model_id for m in models)

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        if not request.model_id:
            raise ProviderNotConfiguredError(
                "No Ollama model selected. Pull a model (e.g., `ollama pull qwen2.5-coder`) "
                "and select it in Model Providers."
            )

        payload: dict[str, Any] = {
            "model": request.model_id,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }

        last_exc: Exception | None = None
        for attempt in range(self.config.max_retries + 1):
            start = time.perf_counter()
            try:
                with self._client() as client:
                    resp = client.post("/api/chat", json=payload)
                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                if resp.status_code == 404:
                    raise ProviderNotConfiguredError(
                        f"Ollama model '{request.model_id}' is not installed locally. "
                        f"Run `ollama pull {request.model_id}` first."
                    )
                if resp.status_code >= 500:
                    raise ProviderError(
                        f"Ollama server error (HTTP {resp.status_code}).",
                        code="ollama_server_error",
                        retryable=True,
                    )
                resp.raise_for_status()
                data = resp.json()
                message = data.get("message") or {}
                prompt_tokens = int(data.get("prompt_eval_count") or 0)
                completion_tokens = int(data.get("eval_count") or 0)
                return GenerationResponse(
                    provider_id=self.config.provider_id,
                    model_id=request.model_id,
                    content=message.get("content", ""),
                    usage=UsageStats(
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=prompt_tokens + completion_tokens,
                    ),
                    latency_ms=latency_ms,
                    raw_metadata={"done_reason": data.get("done_reason")},
                )
            except httpx.TimeoutException as exc:
                last_exc = ProviderTimeoutError(
                    f"Ollama timed out after {self.config.timeout_seconds}s on attempt {attempt + 1}."
                )
                last_exc.__cause__ = exc
            except ProviderError as exc:
                if not exc.retryable or attempt >= self.config.max_retries:
                    raise
                last_exc = exc
            except httpx.HTTPError as exc:
                last_exc = ProviderError(
                    f"Ollama connection failed at {self.base_url}. Ensure Ollama is running.",
                    code="ollama_connection_error",
                    retryable=True,
                )
                last_exc.__cause__ = exc

            if attempt < self.config.max_retries:
                time.sleep(min(0.5 * (2**attempt), 4.0))

        assert last_exc is not None
        raise last_exc

