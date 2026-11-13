"""Service layer bridging Django AI Hub models and independent `ai_engine`."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from ai_engine.agents.registry import list_agent_definitions
from ai_engine.orchestration.orchestrator import AgentOrchestrator
from ai_engine.providers.base import ProviderConfig, ProviderError, ProviderType
from ai_engine.router.model_router import build_provider
from apps.ai_hub.models import AIModel, AIProvider, Agent, AgentTask
from apps.audit.services import log_audit_event


def sync_registered_agents() -> list[Agent]:
    """Ensure all 10 specialized agents from `ai_engine` exist in the database."""
    definitions = list_agent_definitions()
    synced: list[Agent] = []
    for defn in definitions:
        agent, _ = Agent.objects.update_or_create(
            agent_key=defn.agent_id,
            defaults={
                "name": defn.name,
                "role": defn.role,
                "description": defn.description,
                "allowed_tools": defn.allowed_tools,
                "permission_config": defn.permissions.model_dump(),
                "is_active": True,
            },
        )
        synced.append(agent)
    return synced


def to_engine_provider_config(provider: AIProvider) -> ProviderConfig:
    return ProviderConfig(
        provider_id=str(provider.id),
        name=provider.name,
        provider_type=ProviderType(provider.provider_type),
        base_url=provider.base_url,
        api_key=provider.get_api_key() or None,
        timeout_seconds=float(provider.timeout_seconds),
        max_retries=int(provider.max_retries),
        is_local=provider.is_local,
        cloud_code_consent=provider.cloud_code_consent,
    )


@transaction.atomic
def create_provider_for_user(
    *,
    owner,
    name: str,
    provider_type: str,
    base_url: str,
    api_key: str = "",
    cloud_code_consent: bool = False,
    timeout_seconds: int = 30,
    max_retries: int = 2,
    request=None,
) -> AIProvider:
    is_local = provider_type == AIProvider.ProviderType.OLLAMA
    provider = AIProvider(
        owner=owner,
        name=name,
        provider_type=provider_type,
        base_url=base_url,
        is_local=is_local,
        cloud_code_consent=False if is_local else bool(cloud_code_consent),
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
    )
    if api_key:
        provider.set_api_key(api_key)
    provider.save()

    log_audit_event(
        action="ai_provider.create",
        resource_type="AIProvider",
        resource_id=str(provider.id),
        actor=owner,
        request=request,
        details={"name": provider.name, "provider_type": provider.provider_type, "is_local": is_local},
    )
    return provider


def run_provider_health_check(provider: AIProvider, *, request=None) -> dict:
    engine_provider = build_provider(to_engine_provider_config(provider))
    result = engine_provider.health_check()

    provider.last_health_status = result.status
    provider.last_health_detail = result.detail
    provider.last_checked_at = timezone.now()
    provider.save(update_fields=["last_health_status", "last_health_detail", "last_checked_at", "updated_at"])

    discovered_models: list[str] = []
    if result.healthy:
        try:
            for m in engine_provider.list_models():
                AIModel.objects.update_or_create(
                    provider=provider,
                    model_id=m.model_id,
                    defaults={
                        "display_name": m.display_name,
                        "context_window": m.context_window,
                        "supports_tools": m.supports_tools,
                        "is_available": m.available,
                        "metadata": m.metadata,
                    },
                )
                discovered_models.append(m.model_id)
        except ProviderError:
            pass

    log_audit_event(
        action="ai_provider.health_check",
        resource_type="AIProvider",
        resource_id=str(provider.id),
        actor=provider.owner,
        status="success" if result.healthy else "warning",
        request=request,
        details={"healthy": result.healthy, "status": result.status},
    )

    return {
        "provider_id": str(provider.id),
        "healthy": result.healthy,
        "status": result.status,
        "detail": result.detail,
        "latency_ms": result.latency_ms,
        "models_detected": result.models_detected,
        "discovered_models": discovered_models,
    }


def assign_agent_task(*, user, project, agent: Agent, title: str, instructions: str, input_context: dict | None = None) -> AgentTask:
    orchestrator = AgentOrchestrator()
    tracked = orchestrator.assign_task(
        project_id=str(project.id),
        agent_id=agent.agent_key,
        title=title,
        instructions=instructions,
        input_context=input_context or {},
    )
    task = AgentTask.objects.create(
        project=project,
        agent=agent,
        assigned_by=user,
        title=title,
        instructions=instructions,
        status=tracked.status.value,
        input_context=input_context or {},
        output_summary=tracked.result.summary if tracked.result else "",
        metadata=tracked.result.metadata if tracked.result else {},
    )
    return task

