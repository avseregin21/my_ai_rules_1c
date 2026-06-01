"""Tests for BSL routine deduplication (KA2 reindex UNIQUE fix)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from avs_1c_graph_metadata_mcp.bsl.parser import dedupe_module_structure, parse_module
from avs_1c_graph_metadata_mcp.index.bundle import GraphBundle
from avs_1c_graph_metadata_mcp.index.graph_indexer import GraphIndexer

_DUPLICATE_MODULE = """
Процедура Дубль() Экспорт
    а = 1;
КонецПроцедуры

// Ложное срабатывание regex на отдельной строке:
Процедура Дубль()
    б = 2;
КонецПроцедуры

Функция Уникальная() Экспорт
    Возврат 0;
КонецФункции
"""


class TestBslDedupe(unittest.TestCase):
    def test_dedupe_module_structure(self) -> None:
        structure = parse_module(_DUPLICATE_MODULE)
        self.assertEqual(len(structure.procedures), 1)
        self.assertEqual(structure.procedures[0].name, "Дубль")
        self.assertEqual(len(structure.functions), 1)

    def test_index_bsl_module_no_unique_error(self) -> None:
        structure, skipped = dedupe_module_structure(parse_module(_DUPLICATE_MODULE))
        self.assertGreaterEqual(skipped, 0)

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "graph.db"
            bundle = GraphBundle(db)
            routines, calls = bundle.graph.index_bsl_module(
                "Test/Module.bsl",
                structure,
                [],
                owner_object=None,
            )
            bundle.close()

        self.assertEqual(routines, 2)
        self.assertEqual(calls, 0)

    def test_graph_indexer_duplicate_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "src"
            mod_dir = root / "CommonModules" / "ТестДубль"
            mod_dir.mkdir(parents=True)
            (mod_dir / "Module.bsl").write_text(_DUPLICATE_MODULE, encoding="utf-8")

            db = Path(tmp) / "index" / "graph" / "graph.db"
            bundle = GraphBundle(db)
            result = GraphIndexer(root, bundle.graph).full_reindex()
            bundle.close()

        self.assertEqual(result["status"], "ok")
        self.assertGreaterEqual(result["bsl"]["modules"], 1)


if __name__ == "__main__":
    unittest.main()
