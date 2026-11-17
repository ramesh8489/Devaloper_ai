# DEVFORGE AI — BACKUP AND DISASTER RECOVERY SPECIFICATION
## Procedures, Automated CLI Tools, Integrity Manifests & Recovery Protocols

**Project:** DevForge AI  
**Tagline:** Describe Your Idea. AI Builds Your Software.  
**Phase:** 11 — Backup and Recovery Engine  
**Release:** v1.0.0  

---

## 1. Backup Architecture & Invariants

DevForge AI maintains an integrated, verifiable backup subsystem. Every backup operation captures:
1. **Database Snapshot**:
   - **SQLite**: Live online backup using the atomic `sqlite3.Connection.backup()` API ensuring ACID consistency.
   - **PostgreSQL**: Consistent binary dump via `pg_dump -F c` with credentials passed via environment variables (no cleartext passwords in commands).
2. **Workspace Files**:
   - Gzip-compressed archive of all active user workspaces (`workspaces.tar.gz`), excluding `.git` bloat, virtual environments, and node modules.
3. **Cryptographic Integrity Manifest (`manifest.json`)**:
   - Records UTC timestamp, database engine, artifact file list, byte sizes, and SHA-256 hashes of every generated file.
4. **Audit Trail**:
   - Every backup and restore operation writes an immutable record to `AuditLog`.

---

## 2. Automated Backup Execution

### 2.1 Using Django Management Command
```bash
# Standard backup to default ./backups directory
python backend/manage.py backup_system

# Custom backup location with 60-day retention
python backend/manage.py backup_system --output-dir /var/backups/devforge --retention-days 60

# Database-only backup (skips workspaces)
python backend/manage.py backup_system --no-workspaces
```

### 2.2 Using Standalone Script
```bash
python scripts/backup.py --output-dir /mnt/storage/backups
```

### 2.3 Automated Cron Schedule
Add to crontab (`crontab -e`) to take daily backups at 02:00 UTC and retain them for 30 days:
```cron
0 2 * * * /opt/devforge/.venv/bin/python /opt/devforge/scripts/backup.py --output-dir /opt/devforge/backups --retention-days 30 >> /var/log/devforge-backup.log 2>&1
```

---

## 3. Safe Recovery Procedure

### 3.1 Strict Safety Invariants
- **Integrity Pre-check**: Restore **aborts immediately** if any artifact fails SHA-256 verification against `manifest.json`.
- **Dry-run by default**: Running `restore_system` without `--confirm` displays a full preview and exits without altering any database or filesystem state.
- **Emergency Snapshot**: Before applying changes, an emergency pre-restore copy of the existing database is created automatically (e.g. `database.sqlite3.pre_restore_<timestamp>.bak`).

### 3.2 Step-by-Step Restoration

#### Step 1: Inspect and Dry-Run
```bash
python scripts/restore.py backups/devforge_backup_20261117_092129
```
*Output:*
```
Verifying backup artifact integrity...
  [OK] database.sqlite3 SHA-256 verified.
  [OK] workspaces.tar.gz SHA-256 verified.

===============================================================
 RESTORE PREVIEW (DRY RUN - NO CHANGES APPLIED)
===============================================================
Backup Date:     2026-11-17T09:21:29Z
Database Engine: sqlite
Artifacts:       ['database', 'workspaces']
Target Database: /opt/devforge/backend/db.sqlite3
Target Workspaces: /opt/devforge/workspaces
===============================================================
WARNING: Restoring will overwrite existing database records and workspace files!
To apply this restore, execute again with: --confirm
```

#### Step 2: Execute Confirmed Restore
```bash
python scripts/restore.py backups/devforge_backup_20261117_092129 --confirm
```

---

## 4. Disaster Recovery Testing Protocol

To verify recovery readiness quarterly:
1. Spin up a clean staging container or sandbox VM.
2. Download the latest backup folder from your off-site backup storage.
3. Execute `python scripts/restore.py <backup_dir> --confirm`.
4. Run Django migrations check: `python backend/manage.py showmigrations`.
5. Execute the deep health check: `curl http://127.0.0.1:8000/api/health/detailed/`.
6. Verify that projects and workspace files match expectations.
