"""Tests for metadata FTS index and search tools."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from avs_1c_code_metadata_mcp.index.metadata_indexer import MetadataIndexer
from avs_1c_code_metadata_mcp.index.store import MetadataStore
from avs_1c_code_metadata_mcp.tools.metadata import get_metadata_details, metadatasearch

FIXTURES = Path(__file__).parent / "fixtures" / "mini_src"


class TestMetadataSearch(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "metadata.db"
        self.store = MetadataStore(self.db_path)
        indexer = MetadataIndexer(FIXTURES, self.store)
        result = indexer.full_reindex()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["indexed"], 2)

    def tearDown(self) -> None:
        self.store.close()
        self._tmpdir.cleanup()

    def test_fts_by_synonym(self) -> None:
        raw = metadatasearch(self.store, "тестовый справочник", limit=5)
        data = json.loads(raw)
        self.assertGreaterEqual(data["count"], 1)
        names = [r["full_name"] for r in data["results"]]
        self.assertIn("Справочник.ТестСправочник", names)

    def test_fts_qualified_name(self) -> None:
        raw = metadatasearch(
            self.store,
            "РегистрНакопления.ТестРегистр",
            limit=5,
            grep=False,
        )
        data = json.loads(raw)
        self.assertGreaterEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["full_name"], "РегистрНакопления.ТестРегистр")

    def test_names_only(self) -> None:
        raw = metadatasearch(
            self.store,
            "регистр",
            limit=10,
            names_only=True,
        )
        data = json.loads(raw)
        self.assertIn("full_path", data["results"][0])

    def test_get_metadata_details(self) -> None:
        raw = get_metadata_details(self.store, FIXTURES, "Справочник.ТестСправочник")
        data = json.loads(raw)
        self.assertEqual(data["object"], "Справочник.ТестСправочник")
        self.assertEqual(len(data["tabular_sections"]), 1)
        attr_names = [a["name"] for a in data["attributes"]]
        self.assertIn("КодПоле", attr_names)

    def test_object_type_filter(self) -> None:
        raw = metadatasearch(
            self.store,
            "тест",
            limit=10,
            object_type="Справочники",
        )
        data = json.loads(raw)
        for hit in data["results"]:
            self.assertTrue(hit["full_name"].startswith("Справочник."))


if __name__ == "__main__":
    unittest.main()
