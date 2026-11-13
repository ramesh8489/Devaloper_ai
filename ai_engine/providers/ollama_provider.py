"""Local Ollama LLM provider adapter using direct HTTP REST endpoints.

Supports real streaming and non-streaming inference, model discovery,
health checks, and graceful error handling on resource-constrained environments.
"""

from __future__ import annotations

from collections.abc import Iterator
import json
import os
import time
from typing import Any, Callable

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
    StreamChunk,
    UsageStats,
)


class OllamaProvider(BaseLLMProvider):
    """Connects to a local or LAN Ollama daemon (default http://localhost:11434)."""

    DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")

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
                    try:
                        payload = resp.json()
                    except Exception as err:
                        return HealthCheckResult(
                            provider_id=self.config.provider_id,
                            healthy=False,
                            status="invalid_response",
                            detail=f"Ollama returned unparseable JSON: {err}",
                            latency_ms=latency_ms,
                        )
                    models = payload.get("models", [])
                    return HealthCheckResult(
                        provider_id=self.config.provider_id,
                        healthy=True,
                        status="online",
                        detail=f"Connected to Ollama at {self.base_url}. {len(models)} model(s) available.",
                        latency_ms=latency_ms,
                        models_detected=len(models),
                    )
                if resp.status_code in (502, 503, 504):
                    return HealthCheckResult(
                        provider_id=self.config.provider_id,
                        healthy=False,
                        status="unavailable",
                        detail=f"Ollama service unavailable at {self.base_url} (HTTP {resp.status_code}).",
                        latency_ms=latency_ms,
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
                detail=f"Timed out connecting to Ollama at {self.base_url} after {self.config.timeout_seconds}s.",
            )
        except httpx.ConnectError:
            return HealthCheckResult(
                provider_id=self.config.provider_id,
                healthy=False,
                status="unreachable",
                detail=(
                    f"Ollama is not running or unreachable at {self.base_url}. "
                    "Start Ollama locally (`ollama serve`)."
                ),
            )
        except httpx.HTTPError as exc:
            return HealthCheckResult(
                provider_id=self.config.provider_id,
                healthy=False,
                status="unreachable",
                detail=f"Failed to communicate with Ollama at {self.base_url}: {exc}",
            )

    def list_models(self) -> list[ModelInfo]:
        try:
            with self._client() as client:
                resp = client.get("/api/tags")
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"Ollama timed out listing models at {self.base_url}.") from exc
        except httpx.ConnectError as exc:
            raise ProviderError(
                f"Ollama daemon unreachable at {self.base_url}. Ensure Ollama is running.",
                code="ollama_unreachable",
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                f"Unable to reach Ollama at {self.base_url} to list models: {exc}",
                code="ollama_error",
                retryable=True,
            ) from exc

        results: list[ModelInfo] = []
        for item in data.get("models", []):
            name = item.get("name", "")
            if not name:
                continue
            details = item.get("details", {})
            param_size = details.get("parameter_size", "")
            display = f"{name} ({param_size})" if param_size else name
            results.append(
                ModelInfo(
                    model_id=name,
                    display_name=display,
                    provider_id=self.config.provider_id,
                    is_local=True,
                    available=True,
                    metadata={
                        "size": item.get("size"),
                        "digest": item.get("digest"),
                        "details": details,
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
        # Normalize comparison: matches 'qwen2.5-coder:1.5b' or 'qwen2.5-coder:1.5b:latest'
        return any(
            m.model_id == model_id or m.model_id.startswith(f"{model_id}:") or model_id.startswith(f"{m.model_id}:")
            for m in models
        )

    def _build_payload(self, request: GenerationRequest, stream: bool = False) -> dict[str, Any]:
        return {
            "model": request.model_id,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "stream": stream,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }

    def generate(
        self,
        request: GenerationRequest,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> GenerationResponse:
        if not request.model_id:
            raise ProviderNotConfiguredError(
                "No Ollama model selected. Please select an installed model (e.g. `qwen2.5-coder:1.5b`)."
            )

        payload = self._build_payload(request, stream=True)
        last_exc: Exception | None = None

        for attempt in range(self.config.max_retries + 1):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Generation cancelled by user.")

            start = time.perf_counter()
            try:
                with self._client() as client:
                    with client.stream("POST", "/api/chat", json=payload) as resp:
                        if is_cancelled and is_cancelled():
                            resp.close()
                            raise InterruptedError("Generation cancelled by user.")

                        if resp.status_code == 404:
                            raise ProviderNotConfiguredError(
                                f"Ollama model '{request.model_id}' is not installed locally. "
                                f"Use the existing installed model `qwen2.5-coder:1.5b`."
                            )
                        if resp.status_code in (502, 503, 504):
                            raise ProviderError(
                                f"Ollama service unavailable at {self.base_url} (HTTP {resp.status_code}).",
                                code="ollama_unavailable",
                                retryable=True,
                            )
                        if resp.status_code >= 500:
                            raise ProviderError(
                                f"Ollama server error (HTTP {resp.status_code}).",
                                code="ollama_server_error",
                                retryable=True,
                            )
                        resp.raise_for_status()

                        chunks: list[str] = []
                        prompt_tokens = 0
                        completion_tokens = 0
                        done_reason = None
                        total_duration = None

                        for line in resp.iter_lines():
                            if is_cancelled and is_cancelled():
                                resp.close()
                                raise InterruptedError("Generation cancelled by user.")

                            line_str = line.strip() if isinstance(line, str) else line.decode("utf-8").strip()
                            if not line_str:
                                continue
                            try:
                                item = json.loads(line_str)
                            except json.JSONDecodeError:
                                continue

                            msg = item.get("message") or {}
                            delta_text = msg.get("content", "")
                            if delta_text:
                                chunks.append(delta_text)

                            if item.get("prompt_eval_count"):
                                prompt_tokens = int(item["prompt_eval_count"])
                            if item.get("eval_count"):
                                completion_tokens = int(item["eval_count"])
                            if item.get("done"):
                                done_reason = item.get("done_reason")
                                total_duration = item.get("total_duration")
                                break

                        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                        return GenerationResponse(
                            provider_id=self.config.provider_id,
                            model_id=request.model_id,
                            content="".join(chunks),
                            usage=UsageStats(
                                prompt_tokens=prompt_tokens,
                                completion_tokens=completion_tokens,
                                total_tokens=prompt_tokens + completion_tokens,
                            ),
                            latency_ms=latency_ms,
                            raw_metadata={
                                "done_reason": done_reason,
                                "total_duration": total_duration,
                            },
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
            except httpx.ConnectError as exc:
                last_exc = ProviderError(
                    f"Ollama connection refused at {self.base_url}. Ensure Ollama is running.",
                    code="ollama_connection_error",
                    retryable=True,
                )
                last_exc.__cause__ = exc
            except httpx.HTTPError as exc:
                last_exc = ProviderError(
                    f"Ollama communication failure at {self.base_url}: {exc}",
                    code="ollama_http_error",
                    retryable=True,
                )
                last_exc.__cause__ = exc

            if attempt < self.config.max_retries:
                time.sleep(min(0.5 * (2**attempt), 3.0))

        assert last_exc is not None
        raise last_exc

    def generate_stream(self, request: GenerationRequest) -> Iterator[StreamChunk]:
        """Stream real-time tokens from Ollama `/api/chat` using line-delimited JSON."""
        if not request.model_id:
            raise ProviderNotConfiguredError(
                "No Ollama model selected. Please select an installed model (e.g. `qwen2.5-coder:1.5b`)."
            )

        payload = self._build_payload(request, stream=True)

        try:
            with self._client() as client:
                with client.stream("POST", "/api/chat", json=payload) as response:
                    if response.status_code == 404:
                        yield StreamChunk(
                            error=f"Ollama model '{request.model_id}' is not found.",
                            done=True,
                            model_id=request.model_id,
                            provider_id=self.config.provider_id,
                        )
                        return

                    if response.status_code >= 400:
                        yield StreamChunk(
                            error=f"Ollama streaming failed with HTTP {response.status_code}.",
                            done=True,
                            model_id=request.model_id,
                            provider_id=self.config.provider_id,
                        )
                        return

                    for line in response.iter_lines():
                        line_str = line.strip() if isinstance(line, str) else line.decode("utf-8").strip()
                        if not line_str:
                            continue
                        try:
                            item = json.loads(line_str)
                        except json.JSONDecodeError:
                            continue

                        msg = item.get("message") or {}
                        delta_text = msg.get("content", "")
                        is_done = bool(item.get("done", False))

                        usage = None
                        if is_done:
                            prompt_tokens = int(item.get("prompt_eval_count") or 0)
                            completion_tokens = int(item.get("eval_count") or 0)
                            usage = UsageStats(
                                prompt_tokens=prompt_tokens,
                                completion_tokens=completion_tokens,
                                total_tokens=prompt_tokens + completion_tokens,
                            )

                        yield StreamChunk(
                            delta=delta_text,
                            done=is_done,
                            model_id=request.model_id,
                            provider_id=self.config.provider_id,
                            usage=usage,
                            finish_reason=item.get("done_reason"),
                        )
                        if is_done:
                            break
        except httpx.TimeoutException as exc:
            yield StreamChunk(
                error=f"Ollama streaming timed out after {self.config.timeout_seconds}s.",
                done=True,
                model_id=request.model_id,
                provider_id=self.config.provider_id,
            )
        except httpx.ConnectError:
            yield StreamChunk(
                error=f"Ollama connection refused at {self.base_url}. Ensure Ollama is running.",
                done=True,
                model_id=request.model_id,
                provider_id=self.config.provider_id,
            )
        except Exception as exc:
            yield StreamChunk(
                error=f"Streaming interrupted: {exc}",
                done=True,
                model_id=request.model_id,
                provider_id=self.config.provider_id,
            )
