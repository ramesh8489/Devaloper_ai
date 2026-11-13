"""Shared pytest fixtures for DevForge AI test suites."""

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def register_user(api_client: APIClient):
    def _create(username: str, email: str, password: str = "Str0ngPass!23"):
        resp = api_client.post(
            reverse("auth-register"),
            {"username": username, "email": email, "password": password, "display_name": username},
            format="json",
        )
        assert resp.status_code == status.HTTP_201_CREATED
        return resp.data["data"]

    return _create

