"""Stage 2 acceptance tests (TZ §10.2)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from avs_1c_graph_metadata_mcp.index.bundle import GraphBundle
from avs_1c_graph_metadata_mcp.index.graph_indexer import GraphIndexer
from avs_1c_graph_metadata_mcp.tools.semantic_search import (
    business_search,
    execute_graph_query,
    search_code,
    search_metadata_by_description,
)

FIXTURES = Path(__file__).parent / "fixtures" / "mini_src"


class TestStage2Search(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db = Path(self._tmpdir.name) / "graph" / "graph.db"
        self.bundle = GraphBundle(db)
        result = GraphIndexer(FIXTURES, self.bundle.graph).full_reindex()
        self.assertEqual(result["status"], "ok")

    def tearDown(self) -> None:
        self.bundle.close()
        self._tmpdir.cleanup()

    def test_search_metadata_by_description_synonym(self) -> None:
        raw = search_metadata_by_description(
            self.bundle.graph,
            "тестовый справочник",
            top_k=5,
        )
        data = json.loads(raw)
        self.assertGreater(data["count"], 0)
        names = {hit["full_name"] for hit in data["results"]}
        self.assertIn("Справочник.ТестСправочник", names)

    def test_search_code_l1_signature(self) -> None:
        raw = search_code(
            self.bundle.graph,
            "ОбработкаПроведения",
            search_type="fulltext",
            detail_level="L1",
            top_k=5,
        )
        data = json.loads(raw)
        self.assertGreater(data["count"], 0)
        hit = data["results"][0]
        self.assertIn("signature", hit)
        self.assertTrue(hit["signature"])

    def test_business_search_with_structure(self) -> None:
        raw = business_search(
            self.bundle.graph,
            FIXTURES,
            "MCP тестовый",
            top_k=3,
            include_structure=True,
        )
        data = json.loads(raw)
        self.assertGreater(data["count"], 0)
        first = data["results"][0]
        self.assertIn("structure", first)

    def test_execute_graph_query_neighbors(self) -> None:
        raw = execute_graph_query(
            self.bundle.graph,
            json.dumps(
                {
                    "operation": "neighbors",
                    "node": "Справочник.ТестСправочник",
                    "direction": "out",
                    "edge_types": ["USED_IN"],
                    "limit": 20,
                },
                ensure_ascii=False,
            ),
        )
        data = json.loads(raw)
        self.assertEqual(data["operation"], "neighbors")
        self.assertIn("result", data)
        self.assertIn("edges", data["result"])


if __name__ == "__main__":
    unittest.main()
