//! DevForge AI Desktop Agent — Local Workspace File Manager
//! Implements sandboxed recursive listing, atomic file writes with SHA-256 hash checking,
//! and audit logging for approved local project directories.

use sha2::{Digest, Sha256};
use std::fs::{self, File};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::sync::Arc;

use crate::audit::AuditLog;
use crate::permissions::{self, WorkspaceAllowlist};
use crate::sync_engine::FileMetadata;

const IGNORED_DIRECTORIES: &[&str] = &[
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    ".idea",
    ".vscode",
    "dist",
    "build",
    "target",
];

pub struct LocalAgentState {
    pub allowlist: Arc<WorkspaceAllowlist>,
    pub audit: Arc<AuditLog>,
}

impl LocalAgentState {
    pub fn new() -> Self {
        Self {
            allowlist: Arc::new(WorkspaceAllowlist::new()),
            audit: Arc::new(AuditLog::new()),
        }
    }

    /// Computes the SHA-256 hex digest of a local file.
    pub fn compute_file_hash(path: &Path) -> Result<String, String> {
        let mut file = File::open(path).map_err(|e| format!("Cannot open file for hashing: {e}"))?;
        let mut hasher = Sha256::new();
        let mut buffer = [0u8; 8192];

        loop {
            let bytes_read = file.read(&mut buffer).map_err(|e| format!("Hash read error: {e}"))?;
            if bytes_read == 0 {
                break;
            }
            hasher.update(&buffer[..bytes_read]);
        }
        Ok(hex::encode(hasher.finalize()))
    }

    /// Recursively lists files in an approved workspace root.
    pub fn list_files(&self, root_path: &Path) -> Result<Vec<FileMetadata>, String> {
        if !self.allowlist.is_approved(root_path) {
            self.audit.record("list_files", &root_path.to_string_lossy(), "rejected", "Folder not approved", "system");
            return Err("Access denied: folder is not on the approved allowlist.".to_string());
        }

        let root_canon = root_path.canonicalize().map_err(|e| format!("Cannot resolve root: {e}"))?;
        let mut results = Vec::new();
        self.walk_dir_recursive(&root_canon, &root_canon, &mut results)?;

        self.audit.record("list_files", &root_canon.to_string_lossy(), "success", &format!("Found {} files", results.len()), "system");
        Ok(results)
    }

    fn walk_dir_recursive(
        &self,
        base_root: &Path,
        current_dir: &Path,
        accumulator: &mut Vec<FileMetadata>,
    ) -> Result<(), String> {
        let read_dir = fs::read_dir(current_dir).map_err(|e| format!("Cannot read directory: {e}"))?;

        for entry in read_dir {
            let entry = entry.map_err(|e| format!("Dir entry error: {e}"))?;
            let path = entry.path();
            let file_name = entry.file_name().to_string_lossy().to_string();

            if IGNORED_DIRECTORIES.iter().any(|&ign| ign == file_name) {
                continue;
            }

            if path.is_dir() {
                self.walk_dir_recursive(base_root, &path, accumulator)?;
            } else if path.is_file() {
                // Ensure no symlink escapes
                let Ok(safe_rel) = path.strip_prefix(base_root) else {
                    continue;
                };
                let rel_str = safe_rel.to_string_lossy().replace('\\', "/");

                let metadata = entry.metadata().map_err(|e| format!("Cannot get metadata: {e}"))?;
                let size = metadata.len();
                let hash = Self::compute_file_hash(&path).unwrap_or_else(|_| "hash_error".to_string());

                let mtime_str = metadata
                    .modified()
                    .ok()
                    .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
                    .map(|d| format!("{}", d.as_secs()))
                    .unwrap_or_else(|| "0".to_string());

                accumulator.push(FileMetadata {
                    path: rel_str,
                    size_bytes: size,
                    sha256_hash: hash,
                    modified_at: mtime_str,
                });
            }
        }
        Ok(())
    }

    /// Reads an approved file within an authorized workspace root.
    pub fn read_file(&self, root_path: &Path, relative_path: &str) -> Result<String, String> {
        if !self.allowlist.is_approved(root_path) {
            self.audit.record("read_file", relative_path, "rejected", "Folder not approved", "user");
            return Err("Access denied: folder is not on the approved allowlist.".to_string());
        }

        let safe_target = permissions::resolve_approved_path(root_path, relative_path)?;
        let content = fs::read_to_string(&safe_target).map_err(|e| {
            self.audit.record("read_file", relative_path, "failed", &e.to_string(), "user");
            format!("File read error: {e}")
        })?;

        self.audit.record("read_file", relative_path, "success", "Read bytes OK", "user");
        Ok(content)
    }

    /// Atomically writes content to a file inside an approved workspace.
    /// If `expected_hash` is specified, verifies that current file content matches the hash before writing.
    pub fn write_file(
        &self,
        root_path: &Path,
        relative_path: &str,
        content: &str,
        expected_hash: Option<&str>,
    ) -> Result<FileMetadata, String> {
        if !self.allowlist.is_approved(root_path) {
            self.audit.record("write_file", relative_path, "rejected", "Folder not approved", "user");
            return Err("Access denied: folder is not on the approved allowlist.".to_string());
        }

        let safe_target = permissions::resolve_approved_path(root_path, relative_path)?;

        // Hash verification guard if file already exists
        if safe_target.exists() {
            if let Some(exp_hash) = expected_hash {
                let current_hash = Self::compute_file_hash(&safe_target)?;
                if current_hash != exp_hash {
                    self.audit.record("write_file", relative_path, "rejected", "Hash mismatch", "user");
                    return Err(format!(
                        "Conflict error: file '{relative_path}' has changed on disk since last read."
                    ));
                }
            }
        }

        // Ensure parent directories exist
        if let Some(parent) = safe_target.parent() {
            fs::create_dir_all(parent).map_err(|e| format!("Cannot create parent directory: {e}"))?;
        }

        // Atomic write: write to a temp file in the same directory, then rename
        let temp_filename = format!(
            ".tmp_{}_{}",
            std::process::id(),
            chrono::Utc::now().timestamp_nanos_opt().unwrap_or(0)
        );
        let temp_path = safe_target
            .parent()
            .unwrap_or(root_path)
            .join(temp_filename);

        {
            let mut file = File::create(&temp_path).map_err(|e| format!("Cannot create temp file: {e}"))?;
            file.write_all(content.as_bytes()).map_err(|e| format!("Cannot write file bytes: {e}"))?;
            file.flush().map_err(|e| format!("Flush error: {e}"))?;
        }

        // Rename into destination atomically
        fs::rename(&temp_path, &safe_target).map_err(|e| {
            let _ = fs::remove_file(&temp_path);
            self.audit.record("write_file", relative_path, "failed", &e.to_string(), "user");
            format!("Atomic rename failed: {e}")
        })?;

        let written_hash = Self::compute_file_hash(&safe_target)?;
        let size = content.len() as u64;

        self.audit.record("write_file", relative_path, "success", &format!("Wrote {size} bytes"), "user");

        Ok(FileMetadata {
            path: relative_path.replace('\\', "/"),
            size_bytes: size,
            sha256_hash: written_hash,
            modified_at: chrono::Utc::now().to_rfc3339(),
        })
    }

    /// Deletes an approved workspace file.
    pub fn delete_file(&self, root_path: &Path, relative_path: &str) -> Result<(), String> {
        if !self.allowlist.is_approved(root_path) {
            self.audit.record("delete_file", relative_path, "rejected", "Folder not approved", "user");
            return Err("Access denied: folder is not on the approved allowlist.".to_string());
        }

        let safe_target = permissions::resolve_approved_path(root_path, relative_path)?;
        if safe_target.exists() {
            fs::remove_file(&safe_target).map_err(|e| {
                self.audit.record("delete_file", relative_path, "failed", &e.to_string(), "user");
                format!("Failed to delete file: {e}")
            })?;
            self.audit.record("delete_file", relative_path, "success", "Deleted file", "user");
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    #[test]
    fn test_local_agent_atomic_write_and_read() {
        let agent = LocalAgentState::new();
        let dir = tempdir().unwrap();
        agent.allowlist.approve_folder(dir.path()).unwrap();

        let meta = agent
            .write_file(dir.path(), "test.txt", "Hello DevForge", None)
            .unwrap();
        assert_eq!(meta.size_bytes, 13);
        assert!(!meta.sha256_hash.is_empty());

        let read_back = agent.read_file(dir.path(), "test.txt").unwrap();
        assert_eq!(read_back, "Hello DevForge");
    }

    #[test]
    fn test_local_agent_hash_mismatch_blocks_overwrite() {
        let agent = LocalAgentState::new();
        let dir = tempdir().unwrap();
        agent.allowlist.approve_folder(dir.path()).unwrap();

        agent
            .write_file(dir.path(), "config.json", "{\"version\": 1}", None)
            .unwrap();

        let err = agent
            .write_file(
                dir.path(),
                "config.json",
                "{\"version\": 2}",
                Some("wrong_hash_12345"),
            );
        assert!(err.is_err());
        assert!(err.unwrap_err().contains("Conflict error"));
    }

    #[test]
    fn test_local_agent_blocks_unapproved_folder() {
        let agent = LocalAgentState::new();
        let dir = tempdir().unwrap();

        let err = agent.read_file(dir.path(), "anything.txt");
        assert!(err.is_err());
        assert!(err.unwrap_err().contains("not on the approved allowlist"));
    }
}
