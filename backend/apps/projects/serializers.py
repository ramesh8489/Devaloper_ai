from rest_framework import serializers

from apps.projects.models import (
    Checkpoint,
    GitRepository,
    Project,
    ProjectConfiguration,
    ProjectFile,
)


class ProjectConfigurationSerializer(serializers.ModelSerializer):
    ai_provider_name = serializers.CharField(
        source="ai_provider_preference.name", read_only=True, default=None
    )

    class Meta:
        model = ProjectConfiguration
        fields = (
            "id",
            "preferred_frontend",
            "preferred_backend",
            "database_engine",
            "execution_environment",
            "ai_provider_preference",
            "ai_provider_name",
            "ai_model_preference",
            "local_directory_path",
            "docker_cpu_limit",
            "docker_memory_mb",
            "updated_at",
        )
        read_only_fields = ("id", "updated_at")


class GitRepositorySerializer(serializers.ModelSerializer):
    class Meta:
        model = GitRepository
        fields = (
            "id",
            "remote_url",
            "default_branch",
            "current_branch",
            "last_commit_hash",
            "is_dirty",
            "status_summary",
            "updated_at",
        )


class CheckpointSerializer(serializers.ModelSerializer):
    class Meta:
        model = Checkpoint
        fields = (
            "id",
            "label",
            "summary",
            "snapshot_manifest",
            "git_commit_hash",
            "created_at",
        )


class ProjectFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectFile
        fields = (
            "id",
            "path",
            "content",
            "language",
            "size_bytes",
            "checksum_sha256",
            "is_directory",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "size_bytes", "checksum_sha256", "created_at", "updated_at")


class ProjectSerializer(serializers.ModelSerializer):
    configuration = ProjectConfigurationSerializer(required=False)
    git_repository = GitRepositorySerializer(read_only=True)
    file_count = serializers.IntegerField(source="files.count", read_only=True)

    class Meta:
        model = Project
        fields = (
            "id",
            "name",
            "slug",
            "description",
            "project_type",
            "status",
            "workspace_mode",
            "is_private",
            "file_count",
            "configuration",
            "git_repository",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "slug", "created_at", "updated_at")

