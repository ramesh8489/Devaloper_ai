#!/usr/bin/env python3
"""Standalone CLI runner for DevForge AI System Restore.

Delegates safely to Django management command restore_system with argument passing.
Usage: python scripts/restore.py <backup_folder> [--confirm] [--skip-workspaces]
"""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/restore.py <backup_folder> [--confirm] [--skip-workspaces]")
        print("Note: To actually apply restore and overwrite data, --confirm is mandatory.")
        sys.exit(1)

    cmd = [sys.executable, str(REPO_ROOT / "backend" / "manage.py"), "restore_system"] + sys.argv[1:]
    proc = subprocess.run(cmd, cwd=REPO_ROOT, shell=False)
    sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
