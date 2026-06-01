"""Index manifest (index_version, git commit, graph counts)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


INDEX_VERSION = 2


@dataclass
class Manifest:
    index_version: int
    project_id: str
    source_root: str
    last_indexed_commit: str | None
    last_incremental_at: str | None
    last_full_reindex_at: str | None
    embeddings: str
    graph_nodes: int = 0
    graph_edges: int = 0

    @classmethod
    def default(cls, project_id: str, source_root: str) -> Manifest:
        return cls(
            index_version=INDEX_VERSION,
            project_id=project_id,
            source_root=source_root,
            last_indexed_commit=None,
            last_incremental_at=None,
            last_full_reindex_at=None,
            embeddings="disabled",
            graph_nodes=0,
            graph_edges=0,
        )

    @classmethod
    def load(cls, path: Path) -> Manifest:
        if not path.is_file():
            return cls.default("", "")

        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            index_version=int(data.get("index_version", INDEX_VERSION)),
            project_id=str(data.get("project_id", "")),
            source_root=str(data.get("source_root", "")),
            last_indexed_commit=data.get("last_indexed_commit"),
            last_incremental_at=data.get("last_incremental_at"),
            last_full_reindex_at=data.get("last_full_reindex_at"),
            embeddings=str(data.get("embeddings", "disabled")),
            graph_nodes=int(data.get("graph_nodes", 0)),
            graph_edges=int(data.get("graph_edges", 0)),
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
