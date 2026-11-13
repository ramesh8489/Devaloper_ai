"""Serializers for Workspace & Sandboxed Execution."""

from __future__ import annotations

from rest_framework import serializers

from apps.workspace.models import Execution


class ExecutionSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = Execution
        fields = (
            "id",
            "project",
            "project_name",
            "environment",
            "runtime",
            "entry_file",
            "command",
            "status",
            "requires_approval",
            "container_id",
            "is_timeout",
            "error_message",
            "stdout",
            "stderr",
            "exit_code",
            "duration_ms",
            "resource_limits",
            "started_at",
            "completed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "status",
            "container_id",
            "is_timeout",
            "error_message",
            "stdout",
            "stderr",
            "exit_code",
            "duration_ms",
            "started_at",
            "completed_at",
            "created_at",
            "updated_at",
        )


class CreateExecutionRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)
    runtime = serializers.CharField(required=False, default="python3")
    entry_file = serializers.CharField(required=True)
    command_args = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )
    timeout_seconds = serializers.IntegerField(
        required=False,
        default=30,
        min_value=1,
        max_value=180,
    )


class DockerStatusSerializer(serializers.Serializer):
    is_available = serializers.BooleanField()
    server_version = serializers.CharField(allow_blank=True)
    api_version = serializers.CharField(allow_blank=True)
    os_type = serializers.CharField(allow_blank=True)
    is_linux = serializers.BooleanField()
    containers_running = serializers.IntegerField()
    images_count = serializers.IntegerField()
    error_detail = serializers.CharField(allow_blank=True)
