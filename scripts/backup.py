#!/usr/bin/env python3
"""Standalone CLI runner for DevForge AI System Backup.

Delegates safely to Django management command backup_system with argument passing.
Usage: python scripts/backup.py [--output-dir /path/to/backups] [--no-workspaces] [--retention-days 30]
"""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def main():
    cmd = [sys.executable, str(REPO_ROOT / "backend" / "manage.py"), "backup_system"] + sys.argv[1:]
    proc = subprocess.run(cmd, cwd=REPO_ROOT, shell=False)
    sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
