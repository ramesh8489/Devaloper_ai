//! DevForge AI Desktop Agent — Local Audit Logging
//! Tracks all filesystem operations, folder approvals, revocations, and synchronization events.

use chrono::Utc;
use serde::{Deserialize, Serialize};
use std::sync::RwLock;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuditEntry {
    pub id: String,
    pub timestamp: String,
    pub action: String,
    pub path: String,
    pub status: String,
    pub details: String,
    pub actor: String,
}

#[derive(Debug, Default)]
pub struct AuditLog {
    entries: RwLock<Vec<AuditEntry>>,
    max_entries: usize,
}

impl AuditLog {
    pub fn new() -> Self {
        Self {
            entries: RwLock::new(Vec::with_capacity(200)),
            max_entries: 200,
        }
    }

    pub fn record(
        &self,
        action: &str,
        path: &str,
        status: &str,
        details: &str,
        actor: &str,
    ) {
        let entry = AuditEntry {
            id: format!("audit-{}", Utc::now().timestamp_nanos_opt().unwrap_or(0)),
            timestamp: Utc::now().to_rfc3339(),
            action: action.to_string(),
            path: path.to_string(),
            status: status.to_string(),
            details: details.to_string(),
            actor: actor.to_string(),
        };

        if let Ok(mut lock) = self.entries.write() {
            if lock.len() >= self.max_entries {
                lock.remove(0);
            }
            lock.push(entry);
        }
    }

    pub fn get_recent(&self, limit: usize) -> Vec<AuditEntry> {
        if let Ok(lock) = self.entries.read() {
            let start = lock.len().saturating_sub(limit);
            let mut slice: Vec<AuditEntry> = lock[start..].to_vec();
            slice.reverse();
            slice
        } else {
            Vec::new()
        }
    }
}
