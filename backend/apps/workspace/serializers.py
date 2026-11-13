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
            "command",
            "status",
            "requires_approval",
            "stdout",
            "stderr",
            "exit_code",
            "duration_ms",
            "resource_limits",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "status",
            "stdout",
            "stderr",
            "exit_code",
            "duration_ms",
            "created_at",
            "updated_at",
        )

