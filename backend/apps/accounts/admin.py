from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import User, UserProfile


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "is_active", "created_at")
    fieldsets = tuple(BaseUserAdmin.fieldsets or ()) + (("DevForge Role", {"fields": ("role",)}),)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "default_workspace_mode", "cloud_ai_consent_default")

