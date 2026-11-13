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
from ai_engine.orchestration import (
    ORCHESTRATION_STEPS,
    ConsolidatedWorkflowResult,
    MultiAgentOrchestrationEngine,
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
    OrchestrationWorkflow,
    UsageLog,
    WorkflowAgentExecution,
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
    explicit_mode: AIExecutionMode | str | None = None,
    cloud_consent: bool = False,
) -> tuple[ModelRouter, list[RouteCandidate], AIExecutionMode]:
    """Build ModelRouter and RouteCandidates for user's configured providers."""
    ensure_default_ollama_provider(user)
    providers_qs = AIProvider.objects.filter(owner=user, is_active=True).prefetch_related("models")

    def _recorder(prov_id: str, mod_id: str, result: GenerationResponse | StreamChunk):
        record_usage_log(user, prov_id, mod_id, result, project=project)

    router = ModelRouter(usage_recorder=_recorder)
    candidates: list[RouteCandidate] = []

    # Determine execution mode: prioritize explicit_mode, then UserProfile
    if explicit_mode:
        mode_val = explicit_mode.value if isinstance(explicit_mode, AIExecutionMode) else str(explicit_mode).lower()
        try:
            mode = AIExecutionMode(mode_val)
        except ValueError:
            mode = AIExecutionMode.LOCAL_ONLY
    else:
        profile = getattr(user, "profile", None)
        mode_str = getattr(profile, "ai_execution_mode", "local_only")
        try:
            mode = AIExecutionMode(mode_str)
        except ValueError:
            mode = AIExecutionMode.LOCAL_ONLY

    default_model = getattr(settings, "OLLAMA_DEFAULT_MODEL", "qwen2.5-coder:1.5b")

    for prov in providers_qs:
        # Strict privacy invariant: Never register or route to cloud in LOCAL_ONLY mode
        if mode == AIExecutionMode.LOCAL_ONLY and not prov.is_local:
            continue
        # In CLOUD_ONLY mode, omit local providers
        if mode == AIExecutionMode.CLOUD_ONLY and prov.is_local:
            continue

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
        if mode == AIExecutionMode.LOCAL_ONLY:
            raise ProviderNotConfiguredError(
                "Execution mode is LOCAL_ONLY, but no local Ollama provider is available or configured."
            )
        elif mode == AIExecutionMode.CLOUD_ONLY:
            raise ProviderNotConfiguredError(
                "Execution mode is CLOUD_ONLY, but no cloud model provider is configured."
            )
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


# ---------------------------------------------------------------------------
# Phase 3 & 3.1 Multi-Agent Workflow Orchestration
# ---------------------------------------------------------------------------


class WorkflowLockedError(Exception):
    """Raised when an orchestration workflow is currently locked by an active execution."""

    pass


def acquire_workflow_lock(workflow_id: str, timeout_seconds: int = 3600) -> str:
    """Atomically acquire execution lock for workflow using select_for_update."""
    with transaction.atomic():
        wf = OrchestrationWorkflow.objects.select_for_update().filter(id=workflow_id).first()
        if not wf:
            raise ValidationError("Workflow not found.")
        now = timezone.now()
        # Check active lock
        if wf.is_locked and wf.locked_at:
            elapsed = (now - wf.locked_at).total_seconds()
            if elapsed < timeout_seconds and wf.status == OrchestrationWorkflow.Status.RUNNING:
                raise WorkflowLockedError("Workflow is currently running in another process.")

        import uuid

        token = uuid.uuid4().hex
        wf.is_locked = True
        wf.locked_at = now
        wf.lock_token = token
        wf.status = OrchestrationWorkflow.Status.RUNNING
        wf.save(update_fields=["is_locked", "locked_at", "lock_token", "status", "updated_at"])
        return token


def release_workflow_lock(workflow_id: str, lock_token: str | None = None) -> bool:
    """Release workflow execution lock."""
    with transaction.atomic():
        wf = OrchestrationWorkflow.objects.select_for_update().filter(id=workflow_id).first()
        if not wf:
            return False
        if lock_token and wf.lock_token and wf.lock_token != lock_token:
            return False
        wf.is_locked = False
        wf.lock_token = ""
        wf.locked_at = None
        wf.save(update_fields=["is_locked", "lock_token", "locked_at", "updated_at"])
        return True


def create_orchestration_workflow(
    *,
    user,
    project_idea: str,
    title: str = "Multi-Agent Orchestration",
    project_id: str | None = None,
    execution_mode: str = "local_only",
    model_id: str | None = None,
    cloud_consent: bool = False,
) -> OrchestrationWorkflow:
    """Create a new orchestration workflow and pre-allocate the 10 specialist agent steps."""
    project = None
    if project_id:
        project = get_object_or_404(Project, id=project_id, owner=user)

    sync_registered_agents()
    agent_map = {agent.agent_key: agent for agent in Agent.objects.filter(is_active=True)}
    default_model = getattr(settings, "OLLAMA_DEFAULT_MODEL", "qwen2.5-coder:1.5b")

    workflow = OrchestrationWorkflow.objects.create(
        owner=user,
        project=project,
        title=title.strip() or "Multi-Agent Orchestration",
        project_idea=project_idea.strip(),
        status=OrchestrationWorkflow.Status.PENDING,
        execution_mode=execution_mode.lower(),
        model_id=model_id or default_model,
        cloud_consent=cloud_consent,
        total_steps=len(ORCHESTRATION_STEPS),
    )

    for step in ORCHESTRATION_STEPS:
        agent_obj = agent_map.get(step["agent_key"])
        if not agent_obj:
            agent_obj = Agent.objects.filter(role=step["agent_role"]).first()
        if not agent_obj:
            agent_obj = Agent.objects.first()

        WorkflowAgentExecution.objects.create(
            workflow=workflow,
            agent=agent_obj,
            step_number=step["step_number"],
            agent_role=step["agent_role"],
            status=WorkflowAgentExecution.Status.PENDING,
            input_summary=step["title"],
        )

    log_audit_event(
        action="ai.multi_agent_workflow_created",
        resource_type="OrchestrationWorkflow",
        resource_id=str(workflow.id),
        actor=user,
        details={
            "project_id": str(project.id) if project else None,
            "title": workflow.title,
            "execution_mode": workflow.execution_mode,
            "model_id": workflow.model_id,
        },
    )
    return workflow


def get_workflow_or_404(user, workflow_id: str) -> OrchestrationWorkflow:
    """Retrieve an orchestration workflow with strict user ownership isolation."""
    workflow = get_object_or_404(OrchestrationWorkflow, id=workflow_id)
    if workflow.owner != user:
        raise PermissionDenied("You do not have permission to access this workflow.")
    return workflow


def list_orchestration_workflows(user, project_id: str | None = None):
    qs = OrchestrationWorkflow.objects.filter(owner=user).prefetch_related("agent_executions")
    if project_id:
        qs = qs.filter(project_id=project_id)
    return qs


def cancel_orchestration_workflow(user, workflow_id: str) -> OrchestrationWorkflow:
    workflow = get_workflow_or_404(user, workflow_id)
    if workflow.status in (OrchestrationWorkflow.Status.COMPLETED, OrchestrationWorkflow.Status.FAILED):
        return workflow

    workflow.status = OrchestrationWorkflow.Status.CANCELLED
    workflow.is_locked = False
    workflow.lock_token = ""
    workflow.locked_at = None
    workflow.save(update_fields=["status", "is_locked", "lock_token", "locked_at", "updated_at"])

    # Mark remaining pending/running executions as skipped
    workflow.agent_executions.filter(
        status__in=[WorkflowAgentExecution.Status.PENDING, WorkflowAgentExecution.Status.RUNNING]
    ).update(status=WorkflowAgentExecution.Status.SKIPPED)

    log_audit_event(
        action="ai.multi_agent_workflow_cancelled",
        resource_type="OrchestrationWorkflow",
        resource_id=str(workflow.id),
        actor=user,
        details={"workflow_id": str(workflow.id)},
    )
    return workflow


def stream_orchestration_workflow(user, workflow_id: str) -> Iterator[str]:
    """Execute the multi-agent orchestration workflow sequentially and stream SSE events."""
    workflow = get_workflow_or_404(user, workflow_id)

    if workflow.status in (OrchestrationWorkflow.Status.COMPLETED, OrchestrationWorkflow.Status.CANCELLED):
        yield f"data: {json.dumps({'type': 'already_finished', 'status': workflow.status, 'consolidated_result': workflow.consolidated_result})}\n\n"
        return

    # Check Cloud Consent invariant
    exec_mode_str = (workflow.execution_mode or "local_only").lower()
    if exec_mode_str == "cloud_only" and not workflow.cloud_consent:
        workflow.status = OrchestrationWorkflow.Status.FAILED
        workflow.error_message = (
            "Cloud consent is required for CLOUD_ONLY execution mode. "
            "Please grant cloud consent or switch to LOCAL_ONLY."
        )
        workflow.save(update_fields=["status", "error_message", "updated_at"])
        yield f"data: {json.dumps({'type': 'workflow_failed', 'workflow_id': str(workflow.id), 'error': workflow.error_message})}\n\n"
        return

    # Atomic lock acquisition
    try:
        lock_token = acquire_workflow_lock(str(workflow.id))
    except WorkflowLockedError as exc:
        yield f"data: {json.dumps({'type': 'workflow_locked', 'workflow_id': str(workflow.id), 'error': str(exc)})}\n\n"
        return

    try:
        router, candidates, exec_mode = build_user_model_router(
            user=user,
            preferred_provider_id=None,
            preferred_model_id=workflow.model_id,
            project=workflow.project,
            explicit_mode=workflow.execution_mode,
            cloud_consent=workflow.cloud_consent,
        )

        engine = MultiAgentOrchestrationEngine(
            router=router,
            candidates=candidates,
            execution_mode=exec_mode,
            preferred_model_id=workflow.model_id or getattr(settings, "OLLAMA_DEFAULT_MODEL", "qwen2.5-coder:1.5b"),
            cloud_code_consent=workflow.cloud_consent,
            max_context_chars=3500,
        )

        workflow.started_at = timezone.now()
        workflow.save(update_fields=["started_at", "updated_at"])

        active_model_str = (
            engine.preferred_model_id
            if isinstance(getattr(engine, "preferred_model_id", None), str)
            else str(workflow.model_id or "qwen2.5-coder:1.5b")
        )

        yield f"data: {json.dumps({'type': 'workflow_start', 'workflow_id': str(workflow.id), 'title': workflow.title, 'total_steps': workflow.total_steps, 'execution_mode': str(exec_mode.value), 'model_id': active_model_str})}\n\n"

        step_outputs: dict[str, Any] = {}

        for existing_exec in workflow.agent_executions.filter(status=WorkflowAgentExecution.Status.COMPLETED):
            step_outputs[existing_exec.agent_role] = existing_exec.output_data

        def is_cancelled() -> bool:
            wf = OrchestrationWorkflow.objects.filter(id=workflow.id).only("status").first()
            return bool(wf and wf.status == OrchestrationWorkflow.Status.CANCELLED)

        for step_idx in range(1, workflow.total_steps + 1):
            if is_cancelled():
                workflow.status = OrchestrationWorkflow.Status.CANCELLED
                workflow.save(update_fields=["status", "updated_at"])
                yield f"data: {json.dumps({'type': 'workflow_cancelled', 'workflow_id': str(workflow.id)})}\n\n"
                return

            step_meta = ORCHESTRATION_STEPS[step_idx - 1]
            role = step_meta["agent_role"]
            title = step_meta["title"]
            step_record = workflow.agent_executions.filter(step_number=step_idx).first()

            if step_record and step_record.status == WorkflowAgentExecution.Status.COMPLETED and step_record.output_data:
                yield f"data: {json.dumps({'type': 'step_skipped_already_completed', 'step_number': step_idx, 'role': role, 'title': title, 'output_data': step_record.output_data})}\n\n"
                continue

            if step_record:
                step_record.status = WorkflowAgentExecution.Status.RUNNING
                step_record.started_at = timezone.now()
                step_record.save(update_fields=["status", "started_at"])

            workflow.current_step = step_idx
            workflow.save(update_fields=["current_step", "updated_at"])

            agent_name = step_record.agent.name if step_record else role.replace("_", " ").title()
            yield f"data: {json.dumps({'type': 'step_start', 'step_number': step_idx, 'role': role, 'title': title, 'agent_name': agent_name})}\n\n"

            step_res = engine.execute_agent_step(
                step_number=step_idx,
                project_idea=workflow.project_idea,
                upstream_outputs=step_outputs,
                is_cancelled=is_cancelled,
            )

            if step_res.get("status") == "completed":
                step_outputs[role] = step_res["output_data"]
                if step_record:
                    step_record.status = WorkflowAgentExecution.Status.COMPLETED
                    step_record.output_data = step_res["output_data"]
                    step_record.raw_output = step_res.get("raw_output", "")
                    step_record.duration_seconds = step_res.get("duration_seconds", 0.0)
                    step_record.retry_count = step_res.get("retry_count", 0)
                    step_record.completed_at = timezone.now()
                    step_record.save()

                yield f"data: {json.dumps({'type': 'step_complete', 'step_number': step_idx, 'role': role, 'title': title, 'duration_seconds': step_res.get('duration_seconds', 0.0), 'output_data': step_res['output_data']})}\n\n"
            else:
                err = step_res.get("error_details", "Agent step execution failed")
                if step_record:
                    step_record.status = WorkflowAgentExecution.Status.FAILED
                    step_record.error_details = err
                    step_record.completed_at = timezone.now()
                    step_record.save()

                # Mark all subsequent steps as SKIPPED
                workflow.agent_executions.filter(
                    step_number__gt=step_idx,
                    status=WorkflowAgentExecution.Status.PENDING,
                ).update(status=WorkflowAgentExecution.Status.SKIPPED)

                workflow.status = OrchestrationWorkflow.Status.FAILED
                workflow.error_message = f"Step {step_idx} ({role}) failed: {err}"
                workflow.save(update_fields=["status", "error_message", "updated_at"])

                yield f"data: {json.dumps({'type': 'step_failed', 'step_number': step_idx, 'role': role, 'error': err})}\n\n"
                yield f"data: {json.dumps({'type': 'workflow_failed', 'workflow_id': str(workflow.id), 'error': err})}\n\n"
                return

        # Consolidate all 10 outputs into final development plan
        consolidated = engine.consolidate_results(
            workflow_id=str(workflow.id),
            project_idea=workflow.project_idea,
            step_outputs=step_outputs,
        )

        workflow.status = OrchestrationWorkflow.Status.COMPLETED
        workflow.completed_at = timezone.now()
        workflow.consolidated_result = consolidated.model_dump()
        workflow.save(update_fields=["status", "completed_at", "consolidated_result", "updated_at"])

        log_audit_event(
            action="ai.multi_agent_orchestration_complete",
            resource_type="OrchestrationWorkflow",
            resource_id=str(workflow.id),
            actor=user,
            details={
                "title": workflow.title,
                "total_steps": workflow.total_steps,
                "tasks_count": len(consolidated.ordered_development_tasks),
            },
        )

        yield f"data: {json.dumps({'type': 'workflow_complete', 'workflow_id': str(workflow.id), 'status': 'completed', 'consolidated_result': workflow.consolidated_result})}\n\n"

    except InterruptedError:
        workflow.status = OrchestrationWorkflow.Status.CANCELLED
        workflow.save(update_fields=["status", "updated_at"])
        yield f"data: {json.dumps({'type': 'workflow_cancelled', 'workflow_id': str(workflow.id)})}\n\n"
    except Exception as exc:
        workflow.status = OrchestrationWorkflow.Status.FAILED
        workflow.error_message = str(exc)
        workflow.save(update_fields=["status", "error_message", "updated_at"])
        yield f"data: {json.dumps({'type': 'workflow_failed', 'workflow_id': str(workflow.id), 'error': str(exc)})}\n\n"
    finally:
        release_workflow_lock(str(workflow.id), lock_token)


def save_workflow_tasks_to_project(*, user, workflow_id: str, project_id: str) -> list[AgentTask]:
    """Persist generated development tasks from workflow consolidation to project AgentTasks idempotently."""
    workflow = get_workflow_or_404(user, workflow_id)
    project = get_object_or_404(Project, id=project_id, owner=user)

    consolidated = workflow.consolidated_result or {}
    tasks_data = consolidated.get("ordered_development_tasks", [])
    if not tasks_data:
        raise ValidationError("Workflow has not generated development tasks yet.")

    sync_registered_agents()
    planner_agent = Agent.objects.filter(agent_key="agent.planner").first() or Agent.objects.first()
    database_agent = Agent.objects.filter(agent_key="agent.database").first() or planner_agent
    backend_agent = Agent.objects.filter(agent_key="agent.backend_dev").first() or planner_agent
    frontend_agent = Agent.objects.filter(agent_key="agent.frontend_dev").first() or planner_agent
    tester_agent = Agent.objects.filter(agent_key="agent.tester").first() or planner_agent
    devops_agent = Agent.objects.filter(agent_key="agent.devops").first() or planner_agent

    persisted_tasks: list[AgentTask] = []
    with transaction.atomic():
        for item in tasks_data:
            task_title_raw = item.get("task_title", "Engineering Task")
            task_id_tag = item.get("task_id", "TASK")
            full_title = f"[{task_id_tag}] {task_title_raw}"
            desc = item.get("description", "")

            # Map to most relevant agent
            lower_title = (task_title_raw + " " + desc).lower()
            if "database" in lower_title or "model" in lower_title or "migration" in lower_title or "entity" in lower_title:
                assigned_agent = database_agent
            elif "frontend" in lower_title or "ui" in lower_title or "component" in lower_title or "view" in lower_title:
                assigned_agent = frontend_agent
            elif "test" in lower_title or "qa" in lower_title or "acceptance" in lower_title:
                assigned_agent = tester_agent
            elif "docker" in lower_title or "devops" in lower_title or "ci/cd" in lower_title or "container" in lower_title:
                assigned_agent = devops_agent
            elif "backend" in lower_title or "api" in lower_title or "endpoint" in lower_title or "service" in lower_title:
                assigned_agent = backend_agent
            else:
                assigned_agent = planner_agent

            input_ctx = {
                "workflow_id": str(workflow.id),
                "task_id": task_id_tag,
                "priority": item.get("priority", "medium"),
                "complexity": item.get("complexity", "medium"),
                "dependencies": item.get("dependencies", []),
                "expected_output": item.get("expected_output", ""),
            }
            output_sum = f"Expected: {item.get('expected_output', '')}"
            meta = {
                "acceptance_criteria": item.get("acceptance_criteria", []),
                "verification_steps": item.get("verification_steps", []),
                "origin": "multi_agent_orchestration",
                "workflow_id": str(workflow.id),
            }

            # Idempotency check: update if already exists with same project, title, and workflow_id
            existing = AgentTask.objects.filter(
                project=project,
                title=full_title,
                metadata__workflow_id=str(workflow.id),
            ).first()

            if existing:
                existing.instructions = desc
                existing.input_context = input_ctx
                existing.output_summary = output_sum
                existing.metadata = meta
                existing.agent = assigned_agent
                existing.save()
                persisted_tasks.append(existing)
            else:
                task = AgentTask.objects.create(
                    project=project,
                    agent=assigned_agent,
                    assigned_by=user,
                    title=full_title,
                    instructions=desc,
                    status=AgentTask.Status.QUEUED,
                    input_context=input_ctx,
                    output_summary=output_sum,
                    metadata=meta,
                )
                persisted_tasks.append(task)

    log_audit_event(
        action="ai.workflow_tasks_saved",
        resource_type="Project",
        resource_id=str(project.id),
        actor=user,
        details={"workflow_id": str(workflow.id), "tasks_saved": len(persisted_tasks)},
    )
    return persisted_tasks

