"""Service layer bridging Django AI Hub models and independent `ai_engine`.

Implements conversation management, project context building, streaming chat,
requirements analysis, architecture generation, and development planning.
"""

from __future__ import annotations

from collections.abc import Iterator
import json
import logging
from typing import Any

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from ai_engine.agents.registry import list_agent_definitions
from ai_engine.context.context_engine import (
    BuiltContext,
    ProjectContextEngine,
    ProjectContextInput,
    SelectedFileContext,
)
from ai_engine.intelligence.architecture_generator import (
    ArchitectureGenerator,
    ProjectArchitectureDoc,
)
from ai_engine.intelligence.development_planner import (
    DevelopmentPlanDoc,
    DevelopmentPlanner,
)
from ai_engine.intelligence.requirements_analyzer import (
    ProjectRequirementsDoc,
    RequirementsAnalyzer,
)
from ai_engine.orchestration.orchestrator import AgentOrchestrator
from ai_engine.providers.base import (
    AIExecutionMode,
    ChatMessage,
    GenerationRequest,
    GenerationResponse,
    ProviderConfig,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderType,
    StreamChunk,
)
from ai_engine.router.model_router import ModelRouter, RouteCandidate, build_provider
from apps.ai_hub.models import (
    AIModel,
    AIProvider,
    Agent,
    AgentTask,
    Conversation,
    ConversationMessage,
    UsageLog,
)
from apps.audit.services import log_audit_event
from apps.projects.models import Project, ProjectFile

logger = logging.getLogger("devforge.ai_hub")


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
def ensure_default_ollama_provider(user) -> AIProvider:
    """Ensure the user has a configured Local Ollama provider using environment settings."""
    provider = AIProvider.objects.filter(
        owner=user,
        provider_type=AIProvider.ProviderType.OLLAMA,
    ).first()

    if not provider:
        base_url = getattr(settings, "OLLAMA_BASE_URL", "http://localhost:11434")
        default_model = getattr(settings, "OLLAMA_DEFAULT_MODEL", "qwen2.5-coder:1.5b")
        provider = AIProvider.objects.create(
            owner=user,
            name="Local Ollama",
            provider_type=AIProvider.ProviderType.OLLAMA,
            base_url=base_url,
            is_local=True,
            cloud_code_consent=False,
            timeout_seconds=60,
        )
        # Register default model
        AIModel.objects.get_or_create(
            provider=provider,
            model_id=default_model,
            defaults={
                "display_name": f"{default_model} (1.5B)",
                "context_window": 8192,
                "is_default": True,
                "is_available": True,
            },
        )
    return provider


@transaction.atomic
def create_provider_for_user(
    *,
    owner,
    name: str,
    provider_type: str,
    base_url: str,
    api_key: str = "",
    cloud_code_consent: bool = False,
    timeout_seconds: int = 60,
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


def record_usage_log(
    user,
    provider_id: str,
    model_id: str,
    resp_or_chunk: GenerationResponse | StreamChunk,
    project=None,
) -> None:
    """Record telemetry in UsageLog."""
    try:
        provider = AIProvider.objects.filter(id=provider_id).first()
        usage = getattr(resp_or_chunk, "usage", None)
        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        total_tokens = usage.total_tokens if usage else 0
        latency_ms = getattr(resp_or_chunk, "latency_ms", 0.0)

        UsageLog.objects.create(
            user=user,
            project=project,
            provider=provider,
            model_id=model_id,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            status="ok",
        )
    except Exception as exc:
        logger.warning("Failed to record usage log: %s", exc)


def build_user_model_router(
    user,
    preferred_provider_id: str | None = None,
    preferred_model_id: str | None = None,
    project=None,
) -> tuple[ModelRouter, list[RouteCandidate], AIExecutionMode]:
    """Build ModelRouter and RouteCandidates for user's configured providers."""
    ensure_default_ollama_provider(user)
    providers_qs = AIProvider.objects.filter(owner=user, is_active=True).prefetch_related("models")

    def _recorder(prov_id: str, mod_id: str, result: GenerationResponse | StreamChunk):
        record_usage_log(user, prov_id, mod_id, result, project=project)

    router = ModelRouter(usage_recorder=_recorder)
    candidates: list[RouteCandidate] = []

    # Read user execution mode preference from UserProfile
    profile = getattr(user, "profile", None)
    mode_str = getattr(profile, "ai_execution_mode", "local_only")
    try:
        mode = AIExecutionMode(mode_str)
    except ValueError:
        mode = AIExecutionMode.LOCAL_ONLY

    default_model = getattr(settings, "OLLAMA_DEFAULT_MODEL", "qwen2.5-coder:1.5b")

    for prov in providers_qs:
        engine_prov = build_provider(to_engine_provider_config(prov))
        router.register_provider(engine_prov)

        models = list(prov.models.all())
        if not models:
            # Fallback default model candidate
            cand_model = default_model if prov.is_local else "gpt-4o-mini"
            is_preferred = (
                preferred_provider_id == str(prov.id)
                or (preferred_model_id and preferred_model_id == cand_model)
            )
            candidates.append(
                RouteCandidate(
                    provider_id=str(prov.id),
                    model_id=cand_model,
                    priority=0 if is_preferred else (5 if prov.is_local else 20),
                    is_local=prov.is_local,
                )
            )
        else:
            for m in models:
                is_preferred = (
                    (preferred_provider_id == str(prov.id) and preferred_model_id == m.model_id)
                    or (preferred_model_id == m.model_id)
                )
                priority = 0 if is_preferred else (m.is_default and 2 or (5 if prov.is_local else 20))
                candidates.append(
                    RouteCandidate(
                        provider_id=str(prov.id),
                        model_id=m.model_id,
                        priority=priority,
                        is_local=prov.is_local,
                    )
                )

    if not candidates:
        raise ProviderNotConfiguredError(
            "No AI model providers found. Local Ollama or a cloud provider must be configured."
        )

    return router, candidates, mode


# ---------------------------------------------------------------------------
# Project Context Assembly
# ---------------------------------------------------------------------------


def get_project_context(
    user,
    project_id: str | None,
    selected_file_paths: list[str] | None = None,
    include_context: bool = True,
    cloud_consent: bool = False,
    is_cloud_target: bool = False,
) -> tuple[BuiltContext, Project | None]:
    """Retrieve verified project details and assemble safe bounded context."""
    if not project_id:
        empty_ctx = ProjectContextEngine().assemble_context(
            ProjectContextInput(
                project_id="",
                name="",
                include_context=False,
            )
        )
        return empty_ctx, None

    project = get_object_or_404(
        Project.objects.select_related("configuration"),
        id=project_id,
    )
    if project.owner_id != user.id:
        raise PermissionDenied("You do not have access to this private project.")

    config = getattr(project, "configuration", None)
    selected_files: list[SelectedFileContext] = []

    if selected_file_paths:
        file_qs = ProjectFile.objects.filter(project=project, path__in=selected_file_paths)
        for f in file_qs:
            selected_files.append(
                SelectedFileContext(
                    path=f.path,
                    content=f.content,
                    language=f.language,
                )
            )

    ctx_input = ProjectContextInput(
        project_id=str(project.id),
        name=project.name,
        description=project.description,
        project_type=project.project_type,
        workspace_mode=project.workspace_mode,
        preferred_frontend=config.preferred_frontend if config else "",
        preferred_backend=config.preferred_backend if config else "",
        database_engine=config.database_engine if config else "",
        selected_files=selected_files,
        include_context=include_context,
        cloud_consent_granted=cloud_consent,
        is_cloud_target=is_cloud_target,
    )

    built = ProjectContextEngine().assemble_context(ctx_input)
    return built, project


# ---------------------------------------------------------------------------
# Conversation Lifecycle
# ---------------------------------------------------------------------------


def create_conversation(
    user,
    project_id: str | None = None,
    title: str = "Workspace Session",
    execution_mode: str = "local_only",
) -> Conversation:
    project = None
    if project_id:
        project = get_object_or_404(Project, id=project_id, owner=user)

    conv = Conversation.objects.create(
        owner=user,
        project=project,
        title=title[:200],
        execution_mode=execution_mode,
    )
    log_audit_event(
        action="conversation.create",
        resource_type="Conversation",
        resource_id=str(conv.id),
        actor=user,
    )
    return conv


def list_conversations(user, project_id: str | None = None):
    qs = Conversation.objects.filter(owner=user).select_related("project")
    if project_id:
        qs = qs.filter(project_id=project_id)
    return qs


def get_conversation_or_404(user, conversation_id: str) -> Conversation:
    return get_object_or_404(
        Conversation.objects.select_related("project").prefetch_related("messages"),
        id=conversation_id,
        owner=user,
    )


def rename_conversation(user, conversation_id: str, new_title: str) -> Conversation:
    conv = get_conversation_or_404(user, conversation_id)
    conv.title = new_title[:200]
    conv.save(update_fields=["title", "updated_at"])
    return conv


def delete_conversation(user, conversation_id: str) -> None:
    conv = get_conversation_or_404(user, conversation_id)
    conv_id = str(conv.id)
    conv.delete()
    log_audit_event(
        action="conversation.delete",
        resource_type="Conversation",
        resource_id=conv_id,
        actor=user,
    )


# ---------------------------------------------------------------------------
# Real Chat Inference (Streaming & Non-Streaming)
# ---------------------------------------------------------------------------


def execute_chat_message(
    user,
    conversation_id: str,
    user_text: str,
    preferred_provider_id: str | None = None,
    preferred_model_id: str | None = None,
    project_id: str | None = None,
    include_project_context: bool = True,
    selected_file_paths: list[str] | None = None,
    cloud_consent: bool = False,
) -> tuple[ConversationMessage, GenerationResponse]:
    """Execute synchronous non-streaming chat with persistent history and project context."""
    conv = get_conversation_or_404(user, conversation_id)
    effective_project_id = str(conv.project_id) if conv.project_id else project_id

    # 1. Save user message
    ConversationMessage.objects.create(
        conversation=conv,
        role=ConversationMessage.Role.USER,
        content=user_text,
    )

    # 2. Assemble context
    built_ctx, project = get_project_context(
        user,
        effective_project_id,
        selected_file_paths=selected_file_paths,
        include_context=include_project_context,
        cloud_consent=cloud_consent,
    )

    # 3. Retrieve conversation history
    past_messages = conv.messages.order_by("created_at")[:20]
    chat_messages: list[ChatMessage] = []
    if built_ctx.system_prompt_addition:
        chat_messages.append(
            ChatMessage(
                role="system",
                content=(
                    "You are DevForge AI, an expert software development assistant. "
                    + built_ctx.system_prompt_addition
                ),
            )
        )
    for m in past_messages:
        chat_messages.append(ChatMessage(role=m.role, content=m.content))

    # 4. Route and generate
    router, candidates, mode = build_user_model_router(
        user,
        preferred_provider_id=preferred_provider_id,
        preferred_model_id=preferred_model_id,
        project=project,
    )

    req = GenerationRequest(
        model_id=preferred_model_id or "",
        messages=chat_messages,
        temperature=0.2,
        contains_private_code=built_ctx.contains_private_code,
        cloud_consent_granted=cloud_consent,
    )

    response = router.route_and_generate(req, candidates, mode=mode)

    # 5. Save assistant message
    asst_msg = ConversationMessage.objects.create(
        conversation=conv,
        role=ConversationMessage.Role.ASSISTANT,
        content=response.content,
        model_used=response.model_id,
        metadata={"sources": built_ctx.context_sources, "latency_ms": response.latency_ms},
    )

    conv.model_used = response.model_id
    conv.provider_used = response.provider_id
    conv.save(update_fields=["model_used", "provider_used", "updated_at"])

    return asst_msg, response


def stream_chat_message(
    user,
    conversation_id: str,
    user_text: str,
    preferred_provider_id: str | None = None,
    preferred_model_id: str | None = None,
    project_id: str | None = None,
    include_project_context: bool = True,
    selected_file_paths: list[str] | None = None,
    cloud_consent: bool = False,
) -> Iterator[str]:
    """Yield Server-Sent Events (SSE) chunks formatted as `data: {...}\\n\\n`."""
    conv = get_conversation_or_404(user, conversation_id)
    effective_project_id = str(conv.project_id) if conv.project_id else project_id

    # 1. Record User Message
    user_msg = ConversationMessage.objects.create(
        conversation=conv,
        role=ConversationMessage.Role.USER,
        content=user_text,
    )

    # Yield initial ack
    yield f"data: {json.dumps({'type': 'user_ack', 'user_message_id': str(user_msg.id)})}\n\n"

    # 2. Assemble context
    try:
        built_ctx, project = get_project_context(
            user,
            effective_project_id,
            selected_file_paths=selected_file_paths,
            include_context=include_project_context,
            cloud_consent=cloud_consent,
        )
    except Exception as exc:
        yield f"data: {json.dumps({'type': 'error', 'error': str(exc)})}\n\n"
        return

    # 3. Assemble history
    past_messages = conv.messages.order_by("created_at")[:20]
    chat_messages: list[ChatMessage] = []
    if built_ctx.system_prompt_addition:
        chat_messages.append(
            ChatMessage(
                role="system",
                content=(
                    "You are DevForge AI, an expert software development assistant. "
                    + built_ctx.system_prompt_addition
                ),
            )
        )
    for m in past_messages:
        chat_messages.append(ChatMessage(role=m.role, content=m.content))

    # 4. Route and stream
    try:
        router, candidates, mode = build_user_model_router(
            user,
            preferred_provider_id=preferred_provider_id,
            preferred_model_id=preferred_model_id,
            project=project,
        )
    except Exception as exc:
        yield f"data: {json.dumps({'type': 'error', 'error': str(exc)})}\n\n"
        return

    req = GenerationRequest(
        model_id=preferred_model_id or "",
        messages=chat_messages,
        temperature=0.2,
        contains_private_code=built_ctx.contains_private_code,
        cloud_consent_granted=cloud_consent,
        stream=True,
    )

    accumulated_content = []
    active_model = preferred_model_id or ""
    active_provider = preferred_provider_id or ""

    for chunk in router.route_and_stream(req, candidates, mode=mode):
        if chunk.error:
            yield f"data: {json.dumps({'type': 'error', 'error': chunk.error})}\n\n"
            return

        if chunk.model_id:
            active_model = chunk.model_id
        if chunk.provider_id:
            active_provider = chunk.provider_id

        if chunk.delta:
            accumulated_content.append(chunk.delta)
            yield f"data: {json.dumps({'type': 'token', 'delta': chunk.delta})}\n\n"

        if chunk.done:
            full_text = "".join(accumulated_content)
            asst_msg = ConversationMessage.objects.create(
                conversation=conv,
                role=ConversationMessage.Role.ASSISTANT,
                content=full_text,
                model_used=active_model,
                metadata={"sources": built_ctx.context_sources},
            )
            conv.model_used = active_model
            conv.provider_used = active_provider
            conv.save(update_fields=["model_used", "provider_used", "updated_at"])

            yield f"data: {json.dumps({'type': 'done', 'message_id': str(asst_msg.id), 'model_used': active_model})}\n\n"
            return


# ---------------------------------------------------------------------------
# Real AI Intelligence Engines
# ---------------------------------------------------------------------------


def analyze_requirements(
    user,
    idea: str,
    project_id: str | None = None,
    preferred_provider_id: str | None = None,
    preferred_model_id: str | None = None,
    include_project_context: bool = True,
    cloud_consent: bool = False,
) -> dict[str, Any]:
    """Run real AI requirements analysis and return structured 17-field JSON."""
    built_ctx, project = get_project_context(
        user,
        project_id,
        include_context=include_project_context,
        cloud_consent=cloud_consent,
    )
    router, candidates, mode = build_user_model_router(
        user,
        preferred_provider_id=preferred_provider_id,
        preferred_model_id=preferred_model_id,
        project=project,
    )

    analyzer = RequirementsAnalyzer(router)
    doc = analyzer.analyze(
        idea,
        candidates,
        context_prompt=built_ctx.system_prompt_addition,
    )

    log_audit_event(
        action="ai.requirements_analysis",
        resource_type="Project" if project else "User",
        resource_id=str(project.id) if project else str(user.id),
        actor=user,
        details={"project_title": doc.project_title},
    )

    return doc.model_dump()


def generate_architecture(
    user,
    requirements: dict[str, Any],
    project_id: str | None = None,
    preferred_provider_id: str | None = None,
    preferred_model_id: str | None = None,
    include_project_context: bool = True,
    cloud_consent: bool = False,
) -> dict[str, Any]:
    """Run real AI architecture generation and return structured design blueprint."""
    built_ctx, project = get_project_context(
        user,
        project_id,
        include_context=include_project_context,
        cloud_consent=cloud_consent,
    )
    router, candidates, mode = build_user_model_router(
        user,
        preferred_provider_id=preferred_provider_id,
        preferred_model_id=preferred_model_id,
        project=project,
    )

    generator = ArchitectureGenerator(router)
    doc = generator.generate(
        requirements,
        candidates,
        context_prompt=built_ctx.system_prompt_addition,
    )

    log_audit_event(
        action="ai.architecture_generation",
        resource_type="Project" if project else "User",
        resource_id=str(project.id) if project else str(user.id),
        actor=user,
    )

    return doc.model_dump()


def generate_development_plan(
    user,
    requirements_or_architecture: dict[str, Any],
    project_id: str | None = None,
    preferred_provider_id: str | None = None,
    preferred_model_id: str | None = None,
    save_as_tasks: bool = True,
    include_project_context: bool = True,
    cloud_consent: bool = False,
) -> dict[str, Any]:
    """Run real AI development planning and optionally persist tasks."""
    built_ctx, project = get_project_context(
        user,
        project_id,
        include_context=include_project_context,
        cloud_consent=cloud_consent,
    )
    router, candidates, mode = build_user_model_router(
        user,
        preferred_provider_id=preferred_provider_id,
        preferred_model_id=preferred_model_id,
        project=project,
    )

    planner = DevelopmentPlanner(router)
    doc = planner.plan(
        requirements_or_architecture,
        candidates,
        context_prompt=built_ctx.system_prompt_addition,
    )

    created_tasks_count = 0
    if save_as_tasks and project:
        sync_registered_agents()
        planner_agent = Agent.objects.filter(agent_key="agent.planner").first()
        if not planner_agent:
            planner_agent = Agent.objects.first()

        for t in doc.tasks:
            AgentTask.objects.create(
                project=project,
                agent=planner_agent,
                assigned_by=user,
                title=f"[{t.task_id}] {t.task_title}",
                instructions=t.description,
                status=AgentTask.Status.QUEUED,
                input_context={
                    "dependencies": t.dependencies,
                    "priority": t.priority,
                    "complexity": t.complexity,
                    "expected_output": t.expected_output,
                },
                metadata={
                    "acceptance_criteria": t.acceptance_criteria,
                    "verification_steps": t.verification_steps,
                },
            )
            created_tasks_count += 1

    log_audit_event(
        action="ai.development_planning",
        resource_type="Project" if project else "User",
        resource_id=str(project.id) if project else str(user.id),
        actor=user,
        details={"tasks_count": len(doc.tasks), "saved_as_agent_tasks": created_tasks_count},
    )

    result = doc.model_dump()
    result["saved_as_agent_tasks_count"] = created_tasks_count
    return result


def assign_agent_task(
    *,
    user,
    project,
    agent: Agent,
    title: str,
    instructions: str,
    input_context: dict | None = None,
) -> AgentTask:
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
