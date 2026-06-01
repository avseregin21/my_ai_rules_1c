"""Tests for BSL index and code search tools."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from avs_1c_code_metadata_mcp.index.bundle import IndexBundle
from avs_1c_code_metadata_mcp.index.full_indexer import FullIndexer
from avs_1c_code_metadata_mcp.tools.code import (
    codesearch,
    get_module_structure,
    search_function,
)

FIXTURES = Path(__file__).parent / "fixtures" / "mini_src"


class TestCodeSearch(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db = Path(self._tmpdir.name) / "index.db"
        self.bundle = IndexBundle(db)
        result = FullIndexer(FIXTURES, self.bundle).full_reindex()
        self.assertEqual(result["status"], "ok")
        self.bsl = self.bundle.bsl

    def tearDown(self) -> None:
        self.bundle.close()
        self._tmpdir.cleanup()

    def test_search_function_exact(self) -> None:
        raw = search_function(self.bsl, "ОбработкаПроведения", exact=True)
        data = json.loads(raw)
        self.assertGreaterEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["name"], "ОбработкаПроведения")

    def test_codesearch_fragment(self) -> None:
        raw = codesearch(self.bsl, "РеглУчетСервер.ОтразитьДвижения", limit=5)
        data = json.loads(raw)
        self.assertGreaterEqual(data["count"], 1)
        self.assertIn("ОтразитьДвижения", data["results"][0]["snippet"])

    def test_get_module_structure(self) -> None:
        raw = get_module_structure(
            self.bsl,
            "CommonModules/ТестМодуль/Module.bsl",
        )
        data = json.loads(raw)
        self.assertIn("procedures", data)
        names = [p["name"] for p in data["procedures"]]
        self.assertIn("ОбработкаПроведения", names)


if __name__ == "__main__":
    unittest.main()
