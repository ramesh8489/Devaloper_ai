#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod audit;
mod commands;
mod local_agent;
mod permissions;
mod sync_engine;

use local_agent::LocalAgentState;

fn main() {
    let local_agent_state = LocalAgentState::new();

    tauri::Builder::default()
        .manage(local_agent_state)
        .invoke_handler(tauri::generate_handler![
            commands::get_agent_status,
            commands::approve_workspace_folder,
            commands::revoke_workspace_folder,
            commands::list_approved_folders,
            commands::list_local_files,
            commands::read_local_file,
            commands::write_local_file,
            commands::delete_local_file,
            commands::plan_workspace_sync,
            commands::get_audit_history,
        ])
        .run(tauri::generate_context!())
        .expect("error while running DevForge AI Tauri shell");
}
