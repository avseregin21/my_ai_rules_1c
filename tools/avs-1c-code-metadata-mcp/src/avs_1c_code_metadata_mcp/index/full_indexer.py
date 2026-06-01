"""Full reindex: metadata (.mdo) + BSL (.bsl)."""

from __future__ import annotations

from pathlib import Path

from avs_1c_code_metadata_mcp.index.bundle import IndexBundle
from avs_1c_code_metadata_mcp.index.bsl_indexer import BslIndexer
from avs_1c_code_metadata_mcp.index.metadata_indexer import MetadataIndexer


class FullIndexer:
    def __init__(self, source_root: Path, bundle: IndexBundle) -> None:
        self.source_root = source_root
        self.bundle = bundle

    def full_reindex(self) -> dict:
        meta = MetadataIndexer(
            self.source_root,
            self.bundle.metadata,
            self.bundle.graph,
        ).full_reindex()
        bsl = BslIndexer(self.source_root, self.bundle.bsl).full_reindex()
        return {
            "status": "ok" if meta.get("status") == "ok" and bsl.get("status") == "ok" else "error",
            "metadata": meta,
            "bsl": bsl,
            "call_edges": self.bundle.bsl.call_edge_count(),
            "type_refs": self.bundle.graph.type_ref_count(),
        }
