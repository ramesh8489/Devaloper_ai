"""Role-based and ownership permissions for DevForge AI."""

from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsOwner(BasePermission):
    """Strict ownership check: users may only access resources they own."""

    def has_object_permission(self, request, view, obj) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        owner = getattr(obj, "owner", None)
        if owner is not None:
            return owner == request.user
        project = getattr(obj, "project", None)
        if project is not None:
            return project.owner == request.user
        user = getattr(obj, "user", None)
        if user is not None:
            return user == request.user
        return False


class IsDeveloperOrAdmin(BasePermission):
    """Allows write operations only for developer or admin roles."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in ("developer", "admin") or request.user.is_superuser

