"""Comprehensive Phase 2 AI Brain & Intelligence Engine Test Suite.

Includes unit tests for Ollama, Model Router, Execution Modes, Conversations,
Project Context Engine, Intelligence Engines, and Live Ollama Integration.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_engine.context.context_engine import (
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
    extract_json_object,
)
from ai_engine.providers.base import (
    AIExecutionMode,
    ChatMessage,
    CloudConsentRequiredError,
    GenerationRequest,
    GenerationResponse,
    ProviderConfig,
    ProviderNotConfiguredError,
    ProviderType,
    StreamChunk,
)
from ai_engine.providers.cloud_provider import CloudLLMProvider
from ai_engine.providers.ollama_provider import OllamaProvider
from ai_engine.router.model_router import ModelRouter, RouteCandidate
from apps.ai_hub.models import AgentTask, Conversation, ConversationMessage
from apps.projects.models import Project


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def register_user(api_client: APIClient):
    def _create(username: str, email: str, password: str = "Str0ngPass!23"):
        resp = api_client.post(
            reverse("auth-register"),
            {"username": username, "email": email, "password": password, "display_name": username},
            format="json",
        )
        assert resp.status_code == status.HTTP_201_CREATED
        return resp.data["data"]

    return _create


# ===========================================================================
# 1. Ollama Provider Unit Tests (Mocked)
# ===========================================================================


def test_ollama_provider_health_check_success():
    config = ProviderConfig(
        provider_id="ollama-test",
        name="Ollama Test",
        provider_type=ProviderType.OLLAMA,
        base_url="http://localhost:11434",
    )
    provider = OllamaProvider(config)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "models": [{"name": "qwen2.5-coder:1.5b", "size": 986062089, "details": {"parameter_size": "1.5B"}}]
    }

    with patch.object(httpx.Client, "get", return_value=mock_resp):
        res = provider.health_check()
        assert res.healthy is True
        assert res.status == "online"
        assert res.models_detected == 1


def test_ollama_provider_health_check_unreachable():
    config = ProviderConfig(
        provider_id="ollama-test",
        name="Ollama Test",
        provider_type=ProviderType.OLLAMA,
        base_url="http://localhost:11434",
    )
    provider = OllamaProvider(config)

    with patch.object(httpx.Client, "get", side_effect=httpx.ConnectError("Connection refused")):
        res = provider.health_check()
        assert res.healthy is False
        assert res.status == "unreachable"
        assert "not running" in res.detail


def test_ollama_provider_generate_streaming_mock():
    config = ProviderConfig(
        provider_id="ollama-test",
        name="Ollama Test",
        provider_type=ProviderType.OLLAMA,
        base_url="http://localhost:11434",
    )
    provider = OllamaProvider(config)

    req = GenerationRequest(
        model_id="qwen2.5-coder:1.5b",
        messages=[ChatMessage(role="user", content="hello")],
        stream=True,
    )

    lines = [
        json.dumps({"message": {"content": "Hello"}, "done": False}),
        json.dumps({"message": {"content": " world!"}, "done": False}),
        json.dumps({"message": {"content": ""}, "done": True, "done_reason": "stop", "prompt_eval_count": 10, "eval_count": 5}),
    ]

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.iter_lines.return_value = lines

    with patch.object(httpx.Client, "stream") as mock_stream:
        mock_stream.return_value.__enter__.return_value = mock_resp
        chunks = list(provider.generate_stream(req))
        assert len(chunks) == 3
        assert chunks[0].delta == "Hello"
        assert chunks[1].delta == " world!"
        assert chunks[2].done is True
        assert chunks[2].usage.total_tokens == 15


# ===========================================================================
# 2. Model Router & Execution Modes Tests
# ===========================================================================


def test_router_execution_mode_local_only():
    local_cfg = ProviderConfig(
        provider_id="loc-1", name="Local", provider_type=ProviderType.OLLAMA, is_local=True
    )
    cloud_cfg = ProviderConfig(
        provider_id="cld-1", name="Cloud", provider_type=ProviderType.CLOUD_OPENAI_COMPATIBLE, is_local=False, api_key="sk-test"
    )

    local_prov = OllamaProvider(local_cfg)
    cloud_prov = CloudLLMProvider(cloud_cfg)

    router = ModelRouter()
    router.register_provider(local_prov)
    router.register_provider(cloud_prov)

    # 1. Under LOCAL_ONLY mode, cloud candidates are rejected
    with patch.object(local_prov, "generate", return_value=GenerationResponse(provider_id="loc-1", model_id="qwen", content="local response")):
        res = router.route_and_generate(
            GenerationRequest(model_id="qwen", messages=[ChatMessage(role="user", content="hi")]),
            candidates=[
                RouteCandidate(provider_id="cld-1", model_id="gpt-4o", priority=0, is_local=False),
                RouteCandidate(provider_id="loc-1", model_id="qwen", priority=10, is_local=True),
            ],
            mode=AIExecutionMode.LOCAL_ONLY,
        )
        assert res.provider_id == "loc-1"
        assert res.content == "local response"

    # 2. If no local candidates in LOCAL_ONLY mode, raises ProviderNotConfiguredError
    with pytest.raises(ProviderNotConfiguredError):
        router.route_and_generate(
            GenerationRequest(model_id="gpt", messages=[ChatMessage(role="user", content="hi")]),
            candidates=[RouteCandidate(provider_id="cld-1", model_id="gpt-4o", is_local=False)],
            mode=AIExecutionMode.LOCAL_ONLY,
        )


def test_router_privacy_invariant_no_silent_cloud_fallback():
    cloud_cfg = ProviderConfig(
        provider_id="cld-1",
        name="Cloud",
        provider_type=ProviderType.CLOUD_OPENAI_COMPATIBLE,
        is_local=False,
        api_key="sk-test",
        cloud_code_consent=False,
    )
    cloud_prov = CloudLLMProvider(cloud_cfg)
    router = ModelRouter()
    router.register_provider(cloud_prov)

    # In HYBRID mode, request with private code and NO consent MUST NOT route to cloud
    req = GenerationRequest(
        model_id="gpt",
        messages=[ChatMessage(role="user", content="review private code")],
        contains_private_code=True,
        cloud_consent_granted=False,
    )
    with pytest.raises(Exception):
        router.route_and_generate(
            req,
            candidates=[RouteCandidate(provider_id="cld-1", model_id="gpt", is_local=False)],
            mode=AIExecutionMode.HYBRID,
        )


# ===========================================================================
# 3. Conversation Management & Isolation (Django DB)
# ===========================================================================


@pytest.mark.django_db
def test_conversation_crud_and_ownership_isolation(api_client: APIClient, register_user):
    alice = register_user("alice_conv", "alice_conv@devforge.local")
    bob = register_user("bob_conv", "bob_conv@devforge.local")

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {alice['tokens']['access']}")

    # 1. Alice creates a conversation
    c_resp = api_client.post(
        reverse("ai-conversation-list"),
        {"title": "FinTech Architecture Discussion", "execution_mode": "local_only"},
        format="json",
    )
    assert c_resp.status_code == status.HTTP_201_CREATED
    conv_id = c_resp.data["data"]["id"]
    assert c_resp.data["data"]["title"] == "FinTech Architecture Discussion"

    # 2. Alice lists conversations
    list_resp = api_client.get(reverse("ai-conversation-list"))
    assert len(list_resp.data["data"]) == 1

    # 3. Alice renames conversation
    patch_resp = api_client.patch(
        reverse("ai-conversation-detail", kwargs={"pk": conv_id}),
        {"title": "Renamed Session"},
        format="json",
    )
    assert patch_resp.status_code == status.HTTP_200_OK
    assert patch_resp.data["data"]["title"] == "Renamed Session"

    # 4. Bob cannot access, update, or delete Alice's conversation
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {bob['tokens']['access']}")
    assert api_client.get(reverse("ai-conversation-detail", kwargs={"pk": conv_id})).status_code == status.HTTP_404_NOT_FOUND
    assert (
        api_client.patch(reverse("ai-conversation-detail", kwargs={"pk": conv_id}), {"title": "Hijack"}).status_code
        == status.HTTP_404_NOT_FOUND
    )
    assert api_client.delete(reverse("ai-conversation-detail", kwargs={"pk": conv_id})).status_code == status.HTTP_404_NOT_FOUND

    # 5. Alice deletes her conversation
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {alice['tokens']['access']}")
    del_resp = api_client.delete(reverse("ai-conversation-detail", kwargs={"pk": conv_id}))
    assert del_resp.status_code == status.HTTP_200_OK
    assert not Conversation.objects.filter(id=conv_id).exists()


# ===========================================================================
# 4. Project Context Engine Tests
# ===========================================================================


def test_project_context_engine_bounding_and_privacy():
    engine = ProjectContextEngine(default_char_budget=500)

    # 1. Assembles context and truncates files exceeding budget
    inp = ProjectContextInput(
        project_id="p1",
        name="FinTrack",
        description="Accounting service",
        preferred_frontend="React",
        preferred_backend="Django",
        selected_files=[
            SelectedFileContext(path="app.py", content="x = 1\n" * 200, language="python"),
            SelectedFileContext(path="db.py", content="y = 2\n" * 200, language="python"),
        ],
        include_context=True,
    )
    built = engine.assemble_context(inp)
    assert built.contains_private_code is True
    assert "FinTrack" in built.system_prompt_addition
    assert len(built.context_sources) >= 2
    assert built.context_character_count <= 2500  # Stays bounded!

    # 2. Cloud target without consent raises CloudConsentRequiredError
    inp_cloud = ProjectContextInput(
        project_id="p1",
        name="FinTrack",
        selected_files=[SelectedFileContext(path="secret.py", content="key=123")],
        is_cloud_target=True,
        cloud_consent_granted=False,
    )
    with pytest.raises(CloudConsentRequiredError):
        engine.assemble_context(inp_cloud)


# ===========================================================================
# 5. Intelligence Engines: Requirements, Architecture, Planning Tests
# ===========================================================================


def test_requirements_analyzer_extract_json():
    # Tolerates markdown formatting and JSON parsing
    raw_markdown = """Here is the analyzed requirement specification:
```json
{
  "project_title": "Smart Invoice",
  "project_overview": "Autonomous invoice processing",
  "problem_statement": "Manual invoice data entry is error prone",
  "objectives": ["Automate invoice OCR"],
  "target_users": ["Finance managers"],
  "user_roles": ["Admin", "Auditor"],
  "functional_requirements": ["Upload PDF invoices"],
  "non_functional_requirements": ["Process under 2s"],
  "main_modules": ["Ingestion", "Extraction"],
  "frontend_requirements": ["Invoice dashboard"],
  "backend_requirements": ["REST API"],
  "database_requirements": ["PostgreSQL tables"],
  "authentication_and_authorization": ["JWT"],
  "security_requirements": ["Encrypted storage"],
  "external_integrations": ["Stripe"],
  "constraints": ["Zero cost open source"],
  "assumptions": ["Invoices in English"],
  "open_questions": ["Will receipts be supported?"]
}
```
"""
    parsed = extract_json_object(raw_markdown)
    assert parsed["project_title"] == "Smart Invoice"
    doc = ProjectRequirementsDoc.model_validate(parsed)
    assert len(doc.objectives) == 1
    assert doc.assumptions == ["Invoices in English"]


def test_requirements_analyzer_flow():
    mock_router = MagicMock(spec=ModelRouter)
    mock_resp = GenerationResponse(
        provider_id="loc-1",
        model_id="qwen2.5-coder:1.5b",
        content=json.dumps(
            {
                "project_title": "InvoiceBot",
                "project_overview": "AI Invoice processing",
                "problem_statement": "Manual accounting",
                "objectives": ["Speed up bookkeeping"],
                "target_users": ["CPAs"],
                "user_roles": ["Accountant"],
                "functional_requirements": ["Parse invoices"],
                "non_functional_requirements": ["Fast"],
                "main_modules": ["Parser"],
                "frontend_requirements": ["Upload UI"],
                "backend_requirements": ["Django endpoint"],
                "database_requirements": ["Postgres"],
                "authentication_and_authorization": ["JWT"],
                "security_requirements": ["Sanitize uploads"],
                "external_integrations": [],
                "constraints": ["SQLite or Postgres"],
                "assumptions": ["PDF format"],
                "open_questions": [],
            }
        ),
    )
    mock_router.route_and_generate.return_value = mock_resp

    analyzer = RequirementsAnalyzer(mock_router)
    doc = analyzer.analyze("Build an invoice processor", candidates=[])
    assert doc.project_title == "InvoiceBot"
    assert "Parse invoices" in doc.functional_requirements


def test_development_planner_flow():
    mock_router = MagicMock(spec=ModelRouter)
    mock_resp = GenerationResponse(
        provider_id="loc-1",
        model_id="qwen2.5-coder:1.5b",
        content=json.dumps(
            {
                "plan_title": "InvoiceBot Roadmap",
                "summary": "Step by step tasks",
                "tasks": [
                    {
                        "task_id": "TASK-01",
                        "task_title": "Database Schema Setup",
                        "description": "Create Invoice model",
                        "priority": "high",
                        "complexity": "small",
                        "dependencies": [],
                        "expected_output": "models.py",
                        "acceptance_criteria": ["Migration runs cleanly"],
                        "verification_steps": ["pytest"],
                    },
                    {
                        "task_id": "TASK-02",
                        "task_title": "Upload Endpoint",
                        "description": "Create POST /api/invoices/",
                        "priority": "high",
                        "complexity": "medium",
                        "dependencies": ["TASK-01"],
                        "expected_output": "views.py",
                        "acceptance_criteria": ["Accepts multipart PDF"],
                        "verification_steps": ["curl upload test"],
                    },
                ],
            }
        ),
    )
    mock_router.route_and_generate.return_value = mock_resp

    planner = DevelopmentPlanner(mock_router)
    plan_doc = planner.plan({"project_title": "InvoiceBot"}, candidates=[])
    assert len(plan_doc.tasks) == 2
    assert plan_doc.tasks[1].dependencies == ["TASK-01"]


# ===========================================================================
# 6. Live Ollama Integration Test (Distinguished from Unit Tests)
# ===========================================================================


def is_live_ollama_reachable() -> bool:
    try:
        r = httpx.get("http://localhost:11434/api/tags", timeout=2.0)
        return r.status_code == 200
    except Exception:
        return False


@pytest.mark.skipif(not is_live_ollama_reachable(), reason="Live Ollama is not running on host.")
def test_live_ollama_connectivity_and_generation():
    """Real live integration test contacting Ollama at http://localhost:11434 with qwen2.5-coder:1.5b."""
    config = ProviderConfig(
        provider_id="live-ollama",
        name="Live Ollama",
        provider_type=ProviderType.OLLAMA,
        base_url="http://localhost:11434",
        timeout_seconds=30.0,
    )
    provider = OllamaProvider(config)

    # 1. Real health check
    health = provider.health_check()
    assert health.healthy is True
    assert health.status == "online"

    # 2. Real model discovery
    models = provider.list_models()
    assert any("qwen2.5-coder" in m.model_id for m in models)

    # 3. Real non-streaming generation
    req = GenerationRequest(
        model_id="qwen2.5-coder:1.5b",
        messages=[ChatMessage(role="user", content="def add(a, b): return")],
        temperature=0.1,
        max_tokens=60,
    )
    resp = provider.generate(req)
    assert resp.content.strip() != ""
    assert resp.model_id == "qwen2.5-coder:1.5b"
    assert resp.usage.total_tokens > 0

    # 4. Real streaming generation
    stream_req = GenerationRequest(
        model_id="qwen2.5-coder:1.5b",
        messages=[ChatMessage(role="user", content="Say: OK")],
        temperature=0.1,
        max_tokens=20,
        stream=True,
    )
    chunks = list(provider.generate_stream(stream_req))
    assert len(chunks) >= 1
    assert any(c.done for c in chunks)

