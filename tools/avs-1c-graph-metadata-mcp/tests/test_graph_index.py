"""Tests for graph index build and query tools."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from avs_1c_graph_metadata_mcp.index.bundle import GraphBundle
from avs_1c_graph_metadata_mcp.index.graph_indexer import GraphIndexer
from avs_1c_graph_metadata_mcp.mdo.type_refs import metadata_type_to_qualified
from avs_1c_graph_metadata_mcp.tools.search_metadata import search_metadata

FIXTURES = Path(__file__).parent / "fixtures" / "mini_src"


class TestGraphIndex(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db = Path(self._tmpdir.name) / "graph" / "graph.db"
        self.bundle = GraphBundle(db)
        result = GraphIndexer(FIXTURES, self.bundle.graph).full_reindex()
        self.assertEqual(result["status"], "ok")
        self.assertGreater(self.bundle.graph.object_count(), 0)
        self.assertGreater(self.bundle.graph.edge_count(), 0)

    def tearDown(self) -> None:
        self.bundle.close()
        self._tmpdir.cleanup()

    def test_used_in_reverse(self) -> None:
        target = metadata_type_to_qualified("CatalogRef.Организации")
        self.assertEqual(target, "Справочник.Организации")
        data = self.bundle.graph.find_objects_using_object(target)
        self.assertGreaterEqual(data["count"], 1)
        self.assertTrue(any("ТестРегистр" in obj for obj in data["objects"]))

    def test_register_movements(self) -> None:
        data = self.bundle.graph.find_register_movement_docs("РегистрНакопления.ТестРегистр")
        self.assertGreaterEqual(data["count"], 1)
        self.assertIn("Документ.ТестДокумент", data["documents"])

    def test_search_metadata_list_attributes(self) -> None:
        raw = search_metadata(
            self.bundle.graph,
            json.dumps(
                {"operation": "list_attributes", "object_name": "Справочник.ТестСправочник"},
                ensure_ascii=False,
            ),
        )
        data = json.loads(raw)
        self.assertEqual(data["operation"], "list_attributes")
        self.assertTrue(data["attributes"])

    def test_resolve_qualified_name(self) -> None:
        data = self.bundle.graph.resolve_qualified_name("Справочник.ТестСправочник")
        self.assertTrue(data["resolved"])

    def test_find_by_guid(self) -> None:
        data = self.bundle.graph.find_by_guid("00000000-0000-0000-0000-000000000001")
        self.assertTrue(data["found"])
        self.assertEqual(data["object"]["full_name"], "Справочник.ТестСправочник")


if __name__ == "__main__":
    unittest.main()
