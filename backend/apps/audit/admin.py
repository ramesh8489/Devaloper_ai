from django.contrib import admin

from apps.audit.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "resource_type", "resource_id", "actor", "status", "created_at")
    list_filter = ("status", "resource_type")
    readonly_fields = ("id", "actor", "action", "resource_type", "resource_id", "status", "ip_address", "user_agent", "details", "created_at")

