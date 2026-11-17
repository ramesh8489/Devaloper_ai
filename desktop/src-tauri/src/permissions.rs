//! DevForge AI Desktop Agent — Security & Permission System
//! Enforces folder allowlists, prevents path traversal, detects symlink escapes,
//! and blocks access to sensitive system, personal, and credential locations.

use std::collections::HashSet;
use std::path::{Path, PathBuf};
use std::sync::RwLock;

/// List of sensitive sub-paths that the agent is strictly forbidden from accessing,
/// even if a parent folder is accidentally approved by a user.
const SENSITIVE_PATH_PATTERNS: &[&str] = &[
    ".ssh",
    ".aws",
    ".gnupg",
    ".azure",
    ".kube",
    ".docker",
    ".bash_history",
    ".zsh_history",
    "AppData/Local/Google/Chrome",
    "AppData/Local/Microsoft/Edge",
    "AppData/Roaming/Mozilla/Firefox",
    "AppData/Roaming/Opera",
    "AppData/Local/BraveSoftware",
    "id_rsa",
    "id_ed25519",
    "id_dsa",
    "credentials",
    "secrets.env",
    ".env",
];

/// Windows system directory stems forbidden from authorization.
#[cfg(windows)]
const FORBIDDEN_SYSTEM_ROOTS: &[&str] = &[
    "C:\\Windows",
    "C:\\Program Files",
    "C:\\Program Files (x86)",
    "C:\\ProgramData",
];

/// Checks if a path targets sensitive personal credentials or system files.
pub fn is_sensitive_path(path: &Path) -> bool {
    let path_str = path.to_string_lossy().replace('\\', "/");
    let lower = path_str.to_lowercase();

    for pattern in SENSITIVE_PATH_PATTERNS {
        if lower.contains(&pattern.to_lowercase()) {
            return true;
        }
    }

    #[cfg(windows)]
    {
        for sys_root in FORBIDDEN_SYSTEM_ROOTS {
            if path.starts_with(sys_root) {
                return true;
            }
        }
    }

    false
}

/// Validates that `requested` relative path strictly resolves within `approved_root`
/// without path traversal (`..`), null bytes, or escaping symlinks.
pub fn resolve_approved_path(approved_root: &Path, requested: &str) -> Result<PathBuf, String> {
    if requested.trim().is_empty() {
        return Err("Empty path is strictly forbidden.".to_string());
    }
    if requested.contains('\0') {
        return Err("Null bytes in path are forbidden.".to_string());
    }

    let req_path = Path::new(requested);
    if req_path.is_absolute() {
        return Err("Absolute filesystem paths are forbidden inside workspace.".to_string());
    }

    // Canonicalize approved root to resolve symlinks
    let root_canon = approved_root
        .canonicalize()
        .map_err(|e| format!("Approved workspace root cannot be resolved: {e}"))?;

    // Block sensitive system roots
    if is_sensitive_path(&root_canon) {
        return Err("Security violation: approved folder targets a sensitive or system directory.".to_string());
    }

    let target = root_canon.join(req_path);

    // If target exists, canonicalize to verify symlink containment
    if target.exists() {
        let target_canon = target
            .canonicalize()
            .map_err(|e| format!("Target path cannot be resolved: {e}"))?;

        if !target_canon.starts_with(&root_canon) {
            return Err("Security violation: path escapes approved project directory (symlink/traversal).".to_string());
        }

        if is_sensitive_path(&target_canon) {
            return Err("Security violation: target file resolves to a protected or sensitive credential.".to_string());
        }

        Ok(target_canon)
    } else {
        // For new files, verify parent directory containment
        let parent = target.parent().ok_or("Cannot resolve parent directory.")?;
        if parent.exists() {
            let parent_canon = parent
                .canonicalize()
                .map_err(|e| format!("Parent directory cannot be resolved: {e}"))?;

            if !parent_canon.starts_with(&root_canon) {
                return Err("Security violation: destination directory escapes approved project root.".to_string());
            }
        }

        if is_sensitive_path(&target) {
            return Err("Security violation: cannot create sensitive file inside workspace.".to_string());
        }

        Ok(target)
    }
}

/// Thread-safe allowlist of explicitly approved workspace directories.
#[derive(Debug, Default)]
pub struct WorkspaceAllowlist {
    approved_folders: RwLock<HashSet<PathBuf>>,
}

impl WorkspaceAllowlist {
    pub fn new() -> Self {
        Self {
            approved_folders: RwLock::new(HashSet::new()),
        }
    }

    /// Adds a directory to the approved allowlist after security validation.
    pub fn approve_folder(&self, folder_path: &Path) -> Result<PathBuf, String> {
        if !folder_path.exists() {
            return Err("Cannot approve folder: path does not exist.".to_string());
        }
        if !folder_path.is_dir() {
            return Err("Cannot approve folder: path is not a directory.".to_string());
        }

        let canon = folder_path
            .canonicalize()
            .map_err(|e| format!("Cannot canonicalize path: {e}"))?;

        if is_sensitive_path(&canon) {
            return Err("Security rejection: folder is or contains sensitive system credentials or personal data.".to_string());
        }

        let mut lock = self
            .approved_folders
            .write()
            .map_err(|e| format!("Lock poison error: {e}"))?;
        lock.insert(canon.clone());
        Ok(canon)
    }

    /// Revokes authorization for a folder.
    pub fn revoke_folder(&self, folder_path: &Path) -> Result<bool, String> {
        let canon = folder_path.canonicalize().unwrap_or_else(|_| folder_path.to_path_buf());
        let mut lock = self
            .approved_folders
            .write()
            .map_err(|e| format!("Lock poison error: {e}"))?;
        Ok(lock.remove(&canon))
    }

    /// Checks if a folder or any of its parents is in the approved allowlist.
    pub fn is_approved(&self, folder_path: &Path) -> bool {
        let Ok(canon) = folder_path.canonicalize() else {
            return false;
        };
        let Ok(lock) = self.approved_folders.read() else {
            return false;
        };

        for approved in lock.iter() {
            if canon.starts_with(approved) {
                return true;
            }
        }
        false
    }

    /// Lists all currently approved folders.
    pub fn list_approved(&self) -> Vec<String> {
        let Ok(lock) = self.approved_folders.read() else {
            return Vec::new();
        };
        lock.iter().map(|p| p.to_string_lossy().to_string()).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    #[test]
    fn test_resolve_approved_path_traversal_blocked() {
        let dir = tempdir().unwrap();
        let root = dir.path();

        let res = resolve_approved_path(root, "../../Windows/System32/cmd.exe");
        assert!(res.is_err());
        assert!(res.unwrap_err().contains("escapes approved project directory"));
    }

    #[test]
    fn test_resolve_approved_path_valid_subfile() {
        let dir = tempdir().unwrap();
        let root = dir.path();
        let subfile = root.join("src").join("main.rs");
        std::fs::create_dir_all(subfile.parent().unwrap()).unwrap();
        std::fs::write(&subfile, "fn main() {}").unwrap();

        let res = resolve_approved_path(root, "src/main.rs");
        assert!(res.is_ok());
        assert_eq!(res.unwrap(), subfile.canonicalize().unwrap());
    }

    #[test]
    fn test_sensitive_path_detection() {
        assert!(is_sensitive_path(Path::new("C:/Users/Admin/.ssh/id_rsa")));
        assert!(is_sensitive_path(Path::new("C:/Users/Admin/.aws/credentials")));
        assert!(is_sensitive_path(Path::new("C:/Users/Admin/AppData/Local/Google/Chrome/User Data")));
        assert!(!is_sensitive_path(Path::new("E:/Projects/my-web-app/src/index.html")));
    }

    #[test]
    fn test_allowlist_approve_and_revoke() {
        let allowlist = WorkspaceAllowlist::new();
        let dir = tempdir().unwrap();

        let approved = allowlist.approve_folder(dir.path()).unwrap();
        assert!(allowlist.is_approved(&approved));
        assert_eq!(allowlist.list_approved().len(), 1);

        let revoked = allowlist.revoke_folder(dir.path()).unwrap();
        assert!(revoked);
        assert!(!allowlist.is_approved(&approved));
        assert_eq!(allowlist.list_approved().len(), 0);
    }
}
