"""Project lifecycle & ownership service layer."""

from __future__ import annotations

import json
from typing import Any

from django.db import transaction
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from apps.ai_hub.models import AIProvider
from apps.audit.services import log_audit_event
from apps.projects.models import (
    Checkpoint,
    GitRepository,
    Project,
    ProjectConfiguration,
    ProjectFile,
)


def _unique_slug(owner, name: str) -> str:
    base = slugify(name)[:140] or "project"
    candidate = base
    counter = 1
    while Project.objects.filter(owner=owner, slug=candidate).exists():
        counter += 1
        candidate = f"{base[:132]}-{counter}"
    return candidate


@transaction.atomic
def create_project_with_foundation(
    *,
    owner,
    validated_data: dict[str, Any],
    request=None,
) -> Project:
    config_data = validated_data.pop("configuration", {}) or {}
    provider = config_data.get("ai_provider_preference")
    if provider is not None and provider.owner_id != owner.id:
        raise ValidationError({"configuration": {"ai_provider_preference": "Invalid AI provider."}})

    slug = _unique_slug(owner, validated_data["name"])
    project = Project.objects.create(
        owner=owner,
        slug=slug,
        **validated_data,
    )

    config = ProjectConfiguration.objects.create(
        project=project,
        preferred_frontend=config_data.get("preferred_frontend", "React + TypeScript + Vite"),
        preferred_backend=config_data.get("preferred_backend", "Django + DRF"),
        database_engine=config_data.get("database_engine", "PostgreSQL"),
        execution_environment=config_data.get(
            "execution_environment", ProjectConfiguration.ExecutionEnv.DOCKER_ISOLATED
        ),
        ai_provider_preference=provider,
        ai_model_preference=config_data.get("ai_model_preference"),
        local_directory_path=config_data.get("local_directory_path", ""),
    )

    GitRepository.objects.create(
        project=project,
        default_branch="main",
        current_branch="main",
        status_summary={"initialized": True, "clean": True, "ahead": 0, "behind": 0},
    )

    readme_content = (
        f"# {project.name}\n\n"
        f"{project.description or 'Initialized in DevForge AI Phase 1 workspace.'}\n\n"
        f"- **Frontend**: {config.preferred_frontend}\n"
        f"- **Backend**: {config.preferred_backend}\n"
        f"- **Database**: {config.database_engine}\n"
        f"- **Workspace Mode**: {project.workspace_mode}\n"
        f"- **Execution Environment**: {config.execution_environment}\n"
    )
    ProjectFile.objects.create(
        project=project,
        path="README.md",
        content=readme_content,
        language="markdown",
    )
    ProjectFile.objects.create(
        project=project,
        path="devforge.project.json",
        content=json.dumps(
            {
                "project_id": str(project.id),
                "name": project.name,
                "project_type": project.project_type,
                "workspace_mode": project.workspace_mode,
                "stack": {
                    "frontend": config.preferred_frontend,
                    "backend": config.preferred_backend,
                    "database": config.database_engine,
                },
            },
            indent=2,
        ),
        language="json",
    )

    Checkpoint.objects.create(
        project=project,
        created_by=owner,
        label="Initial Project Scaffold",
        summary="Baseline workspace metadata created during project initialization.",
        snapshot_manifest={"files": ["README.md", "devforge.project.json"]},
    )

    log_audit_event(
        action="project.create",
        resource_type="Project",
        resource_id=str(project.id),
        actor=owner,
        request=request,
        details={"name": project.name, "workspace_mode": project.workspace_mode},
    )
    return project


@transaction.atomic
def update_project_with_config(
    *,
    project: Project,
    validated_data: dict[str, Any],
    actor,
    request=None,
) -> Project:
    config_data = validated_data.pop("configuration", None)
    for field, value in validated_data.items():
        setattr(project, field, value)
    project.save()

    if config_data is not None:
        config, _ = ProjectConfiguration.objects.get_or_create(project=project)
        provider = config_data.get("ai_provider_preference")
        if isinstance(provider, AIProvider) and provider.owner_id != actor.id:
            raise ValidationError({"configuration": {"ai_provider_preference": "Invalid AI provider."}})
        for field, value in config_data.items():
            setattr(config, field, value)
        config.save()

    log_audit_event(
        action="project.update",
        resource_type="Project",
        resource_id=str(project.id),
        actor=actor,
        request=request,
        details={"status": project.status},
    )
    return project

