"""DRF Serializers for Phase 7 Preview and Browser Automation."""

from rest_framework import serializers

from apps.preview_hub.models import (
    BrowserAction,
    BrowserConsoleLog,
    BrowserScreenshot,
    BrowserSession,
    BrowserTask,
    PreviewSession,
)


class PreviewSessionSerializer(serializers.ModelSerializer):
    project_name = serializers.ReadOnlyField(source="project.name")
    user_username = serializers.ReadOnlyField(source="user.username")

    class Meta:
        model = PreviewSession
        fields = [
            "id",
            "project",
            "project_name",
            "user",
            "user_username",
            "container_id",
            "container_name",
            "host_port",
            "container_port",
            "preview_url",
            "runtime",
            "entry_file",
            "command",
            "status",
            "is_healthy",
            "error_message",
            "started_at",
            "stopped_at",
        ]
        read_only_fields = [
            "id",
            "project_name",
            "user_username",
            "container_id",
            "container_name",
            "host_port",
            "preview_url",
            "started_at",
            "stopped_at",
        ]


class LaunchPreviewRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)
    entry_file = serializers.CharField(required=False, allow_blank=True, default="")
    command = serializers.ListField(
        child=serializers.CharField(max_length=200),
        required=False,
        default=list,
    )
    port = serializers.IntegerField(required=False, min_value=1024, max_value=65535, default=None)
    timeout_seconds = serializers.IntegerField(required=False, min_value=5, max_value=60, default=10)


class BrowserActionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BrowserAction
        fields = [
            "id",
            "task",
            "action_type",
            "selector",
            "value",
            "success",
            "error_message",
            "duration_ms",
            "executed_at",
        ]


class BrowserScreenshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = BrowserScreenshot
        fields = [
            "id",
            "browser_session",
            "task",
            "caption",
            "image_base64",
            "file_path",
            "width",
            "height",
            "created_at",
        ]


class BrowserConsoleLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = BrowserConsoleLog
        fields = [
            "id",
            "browser_session",
            "task",
            "log_type",
            "text",
            "location",
            "timestamp",
            "created_at",
        ]


class BrowserTaskSerializer(serializers.ModelSerializer):
    actions = BrowserActionSerializer(many=True, read_only=True)
    screenshots = BrowserScreenshotSerializer(many=True, read_only=True)
    logs = BrowserConsoleLogSerializer(many=True, read_only=True)

    class Meta:
        model = BrowserTask
        fields = [
            "id",
            "browser_session",
            "task_type",
            "status",
            "target_url",
            "input_actions",
            "result_summary",
            "dom_inspection",
            "duration_ms",
            "error_message",
            "created_at",
            "completed_at",
            "actions",
            "screenshots",
            "logs",
        ]
        read_only_fields = [
            "id",
            "status",
            "result_summary",
            "dom_inspection",
            "duration_ms",
            "error_message",
            "created_at",
            "completed_at",
        ]


class BrowserSessionSerializer(serializers.ModelSerializer):
    preview_url = serializers.ReadOnlyField(source="preview_session.preview_url")
    tasks_count = serializers.SerializerMethodField()
    screenshots_count = serializers.SerializerMethodField()
    logs_count = serializers.SerializerMethodField()

    class Meta:
        model = BrowserSession
        fields = [
            "id",
            "preview_session",
            "preview_url",
            "user",
            "status",
            "viewport_width",
            "viewport_height",
            "created_at",
            "closed_at",
            "tasks_count",
            "screenshots_count",
            "logs_count",
        ]
        read_only_fields = [
            "id",
            "preview_url",
            "status",
            "created_at",
            "closed_at",
            "tasks_count",
            "screenshots_count",
            "logs_count",
        ]

    def get_tasks_count(self, obj) -> int:
        return obj.tasks.count()

    def get_screenshots_count(self, obj) -> int:
        return obj.screenshots.count()

    def get_logs_count(self, obj) -> int:
        return obj.logs.count()


class CreateBrowserSessionRequestSerializer(serializers.Serializer):
    preview_session_id = serializers.UUIDField(required=True)
    viewport_width = serializers.IntegerField(required=False, default=1280, min_value=320, max_value=3840)
    viewport_height = serializers.IntegerField(required=False, default=720, min_value=240, max_value=2160)


class CreateBrowserTaskRequestSerializer(serializers.Serializer):
    task_type = serializers.ChoiceField(
        choices=BrowserTask.TaskType.choices,
        default=BrowserTask.TaskType.FULL_UI_TEST,
    )
    target_url = serializers.CharField(required=False, allow_blank=True, default="")
    actions = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list,
    )
    capture_screenshot = serializers.BooleanField(required=False, default=True)
    inspect_dom = serializers.BooleanField(required=False, default=True)
    timeout_seconds = serializers.IntegerField(required=False, default=30, min_value=5, max_value=120)

