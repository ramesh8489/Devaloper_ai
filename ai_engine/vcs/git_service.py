"""DevForge AI Git Service orchestrating repository operations, checkpoints, and safe rollbacks."""

from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path
from typing import Sequence

from ai_engine.code_generation.workspace_manager import PROTECTED_SECRET_PATTERNS
from ai_engine.vcs.contracts import (
    CheckpointInfo,
    CheckpointTrigger,
    FileChangeType,
    GitCommitInfo,
    GitDiffEntry,
    GitRepoStatus,
    RollbackPreview,
    RollbackResult,
)
from ai_engine.vcs.exceptions import (
    DirtyWorkingTreeError,
    GitRepositoryNotFoundError,
    InvalidCheckpointError,
    RollbackFailedError,
    VCSError,
)
from ai_engine.vcs.git_cli import GitCLI

logger = logging.getLogger(__name__)

DEFAULT_GITIGNORE_CONTENT = """# DevForge AI Default Workspace Ignores
# Secrets & Credentials (Strict Protection)
.env
.env.*
*.pem
*.key
*.cert
*secret*
*credentials*
*private_key*
*id_rsa*
*.p12

# Python artifacts
__pycache__/
*.py[cod]
*$py.class
*.so
.venv/
venv/
env/
.pytest_cache/
.coverage
htmlcov/

# Node.js artifacts
node_modules/
dist/
dist-ssr/
*.local
npm-debug.log*
yarn-debug.log*
yarn-error.log*

# OS & Editor files
.DS_Store
Thumbs.db
.vscode/
.idea/
"""


class GitService:
    """Core VCS engine for Git status, history, diffs, checkpoints, and safe rollbacks."""

    def __init__(self, cli: GitCLI | None = None) -> None:
        self.cli = cli or GitCLI()

    def is_git_repository(self, repo_dir: Path) -> bool:
        """Checks whether repo_dir contains an initialized Git work tree."""
        if not repo_dir.exists() or not repo_dir.is_dir():
            return False
        git_dir = repo_dir / ".git"
        if not git_dir.exists():
            return False
        try:
            res = self.cli.run(["rev-parse", "--is-inside-work-tree"], cwd=repo_dir, check=False)
            return res.returncode == 0 and res.stdout.strip() == "true"
        except Exception:
            return False

    def init_repository(
        self,
        repo_dir: Path,
        *,
        initial_message: str = "Initial project commit",
        user_name: str = "DevForge AI",
        user_email: str = "agent@devforge.local",
    ) -> GitRepoStatus:
        """
        Initializes a Git repository in repo_dir, installs safe default .gitignore,
        and creates an initial commit if repository is empty.
        """
        repo_dir.mkdir(parents=True, exist_ok=True)

        if not self.is_git_repository(repo_dir):
            # Try git init -b main; if unsupported by git version, fallback to git init
            res = self.cli.run(["init", "-b", "main"], cwd=repo_dir, check=False)
            if res.returncode != 0:
                self.cli.run(["init"], cwd=repo_dir)
                self.cli.run(["checkout", "-b", "main"], cwd=repo_dir, check=False)

        # Set local repository author configs
        self.cli.run(["config", "user.name", user_name], cwd=repo_dir)
        self.cli.run(["config", "user.email", user_email], cwd=repo_dir)

        # Ensure safe default .gitignore exists
        gitignore_path = repo_dir / ".gitignore"
        if not gitignore_path.exists():
            gitignore_path.write_text(DEFAULT_GITIGNORE_CONTENT, encoding="utf-8")

        # Stage files and create initial commit if empty
        status = self.get_status(repo_dir)
        if status.total_commits == 0:
            self.cli.run(["add", "."], cwd=repo_dir)
            # Check if there is anything to commit
            status_after_add = self.get_status(repo_dir)
            if status_after_add.staged_files:
                self.cli.run(
                    ["commit", "-m", initial_message],
                    cwd=repo_dir,
                    extra_env={"GIT_AUTHOR_NAME": user_name, "GIT_AUTHOR_EMAIL": user_email},
                )
            else:
                # Create empty initial commit so HEAD exists
                self.cli.run(
                    ["commit", "--allow-empty", "-m", initial_message],
                    cwd=repo_dir,
                    extra_env={"GIT_AUTHOR_NAME": user_name, "GIT_AUTHOR_EMAIL": user_email},
                )

        return self.get_status(repo_dir)

    def get_status(self, repo_dir: Path) -> GitRepoStatus:
        """Returns structured repository status (branch, staged, unstaged, untracked, commits)."""
        if not self.is_git_repository(repo_dir):
            return GitRepoStatus(is_git_repo=False, is_clean=True, total_commits=0)

        # 1. Get current branch
        branch_res = self.cli.run(["rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_dir, check=False)
        branch = branch_res.stdout.strip() or "main"

        # 2. Check total commits and HEAD info
        count_res = self.cli.run(["rev-list", "--count", "HEAD"], cwd=repo_dir, check=False)
        total_commits = int(count_res.stdout.strip()) if count_res.returncode == 0 and count_res.stdout.strip().isdigit() else 0

        head_commit = None
        head_commit_short = None
        head_commit_message = None

        if total_commits > 0:
            head_res = self.cli.run(["log", "-1", "--format=%H%x1f%h%x1f%s"], cwd=repo_dir, check=False)
            if head_res.returncode == 0 and head_res.stdout.strip():
                parts = head_res.stdout.strip().split("\x1f")
                if len(parts) >= 3:
                    head_commit, head_commit_short, head_commit_message = parts[0], parts[1], parts[2]

        # 3. Parse porcelain status
        status_res = self.cli.run(["status", "--porcelain=v1"], cwd=repo_dir, check=False)
        staged_files: list[str] = []
        unstaged_files: list[str] = []
        untracked_files: list[str] = []

        if status_res.returncode == 0:
            for line in status_res.stdout.splitlines():
                if len(line) < 3:
                    continue
                index_status = line[0]
                worktree_status = line[1]
                file_path = line[3:].strip()
                if " -> " in file_path:
                    file_path = file_path.split(" -> ")[-1].strip()

                if index_status == "?" and worktree_status == "?":
                    untracked_files.append(file_path)
                else:
                    if index_status in ("M", "A", "D", "R", "C"):
                        staged_files.append(file_path)
                    if worktree_status in ("M", "D"):
                        unstaged_files.append(file_path)

        is_clean = len(staged_files) == 0 and len(unstaged_files) == 0 and len(untracked_files) == 0

        return GitRepoStatus(
            is_git_repo=True,
            branch=branch,
            head_commit=head_commit,
            head_commit_short=head_commit_short,
            head_commit_message=head_commit_message,
            is_clean=is_clean,
            staged_files=staged_files,
            unstaged_files=unstaged_files,
            untracked_files=untracked_files,
            total_commits=total_commits,
        )

    def get_commit_history(self, repo_dir: Path, *, max_count: int = 50) -> list[GitCommitInfo]:
        """Returns structured commit history from HEAD backwards."""
        if not self.is_git_repository(repo_dir):
            return []

        status = self.get_status(repo_dir)
        if status.total_commits == 0:
            return []

        # Format: %H (hash), %h (short), %an (author name), %ae (author email), %aI (ISO timestamp), %P (parents), %B (full message), %x1e (record sep)
        log_format = "%H%x1f%h%x1f%an%x1f%ae%x1f%aI%x1f%P%x1f%B%x1e"
        res = self.cli.run(
            ["log", f"-n{max_count}", f"--format={log_format}"],
            cwd=repo_dir,
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []

        commits: list[GitCommitInfo] = []
        raw_records = res.stdout.split("\x1e")
        for rec in raw_records:
            rec = rec.strip()
            if not rec:
                continue
            fields = rec.split("\x1f")
            if len(fields) >= 7:
                parents = [p for p in fields[5].strip().split() if p]
                commits.append(
                    GitCommitInfo(
                        commit_hash=fields[0].strip(),
                        short_hash=fields[1].strip(),
                        author_name=fields[2].strip(),
                        author_email=fields[3].strip(),
                        timestamp=fields[4].strip(),
                        message=fields[6].strip(),
                        parent_hashes=parents,
                    )
                )

        return commits

    def get_diff(
        self,
        repo_dir: Path,
        *,
        file_path: str | None = None,
        commit_a: str | None = None,
        commit_b: str | None = None,
    ) -> list[GitDiffEntry]:
        """
        Calculates file-level diffs.
        If commit_a and commit_b are provided: diffs between commit_a and commit_b.
        If only commit_a: diffs commit_a against its parent.
        If neither: diffs working tree against HEAD.
        """
        if not self.is_git_repository(repo_dir):
            return []

        cmd = ["diff", "-U3"]
        if commit_a and commit_b:
            cmd.extend([commit_a, commit_b])
        elif commit_a:
            cmd.extend([f"{commit_a}^!", commit_a])
        else:
            cmd.append("HEAD")

        if file_path:
            cmd.extend(["--", file_path])

        res = self.cli.run(cmd, cwd=repo_dir, check=False)
        if res.returncode != 0:
            # Fallback if HEAD doesn't exist yet or commit has no parent
            if not commit_a and not commit_b:
                res = self.cli.run(["diff", "-U3"], cwd=repo_dir, check=False)
            elif commit_a and not commit_b:
                res = self.cli.run(["show", "-U3", "--format=", commit_a], cwd=repo_dir, check=False)

        raw_diff = res.stdout or ""
        return self._parse_diff_output(raw_diff)

    def _parse_diff_output(self, raw_diff: str) -> list[GitDiffEntry]:
        """Parses unified diff output into structured GitDiffEntry list."""
        if not raw_diff.strip():
            return []

        entries: list[GitDiffEntry] = []
        file_diffs = re.split(r"(?=^diff --git )", raw_diff, flags=re.MULTILINE)

        for chunk in file_diffs:
            chunk = chunk.strip()
            if not chunk or not chunk.startswith("diff --git"):
                continue

            header_match = re.search(r"^diff --git a/(.*?) b/(.*?)$", chunk, re.MULTILINE)
            if not header_match:
                continue

            old_file = header_match.group(1).strip()
            new_file = header_match.group(2).strip()

            change_type = FileChangeType.MODIFIED
            if "new file mode" in chunk:
                change_type = FileChangeType.ADDED
            elif "deleted file mode" in chunk:
                change_type = FileChangeType.DELETED
            elif "rename from" in chunk:
                change_type = FileChangeType.RENAMED

            additions = 0
            deletions = 0
            for line in chunk.splitlines():
                if line.startswith("+") and not line.startswith("+++"):
                    additions += 1
                elif line.startswith("-") and not line.startswith("---"):
                    deletions += 1

            entries.append(
                GitDiffEntry(
                    file_path=new_file,
                    old_path=old_file if change_type == FileChangeType.RENAMED else None,
                    change_type=change_type,
                    diff_content=chunk,
                    additions=additions,
                    deletions=deletions,
                )
            )

        return entries

    def create_checkpoint(
        self,
        repo_dir: Path,
        *,
        project_id: str,
        trigger_reason: CheckpointTrigger,
        message: str,
        user_id: str,
        associated_id: str | None = None,
    ) -> CheckpointInfo:
        """
        Creates a version control checkpoint:
        1. Ensures repository is initialized.
        2. Verifies working tree and stages non-secret files.
        3. Commits if changes exist or uses current HEAD.
        4. Creates a lightweight checkpoint tag.
        5. Returns structured CheckpointInfo.
        """
        if not self.is_git_repository(repo_dir):
            self.init_repository(repo_dir)

        checkpoint_uuid = str(uuid.uuid4())
        short_id = checkpoint_uuid[:8]
        tag_name = f"checkpoint-{short_id}"

        # Stage files (respecting .gitignore)
        self.cli.run(["add", "-A", "."], cwd=repo_dir)

        # Check status after staging
        status = self.get_status(repo_dir)
        commit_message = f"[DevForge Checkpoint] {trigger_reason.value}: {message.strip()}"

        if status.staged_files:
            commit_res = self.cli.run(
                ["commit", "-m", commit_message],
                cwd=repo_dir,
                extra_env={"GIT_AUTHOR_NAME": "DevForge AI", "GIT_AUTHOR_EMAIL": "agent@devforge.local"},
            )
            # Refresh status for commit hash
            status = self.get_status(repo_dir)
        elif status.total_commits == 0:
            # First commit was empty
            self.cli.run(
                ["commit", "--allow-empty", "-m", commit_message],
                cwd=repo_dir,
            )
            status = self.get_status(repo_dir)

        head_hash = status.head_commit or ""
        short_hash = status.head_commit_short or head_hash[:8]

        # Tag the commit
        self.cli.run(["tag", "-f", tag_name, head_hash], cwd=repo_dir)

        # Determine affected files in this commit
        affected_files: list[str] = []
        if status.total_commits > 1:
            diff_res = self.cli.run(
                ["diff-tree", "--no-commit-id", "--name-only", "-r", head_hash],
                cwd=repo_dir,
                check=False,
            )
            if diff_res.returncode == 0 and diff_res.stdout.strip():
                affected_files = [f.strip() for f in diff_res.stdout.strip().splitlines() if f.strip()]
        else:
            ls_res = self.cli.run(["ls-tree", "-r", "--name-only", head_hash], cwd=repo_dir, check=False)
            if ls_res.returncode == 0 and ls_res.stdout.strip():
                affected_files = [f.strip() for f in ls_res.stdout.strip().splitlines() if f.strip()]

        from django.utils import timezone
        created_at = timezone.now().isoformat()

        return CheckpointInfo(
            checkpoint_id=checkpoint_uuid,
            project_id=str(project_id),
            commit_hash=head_hash,
            short_hash=short_hash,
            tag_name=tag_name,
            trigger_reason=trigger_reason,
            message=message,
            created_at=created_at,
            user_id=str(user_id),
            associated_id=associated_id,
            affected_files=affected_files,
        )

    def preview_rollback(
        self,
        repo_dir: Path,
        *,
        target_commit: str,
        target_checkpoint_id: str,
    ) -> RollbackPreview:
        """
        Pre-flight analysis before rollback:
        Checks dirty tree, calculates affected files, and generates unified diff against target commit.
        """
        if not self.is_git_repository(repo_dir):
            raise GitRepositoryNotFoundError(f"Directory '{repo_dir}' is not a Git repository.")

        # Verify target commit exists
        check_res = self.cli.run(["cat-file", "-e", f"{target_commit}^{{commit}}"], cwd=repo_dir, check=False)
        if check_res.returncode != 0:
            raise InvalidCheckpointError(f"Target commit '{target_commit}' does not exist in repository.")

        status = self.get_status(repo_dir)
        current_commit = status.head_commit or ""
        current_short = status.head_commit_short or current_commit[:8]

        # Target commit message
        target_msg_res = self.cli.run(["log", "-1", "--format=%s", target_commit], cwd=repo_dir, check=False)
        target_message = target_msg_res.stdout.strip() if target_msg_res.returncode == 0 else ""

        # Uncommitted changes check
        has_uncommitted = not status.is_clean
        warning_message = ""
        safe_to_rollback = True

        if has_uncommitted:
            safe_to_rollback = False
            warning_message = (
                f"Working tree has uncommitted modifications ({len(status.staged_files) + len(status.unstaged_files)} modified, "
                f"{len(status.untracked_files)} untracked). Please commit or checkpoint your current changes before rolling back."
            )

        # Calculate affected files between current HEAD and target commit
        diff_names_res = self.cli.run(
            ["diff", "--name-only", "HEAD", target_commit],
            cwd=repo_dir,
            check=False,
        )
        affected_files: list[str] = []
        if diff_names_res.returncode == 0 and diff_names_res.stdout.strip():
            affected_files = [f.strip() for f in diff_names_res.stdout.strip().splitlines() if f.strip()]

        # Generate unified diffs
        diffs = self.get_diff(repo_dir, commit_a="HEAD", commit_b=target_commit)

        return RollbackPreview(
            target_checkpoint_id=target_checkpoint_id,
            target_commit=target_commit,
            target_commit_short=target_commit[:8],
            target_commit_message=target_message,
            current_commit=current_commit,
            current_commit_short=current_short,
            affected_files=affected_files,
            diffs=diffs,
            has_uncommitted_changes=has_uncommitted,
            safe_to_rollback=safe_to_rollback,
            warning_message=warning_message,
        )

    def safe_rollback(
        self,
        repo_dir: Path,
        *,
        project_id: str,
        target_commit: str,
        user_id: str,
        target_checkpoint_id: str,
        force_dirty_stash: bool = False,
    ) -> RollbackResult:
        """
        Executes a safe, non-destructive rollback:
        1. Verifies working tree. If dirty and not force_dirty_stash, raises DirtyWorkingTreeError.
        2. Automatically creates a PRE_ROLLBACK safety checkpoint of the current state.
        3. Restores file tree to target_commit using non-destructive checkout (`git checkout target_commit -- .`).
        4. Creates a new rollback commit, preserving full git lineage and allowing rollback reversal.
        """
        if not self.is_git_repository(repo_dir):
            raise GitRepositoryNotFoundError(f"Directory '{repo_dir}' is not a Git repository.")

        status = self.get_status(repo_dir)
        if not status.is_clean and not force_dirty_stash:
            raise DirtyWorkingTreeError(
                "Cannot perform rollback: working tree contains uncommitted changes. "
                "Create a checkpoint or commit changes first to avoid data loss."
            )

        # 1. Create automatic PRE_ROLLBACK safety checkpoint
        safety_checkpoint = self.create_checkpoint(
            repo_dir,
            project_id=project_id,
            trigger_reason=CheckpointTrigger.PRE_ROLLBACK,
            message=f"Automatic safety checkpoint before rollback to {target_commit[:8]} ({target_checkpoint_id[:8]})",
            user_id=user_id,
            associated_id=target_checkpoint_id,
        )

        try:
            # 2. Check out all files from target_commit into index and worktree
            # Non-destructive: Does NOT alter branch ref or delete prior commits
            self.cli.run(["checkout", target_commit, "--", "."], cwd=repo_dir)

            # Check if any deleted files in target_commit need removal from worktree
            # git diff --name-status target_commit HEAD gives files that were added since target_commit
            diff_status_res = self.cli.run(["diff", "--name-status", target_commit, "HEAD"], cwd=repo_dir, check=False)
            if diff_status_res.returncode == 0:
                for line in diff_status_res.stdout.splitlines():
                    if line.startswith("A\t"):
                        new_file_to_remove = line.split("\t")[-1].strip()
                        file_on_disk = repo_dir / new_file_to_remove
                        if file_on_disk.exists() and file_on_disk.is_file():
                            try:
                                file_on_disk.unlink()
                            except Exception:
                                pass

            # Stage restored state
            self.cli.run(["add", "-A", "."], cwd=repo_dir)

            # 3. Create a new rollback commit
            rollback_msg = f"[DevForge Rollback] Restored state to checkpoint {target_checkpoint_id} ({target_commit[:8]})"
            self.cli.run(
                ["commit", "-m", rollback_msg],
                cwd=repo_dir,
                extra_env={"GIT_AUTHOR_NAME": "DevForge AI", "GIT_AUTHOR_EMAIL": "agent@devforge.local"},
            )

            new_status = self.get_status(repo_dir)
            new_commit = new_status.head_commit or ""

            return RollbackResult(
                success=True,
                target_commit=target_commit,
                new_commit=new_commit,
                safety_checkpoint_id=safety_checkpoint.checkpoint_id,
                affected_files=safety_checkpoint.affected_files,
                message=f"Successfully rolled back project to checkpoint {target_commit[:8]}. Full history preserved.",
            )

        except Exception as exc:
            logger.error("Safe rollback failed in '%s': %s", repo_dir, exc, exc_info=True)
            raise RollbackFailedError(f"Rollback execution failed: {exc}") from exc

