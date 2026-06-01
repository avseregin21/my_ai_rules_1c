"""Tests for call graph and graph_dependencies (stage 3)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from avs_1c_code_metadata_mcp.bsl.calls import extract_call_edges
from avs_1c_code_metadata_mcp.bsl.parser import parse_module
from avs_1c_code_metadata_mcp.index.bundle import IndexBundle
from avs_1c_code_metadata_mcp.index.full_indexer import FullIndexer
from avs_1c_code_metadata_mcp.mdo.type_refs import metadata_type_to_qualified
from avs_1c_code_metadata_mcp.tools.graph import (
    get_method_call_hierarchy,
    graph_dependencies,
)

FIXTURES = Path(__file__).parent / "fixtures" / "mini_src"
MODULE = FIXTURES / "CommonModules" / "ТестМодуль" / "Module.bsl"


class TestCallExtraction(unittest.TestCase):
    def test_extract_qualified_call(self) -> None:
        content = MODULE.read_text(encoding="utf-8")
        structure = parse_module(content)
        edges = extract_call_edges("CommonModules/ТестМодуль/Module.bsl", content, structure)
        qualified = {edge.callee_qualified for edge in edges}
        self.assertIn("РеглУчетСервер.ОтразитьДвижения", qualified)


class TestGraphTools(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db = Path(self._tmpdir.name) / "index.db"
        self.bundle = IndexBundle(db)
        result = FullIndexer(FIXTURES, self.bundle).full_reindex()
        self.assertEqual(result["status"], "ok")
        self.assertGreater(result["call_edges"], 0)
        self.assertGreater(result["type_refs"], 0)

    def tearDown(self) -> None:
        self.bundle.close()
        self._tmpdir.cleanup()

    def test_call_hierarchy_callees(self) -> None:
        raw = get_method_call_hierarchy(
            self.bundle.bsl,
            "ОбработкаПроведения",
            direction="callees",
            depth=2,
        )
        data = json.loads(raw)
        self.assertTrue(data["callees"])
        all_qualified = []
        for level in data["callees"]:
            for node in level["nodes"]:
                all_qualified.append(node["callee_qualified"])
        self.assertIn("РеглУчетСервер.ОтразитьДвижения", all_qualified)

    def test_graph_dependencies_reverse(self) -> None:
        target = metadata_type_to_qualified("CatalogRef.Организации")
        self.assertEqual(target, "Справочник.Организации")

        raw = graph_dependencies(
            self.bundle.graph,
            "Справочник.Организации",
            direction="reverse",
            limit=20,
        )
        data = json.loads(raw)
        self.assertGreaterEqual(data["count"], 1)
        sources = {edge["source_object"] for edge in data["edges"]}
        self.assertTrue(any("ТестРегистр" in source for source in sources))


if __name__ == "__main__":
    unittest.main()
