from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.models import UserProfile
from apps.accounts.serializers import (
    LoginSerializer,
    RegisterSerializer,
    UserProfileSerializer,
    UserSerializer,
)
from apps.accounts.services import (
    issue_tokens_for_user,
    list_active_sessions,
    register_user,
    revoke_refresh_token,
)
from apps.audit.services import log_audit_event
from config.responses import api_success


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, tokens = register_user(
            username=serializer.validated_data["username"],
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
            display_name=serializer.validated_data.get("display_name", ""),
            request=request,
        )
        return api_success(
            {
                "user": UserSerializer(user).data,
                "tokens": tokens,
            },
            message="Account registered successfully.",
            status_code=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        tokens = issue_tokens_for_user(user)
        log_audit_event(
            action="auth.login",
            resource_type="User",
            resource_id=str(user.id),
            actor=user,
            request=request,
        )
        return api_success(
            {
                "user": UserSerializer(user).data,
                "tokens": tokens,
            },
            message="Login successful.",
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        revoke_refresh_token(refresh_token=refresh_token, user=request.user, request=request)
        return api_success(None, message="Logged out successfully.")


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        UserProfile.objects.get_or_create(
            user=request.user,
            defaults={"display_name": request.user.username},
        )
        return api_success(UserSerializer(request.user).data)

    def patch(self, request):
        user = request.user
        allowed_user_fields = ("first_name", "last_name")
        updated = []
        for field in allowed_user_fields:
            if field in request.data:
                setattr(user, field, str(request.data[field])[:150])
                updated.append(field)
        if updated:
            user.save(update_fields=updated)

        profile, _ = UserProfile.objects.get_or_create(
            user=user,
            defaults={"display_name": user.username},
        )
        profile_data = request.data.get("profile") if isinstance(request.data.get("profile"), dict) else request.data
        profile_serializer = UserProfileSerializer(profile, data=profile_data, partial=True)
        profile_serializer.is_valid(raise_exception=True)
        profile_serializer.save()

        log_audit_event(
            action="auth.profile_update",
            resource_type="UserProfile",
            resource_id=str(profile.id),
            actor=user,
            request=request,
        )
        return api_success(UserSerializer(user).data, message="Profile updated.")


class SessionsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return api_success({"sessions": list_active_sessions(request.user)})


class RefreshView(TokenRefreshView):
    permission_classes = [AllowAny]

