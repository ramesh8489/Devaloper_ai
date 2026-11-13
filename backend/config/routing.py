"""WebSocket consumers and routing for Django Channels (Phase 1 workspace stream foundation)."""

from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.urls import re_path


class WorkspaceEventConsumer(AsyncJsonWebsocketConsumer):
    """Authenticated WebSocket channel per project for future agent/terminal streaming."""

    async def connect(self):
        user = self.scope.get("user")
        if user is None or user.is_anonymous:
            await self.close(code=4401)
            return
        self.project_id = self.scope["url_route"]["kwargs"]["project_id"]
        self.group_name = f"workspace_{self.project_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send_json(
            {
                "type": "workspace.connected",
                "project_id": self.project_id,
                "phase": "phase_1_foundation",
            }
        )

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        event_type = content.get("type", "ping")
        if event_type == "ping":
            await self.send_json({"type": "pong"})


websocket_urlpatterns = [
    re_path(r"^ws/workspace/(?P<project_id>[0-9a-f-]+)/$", WorkspaceEventConsumer.as_asgi()),
]

