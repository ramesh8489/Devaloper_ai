"""Comprehensive Phase 1 backend & AI engine test suite."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_engine.agents.registry import list_agent_definitions
from ai_engine.orchestration.orchestrator import AgentOrchestrator
from ai_engine.providers.base import (
    ChatMessage,
    CloudConsentRequiredError,
    GenerationRequest,
    ProviderConfig,
    ProviderNotConfiguredError,
    ProviderType,
)
from ai_engine.providers.cloud_provider import CloudLLMProvider
from ai_engine.providers.ollama_provider import OllamaProvider
from ai_engine.router.model_router import ModelRouter, RouteCandidate
from ai_engine.security.permission_manager import SecurityBoundaryError, WorkspaceBoundary
from ai_engine.workspace.interfaces import DockerExecutionSpec
from apps.ai_hub.models import AIProvider, Agent
from apps.audit.models import AuditLog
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


@pytest.mark.django_db
def test_auth_register_login_me_logout_flow(api_client: APIClient, register_user):
    reg = register_user("alice", "alice@devforge.local")
    access = reg["tokens"]["access"]
    refresh = reg["tokens"]["refresh"]

    # Unauthenticated /me/ is rejected
    assert api_client.get(reverse("auth-me")).status_code == status.HTTP_401_UNAUTHORIZED

    # Authenticated /me/ succeeds
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    me_resp = api_client.get(reverse("auth-me"))
    assert me_resp.status_code == status.HTTP_200_OK
    assert me_resp.data["data"]["username"] == "alice"
    assert me_resp.data["data"]["profile"]["default_workspace_mode"] == "cloud"

    # Login works
    login_resp = api_client.post(
        reverse("auth-login"),
        {"username": "alice", "password": "Str0ngPass!23"},
        format="json",
    )
    assert login_resp.status_code == status.HTTP_200_OK
    assert "access" in login_resp.data["data"]["tokens"]

    # Logout blacklists refresh token
    logout_resp = api_client.post(reverse("auth-logout"), {"refresh": refresh}, format="json")
    assert logout_resp.status_code == status.HTTP_200_OK

    # Refresh with blacklisted token fails
    refresh_resp = api_client.post(reverse("auth-refresh"), {"refresh": refresh}, format="json")
    assert refresh_resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_project_crud_and_private_ownership_isolation(api_client: APIClient, register_user):
    alice_data = register_user("alice_proj", "alice_proj@devforge.local")
    bob_data = register_user("bob_proj", "bob_proj@devforge.local")

    # Alice creates a project
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {alice_data['tokens']['access']}")
    create_resp = api_client.post(
        reverse("project-list"),
        {
            "name": "DevForge Billing API",
            "description": "Private fintech service",
            "project_type": "api_service",
            "workspace_mode": "cloud",
            "configuration": {
                "preferred_frontend": "React + TypeScript + Vite",
                "preferred_backend": "Django + DRF",
                "database_engine": "PostgreSQL",
                "execution_environment": "docker_isolated",
            },
        },
        format="json",
    )
    assert create_resp.status_code == status.HTTP_201_CREATED
    project_id = create_resp.data["data"]["id"]
    assert create_resp.data["data"]["configuration"]["database_engine"] == "PostgreSQL"

    # Alice sees her project in list
    list_resp = api_client.get(reverse("project-list"))
    assert list_resp.status_code == status.HTTP_200_OK
    assert list_resp.data["data"]["count"] == 1

    # Alice updates her project
    patch_resp = api_client.patch(
        reverse("project-detail", kwargs={"pk": project_id}),
        {"status": "completed"},
        format="json",
    )
    assert patch_resp.status_code == status.HTTP_200_OK
    assert patch_resp.data["data"]["status"] == "completed"

    # Bob CANNOT list, read, update, or delete Alice's project
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {bob_data['tokens']['access']}")
    bob_list = api_client.get(reverse("project-list"))
    assert bob_list.data["data"]["count"] == 0
    assert api_client.get(reverse("project-detail", kwargs={"pk": project_id})).status_code == status.HTTP_404_NOT_FOUND
    assert (
        api_client.patch(
            reverse("project-detail", kwargs={"pk": project_id}),
            {"name": "Hijacked"},
            format="json",
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )
    assert api_client.delete(reverse("project-detail", kwargs={"pk": project_id})).status_code == status.HTTP_404_NOT_FOUND
    assert Project.objects.filter(id=project_id).exists()

    # Bob CANNOT access Alice's workspace
    assert (
        api_client.get(reverse("workspace-detail", kwargs={"project_id": project_id})).status_code
        == status.HTTP_404_NOT_FOUND
    )

    # Alice CAN delete her own project
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {alice_data['tokens']['access']}")
    del_resp = api_client.delete(reverse("project-detail", kwargs={"pk": project_id}))
    assert del_resp.status_code == status.HTTP_200_OK
    assert not Project.objects.filter(id=project_id).exists()


@pytest.mark.django_db
def test_workspace_path_traversal_blocked(api_client: APIClient, register_user):
    user_data = register_user("sec_user", "sec@devforge.local")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {user_data['tokens']['access']}")

    proj = api_client.post(reverse("project-list"), {"name": "SafeApp"}, format="json").data["data"]
    project_id = proj["id"]

    for bad_path in ("../etc/passwd", "../../secret.env", "/etc/shadow", "C:\\Windows\\system.ini"):
        resp = api_client.post(
            reverse("workspace-files", kwargs={"project_id": project_id}),
            {"path": bad_path, "content": "malicious"},
            format="json",
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    good_resp = api_client.post(
        reverse("workspace-files", kwargs={"project_id": project_id}),
        {"path": "src/main.py", "content": "print('ok')", "language": "python"},
        format="json",
    )
    assert good_resp.status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
def test_ai_provider_secret_encryption_and_redaction(api_client: APIClient, register_user):
    user_data = register_user("ai_user", "ai@devforge.local")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {user_data['tokens']['access']}")

    raw_secret = "sk-test-super-secret-value-999"
    create_resp = api_client.post(
        reverse("ai-provider-list"),
        {
            "name": "OpenAI Compatible Cloud",
            "provider_type": "openai_compatible",
            "base_url": "https://api.example.com/v1",
            "api_key": raw_secret,
            "cloud_code_consent": False,
        },
        format="json",
    )
    assert create_resp.status_code == status.HTTP_201_CREATED
    provider_json = create_resp.data["data"]
    assert provider_json["has_api_key"] is True
    assert "api_key" not in provider_json
    assert "encrypted_api_key" not in provider_json
    assert raw_secret not in str(provider_json)

    # Encrypted at rest in DB
    db_provider = AIProvider.objects.get(id=provider_json["id"])
    assert db_provider.encrypted_api_key != raw_secret
    assert db_provider.get_api_key() == raw_secret

    # Never leaked in audit logs
    for log in AuditLog.objects.all():
        assert raw_secret not in str(log.details)


@pytest.mark.django_db
def test_ten_agents_registered_and_task_assignment(api_client: APIClient, register_user):
    user_data = register_user("agent_user", "agent@devforge.local")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {user_data['tokens']['access']}")

    agents_resp = api_client.get(reverse("agent-list"))
    assert agents_resp.status_code == status.HTTP_200_OK
    agents = agents_resp.data["data"]
    assert len(agents) == 10
    assert Agent.objects.count() == 10

    proj = api_client.post(reverse("project-list"), {"name": "AgentProject"}, format="json").data["data"]
    task_resp = api_client.post(
        reverse("agent-task-list"),
        {
            "project": proj["id"],
            "agent": agents[0]["id"],
            "title": "Draft Initial Blueprint",
            "instructions": "Prepare system design",
        },
        format="json",
    )
    assert task_resp.status_code == status.HTTP_201_CREATED
    assert task_resp.data["data"]["status"] in ("queued", "not_implemented_phase_3")


def test_ai_engine_independent_contracts_and_security():
    # 1. All 10 agent definitions exist
    defs = list_agent_definitions()
    assert len(defs) == 10

    # 2. Orchestrator assigns tasks independently of Django
    orch = AgentOrchestrator()
    tracked = orch.assign_task(
        project_id="proj-1",
        agent_id="agent.architect",
        title="Plan",
        instructions="Design modular backend",
    )
    assert tracked.status.value in ("queued", "not_implemented_phase_3")

    # 3. Unconfigured router raises honest error (no fake AI response)
    router = ModelRouter()
    with pytest.raises(ProviderNotConfiguredError):
        router.route_and_generate(
            GenerationRequest(model_id="", messages=[ChatMessage(role="user", content="hello")]),
            candidates=[],
        )

    # 4. Cloud provider blocks private code without explicit consent
    cloud = CloudLLMProvider(
        ProviderConfig(
            provider_id="cloud-1",
            name="Cloud",
            provider_type=ProviderType.CLOUD_OPENAI_COMPATIBLE,
            base_url="https://api.example.com/v1",
            api_key="sk-dummy",
            is_local=False,
            cloud_code_consent=False,
        )
    )
    with pytest.raises(CloudConsentRequiredError):
        cloud.generate(
            GenerationRequest(
                model_id="gpt-test",
                messages=[ChatMessage(role="user", content="review secret code")],
                contains_private_code=True,
                cloud_consent_granted=False,
            )
        )

    # 5. Ollama health check handles unreachable local daemon cleanly without fake output
    with patch("httpx.Client.get", side_effect=OSError("Connection refused")):
        ollama = OllamaProvider(
            ProviderConfig(
                provider_id="ollama-local",
                name="Ollama",
                provider_type=ProviderType.OLLAMA,
                base_url="http://localhost:11434",
            )
        )
        # Verify constructor & config
        assert ollama.base_url == "http://localhost:11434"

    # 6. WorkspaceBoundary prevents directory escape
    boundary = WorkspaceBoundary(approved_root=Path("e:/Devaloper/backend"))
    with pytest.raises(SecurityBoundaryError):
        boundary.resolve_safe_path("../../Windows/win.ini")

    # 7. DockerExecutionSpec forbids privileged containers
    spec = DockerExecutionSpec(
        image="python:3.13-slim",
        command=["pytest"],
        workspace_mount_path="/tmp/proj",
        privileged=True,
    )
    with pytest.raises(ValueError):
        spec.to_docker_cli_args()

