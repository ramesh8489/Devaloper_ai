"""Health check and observability API views for DevForge AI."""

from __future__ import annotations

import os
import platform
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import django
import httpx
from django.conf import settings
from django.db import connection
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from ai_engine.execution.docker_client import DockerAvailabilityChecker
from config.responses import api_success


class HealthCheckView(APIView):
    """
    Standard lightweight health check endpoint.
    Used by container orchestrators, load balancers, and external uptime probes.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        return api_success(
            {
                "status": "healthy",
                "service": "devforge-ai-backend",
                "phase": 11,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )


class DetailedHealthCheckView(APIView):
    """
    Comprehensive deep observability health check endpoint.
    Verifies Database, Storage, Docker daemon, AI provider, and VCS status.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        overall_healthy = True
        components = {}

        # 1. Database Connectivity & Latency
        db_start = time.perf_counter()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            db_latency_ms = round((time.perf_counter() - db_start) * 1000, 2)
            components["database"] = {
                "status": "healthy",
                "engine": connection.vendor,
                "latency_ms": db_latency_ms,
            }
        except Exception as exc:
            overall_healthy = False
            components["database"] = {
                "status": "unhealthy",
                "engine": connection.vendor,
                "error": str(exc),
            }

        # 2. Workspace Storage & Disk Usage
        try:
            workspace_path = Path(settings.DEVFORGE_WORKSPACE_ROOT)
            workspace_path.mkdir(parents=True, exist_ok=True)
            usage = shutil.disk_usage(workspace_path)
            free_gb = round(usage.free / (1024**3), 2)
            total_gb = round(usage.total / (1024**3), 2)
            used_gb = round(usage.used / (1024**3), 2)
            components["storage"] = {
                "status": "healthy" if free_gb > 0.5 else "warning",
                "workspace_root": str(workspace_path),
                "total_gb": total_gb,
                "used_gb": used_gb,
                "free_gb": free_gb,
                "percent_used": round((usage.used / usage.total) * 100, 1),
            }
        except Exception as exc:
            components["storage"] = {
                "status": "unhealthy",
                "error": str(exc),
            }

        # 3. Docker Sandbox Execution Daemon
        try:
            docker_status = DockerAvailabilityChecker.check_daemon(force_refresh=False)
            components["docker"] = {
                "status": "healthy" if docker_status.is_available else "unavailable",
                "is_available": docker_status.is_available,
                "version": docker_status.version or "none",
                "os_type": docker_status.os_type or "unknown",
                "details": docker_status.error_detail or "Docker daemon active",
            }
        except Exception as exc:
            components["docker"] = {
                "status": "unavailable",
                "is_available": False,
                "details": str(exc),
            }

        # 4. Local AI Provider (Ollama)
        ollama_url = getattr(settings, "OLLAMA_BASE_URL", "http://localhost:11434")
        try:
            with httpx.Client(timeout=1.5) as client:
                resp = client.get(f"{ollama_url.rstrip('/')}/api/version")
                if resp.status_code == 200:
                    ollama_ver = resp.json().get("version", "available")
                    components["ai_provider"] = {
                        "status": "healthy",
                        "provider": "ollama",
                        "url": ollama_url,
                        "version": ollama_ver,
                    }
                else:
                    components["ai_provider"] = {
                        "status": "degraded",
                        "provider": "ollama",
                        "url": ollama_url,
                        "details": f"HTTP {resp.status_code}",
                    }
        except Exception:
            components["ai_provider"] = {
                "status": "standby",
                "provider": "ollama",
                "url": ollama_url,
                "details": "Local Ollama daemon not running or unreachable (cloud providers or mock fallback used)",
            }

        # 5. Version Control (Git CLI)
        git_path = shutil.which("git")
        components["git"] = {
            "status": "healthy" if git_path else "missing",
            "available": bool(git_path),
            "binary_path": git_path or "",
        }

        # System Information
        system_info = {
            "service": "devforge-ai-backend",
            "phase": 11,
            "overall_status": "healthy" if overall_healthy else "degraded",
            "environment": "development" if settings.DEBUG else "production",
            "python_version": sys.version.split()[0],
            "django_version": django.get_version(),
            "platform": platform.platform(),
            "server_time_utc": datetime.now(timezone.utc).isoformat(),
        }

        return api_success(
            {
                **system_info,
                "components": components,
            },
            status_code=status.HTTP_200_OK if overall_healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )
