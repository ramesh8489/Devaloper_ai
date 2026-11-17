"""DRF Serializers for DevForge AI Version Control & Checkpoint Subsystem."""

from __future__ import annotations

from rest_framework import serializers
from apps.vcs_hub.models import (
    GitBranchSnapshot,
    GitCheckpoint,
    GitOperation,
    GitRepository,
)


class GitRepositorySerializer(serializers.ModelSerializer):
    project_id = serializers.UUIDField(source="project.id", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = GitRepository
        fields = [
            "id",
            "project_id",
            "project_name",
            "root_path",
            "default_branch",
            "is_initialized",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class GitCheckpointSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.username", read_only=True, default=None)

    class Meta:
        model = GitCheckpoint
        fields = [
            "id",
            "project_id",
            "commit_hash",
            "short_hash",
            "tag_name",
            "trigger_reason",
            "message",
            "user_id",
            "user_name",
            "associated_id",
            "affected_files",
            "created_at",
        ]
        read_only_fields = fields


class GitOperationSerializer(serializers.ModelSerializer):
    initiated_by_name = serializers.CharField(source="initiated_by.username", read_only=True, default=None)

    class Meta:
        model = GitOperation
        fields = [
            "id",
            "project_id",
            "operation_type",
            "status",
            "details",
            "error_message",
            "initiated_by_id",
            "initiated_by_name",
            "created_at",
            "completed_at",
        ]
        read_only_fields = fields


class GitBranchSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = GitBranchSnapshot
        fields = [
            "id",
            "name",
            "commit_hash",
            "is_current",
            "created_at",
        ]
        read_only_fields = fields


class CreateCheckpointRequestSerializer(serializers.Serializer):
    message = serializers.CharField(required=True, max_length=500, min_length=1)
    trigger_reason = serializers.ChoiceField(
        choices=GitCheckpoint.Trigger.choices,
        default=GitCheckpoint.Trigger.MANUAL,
    )
    associated_id = serializers.CharField(required=False, allow_blank=True, default="")


class RollbackPreviewRequestSerializer(serializers.Serializer):
    checkpoint_id = serializers.UUIDField(required=True)


class RollbackApplyRequestSerializer(serializers.Serializer):
    checkpoint_id = serializers.UUIDField(required=True)
    confirmation = serializers.CharField(required=True)

