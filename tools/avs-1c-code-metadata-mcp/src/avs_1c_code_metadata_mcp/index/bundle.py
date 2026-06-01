"""Single-connection bundle for metadata, BSL, and graph stores."""

from __future__ import annotations

from pathlib import Path

from avs_1c_code_metadata_mcp.index.bsl_store import BslStore
from avs_1c_code_metadata_mcp.index.db import open_index_db
from avs_1c_code_metadata_mcp.index.graph_store import GraphStore
from avs_1c_code_metadata_mcp.index.store import MetadataStore


class IndexBundle:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._conn = open_index_db(db_path)
        self.metadata = MetadataStore(db_path, conn=self._conn, owns_conn=False)
        self.bsl = BslStore(db_path, conn=self._conn, owns_conn=False)
        self.graph = GraphStore(db_path, conn=self._conn, owns_conn=False)

    def close(self) -> None:
        self.graph.close()
        self.bsl.close()
        self.metadata.close()
        self._conn.close()

    def commit(self) -> None:
        self._conn.commit()
