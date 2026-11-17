#!/usr/bin/env python3
"""DevForge AI Final Release Packaging Automation.

Packages clean distribution source code into a verified ZIP archive:
- Includes: source code, migrations, configs, docs, tests, scripts
- Excludes: .git, .env with real secrets, .venv, node_modules, __pycache__, db.sqlite3, caches
- Computes: SHA-256 checksum and manifest
"""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "dist_release"
RELEASE_VERSION = "v1.0.0"
ZIP_NAME = f"devforge-ai-release-{RELEASE_VERSION}.zip"

EXCLUDE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "dist",
    "dist_release",
    ".idea",
    ".vscode",
    "backups",
    "backups_test",
}

EXCLUDE_FILES = {
    ".env",
    "db.sqlite3",
    ".DS_Store",
    "Thumbs.db",
    "tsconfig.tsbuildinfo",
}

EXCLUDE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".log",
    ".bak",
}


def should_exclude(rel_path: Path) -> bool:
    for part in rel_path.parts:
        if part in EXCLUDE_DIRS:
            return True
    if rel_path.name in EXCLUDE_FILES:
        return True
    if rel_path.suffix.lower() in EXCLUDE_EXTENSIONS:
        return True
    return False


def calculate_sha256(filepath: Path) -> str:
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = OUTPUT_DIR / ZIP_NAME
    manifest_path = OUTPUT_DIR / f"devforge-ai-release-{RELEASE_VERSION}-manifest.json"

    print("=" * 70)
    print(" DEVFORGE AI — FINAL RELEASE PACKAGING")
    print(f" Version: {RELEASE_VERSION} | Destination: {zip_path}")
    print("=" * 70)

    packaged_files = []
    total_uncompressed_bytes = 0

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for root, dirs, files in os.walk(REPO_ROOT):
            # Prune directory search
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]

            for file in files:
                abs_file = Path(root) / file
                rel_file = abs_file.relative_to(REPO_ROOT)

                if should_exclude(rel_file):
                    continue

                archive_arcname = f"devforge-ai-{RELEASE_VERSION}/{rel_file.as_posix()}"
                zip_file.write(abs_file, arcname=archive_arcname)
                stat = abs_file.stat()
                total_uncompressed_bytes += stat.st_size
                packaged_files.append({
                    "path": rel_file.as_posix(),
                    "size_bytes": stat.st_size,
                })

    zip_sha256 = calculate_sha256(zip_path)
    zip_size_bytes = zip_path.stat().st_size

    manifest = {
        "release": "DevForge AI",
        "tagline": "Describe Your Idea. AI Builds Your Software.",
        "version": RELEASE_VERSION,
        "phase": 11,
        "packaged_at": datetime.now(timezone.utc).isoformat(),
        "zip_filename": ZIP_NAME,
        "zip_size_bytes": zip_size_bytes,
        "zip_sha256": zip_sha256,
        "total_files": len(packaged_files),
        "total_uncompressed_bytes": total_uncompressed_bytes,
        "packaged_files": packaged_files,
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print("\n✓ Release packaging completed successfully!")
    print(f"  Package:            {zip_path}")
    print(f"  Package Size:       {round(zip_size_bytes / (1024 * 1024), 2)} MB ({zip_size_bytes:,} bytes)")
    print(f"  Total Files:        {len(packaged_files)}")
    print(f"  SHA-256 Checksum:   {zip_sha256}")
    print(f"  Manifest:           {manifest_path}")


if __name__ == "__main__":
    main()
