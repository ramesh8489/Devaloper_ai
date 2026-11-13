//! DevForge AI Tauri 2 Local Agent Preparation (Phase 1)
//! Enforces strict canonicalized directory sandboxing before any local file read.

use serde::Serialize;
use std::path::{Path, PathBuf};

#[derive(Debug, Serialize)]
pub struct LocalWorkspaceEntry {
    pub path: String,
    pub is_dir: bool,
    pub size_bytes: u64,
}

/// Validates that `requested` resolves strictly inside `approved_root`.
pub fn resolve_approved_path(approved_root: &Path, requested: &str) -> Result<PathBuf, String> {
    if requested.trim().is_empty() {
        return Err("Empty path is forbidden.".to_string());
    }
    let req_path = Path::new(requested);
    if req_path.is_absolute() {
        return Err("Absolute paths are forbidden in DevForge local workspaces.".to_string());
    }

    let root_canon = approved_root
        .canonicalize()
        .map_err(|e| format!("Approved workspace root unavailable: {e}"))?;
    let target = root_canon.join(req_path);
    let target_canon = target
        .canonicalize()
        .map_err(|e| format!("Target file unavailable: {e}"))?;

    if !target_canon.starts_with(&root_canon) {
        return Err("Security violation: path escapes approved project directory.".to_string());
    }
    Ok(target_canon)
}

