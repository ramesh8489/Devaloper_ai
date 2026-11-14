"""Model router supporting execution modes, safe fallback, and privacy enforcement."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from ai_engine.providers.base import (
    AIExecutionMode,
    BaseLLMProvider,
    CloudConsentRequiredError,
    GenerationRequest,
    GenerationResponse,
    ProviderConfig,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderType,
    StreamChunk,
    UsageStats,
)
from ai_engine.providers.cloud_provider import CloudLLMProvider
from ai_engine.providers.ollama_provider import OllamaProvider

UsageRecorder = Callable[[str, str, GenerationResponse | StreamChunk], None]


@dataclass(frozen=True)
class RouteCandidate:
    provider_id: str
    model_id: str
    priority: int = 0
    is_local: bool = True


def build_provider(config: ProviderConfig) -> BaseLLMProvider:
    if config.provider_type == ProviderType.OLLAMA:
        return OllamaProvider(config)
    return CloudLLMProvider(config)


class ModelRouter:
    """
    Routes inference requests across local and cloud providers.
    Enforces LOCAL_ONLY, CLOUD_ONLY, and HYBRID execution policies
    with strict privacy gates.
    """

    def __init__(
        self,
        providers: dict[str, BaseLLMProvider] | None = None,
        usage_recorder: UsageRecorder | None = None,
    ) -> None:
        self._providers: dict[str, BaseLLMProvider] = providers or {}
        self._usage_recorder = usage_recorder

    def register_provider(self, provider: BaseLLMProvider) -> None:
        self._providers[provider.config.provider_id] = provider

    def get_provider(self, provider_id: str) -> BaseLLMProvider | None:
        return self._providers.get(provider_id)

    def list_providers(self) -> list[BaseLLMProvider]:
        return list(self._providers.values())

    def _filter_candidates(
        self,
        candidates: list[RouteCandidate],
        mode: AIExecutionMode,
        contains_private_code: bool,
        cloud_consent_granted: bool,
    ) -> list[RouteCandidate]:
        if not candidates:
            return []

        filtered: list[RouteCandidate] = []
        for c in candidates:
            provider = self._providers.get(c.provider_id)
            is_local = provider.config.is_local if provider else c.is_local

            if mode == AIExecutionMode.LOCAL_ONLY:
                if is_local:
                    filtered.append(c)
            elif mode == AIExecutionMode.CLOUD_ONLY:
                if not is_local:
                    filtered.append(c)
            elif mode == AIExecutionMode.HYBRID:
                # In HYBRID, keep both, but if not local and contains private code without consent,
                # we don't silently switch to cloud!
                filtered.append(c)

        if mode == AIExecutionMode.CLOUD_ONLY and not cloud_consent_granted:
            raise CloudConsentRequiredError("Cloud consent is required for CLOUD_ONLY execution mode.")

        if mode == AIExecutionMode.LOCAL_ONLY and not filtered:
            raise ProviderNotConfiguredError(
                "Execution mode is LOCAL_ONLY, but no local Ollama provider is available or configured. "
                "Ensure local Ollama is running at http://localhost:11434 with `qwen2.5-coder:1.5b`."
            )
        if mode == AIExecutionMode.CLOUD_ONLY and not filtered:
            raise ProviderNotConfiguredError(
                "Execution mode is CLOUD_ONLY, but no cloud model provider is configured or available. "
                "Configure a cloud provider in Model Providers or switch to LOCAL_ONLY / HYBRID."
            )
        if not filtered:
            raise ProviderNotConfiguredError(
                "No eligible AI providers found matching the current execution mode and configuration."
            )

        # In HYBRID mode, sort so local providers are evaluated first unless cloud is explicitly prioritized
        def _sort_key(candidate: RouteCandidate) -> tuple[int, int]:
            provider = self._providers.get(candidate.provider_id)
            is_loc = provider.config.is_local if provider else candidate.is_local
            # 0 for local first, 1 for cloud second, then priority
            local_pref = 0 if is_loc else 1
            return (local_pref, candidate.priority)

        return sorted(filtered, key=_sort_key)

    def generate(
        self,
        request: GenerationRequest,
        *,
        mode: AIExecutionMode = AIExecutionMode.HYBRID,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> GenerationResponse:
        """Convenience method routing generation requests across available providers."""
        candidates = [
            RouteCandidate(
                provider_id=p.config.provider_id,
                model_id=request.model_id or p.config.default_model or "qwen2.5-coder:1.5b",
                is_local=p.config.is_local,
            )
            for p in self.list_providers()
        ]
        return self.route_and_generate(
            request=request,
            candidates=candidates,
            mode=mode,
            is_cancelled=is_cancelled,
        )

    def route_and_generate(
        self,
        request: GenerationRequest,
        candidates: list[RouteCandidate],
        mode: AIExecutionMode = AIExecutionMode.LOCAL_ONLY,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> GenerationResponse:
        if is_cancelled and is_cancelled():
            raise InterruptedError("Generation cancelled by user.")

        if not self._providers or not candidates:
            raise ProviderNotConfiguredError(
                "No AI model or provider is configured. Connect a local Ollama server "
                "or add a cloud provider in Model Providers before running AI inference."
            )

        if mode == AIExecutionMode.CLOUD_ONLY and not request.cloud_consent_granted:
            raise CloudConsentRequiredError("Cloud consent is required for CLOUD_ONLY execution mode.")

        ordered = self._filter_candidates(
            candidates,
            mode=mode,
            contains_private_code=request.contains_private_code,
            cloud_consent_granted=request.cloud_consent_granted,
        )
        errors: list[str] = []

        for candidate in ordered:
            if is_cancelled and is_cancelled():
                raise InterruptedError("Generation cancelled by user.")

            provider = self._providers.get(candidate.provider_id)
            if provider is None:
                errors.append(f"Provider '{candidate.provider_id}' is not registered.")
                continue

            # Strict privacy invariant: Never invoke cloud in LOCAL_ONLY mode
            if not provider.config.is_local and mode == AIExecutionMode.LOCAL_ONLY:
                errors.append(f"{candidate.provider_id}: Cloud provider rejected under LOCAL_ONLY execution mode.")
                continue

            # Strict privacy invariant: Never silently switch private local request to cloud
            if not provider.config.is_local and request.contains_private_code and not request.cloud_consent_granted:
                errors.append(
                    f"{candidate.provider_id}: Cloud provider skipped because private code consent was not granted."
                )
                continue

            routed_request = request.model_copy(update={"model_id": candidate.model_id})
            try:
                try:
                    response = provider.generate(routed_request, is_cancelled=is_cancelled)
                except TypeError:
                    response = provider.generate(routed_request)

                if self._usage_recorder is not None:
                    self._usage_recorder(candidate.provider_id, candidate.model_id, response)
                return response
            except (CloudConsentRequiredError, InterruptedError):
                raise
            except ProviderError as exc:
                errors.append(f"{candidate.provider_id}/{candidate.model_id}: {exc.message}")

        raise ProviderError(
            "All configured model routes failed: " + "; ".join(errors),
            code="all_routes_failed",
            retryable=True,
        )

    def route_and_stream(
        self,
        request: GenerationRequest,
        candidates: list[RouteCandidate],
        mode: AIExecutionMode = AIExecutionMode.LOCAL_ONLY,
    ) -> Iterator[StreamChunk]:
        """Stream response chunks from the first responding provider under the active execution mode."""
        if not self._providers or not candidates:
            yield StreamChunk(
                error=(
                    "No AI provider configured. Ensure Ollama is running at http://localhost:11434 "
                    "with `qwen2.5-coder:1.5b`."
                ),
                done=True,
            )
            return

        try:
            ordered = self._filter_candidates(
                candidates,
                mode=mode,
                contains_private_code=request.contains_private_code,
                cloud_consent_granted=request.cloud_consent_granted,
            )
        except ProviderError as exc:
            yield StreamChunk(error=exc.message, done=True)
            return

        errors: list[str] = []
        for candidate in ordered:
            provider = self._providers.get(candidate.provider_id)
            if provider is None:
                errors.append(f"Provider '{candidate.provider_id}' not found.")
                continue

            if not provider.config.is_local and request.contains_private_code and not request.cloud_consent_granted:
                errors.append(f"{candidate.provider_id}: Cloud consent required for private code.")
                continue

            routed_request = request.model_copy(update={"model_id": candidate.model_id, "stream": True})
            try:
                chunk_count = 0
                accumulated_tokens = 0
                for chunk in provider.generate_stream(routed_request):
                    chunk_count += 1
                    if chunk.error:
                        # If early error on first chunk, try next route if available
                        if chunk_count == 1:
                            errors.append(f"{candidate.provider_id}: {chunk.error}")
                            break
                    yield chunk
                    if chunk.done and chunk.usage:
                        accumulated_tokens = chunk.usage.total_tokens

                # If streamed successfully, record and exit
                if chunk_count > 1 or (chunk_count == 1 and not chunk.error):
                    if self._usage_recorder is not None:
                        self._usage_recorder(
                            candidate.provider_id,
                            candidate.model_id,
                            StreamChunk(
                                done=True,
                                provider_id=candidate.provider_id,
                                model_id=candidate.model_id,
                                usage=UsageStats(total_tokens=accumulated_tokens),
                            ),
                        )
                    return
            except CloudConsentRequiredError as exc:
                yield StreamChunk(error=str(exc), done=True)
                return
            except Exception as exc:
                errors.append(f"{candidate.provider_id}/{candidate.model_id}: {exc}")

        yield StreamChunk(
            error="All configured model streaming routes failed: " + "; ".join(errors),
            done=True,
        )
