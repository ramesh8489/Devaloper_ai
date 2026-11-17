"""DevForge AI System Backup Management Command.

Generates verified database dumps, workspace archives, SHA-256 integrity manifests,
and records the backup in the immutable AuditLog.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.audit.services import log_audit_event


def calculate_sha256(filepath: Path) -> str:
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


class Command(BaseCommand):
    help = "Creates a cryptographically verified backup of database and workspaces."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output-dir",
            type=str,
            default=str(settings.BASE_DIR.parent / "backups"),
            help="Destination directory for backups (default: <root>/backups)",
        )
        parser.add_argument(
            "--no-workspaces",
            action="store_true",
            help="Exclude project workspaces from backup",
        )
        parser.add_argument(
            "--retention-days",
            type=int,
            default=30,
            help="Retention policy: delete backups older than N days (default: 30)",
        )

    def handle(self, *args, **options):
        output_dir = Path(options["output_dir"]).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

        timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_folder = output_dir / f"devforge_backup_{timestamp_str}"
        backup_folder.mkdir(parents=True, exist_ok=True)

        self.stdout.write(self.style.NOTICE(f"Initiating DevForge AI backup at: {backup_folder}"))

        manifest = {
            "version": "1.0",
            "phase": 11,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "database_engine": connection.vendor,
            "artifacts": {},
        }

        # 1. Database Backup
        db_artifact_path = None
        if connection.vendor == "sqlite":
            db_dest = backup_folder / "database.sqlite3"
            self.stdout.write("Backing up SQLite database using atomic SQLite backup API...")
            try:
                # Use sqlite3 online backup API directly on active connection
                dst_conn = sqlite3.connect(db_dest)
                connection.connection.backup(dst_conn)
                dst_conn.close()
            except Exception:
                db_source = Path(settings.DATABASES["default"]["NAME"]).resolve()
                shutil.copy2(db_source, db_dest)

            sha = calculate_sha256(db_dest)
            manifest["artifacts"]["database"] = {
                "filename": "database.sqlite3",
                "sha256": sha,
                "size_bytes": db_dest.stat().st_size,
                "engine": "sqlite",
            }
            db_artifact_path = db_dest
        elif connection.vendor in ("postgresql", "postgres"):
            db_dest = backup_folder / "database.sql"
            self.stdout.write("Backing up PostgreSQL database using pg_dump...")
            db_conf = settings.DATABASES["default"]
            cmd = [
                "pg_dump",
                "-h", str(db_conf.get("HOST", "localhost")),
                "-p", str(db_conf.get("PORT", "5432")),
                "-U", str(db_conf.get("USER", "devforge")),
                "-d", str(db_conf.get("NAME", "devforge_ai")),
                "-F", "c",  # Custom archive format
                "-f", str(db_dest),
            ]
            env = os.environ.copy()
            if db_conf.get("PASSWORD"):
                env["PGPASSWORD"] = str(db_conf.get("PASSWORD"))
            try:
                proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True, shell=False)
                sha = calculate_sha256(db_dest)
                manifest["artifacts"]["database"] = {
                    "filename": "database.sql",
                    "sha256": sha,
                    "size_bytes": db_dest.stat().st_size,
                    "engine": "postgresql",
                }
                db_artifact_path = db_dest
            except (subprocess.SubprocessError, FileNotFoundError) as e:
                raise CommandError(f"pg_dump failed: {e}")

        # 2. Workspaces Backup
        include_workspaces = not options["no_workspaces"]
        if include_workspaces:
            ws_root = Path(settings.DEVFORGE_WORKSPACE_ROOT).resolve()
            ws_dest = backup_folder / "workspaces.tar.gz"
            self.stdout.write(f"Archiving workspaces from {ws_root}...")
            ws_root.mkdir(parents=True, exist_ok=True)
            with tarfile.open(ws_dest, "w:gz") as tar:
                # Exclude .git caches and virtualenvs within workspaces
                def tar_filter(tarinfo):
                    parts = Path(tarinfo.name).parts
                    if any(p in (".venv", "node_modules", "__pycache__", ".git") for p in parts):
                        return None
                    return tarinfo

                tar.add(ws_root, arcname="workspaces", filter=tar_filter)

            sha = calculate_sha256(ws_dest)
            manifest["artifacts"]["workspaces"] = {
                "filename": "workspaces.tar.gz",
                "sha256": sha,
                "size_bytes": ws_dest.stat().st_size,
            }

        # 3. Write Manifest
        manifest_path = backup_folder / "manifest.json"
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)

        # 4. Audit Log
        try:
            log_audit_event(
                action="system.backup_created",
                resource_type="Backup",
                resource_id=backup_folder.name,
                details={
                    "backup_path": str(backup_folder),
                    "database_engine": manifest["database_engine"],
                    "artifacts": list(manifest["artifacts"].keys()),
                },
            )
        except Exception:
            pass

        # 5. Retention Pruning
        retention_days = options["retention_days"]
        if retention_days > 0:
            now = datetime.now(timezone.utc)
            for item in output_dir.iterdir():
                if item.is_dir() and item.name.startswith("devforge_backup_"):
                    try:
                        mtime = datetime.fromtimestamp(item.stat().st_mtime, tz=timezone.utc)
                        age_days = (now - mtime).days
                        if age_days > retention_days:
                            self.stdout.write(f"Pruning expired backup ({age_days} days old): {item.name}")
                            shutil.rmtree(item)
                    except Exception:
                        pass

        self.stdout.write(self.style.SUCCESS(
            f"Backup completed successfully!\n"
            f"Location: {backup_folder}\n"
            f"Manifest: {manifest_path}"
        ))
        return str(backup_folder)
