//! DevForge AI Desktop Agent — Workspace Synchronization Engine
//! Compares local filesystem entries with backend workspace files, detects changes,
//! identifies conflicts, and plans safe push/pull operations.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct FileMetadata {
    pub path: String,
    pub size_bytes: u64,
    pub sha256_hash: String,
    pub modified_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum SyncActionType {
    UploadToRemote,
    DownloadToLocal,
    Conflict,
    UpToDate,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SyncItemPlan {
    pub path: String,
    pub action: SyncActionType,
    pub local_hash: Option<String>,
    pub remote_hash: Option<String>,
    pub reason: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SyncPlanResult {
    pub items: Vec<SyncItemPlan>,
    pub to_upload_count: usize,
    pub to_download_count: usize,
    pub conflicts_count: usize,
    pub up_to_date_count: usize,
}

pub struct SyncEngine;

impl SyncEngine {
    /// Compares a list of local files against remote backend files to build a synchronization plan.
    pub fn plan_sync(
        local_files: &[FileMetadata],
        remote_files: &[FileMetadata],
        base_hashes: &std::collections::HashMap<String, String>,
    ) -> SyncPlanResult {
        let mut items = Vec::new();
        let mut local_map = std::collections::HashMap::new();
        for f in local_files {
            local_map.insert(f.path.clone(), f);
        }

        let mut remote_map = std::collections::HashMap::new();
        for f in remote_files {
            remote_map.insert(f.path.clone(), f);
        }

        // Union of all paths
        let mut all_paths: std::collections::BTreeSet<String> = std::collections::BTreeSet::new();
        for p in local_map.keys() {
            all_paths.insert(p.clone());
        }
        for p in remote_map.keys() {
            all_paths.insert(p.clone());
        }

        let mut to_upload_count = 0;
        let mut to_download_count = 0;
        let mut conflicts_count = 0;
        let mut up_to_date_count = 0;

        for path in all_paths {
            let l_opt = local_map.get(&path);
            let r_opt = remote_map.get(&path);
            let b_opt = base_hashes.get(&path);

            match (l_opt, r_opt) {
                (Some(local), Some(remote)) => {
                    if local.sha256_hash == remote.sha256_hash {
                        items.push(SyncItemPlan {
                            path: path.clone(),
                            action: SyncActionType::UpToDate,
                            local_hash: Some(local.sha256_hash.clone()),
                            remote_hash: Some(remote.sha256_hash.clone()),
                            reason: "Hashes match. File is in sync.".to_string(),
                        });
                        up_to_date_count += 1;
                    } else {
                        // Check baseline for conflict detection
                        let local_changed = b_opt.map_or(true, |base| base != &local.sha256_hash);
                        let remote_changed = b_opt.map_or(true, |base| base != &remote.sha256_hash);

                        if local_changed && remote_changed {
                            items.push(SyncItemPlan {
                                path: path.clone(),
                                action: SyncActionType::Conflict,
                                local_hash: Some(local.sha256_hash.clone()),
                                remote_hash: Some(remote.sha256_hash.clone()),
                                reason: "Conflict: modified both locally and on server since baseline.".to_string(),
                            });
                            conflicts_count += 1;
                        } else if local_changed {
                            items.push(SyncItemPlan {
                                path: path.clone(),
                                action: SyncActionType::UploadToRemote,
                                local_hash: Some(local.sha256_hash.clone()),
                                remote_hash: Some(remote.sha256_hash.clone()),
                                reason: "Local modification detected; ready to push.".to_string(),
                            });
                            to_upload_count += 1;
                        } else {
                            items.push(SyncItemPlan {
                                path: path.clone(),
                                action: SyncActionType::DownloadToLocal,
                                local_hash: Some(local.sha256_hash.clone()),
                                remote_hash: Some(remote.sha256_hash.clone()),
                                reason: "Remote modification detected; ready to pull.".to_string(),
                            });
                            to_download_count += 1;
                        }
                    }
                }
                (Some(local), None) => {
                    items.push(SyncItemPlan {
                        path: path.clone(),
                        action: SyncActionType::UploadToRemote,
                        local_hash: Some(local.sha256_hash.clone()),
                        remote_hash: None,
                        reason: "New local file; ready to push.".to_string(),
                    });
                    to_upload_count += 1;
                }
                (None, Some(remote)) => {
                    items.push(SyncItemPlan {
                        path: path.clone(),
                        action: SyncActionType::DownloadToLocal,
                        local_hash: None,
                        remote_hash: Some(remote.sha256_hash.clone()),
                        reason: "New remote file; ready to pull.".to_string(),
                    });
                    to_download_count += 1;
                }
                (None, None) => unreachable!(),
            }
        }

        SyncPlanResult {
            items,
            to_upload_count,
            to_download_count,
            conflicts_count,
            up_to_date_count,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_sync_plan_identical_files_up_to_date() {
        let local = vec![FileMetadata {
            path: "index.html".to_string(),
            size_bytes: 100,
            sha256_hash: "hash123".to_string(),
            modified_at: "2026-11-17T00:00:00Z".to_string(),
        }];
        let remote = local.clone();
        let base = std::collections::HashMap::new();

        let plan = SyncEngine::plan_sync(&local, &remote, &base);
        assert_eq!(plan.up_to_date_count, 1);
        assert_eq!(plan.conflicts_count, 0);
        assert_eq!(plan.to_upload_count, 0);
    }

    #[test]
    fn test_sync_plan_detects_conflict() {
        let local = vec![FileMetadata {
            path: "app.py".to_string(),
            size_bytes: 200,
            sha256_hash: "local_hash_999".to_string(),
            modified_at: "2026-11-17T01:00:00Z".to_string(),
        }];
        let remote = vec![FileMetadata {
            path: "app.py".to_string(),
            size_bytes: 250,
            sha256_hash: "remote_hash_888".to_string(),
            modified_at: "2026-11-17T02:00:00Z".to_string(),
        }];
        let mut base = std::collections::HashMap::new();
        base.insert("app.py".to_string(), "base_hash_000".to_string());

        let plan = SyncEngine::plan_sync(&local, &remote, &base);
        assert_eq!(plan.conflicts_count, 1);
        assert_eq!(plan.items[0].action, SyncActionType::Conflict);
    }
}
