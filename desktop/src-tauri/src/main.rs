#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod local_agent;

#[tauri::command]
fn read_approved_workspace_file(approved_root: String, relative_path: String) -> Result<String, String> {
    let root = std::path::Path::new(&approved_root);
    let safe_path = local_agent::resolve_approved_path(root, &relative_path)?;
    std::fs::read_to_string(safe_path).map_err(|e| format!("Read error: {e}"))
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![read_approved_workspace_file])
        .run(tauri::generate_context!())
        .expect("error while running DevForge AI Tauri shell");
}

