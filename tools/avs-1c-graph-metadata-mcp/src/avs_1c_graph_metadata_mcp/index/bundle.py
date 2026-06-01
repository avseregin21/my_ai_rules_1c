"""Lazy-open graph index bundle."""

from __future__ import annotations

from pathlib import Path

from avs_1c_graph_metadata_mcp.index.graph_store import GraphStore


class GraphBundle:
    def __init__(self, graph_db_path: Path) -> None:
        self.graph_db_path = graph_db_path
        self._graph: GraphStore | None = None

    @property
    def graph(self) -> GraphStore:
        if self._graph is None:
            self.graph_db_path.parent.mkdir(parents=True, exist_ok=True)
            self._graph = GraphStore(self.graph_db_path)
        return self._graph

    def close(self) -> None:
        if self._graph is not None:
            self._graph.close()
            self._graph = None
