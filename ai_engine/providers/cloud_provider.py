"""Pluggable cloud LLM adapter with explicit privacy consent and retry/rate-limit handling."""

from __future__ import annotations

from collections.abc import Iterator
import json
import time
from typing import Any, Callable

import httpx

from ai_engine.providers.base import (
    BaseLLMProvider,
    CloudConsentRequiredError,
    GenerationRequest,
    GenerationResponse,
    HealthCheckResult,
    ModelInfo,
    ProviderConfig,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderTimeoutError,
    RateLimitError,
    StreamChunk,
    UsageStats,
)


class CloudLLMProvider(BaseLLMProvider):
    """
    Vendor-neutral OpenAI-compatible cloud provider adapter.

    Security invariant: never transmits private source code unless both provider-level
    consent (`config.cloud_code_consent`) and request-level consent (`request.cloud_consent_granted`)
    are explicitly enabled by the user.
    """

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = config.base_url.rstrip("/")

    def _validate_configured(self) -> None:
        if not self.base_url:
            raise ProviderNotConfiguredError(
                f"Cloud provider '{self.config.name}' has no API base URL configured."
            )
        if not self.config.api_key:
            raise ProviderNotConfiguredError(
                f"Cloud provider '{self.config.name}' requires an API key. "
                "Add credentials in Model Providers or configure a local Ollama model instead."
            )

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        headers.update(self.config.extra_headers)
        return headers

    def health_check(self) -> HealthCheckResult:
        if not self.base_url or not self.config.api_key:
            return HealthCheckResult(
                provider_id=self.config.provider_id,
                healthy=False,
                status="unconfigured",
                detail=(
                    "Cloud provider credentials or endpoint are not configured. "
                    "Configure an API key in Model Providers or connect local Ollama."
                ),
            )
        start = time.perf_counter()
        try:
            with httpx.Client(base_url=self.base_url, timeout=self.config.timeout_seconds) as client:
                resp = client.get("/models", headers=self._headers())
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            if resp.status_code == 200:
                models = resp.json().get("data", [])
                return HealthCheckResult(
                    provider_id=self.config.provider_id,
                    healthy=True,
                    status="online",
                    detail=f"Cloud provider '{self.config.name}' is reachable.",
                    latency_ms=latency_ms,
                    models_detected=len(models),
                )
            if resp.status_code in (401, 403):
                return HealthCheckResult(
                    provider_id=self.config.provider_id,
                    healthy=False,
                    status="auth_error",
                    detail="Cloud provider rejected credentials (HTTP 401/403).",
                    latency_ms=latency_ms,
                )
            if resp.status_code == 429:
                return HealthCheckResult(
                    provider_id=self.config.provider_id,
                    healthy=False,
                    status="rate_limited",
                    detail="Cloud provider rate limit exceeded (HTTP 429).",
                    latency_ms=latency_ms,
                )
            return HealthCheckResult(
                provider_id=self.config.provider_id,
                healthy=False,
                status="error",
                detail=f"Cloud provider returned HTTP {resp.status_code}.",
                latency_ms=latency_ms,
            )
        except httpx.TimeoutException:
            return HealthCheckResult(
                provider_id=self.config.provider_id,
                healthy=False,
                status="timeout",
                detail=f"Timed out reaching cloud provider '{self.config.name}'.",
            )
        except httpx.HTTPError as exc:
            return HealthCheckResult(
                provider_id=self.config.provider_id,
                healthy=False,
                status="unreachable",
                detail=f"Could not reach cloud provider '{self.config.name}' ({exc.__class__.__name__}).",
            )

    def list_models(self) -> list[ModelInfo]:
        self._validate_configured()
        try:
            with httpx.Client(base_url=self.base_url, timeout=self.config.timeout_seconds) as client:
                resp = client.get("/models", headers=self._headers())
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Cloud provider timed out while listing models.") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("Failed to contact cloud provider.", retryable=True) from exc

        if resp.status_code == 429:
            raise RateLimitError("Cloud provider rate limit reached while listing models.")
        if resp.status_code >= 400:
            raise ProviderError(
                f"Cloud provider model discovery failed with HTTP {resp.status_code}.",
                code="cloud_model_list_error",
                retryable=resp.status_code >= 500,
            )

        data = resp.json().get("data", [])
        return [
            ModelInfo(
                model_id=item["id"],
                display_name=item.get("name", item["id"]),
                provider_id=self.config.provider_id,
                is_local=False,
                available=True,
                metadata={"owned_by": item.get("owned_by")},
            )
            for item in data
            if isinstance(item, dict) and item.get("id")
        ]

    def is_model_available(self, model_id: str) -> bool:
        if not model_id or not self.base_url or not self.config.api_key:
            return False
        try:
            return any(m.model_id == model_id for m in self.list_models())
        except ProviderError:
            return False

    def generate(
        self,
        request: GenerationRequest,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> GenerationResponse:
        self._validate_configured()
        if not request.model_id:
            raise ProviderNotConfiguredError("No cloud model selected for generation.")

        if is_cancelled and is_cancelled():
            raise InterruptedError("Generation cancelled by user.")

        if request.contains_private_code and not (
            self.config.cloud_code_consent and request.cloud_consent_granted
        ):
            raise CloudConsentRequiredError()

        payload: dict[str, Any] = {
            "model": request.model_id,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }

        last_exc: Exception | None = None
        for attempt in range(self.config.max_retries + 1):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Generation cancelled by user.")
            start = time.perf_counter()
            try:
                with httpx.Client(base_url=self.base_url, timeout=self.config.timeout_seconds) as client:
                    resp = client.post("/chat/completions", json=payload, headers=self._headers())
                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

                if resp.status_code == 429:
                    raise RateLimitError("Cloud provider rate limit exceeded (HTTP 429).")
                if resp.status_code in (401, 403):
                    raise ProviderError(
                        "Cloud provider authentication failed. Verify your API key.",
                        code="cloud_auth_error",
                        retryable=False,
                    )
                if resp.status_code >= 500:
                    raise ProviderError(
                        f"Cloud provider upstream error (HTTP {resp.status_code}).",
                        code="cloud_upstream_error",
                        retryable=True,
                    )
                resp.raise_for_status()
                data = resp.json()
                choices = data.get("choices") or []
                content = ""
                if choices:
                    content = (choices[0].get("message") or {}).get("content", "")
                usage = data.get("usage") or {}
                return GenerationResponse(
                    provider_id=self.config.provider_id,
                    model_id=request.model_id,
                    content=content,
                    usage=UsageStats(
                        prompt_tokens=int(usage.get("prompt_tokens") or 0),
                        completion_tokens=int(usage.get("completion_tokens") or 0),
                        total_tokens=int(usage.get("total_tokens") or 0),
                    ),
                    latency_ms=latency_ms,
                )
            except httpx.TimeoutException as exc:
                last_exc = ProviderTimeoutError(
                    f"Cloud provider timed out after {self.config.timeout_seconds}s."
                )
                last_exc.__cause__ = exc
            except ProviderError as exc:
                if not exc.retryable or attempt >= self.config.max_retries:
                    raise
                last_exc = exc
            except httpx.HTTPError as exc:
                last_exc = ProviderError(
                    f"Network error contacting cloud provider '{self.config.name}'.",
                    code="cloud_network_error",
                    retryable=True,
                )
                last_exc.__cause__ = exc

            if attempt < self.config.max_retries:
                time.sleep(min(0.5 * (2**attempt), 4.0))

        assert last_exc is not None
        raise last_exc

    def generate_stream(self, request: GenerationRequest) -> Iterator[StreamChunk]:
        """Stream real-time tokens from an OpenAI-compatible cloud endpoint."""
        self._validate_configured()
        if not request.model_id:
            raise ProviderNotConfiguredError("No cloud model selected for generation.")

        if request.contains_private_code and not (
            self.config.cloud_code_consent and request.cloud_consent_granted
        ):
            raise CloudConsentRequiredError()

        payload: dict[str, Any] = {
            "model": request.model_id,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": True,
        }

        try:
            with httpx.Client(base_url=self.base_url, timeout=self.config.timeout_seconds) as client:
                with client.stream("POST", "/chat/completions", json=payload, headers=self._headers()) as response:
                    if response.status_code in (401, 403):
                        yield StreamChunk(
                            error="Cloud authentication failed.",
                            done=True,
                            model_id=request.model_id,
                            provider_id=self.config.provider_id,
                        )
                        return
                    if response.status_code == 429:
                        yield StreamChunk(
                            error="Cloud provider rate limit exceeded.",
                            done=True,
                            model_id=request.model_id,
                            provider_id=self.config.provider_id,
                        )
                        return
                    if response.status_code >= 400:
                        yield StreamChunk(
                            error=f"Cloud streaming error HTTP {response.status_code}.",
                            done=True,
                            model_id=request.model_id,
                            provider_id=self.config.provider_id,
                        )
                        return

                    for raw_line in response.iter_lines():
                        line = raw_line.strip() if isinstance(raw_line, str) else raw_line.decode("utf-8").strip()
                        if not line or not line.startswith("data:"):
                            continue
                        body = line[len("data:") :].strip()
                        if body == "[DONE]":
                            yield StreamChunk(
                                delta="",
                                done=True,
                                model_id=request.model_id,
                                provider_id=self.config.provider_id,
                            )
                            break
                        try:
                            parsed = json.loads(body)
                        except json.JSONDecodeError:
                            continue
                        choices = parsed.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        token = delta.get("content", "")
                        finish_reason = choices[0].get("finish_reason")
                        yield StreamChunk(
                            delta=token,
                            done=bool(finish_reason),
                            model_id=request.model_id,
                            provider_id=self.config.provider_id,
                            finish_reason=finish_reason,
                        )
        except Exception as exc:
            yield StreamChunk(
                error=f"Cloud stream failure: {exc}",
                done=True,
                model_id=request.model_id,
                provider_id=self.config.provider_id,
            )
