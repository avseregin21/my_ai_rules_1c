"""Runtime configuration from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    project_id: str
    source_root: Path
    index_path: Path
    git_repo_root: Path | None
    mcp_host: str
    mcp_port: int
    reindex_snapshot_commit: str | None = None

    @property
    def manifest_path(self) -> Path:
        return self.index_path / "manifest.json"

    @property
    def vectors_path(self) -> Path:
        return self.index_path / "vectors"

    @property
    def fts_path(self) -> Path:
        return self.index_path / "fts"

    @property
    def metadata_db_path(self) -> Path:
        return self.fts_path / "metadata.db"

    @property
    def bsl_db_path(self) -> Path:
        """BSL tables live in the same SQLite file as metadata (stage 2+)."""
        return self.metadata_db_path


def load_settings() -> Settings:
    project_id = os.environ.get("PROJECT_ID", "default")
    source_root = Path(os.environ.get("SOURCE_ROOT", "/data/src")).resolve()
    index_path = Path(os.environ.get("INDEX_PATH", "/data/index")).resolve()
    git_root_raw = os.environ.get("GIT_REPO_ROOT", "").strip()
    git_repo_root = Path(git_root_raw).resolve() if git_root_raw else None
    snapshot_commit = os.environ.get("REINDEX_SNAPSHOT_COMMIT", "").strip() or None

    return Settings(
        project_id=project_id,
        source_root=source_root,
        index_path=index_path,
        git_repo_root=git_repo_root,
        reindex_snapshot_commit=snapshot_commit,
        mcp_host=os.environ.get("MCP_HOST", "0.0.0.0"),
        mcp_port=int(os.environ.get("MCP_PORT", "8010")),
    )
