"""Git diff between last_indexed_commit and HEAD for incremental reindex."""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

_MDO_SUFFIX = ".mdo"
_BSL_SUFFIX = ".bsl"


@dataclass(frozen=True)
class GitDiffChanges:
    """Paths relative to SOURCE_ROOT (posix)."""

    mdo_added: list[str] = field(default_factory=list)
    mdo_modified: list[str] = field(default_factory=list)
    mdo_deleted: list[str] = field(default_factory=list)
    bsl_added: list[str] = field(default_factory=list)
    bsl_modified: list[str] = field(default_factory=list)
    bsl_deleted: list[str] = field(default_factory=list)

    @property
    def total_files(self) -> int:
        return (
            len(self.mdo_added)
            + len(self.mdo_modified)
            + len(self.mdo_deleted)
            + len(self.bsl_added)
            + len(self.bsl_modified)
            + len(self.bsl_deleted)
        )


class GitTracker:
    def __init__(self, source_root: Path, git_repo_root: Path | None) -> None:
        self.source_root = source_root.resolve()
        self.git_root = _resolve_git_root(self.source_root, git_repo_root)
        self.source_prefix = _source_prefix(self.git_root, self.source_root)
        if self.git_root:
            _git_config(self.git_root, "core.quotepath", "false")

    @property
    def available(self) -> bool:
        return self.git_root is not None and self.source_prefix is not None

    def head_commit(self) -> str | None:
        if not self.git_root:
            return None
        return _git_rev_parse(self.git_root, "HEAD")

    def commit_exists(self, commit: str) -> bool:
        if not self.git_root:
            return False
        proc = subprocess.run(
            ["git", "-C", str(self.git_root), "cat-file", "-e", f"{commit}^{{commit}}"],
            capture_output=True,
            text=True,
        )
        return proc.returncode == 0

    def is_ancestor(self, ancestor_commit: str, descendant_commit: str = "HEAD") -> bool:
        if not self.git_root:
            return False
        proc = subprocess.run(
            [
                "git",
                "-C",
                str(self.git_root),
                "merge-base",
                "--is-ancestor",
                ancestor_commit,
                descendant_commit,
            ],
            capture_output=True,
            text=True,
        )
        return proc.returncode == 0

    def diff_since(self, from_commit: str) -> GitDiffChanges | None:
        if not self.available or not self.source_prefix:
            return None
        if not self.commit_exists(from_commit):
            logger.warning("Commit %s not found in %s", from_commit, self.git_root)
            return None

        proc = subprocess.run(
            [
                "git",
                "-C",
                str(self.git_root),
                "diff",
                "--name-status",
                "--find-renames=50%",
                f"{from_commit}..HEAD",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            logger.warning("git diff failed: %s", proc.stderr.strip())
            return None

        changes = GitDiffChanges()
        prefix = self.source_prefix
        if prefix and not prefix.endswith("/"):
            prefix_slash = prefix + "/"
        else:
            prefix_slash = prefix

        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue

            status = parts[0]
            if status.startswith("R") and len(parts) >= 3:
                old_repo = _normalize_repo_path(parts[1])
                new_repo = _normalize_repo_path(parts[2])
                _apply_delete(changes, old_repo, prefix_slash)
                _apply_add_or_modify(changes, new_repo, prefix_slash, "A")
                continue

            repo_path = _normalize_repo_path(parts[1])
            code = status[0] if status else "M"
            if code == "D":
                _apply_delete(changes, repo_path, prefix_slash)
            elif code in ("A", "M"):
                _apply_add_or_modify(changes, repo_path, prefix_slash, code)
            elif code == "T":
                _apply_add_or_modify(changes, repo_path, prefix_slash, "M")

        return changes


def _resolve_git_root(source_root: Path, git_repo_root: Path | None) -> Path | None:
    candidates: list[Path] = []
    if git_repo_root:
        candidates.append(git_repo_root.resolve())
    candidates.append(source_root)

    for root in candidates:
        if (root / ".git").exists():
            return root
        found = _git_toplevel(root)
        if found:
            return found
    return None


def _git_toplevel(start: Path) -> Path | None:
    proc = subprocess.run(
        ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        return None
    path = proc.stdout.strip()
    return Path(path).resolve() if path else None


def _source_prefix(git_root: Path | None, source_root: Path) -> str | None:
    if not git_root:
        return None
    try:
        rel = source_root.relative_to(git_root)
    except ValueError:
        return None
    return rel.as_posix()


def _git_config(git_root: Path, key: str, value: str) -> None:
    subprocess.run(
        ["git", "-C", str(git_root), "config", key, value],
        capture_output=True,
        text=True,
    )


def _normalize_repo_path(path: str) -> str:
    path = path.strip().strip('"')
    return path.replace("\\", "/")


def _git_rev_parse(git_root: Path, ref: str) -> str | None:
    proc = subprocess.run(
        ["git", "-C", str(git_root), "rev-parse", ref],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def _repo_path_to_source_rel(repo_path: str, prefix_slash: str) -> str | None:
    if prefix_slash:
        if not repo_path.startswith(prefix_slash):
            return None
        rel = repo_path[len(prefix_slash) :]
    else:
        rel = repo_path
    return rel.replace("\\", "/")


def _classify_rel(rel: str, changes: GitDiffChanges, *, deleted: bool, added: bool) -> None:
    lower = rel.lower()
    if lower.endswith(_MDO_SUFFIX):
        if deleted:
            changes.mdo_deleted.append(rel)
        elif added:
            changes.mdo_added.append(rel)
        else:
            changes.mdo_modified.append(rel)
    elif lower.endswith(_BSL_SUFFIX):
        if deleted:
            changes.bsl_deleted.append(rel)
        elif added:
            changes.bsl_added.append(rel)
        else:
            changes.bsl_modified.append(rel)


def _apply_delete(changes: GitDiffChanges, repo_path: str, prefix_slash: str) -> None:
    rel = _repo_path_to_source_rel(repo_path, prefix_slash)
    if rel:
        _classify_rel(rel, changes, deleted=True, added=False)


def _apply_add_or_modify(
    changes: GitDiffChanges,
    repo_path: str,
    prefix_slash: str,
    code: str,
) -> None:
    rel = _repo_path_to_source_rel(repo_path, prefix_slash)
    if rel:
        _classify_rel(rel, changes, deleted=False, added=(code == "A"))

