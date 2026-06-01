"""Tests for trace_impact and trace_call_chain."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from avs_1c_graph_metadata_mcp.index.bundle import GraphBundle
from avs_1c_graph_metadata_mcp.index.graph_indexer import GraphIndexer

FIXTURES = Path(__file__).parent / "fixtures" / "mini_src"


class TestTraceTools(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db = Path(self._tmpdir.name) / "graph" / "graph.db"
        self.bundle = GraphBundle(db)
        GraphIndexer(FIXTURES, self.bundle.graph).full_reindex()

    def tearDown(self) -> None:
        self.bundle.close()
        self._tmpdir.cleanup()

    def test_trace_impact_downstream(self) -> None:
        data = self.bundle.graph.trace_impact(
            "Справочник.Организации",
            depth=2,
            direction="downstream",
            relationship_types=["USED_IN"],
        )
        self.assertIsNotNone(data["resolved"])
        self.assertTrue(data["levels"])

    def test_trace_call_chain_callees(self) -> None:
        data = self.bundle.graph.trace_call_chain(
            "ОбработкаПроведения",
            object_name="Документ.ТестДокумент",
            direction="callees",
            depth=2,
        )
        self.assertTrue(data["start_nodes"])
        all_targets = []
        for level in data["levels"]:
            for node in level["nodes"]:
                if "callee_qualified" in node:
                    all_targets.append(node["callee_qualified"])
        self.assertIn("РеглУчетСервер.ОтразитьДвижения", all_targets)


if __name__ == "__main__":
    unittest.main()
