//! DevForge AI Desktop Agent — Tauri 2 IPC Command Handlers
//! Exposes sandboxed local agent functions to the React frontend.

use serde::Serialize;
use std::collections::HashMap;
use std::path::Path;
use tauri::State;

use crate::audit::AuditEntry;
use crate::local_agent::LocalAgentState;
use crate::sync_engine::{FileMetadata, SyncEngine, SyncPlanResult};

#[derive(Debug, Serialize)]
pub struct AgentStatus {
    pub is_running: bool,
    pub approved_folders_count: usize,
    pub platform: String,
    pub version: String,
}

#[tauri::command]
pub fn get_agent_status(state: State<LocalAgentState>) -> AgentStatus {
    AgentStatus {
        is_running: true,
        approved_folders_count: state.allowlist.list_approved().len(),
        platform: std::env::consts::OS.to_string(),
        version: "0.2.0".to_string(),
    }
}

#[tauri::command]
pub fn approve_workspace_folder(
    state: State<LocalAgentState>,
    folder_path: String,
) -> Result<String, String> {
    let path = Path::new(&folder_path);
    let approved = state.allowlist.approve_folder(path)?;
    state.audit.record("approve_folder", &approved.to_string_lossy(), "success", "Folder approved by user", "user");
    Ok(approved.to_string_lossy().to_string())
}

#[tauri::command]
pub fn revoke_workspace_folder(
    state: State<LocalAgentState>,
    folder_path: String,
) -> Result<bool, String> {
    let path = Path::new(&folder_path);
    let removed = state.allowlist.revoke_folder(path)?;
    state.audit.record("revoke_folder", &folder_path, "success", "Folder revoked by user", "user");
    Ok(removed)
}

#[tauri::command]
pub fn list_approved_folders(state: State<LocalAgentState>) -> Vec<String> {
    state.allowlist.list_approved()
}

#[tauri::command]
pub fn list_local_files(
    state: State<LocalAgentState>,
    root_path: String,
) -> Result<Vec<FileMetadata>, String> {
    let path = Path::new(&root_path);
    state.list_files(path)
}

#[tauri::command]
pub fn read_local_file(
    state: State<LocalAgentState>,
    root_path: String,
    relative_path: String,
) -> Result<String, String> {
    let path = Path::new(&root_path);
    state.read_file(path, &relative_path)
}

#[tauri::command]
pub fn write_local_file(
    state: State<LocalAgentState>,
    root_path: String,
    relative_path: String,
    content: String,
    expected_hash: Option<String>,
) -> Result<FileMetadata, String> {
    let path = Path::new(&root_path);
    state.write_file(path, &relative_path, &content, expected_hash.as_deref())
}

#[tauri::command]
pub fn delete_local_file(
    state: State<LocalAgentState>,
    root_path: String,
    relative_path: String,
) -> Result<(), String> {
    let path = Path::new(&root_path);
    state.delete_file(path, &relative_path)
}

#[tauri::command]
pub fn plan_workspace_sync(
    state: State<LocalAgentState>,
    root_path: String,
    remote_files: Vec<FileMetadata>,
    base_hashes: HashMap<String, String>,
) -> Result<SyncPlanResult, String> {
    let path = Path::new(&root_path);
    let local_files = state.list_files(path)?;
    let plan = SyncEngine::plan_sync(&local_files, &remote_files, &base_hashes);
    state.audit.record(
        "plan_sync",
        &root_path,
        "success",
        &format!("Planned sync: {} up, {} down, {} conflicts", plan.to_upload_count, plan.to_download_count, plan.conflicts_count),
        "system",
    );
    Ok(plan)
}

#[tauri::command]
pub fn get_audit_history(
    state: State<LocalAgentState>,
    limit: Option<usize>,
) -> Vec<AuditEntry> {
    state.audit.get_recent(limit.unwrap_or(50))
}
