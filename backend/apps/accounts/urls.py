from django.urls import path

from apps.accounts.views import LoginView, LogoutView, MeView, RefreshView, RegisterView, SessionsView

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("sessions/", SessionsView.as_view(), name="auth-sessions"),
]

