#!/usr/bin/env python3
"""DevForge AI Final Release Packaging Automation.

Packages clean distribution source code into a verified ZIP archive:
- Includes: source code, migrations, configs, docs, tests, scripts
- Excludes: .git, .env with real secrets, .venv, node_modules, __pycache__, db.sqlite3, workspaces, caches
- Validates: Pre-packaging security scan for leaked secrets, databases, or private keys
- Computes: SHA-256 checksum and manifest
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "dist_release"
RELEASE_VERSION = "v1.0.1"
ZIP_NAME = f"devforge-ai-release-{RELEASE_VERSION}.zip"

EXCLUDE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".vitest",
    ".cache",
    "dist",
    "dist_release",
    ".idea",
    ".vscode",
    "backups",
    "backups_test",
    "workspaces",
    "coverage",
    "certs",
}

EXCLUDE_FILES = {
    ".env",
    ".env.local",
    ".env.production",
    ".deployment_history.json",
    "db.sqlite3",
    ".DS_Store",
    "Thumbs.db",
    "tsconfig.tsbuildinfo",
    ".coverage",
    "fullchain.pem",
    "privkey.pem",
}

EXCLUDE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".log",
    ".bak",
    ".sqlite3",
    ".db",
    ".key",
}

BINARY_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".webp",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".zip",
    ".tar",
    ".gz",
}

SECRET_PATTERNS = [
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    re.compile(r"sk-(?:proj-|ant-)?[a-zA-Z0-9_\-]{32,}"),
]


def should_exclude(rel_path: Path) -> bool:
    for part in rel_path.parts:
        if part in EXCLUDE_DIRS:
            return True
    if rel_path.name in EXCLUDE_FILES:
        return True
    if rel_path.suffix.lower() in EXCLUDE_EXTENSIONS:
        return True
    return False


def pre_packaging_security_scan(candidate_files: list[tuple[Path, Path]]) -> list[str]:
    """Scans candidate files before packaging to ensure zero secret leakage or unapproved files."""
    violations = []

    for abs_path, rel_path in candidate_files:
        filename = abs_path.name.lower()
        suffix = abs_path.suffix.lower()

        # Check for forbidden files
        if "sqlite" in filename or suffix in (".db", ".sqlite3"):
            violations.append(f"Forbidden database file detected: {rel_path}")

        if filename.startswith(".env") and filename != ".env.example":
            violations.append(f"Forbidden environment file detected: {rel_path}")

        if suffix in (".pem", ".key") and "cert" in str(rel_path).lower():
            violations.append(f"Forbidden certificate or private key detected: {rel_path}")

        # Scan source and configuration files for exposed private keys or tokens (excluding docs)
        if suffix not in BINARY_EXTENSIONS and suffix != ".md" and abs_path.stat().st_size < 2 * 1024 * 1024:
            try:
                content = abs_path.read_text(encoding="utf-8", errors="ignore")
                for pattern in SECRET_PATTERNS:
                    if pattern.search(content):
                        # Verify it's not a documentation or placeholder file
                        if "example" not in filename and "test" not in filename:
                            violations.append(f"Potential exposed credential detected in: {rel_path}")
            except Exception:
                pass

    return violations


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

    # 1. Collect candidate files
    candidates: list[tuple[Path, Path]] = []
    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        for file in files:
            abs_file = Path(root) / file
            rel_file = abs_file.relative_to(REPO_ROOT)
            if not should_exclude(rel_file):
                candidates.append((abs_file, rel_file))

    # 2. Run Pre-Packaging Security Validation Scan
    print(f"Running pre-packaging security scan across {len(candidates)} candidate files...")
    violations = pre_packaging_security_scan(candidates)
    if violations:
        print("\n" + "!" * 70)
        print("PRE-PACKAGING SECURITY AUDIT FAILED!")
        for v in violations:
            print(f"  - {v}")
        print("Packaging aborted. Please remediate issues before distributing.")
        print("!" * 70)
        raise SystemExit(1)
    print("  ✓ Pre-packaging security scan passed (0 violations detected).")

    # 3. Create clean ZIP archive
    print(f"Packaging {len(candidates)} verified files into {ZIP_NAME}...")
    packaged_files = []
    total_uncompressed_bytes = 0

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for abs_file, rel_file in candidates:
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
        "remediation_status": "audited_and_hardened",
        "packaged_at": datetime.now(timezone.utc).isoformat(),
        "zip_filename": ZIP_NAME,
        "zip_size_bytes": zip_size_bytes,
        "zip_sha256": zip_sha256,
        "total_files": len(packaged_files),
        "total_uncompressed_bytes": total_uncompressed_bytes,
        "security_scan": {
            "status": "passed",
            "violations_found": 0,
        },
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
