from django.contrib import admin

from apps.ai_hub.models import AIModel, AIProvider, Agent, AgentTask, Conversation, ConversationMessage, UsageLog


@admin.register(AIProvider)
class AIProviderAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "provider_type", "is_local", "is_active", "last_health_status")
    exclude = ("encrypted_api_key",)


admin.site.register(AIModel)
admin.site.register(Agent)
admin.site.register(AgentTask)
admin.site.register(Conversation)
admin.site.register(ConversationMessage)
admin.site.register(UsageLog)

