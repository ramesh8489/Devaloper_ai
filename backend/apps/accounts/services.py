"""Authentication & user session service layer."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User, UserProfile
from apps.audit.services import log_audit_event


@transaction.atomic
def register_user(
    *,
    username: str,
    email: str,
    password: str,
    display_name: str = "",
    request=None,
) -> tuple[User, dict[str, str]]:
    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        role=User.Role.DEVELOPER,
    )
    UserProfile.objects.create(
        user=user,
        display_name=display_name or username,
    )
    tokens = issue_tokens_for_user(user)

    try:
        from apps.ai_hub.services import ensure_default_ollama_provider, run_provider_health_check
        p = ensure_default_ollama_provider(user)
        run_provider_health_check(p)
    except Exception:
        pass

    log_audit_event(
        action="auth.register",
        resource_type="User",
        resource_id=str(user.id),
        actor=user,
        request=request,
        details={"username": user.username},
    )
    return user, tokens


def issue_tokens_for_user(user: User) -> dict[str, str]:
    refresh = RefreshToken.for_user(user)
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }


def revoke_refresh_token(*, refresh_token: str | None, user: User, request=None) -> None:
    if refresh_token:
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except Exception:
            # Even if token is malformed/expired, proceed cleanly and record logout
            pass
    log_audit_event(
        action="auth.logout",
        resource_type="User",
        resource_id=str(user.id),
        actor=user,
        request=request,
    )


def list_active_sessions(user: User) -> list[dict]:
    tokens = OutstandingToken.objects.filter(
        user=user,
        blacklistedtoken__isnull=True,
        expires_at__gt=timezone.now(),
    ).order_by("-created_at")[:20]
    return [
        {
            "id": str(t.id),
            "jti": t.jti,
            "created_at": t.created_at,
            "expires_at": t.expires_at,
        }
        for t in tokens
    ]

